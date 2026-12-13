"""Orders from AI agents: hold items for pickup, and the shop owner says yes or no by voice.

An agent (Claude, via the MCP server) asks for items. The request waits on the shop's phone, read aloud. "Haudu" (yes)
accepts it and records the sale, so stock goes down and plain undo works. "Illa" (no) declines it. A request nobody
answers expires after 10 minutes. Nothing is paid online and nobody's name or number is taken: the buyer pays at the
counter. Limits keep a runaway agent from flooding the counter.
"""
import json
import secrets
from datetime import datetime, timedelta

from . import db, lang, parse

TTL_MINUTES = 10
MAX_ITEMS = 10     # different items in one order
MAX_QTY = 20       # of one item
MAX_OPEN = 5       # orders waiting at once, from all agents


class OrderError(ValueError):
    """A request the shop can't take, said plainly so the agent can tell the person."""


def _expire(con) -> None:
    t = db.now().isoformat()
    con.execute("UPDATE orders SET status='expired', decided_at=expires_at WHERE status='pending' AND expires_at<=?", (t,))


def _find(con, words: str) -> dict:
    """The one product meant by the agent's words, or OrderError naming the choices."""
    products = {p["id"]: p for p in db.products(con)}
    said = " ".join(parse._norm(words).split())
    exact = [p for p in products.values() if p["name"].casefold() == words.strip().casefold()]
    if exact:
        return exact[0]
    m = parse.match(said, db.aliases(con), products)
    if m["status"] == "matched":
        return products[m["product"]["id"]]
    # a guess must share a word's start with the request: "colgate" may mean either Colgate, "iphone" isn't Pond's
    heads = {w[:3] for w in said.split() if len(w) >= 3}
    names_of = {}
    for pid, alias in db.aliases(con):
        names_of.setdefault(pid, set()).update(w[:3] for w in alias.split())
    options = [o for o in m["options"] if heads & names_of.get(o["id"], set())]
    if m["status"] == "unclear" and options:
        names = ", ".join(o["name"] for o in options)
        raise OrderError(f"\"{words}\" could be {names}. Ask which one, then order it by that name.")
    raise OrderError(f"This shop doesn't stock \"{words}\". Try find_price for other shops in town.")


def request(con, items: list[dict]) -> dict:
    """items: [{"item": "Maggi", "qty": 2}, ...] -> the waiting order (code, items, total, expiry)."""
    _expire(con)
    if not items:
        raise OrderError("Say which items, e.g. [{\"item\": \"Maggi\", \"qty\": 2}].")
    if len(items) > MAX_ITEMS:
        raise OrderError(f"At most {MAX_ITEMS} different items in one order.")
    waiting = con.execute("SELECT COUNT(*) FROM orders WHERE status='pending'").fetchone()[0]
    if waiting >= MAX_OPEN:
        raise OrderError("The shop already has orders waiting for an answer. Try again in a few minutes.")
    lines: dict[int, dict] = {}
    for it in items:
        words = str(it.get("item", "")).strip()[:80]
        try:
            qty = int(it.get("qty", 1))
        except (TypeError, ValueError):
            raise OrderError(f"Quantity for \"{words}\" must be a whole number.") from None
        if len(words) < 2:
            raise OrderError("Each item needs a name, e.g. \"Maggi\".")
        if not 1 <= qty <= MAX_QTY:
            raise OrderError(f"Order between 1 and {MAX_QTY} of each item.")
        p = _find(con, words)
        line = lines.setdefault(p["id"], {"product_id": p["id"], "name": p["name"], "qty": 0, "price": p["price"]})
        line["qty"] += qty
        if line["qty"] > MAX_QTY:
            raise OrderError(f"Order between 1 and {MAX_QTY} of each item.")
        if line["qty"] > p["stock"]:
            left = int(p["stock"])
            raise OrderError(f"Only {left} {p['name']} left." if left else f"{p['name']} is out of stock.")
    rows = list(lines.values())
    total = round(sum(l["qty"] * l["price"] for l in rows), 2)
    at = db.now()
    code = "PQ-" + secrets.token_hex(3).upper()   # not a counter: one agent can't look up another's orders
    con.execute("INSERT INTO orders(code,at,expires_at,items,total) VALUES(?,?,?,?,?)",
                (code, at.isoformat(), (at + timedelta(minutes=TTL_MINUTES)).isoformat(), json.dumps(rows), total))
    return get(con, code)


def _row(con, code: str):
    return con.execute("SELECT * FROM orders WHERE code=?", (code.strip().upper(),)).fetchone()


def _view(r) -> dict:
    left = (datetime.fromisoformat(r["expires_at"]) - db.now()).total_seconds()
    return {"id": r["id"], "order_id": r["code"], "status": r["status"], "items": json.loads(r["items"]),
            "total": r["total"], "at": r["at"], "seconds_left": max(0, round(left)) if r["status"] == "pending" else 0}


def get(con, code: str) -> dict | None:
    _expire(con)
    r = _row(con, code)
    return _view(r) if r else None


def pending(con) -> list[dict]:
    _expire(con)
    return [_view(r) for r in con.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id")]


def spoken(order: dict, code: str) -> str:
    items = ", ".join(f"{parse._n(l['qty'])} {parse._short(l['name'])}" for l in order["items"])
    return lang.say("order_new", code, items=items, total=lang.rupees(order["total"]))


def _pending_row(con, order_id: int):
    _expire(con)
    return con.execute("SELECT * FROM orders WHERE id=? AND status='pending'", (order_id,)).fetchone()


def accept(con, order_id: int) -> dict | None:
    """Yes: record the sale (stock goes down; undo cancels it) and tell the agent. None if it's no longer waiting."""
    r = _pending_row(con, order_id)
    if not r:
        return None
    items = json.loads(r["items"])
    t = db.now().isoformat()
    eid = con.execute("INSERT INTO entries(kind,at,payment,total,heard,source) VALUES('sale',?,'',?,?,'agent')",
                      (t, r["total"], f"agent order {r['code']}")).lastrowid
    for l in items:
        cost = con.execute("SELECT cost FROM products WHERE id=?", (l["product_id"],)).fetchone()[0]
        con.execute("INSERT INTO lines(entry_id,product_id,qty,unit_price,unit_cost) VALUES(?,?,?,?,?)",
                    (eid, l["product_id"], l["qty"], l["price"], cost))
        con.execute("UPDATE products SET stock=MAX(0, stock-?) WHERE id=?", (l["qty"], l["product_id"]))
    con.execute("UPDATE orders SET status='accepted', decided_at=?, entry_id=? WHERE id=?", (t, eid, order_id))
    return {"entry_id": eid, **_view(_row(con, r["code"]))}


def decline(con, order_id: int) -> dict | None:
    r = _pending_row(con, order_id)
    if not r:
        return None
    con.execute("UPDATE orders SET status='declined', decided_at=? WHERE id=?", (db.now().isoformat(), order_id))
    return _view(_row(con, r["code"]))


def undone(con, entry_id: int) -> None:
    """The owner undid an accepted order's sale: the agent now hears it was cancelled."""
    con.execute("UPDATE orders SET status='cancelled', decided_at=? WHERE entry_id=? AND status='accepted'",
                (db.now().isoformat(), entry_id))


def for_agent(order: dict, shop: str) -> dict:
    """What the agent tells the person: plain status, no shop internals (cost, stock levels)."""
    total = lang.rupees(order["total"])
    msg = {
        "pending": f"Waiting for {shop} to answer (about {max(1, order['seconds_left'] // 60)} min left). "
                   "Call check_order again in a minute.",
        "accepted": f"Confirmed: ready for pickup at {shop}. Pay ₹{total} at the counter.",
        "declined": f"{shop} can't do this order. Nothing is held. find_price can show other shops.",
        "expired": f"{shop} didn't answer within {TTL_MINUTES} minutes, so nothing is held.",
        "cancelled": f"{shop} cancelled this order after accepting it. Nothing is held.",
    }[order["status"]]
    return {"order_id": order["order_id"], "status": order["status"], "shop": shop, "message": msg,
            "items": [{"name": l["name"], "qty": l["qty"], "price_rupees": l["price"]} for l in order["items"]],
            "total_rupees": order["total"], "payment": "at the counter, on pickup"}
