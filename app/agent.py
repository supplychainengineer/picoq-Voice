"""A connector for AI assistants (MCP, streamable HTTP at /mcp): any assistant can find Gowribidanur's shops near a
place, this shop's prices and stock, and the deals it published by voice. Read-only: nothing an assistant asks can
change the shop. No key needed, and only what a customer at the counter could see is shared (never costs or margins).

Add it in Claude: Settings -> Connectors -> Add custom connector -> https://<this app>/mcp
"""
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from . import db, insights, nearby, parse

router = APIRouter()
VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = ("Picoq: shops in Gowribidanur (Gauribidanur), Karnataka, India. Use find_shops_near for 'shops near me' "
                "or a kind of shop (milk, petrol, vegetables, fruits, flowers, bakery, grocery); shop_products for what "
                f"{nearby.own_shop()[0]} sells, its prices and whether it's in stock; shop_deals for its current deals. "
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
    {"name": "shop_products", "title": "This shop's prices and stock",
     "description": f"What {nearby.own_shop()[0]} (Gowribidanur) sells: selling price in rupees and whether it's in stock. "
                    "Optionally only products matching 'item' (e.g. 'shampoo', 'Colgate').",
     "inputSchema": {"type": "object", "properties": {"item": {"type": "string"}}},
     "annotations": READ_ONLY},
    {"name": "shop_deals", "title": "This shop's deals",
     "description": f"Deals {nearby.own_shop()[0]} published (the owner says 'clear the shampoos' and publishes one), newest first.",
     "inputSchema": {"type": "object", "properties": {}},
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


def shop_products(item: str = "") -> dict:
    name, _t, lat, lng = nearby.own_shop()
    with db.connect() as con:
        products = db.products(con)
        names: dict[int, set[str]] = {}
        for pid, alias in db.aliases(con):
            names.setdefault(pid, set()).add(alias)
    asked = [w for w in parse._norm(item).split() if w not in {"price", "of", "the", "a", "an"}]
    rows = []
    for p in products:
        text = " ".join([p["name"], p["category"], *names.get(p["id"], ())]).casefold()
        if all(w in text for w in asked):
            rows.append({"product": p["name"], "category": p["category"], "price_rupees": p["price"],
                         "in_stock": p["stock"] > 0})
    return {"shop": name, "map": f"https://maps.google.com/?q={lat:.6f},{lng:.6f}", "products": rows[:40],
            "matched": len(rows)}


def shop_deals() -> dict:
    name, _t, lat, lng = nearby.own_shop()
    with db.connect() as con:
        deals = [{"deal": d["title"], "price_rupees": d["price"], "published": d["created_at"][:16]} for d in insights.deals(con)]
    return {"shop": name, "map": f"https://maps.google.com/?q={lat:.6f},{lng:.6f}", "deals": deals}


CALLS = {"find_shops_near": find_shops_near, "shop_products": shop_products, "shop_deals": shop_deals}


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
