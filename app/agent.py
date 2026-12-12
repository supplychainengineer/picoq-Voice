"""Picoq for AI agents: a small, read-only MCP server at /mcp (Streamable HTTP).

Any MCP client (Claude, the MCP inspector, other agents) can find prices and deals at the town's shops on Picoq
Local, and ask this shop's own numbers. Nothing here writes: no sales, no stock, no deals.

- find_price(item):        Picoq Local's price search   (GET {PICOQ_LOCAL_URL}/api/local/search?q=, bot key)
- shop_deals():            deals running in town        (GET {PICOQ_LOCAL_URL}/api/local/deals, bot key)
- shop_insights(question): this shop's profit / stuck stock / reorder / today answers, from the voice app's own book
"""
import contextlib
import re

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from . import db, insights, keys, lang, local, parse

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)

server = MCPServer(
    name="picoq",
    log_level="WARNING",
    title="Picoq: shops in Gowribidanur",
    instructions=(
        "Picoq knows prices and deals at local shops in Gowribidanur (Karnataka, India), collected in person, and one "
        "shop's own sales book. Prices are in paise (integer) unless a field says rupees. Each price has the time it "
        "was seen: say when, don't claim it is the cheapest in town or that stock is guaranteed. Deals run while "
        "stocks last."),
)


def _local(call, *args):
    """A Picoq Local call, with its failure said plainly to the agent ("PICOQ_BOT_KEY not set", unreachable...)."""
    try:
        return call(*args)
    except keys.KeyNotSet as e:
        raise ToolError(f"{e}: key not set, so Picoq Local can't be asked.") from None
    except httpx.HTTPStatusError as e:
        raise ToolError(f"Picoq Local answered {e.response.status_code}.") from None
    except httpx.HTTPError:
        raise ToolError("Picoq Local isn't reachable right now.") from None


# Picoq Local's answers are made for its own bot. Who collected a price, where they stood and how long it took are
# Picoq's people's details, not the shop's: never given to an agent. (Shop names, addresses, maps stay.)
_PRIVATE = {"actor", "trip_id", "lat", "lng", "minutes", "recorded_at", "source", "phone_number", "wanted"}


def _public(value):
    if isinstance(value, dict):
        return {k: _public(v) for k, v in value.items()
                if k not in _PRIVATE and not k.startswith(("collector", "customer"))}
    if isinstance(value, list):
        return [_public(v) for v in value]
    return value


@server.tool(title="Find a price at local shops", annotations=READ_ONLY)
def find_price(item: str) -> dict:
    """Prices for an item at Picoq's shops in Gowribidanur, e.g. "Diet Coke", "tomato", "Sunsilk shampoo".

    Returns Picoq Local's answer: status "results" (offers per shop: price in paise, unit, when it was seen and
    whether the price and stock are still current), "clarify" (several variants: ask which one), or "no_results"
    (with close suggestions when there are some). Matching deals are under shop_deals.
    """
    item = item.strip()
    if len(item) < 2:
        raise ToolError("Say which item, e.g. \"rice 5 kg\".")
    return _public(_local(local.search, item[:120]))


@server.tool(title="Deals running at local shops", annotations=READ_ONLY)
def shop_deals() -> dict:
    """Deals running today at Picoq's shops, biggest saving first: item, MRP and deal price in paise (or an offer
    such as "Buy 1 Get 1 Free"), the shop, its map link and the last day of the deal."""
    keep = ("title", "shop", "mrp_paise", "price_paise", "saving_paise", "offer", "ends_on", "map")
    return {"deals": [{k: d.get(k) for k in keep} for d in _local(local.deals, 30)]}   # only these fields


_KINDS = {
    "profit": r"profit|money|earn|margin|best|top",
    "stuck": r"stuck|slow|not sell|unsold|dead|clear",
    "reorder": r"reorder|re-order|restock|order|running out|low|buy more",
    "today": r"today|sales|so far|how much did i",
}


def _kind(question: str) -> tuple[str | None, dict]:
    with db.connect() as con:
        said = parse.understand(question, db.products(con), db.aliases(con), "")
    if said["intent"].startswith("ask_"):
        return said["intent"][4:], said
    q = question.casefold()
    return next((k for k, words in _KINDS.items() if re.search(rf"\b({words})", q)), None), said


@server.tool(title="This shop's numbers", annotations=READ_ONLY.model_copy(update={"open_world_hint": False}))
def shop_insights(question: str) -> dict:
    """Answers from this shop's own sales book (the Picoq voice app): which products made the most profit this
    month, what stock is stuck (unsold for 21 days, and the cash locked in it), what to reorder (high-profit items
    with under 7 days of stock left), today's, yesterday's or this week's sales, or one product's stock and price
    ("how many Lux left?"). Ask in plain words, e.g. "what's stuck?". Kannada, Telugu and Hindi questions work too.
    A question that is none of these gets the profit, stuck and reorder answers."""
    kind, said = _kind(question)
    code = lang.detect_lang(question) if kind else "en"
    with db.connect() as con:
        if kind == "item":
            return {"question": "item", **insights.item(con, code, said["product_id"], said.get("qty"))}
        if kind:
            return {"question": kind, **getattr(insights, kind)(con, code)}
        return {"question": "overview", **{k: getattr(insights, k)(con, "en") for k in ("profit", "stuck", "reorder")}}


# --- serving it at /mcp inside the FastAPI app -----------------------------------------------------------------------

class _Endpoint:
    """ASGI endpoint for /mcp. The MCP session manager runs once per app start (see `running`)."""
    app = None

    async def __call__(self, scope, receive, send):
        if self.app is None:
            raise RuntimeError("The MCP server isn't running: start the app with its lifespan.")
        await self.app(scope, receive, send)


endpoint = _Endpoint()


@contextlib.asynccontextmanager
async def running():
    """Start the MCP server with the app. Stateless JSON: any client, any number of app workers, no sessions to keep.
    Read-only tools, so the Host header isn't restricted (the app is reached by LAN address or tunnel at demos)."""
    endpoint.app = server.streamable_http_app(
        streamable_http_path="/mcp", stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    try:
        async with server.session_manager.run():
            yield
    finally:
        endpoint.app = None
