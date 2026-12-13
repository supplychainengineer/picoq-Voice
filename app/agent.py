"""A connector for AI assistants (MCP, streamable HTTP at /mcp): any assistant can find Gowribidanur's shops near a
place, this shop's prices and stock, and the deals it published by voice. Read-only: nothing an assistant asks can
change the shop. No key needed, and only what a customer at the counter could see is shared (never costs or margins).

Add it in Claude: Settings -> Connectors -> Add custom connector -> https://<this app>/mcp
"""
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from . import localbiz, nearby, parse, storefront
from .stores import STORES

router = APIRouter()
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SHOPS = list(STORES)                        # kirana, barber, bakery, fresh: every shop on this app


def _shops_text() -> str:
    return ", ".join(f"{storefront.shop_name(k)} ({STORES[k]['kind'] if k != 'fresh' else 'vegetables and fruits'})" for k in SHOPS)


SHOP_ARG = {"type": "string", "enum": SHOPS,
            "description": "One shop: kirana (groceries), fresh (vegetables and fruits), bakery, barber. Leave out to search every shop."}
INSTRUCTIONS = ("Picoq: shops in Gowribidanur (Gauribidanur), Karnataka, India. Use find_shops_near for 'shops near me' "
                "or a kind of shop (milk, petrol, vegetables, fruits, flowers, bakery, grocery); shop_products for what "
                f"the Picoq shops sell ({_shops_text()}): prices, whether it's in stock and whether the shop is open now. "
                "Leave out 'shop' to search all of them (tomatoes and onions are at the vegetable shop); shop_deals for "
                "their current deals. Stock is live from the shop's own records. barber_times gives barbers' open times and "
                "bakery_cakes bakeries' whole-cake prices, each with the advance/cancellation policy and a book_online / "
                "order_online link: give the person that link, where they pick the time or cake and pay the advance "
                "(you can't book or pay for them). "
                "Distances are straight-line. Give the map link with each shop.")
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
TOOLS = [
    {"name": "find_shops_near", "title": "Shops near me in Gowribidanur",
     "description": "The nearest shops in Gowribidanur, nearest first, with distance and a Google Maps link. Optionally "
                    "only one type. 'near' is the person's location as 'lat,lng', or a landmark in town (Gandhi Circle, "
                    "KSRTC Bus Stand, BH Road, Nagappa Block, Madhugiri Road...); without it, distances are from Gandhi Circle.",
     "inputSchema": {"type": "object", "properties": {
         "near": {"type": "string", "description": "'13.6095,77.5185' or a landmark in Gowribidanur"},
         "type": {"type": "string", "enum": nearby.TYPES, "description": "grocery includes supermarkets"},
         "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 5}}},
     "annotations": READ_ONLY},
    {"name": "shop_products", "title": "Picoq shops' prices and stock",
     "description": f"What the Picoq shops in Gowribidanur sell, live: {_shops_text()}. Selling price in rupees, "
                    "availability (in_stock, few_left, out_of_stock) and whether the shop is open now. Optionally only "
                    "products matching 'item' (e.g. 'tomato', 'shampoo', 'puff') and only one 'shop'; without 'shop', every shop is searched.",
     "inputSchema": {"type": "object", "properties": {"item": {"type": "string"}, "shop": SHOP_ARG}},
     "annotations": READ_ONLY},
    # search + fetch: the pair ChatGPT connectors (deep research, company knowledge) look for
    {"name": "search", "title": "Search the Picoq shops",
     "description": f"Search every Picoq shop in Gowribidanur ({_shops_text()}) for a product, live: returns matching items with ids for fetch.",
     "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
     "annotations": READ_ONLY},
    {"name": "fetch", "title": "One item's live price and stock",
     "description": "The full live record for an id from search: price in rupees, availability, whether the shop is open.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
     "annotations": READ_ONLY},
    {"name": "barber_times", "title": "Barber open times in Gowribidanur",
     "description": "Barbers in Gowribidanur with their next open times, the advance to hold a slot, the booking charge and "
                    "cancellation fee, and a book_online link: a page where the person picks the time and pays the "
                    "advance. Give them that link; you can't book or pay for them.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": READ_ONLY},
    {"name": "bakery_cakes", "title": "Cake orders from Gowribidanur bakeries",
     "description": "Bakeries in Gowribidanur with whole-cake prices per kg (normal, premium, photo, custom), how many hours "
                    "ahead to order, the advance and cancellation policy, and an order_online link: a page where the "
                    "person orders and pays the advance. Give them that link; you can't order for them.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": READ_ONLY},
    {"name": "shop_deals", "title": "Picoq shops' deals",
     "description": "Deals the Picoq shops published (the owner says 'clear the shampoos' and publishes one), newest first. "
                    "Optionally only one 'shop'.",
     "inputSchema": {"type": "object", "properties": {"shop": SHOP_ARG}},
     "annotations": READ_ONLY},
]


def _point(near: str) -> tuple[float | None, float | None, str]:
    """'13.61,77.51' -> that point; a landmark -> the first shop whose name has all its words; else none."""
    near = (near or "").strip()
    if not near:
        return None, None, ""
    try:
        lat, lng = (float(x) for x in near.replace(" ", "").split(","))
        return lat, lng, ""
    except ValueError:
        pass
    words = {w for w in parse._norm(near).replace(",", " ").split() if w not in {"near", "the", "gowribidanur", "gauribidanur"}}
    for name, _typ, lat, lng in [nearby.own_shop(), *nearby.SHOPS]:
        if words and words <= set(parse._norm(name).replace(",", " ").split()):
            return lat, lng, name
    return None, None, ""


def find_shops_near(near: str = "", type: str = "", limit: int = 5) -> dict:
    lat, lng, landmark = _point(near)
    found = nearby.near(lat, lng, type if type in nearby.TYPES else None, limit=int(limit or 5))
    found["from"] = f"next to {landmark}" if landmark else found["from"]
    for s in found["shops"]:
        s["type"] = nearby.LABEL[s["type"]]["en"]
    return found


def _which(shop: str) -> list[str]:
    if shop and shop not in STORES:
        raise ValueError(f"unknown shop {shop!r}; one of {', '.join(SHOPS)}")
    return [shop] if shop else SHOPS


def _head(c: dict, key: str) -> dict:
    return {"shop": c["shop"], "shop_id": key, "kind": STORES[key]["kind"]} | {k: c[k] for k in ("map", "open_now", "stock_updated_at", "page")}


def shop_products(item: str = "", shop: str = "") -> dict:
    shops, products = [], []
    for key in _which(shop):
        c = storefront.catalogue(item, key)
        if item and not c["products"] and not shop:
            continue                           # searching every shop: only the shops that have it
        shops.append(_head(c, key) | {"matched": len(c["products"])})
        products += [p | {"shop": c["shop"], "shop_id": key} for p in c["products"][:40]]
    out = {"products": products[:60], "matched": sum(s["matched"] for s in shops), "shops": shops}
    if len(shops) == 1:                        # one shop: its details at the top, as before
        out = {k: v for k, v in shops[0].items() if k != "matched"} | out
    if item and not shops:
        out["note"] = f"No Picoq shop has '{item}' on its list."
    return out


def shop_deals(shop: str = "") -> dict:
    deals = []
    for key in _which(shop):
        c = storefront.catalogue(store=key)
        deals += [d | {"shop": c["shop"], "shop_id": key, "map": c["map"], "open_now": c["open_now"]} for d in c["deals"]]
    return {"deals": sorted(deals, key=lambda d: d["published"], reverse=True)}


def _item_id(key: str, name: str) -> str:
    return f"product:{name}" if key == "kirana" else f"product:{key}:{name}"   # the kirana's ids stay as they were


def search(query: str = "") -> dict:
    results = []
    for key in SHOPS:
        c = storefront.catalogue(query[:60], key)
        if not c["products"]:                  # nothing matched every word: try any word
            words = [w for w in query.casefold().split() if len(w) > 2]
            c["products"] = [p for p in storefront.catalogue(store=key)["products"]
                             if any(w in (p["product"] + " " + p["category"]).casefold() for w in words)]
        results += [{"id": _item_id(key, p["product"]), "title": f"{p['product']} at {c['shop']}: ₹{p['price_rupees']:g}, "
                     f"{storefront.LABEL[p['availability']].lower()}", "url": f"{c['page']}#{p['product'].replace(' ', '-')}"}
                    for p in c["products"]]
    return {"results": results[:20]}


def fetch(id: str = "") -> dict:
    rest = id.removeprefix("product:")
    key, _, name = rest.partition(":")
    if key not in STORES:                      # an id from before every shop was searched: the kirana's
        key, name = "kirana", rest
    c = storefront.catalogue(store=key)
    p = next((x for x in c["products"] if x["product"] == name), None)
    if not p:
        raise ValueError(f"no product with id {id!r}; use search first")
    text = (f"{p['product']} ({p['category']}) at {c['shop']}, {c['place']}: ₹{p['price_rupees']:g}, "
            f"{storefront.LABEL[p['availability']].lower()}. The shop is {'open' if c['open_now'] else 'closed'} now. "
            f"Map: {c['map']}. Stock last updated {c['stock_updated_at'] or 'not yet'}.")
    return {"id": id, "title": f"{p['product']} at {c['shop']}", "text": text, "url": c["page"],
            "metadata": {"price_rupees": p["price_rupees"], "availability": p["availability"], "open_now": c["open_now"],
                         "shop": c["shop"], "map": c["map"]}}


def _local(key: str) -> dict:
    data = localbiz.public()
    if data is None:
        return {"available": False, "note": "Online booking isn't connected right now. Use find_shops_near to find one."}
    return {"available": True, key: data.get(key, []), "how_to_book": data.get("how_to_book", ""),
            "updated_at": data.get("updated_at")}


def barber_times() -> dict:
    return _local("barbers")


def bakery_cakes() -> dict:
    return _local("bakeries")


CALLS = {"find_shops_near": find_shops_near, "shop_products": shop_products, "search": search, "fetch": fetch,
         "shop_deals": shop_deals, "barber_times": barber_times, "bakery_cakes": bakery_cakes}


def _result(rid, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _error(rid, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}


def handle(msg: dict) -> dict | None:
    """One JSON-RPC message -> its response (None for a notification)."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid request")
    rid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if "id" not in msg:
        return None                                   # notifications/initialized and the like
    if method == "initialize":
        asked = params.get("protocolVersion")
        return _result(rid, {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0],
                             "capabilities": {"tools": {"listChanged": False}},
                             "serverInfo": {"name": "picoq-gowribidanur", "title": "Picoq: shops in Gowribidanur", "version": "1.0"},
                             "instructions": INSTRUCTIONS})
    if method == "ping":
        return _result(rid, {})
    if method == "tools/list":
        return _result(rid, {"tools": TOOLS})
    if method == "tools/call":
        fn = CALLS.get(params.get("name"))
        if not fn:
            return _error(rid, -32602, f"Unknown tool: {params.get('name')}")
        args = params.get("arguments") or {}
        try:
            out = fn(**{k: v for k, v in args.items() if k in fn.__code__.co_varnames[:fn.__code__.co_argcount]})
        except (TypeError, ValueError) as e:
            return _result(rid, {"content": [{"type": "text", "text": f"Couldn't read the arguments: {e}"}], "isError": True})
        return _result(rid, {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
                             "structuredContent": out, "isError": False})
    return _error(rid, -32601, f"Method not found: {method}")


@router.post("/mcp")
async def mcp(request: Request):
    try:
        body = await request.json()
    except ValueError:
        return JSONResponse(_error(None, -32700, "Parse error"), status_code=400)
    if isinstance(body, list):                        # a batch (older clients)
        out = [r for r in (handle(m) for m in body) if r is not None]
        return JSONResponse(out) if out else Response(status_code=202)
    out = handle(body)
    return JSONResponse(out) if out is not None else Response(status_code=202)


@router.get("/mcp")
@router.delete("/mcp")
def mcp_no_stream():
    """No server-to-client stream and no sessions: every answer comes back on its own POST."""
    return Response(status_code=405, headers={"Allow": "POST"})
