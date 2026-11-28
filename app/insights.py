"""Answers to the owner's questions, from what was actually sold and what it cost.

- profit:  the top products by profit (sales minus cost) over 30 days, not by how many sold
- stuck:   in stock but unsold for 21 days, and the cash locked in them (stock x cost)
- reorder: products that earn well and have under 7 days of stock left, with a quantity for 14 days
- today:   sales, profit and number of bills since midnight
- clear:   a price for stuck stock that keeps a 5% margin, or a bundle with a fast seller
"""
import json
from datetime import timedelta

from . import db, lang
from .parse import _short

STUCK_DAYS, WINDOW_DAYS, REORDER_DAYS_LEFT, MIN_MARGIN = 21, 30, 7, 0.05


def _sales(con, days: int) -> dict[int, dict]:
    since = (db.now() - timedelta(days=days)).isoformat()
    rows = con.execute("SELECT l.product_id pid, SUM(l.qty) qty, SUM(l.qty*l.unit_price) sales, "
                       "SUM(l.qty*(l.unit_price-l.unit_cost)) profit, MAX(e.at) last FROM lines l JOIN entries e ON e.id=l.entry_id "
                       "WHERE e.kind='sale' AND e.undone=0 AND e.at>=? GROUP BY l.product_id", (since,))
    return {r["pid"]: dict(r) for r in rows}


def last_sold(con) -> dict[int, str]:
    rows = con.execute("SELECT l.product_id pid, MAX(e.at) last FROM lines l JOIN entries e ON e.id=l.entry_id "
                       "WHERE e.kind='sale' AND e.undone=0 GROUP BY l.product_id")
    return {r["pid"]: r["last"] for r in rows}


def profit(con, code: str) -> dict:
    sold = _sales(con, WINDOW_DAYS)
    names = {p["id"]: p["name"] for p in db.products(con)}
    rows = sorted(sold.values(), key=lambda r: -r["profit"])
    top = [{"name": names[r["pid"]], "qty": r["qty"], "sales": round(r["sales"]), "profit": round(r["profit"])} for r in rows[:5]]
    if not top:
        return {"reply": lang.say("today", code, s=0, p=0, b=0), "table": []}
    fastest = max(sold.values(), key=lambda r: r["qty"])
    reply = lang.say("profit", code, top=_short(top[0]["name"]), p=lang.rupees(top[0]["profit"]))
    if names[fastest["pid"]] != top[0]["name"]:
        reply += lang.say("profit_vs_fast", code, fast=_short(names[fastest["pid"]]))
    return {"reply": reply, "table": top, "columns": ["name", "qty", "sales", "profit"],
            "note": f"Most sold: {names[fastest['pid']]} ({fastest['qty']:g}), profit ₹{lang.rupees(fastest['profit'])}"}


def stuck(con, code: str) -> dict:
    last = last_sold(con)
    cutoff = (db.now() - timedelta(days=STUCK_DAYS)).isoformat()
    rows = []
    for p in db.products(con):
        if p["stock"] > 0 and (p["id"] not in last or last[p["id"]] < cutoff):
            days = (db.now() - db.datetime.fromisoformat(last[p["id"]])).days if p["id"] in last else None
            rows.append({"name": p["name"], "stock": p["stock"], "locked": round(p["stock"] * p["cost"]),
                         "unsold_days": days if days is not None else "never"})
    rows.sort(key=lambda r: -r["locked"])
    if not rows:
        return {"reply": lang.say("stuck_none", code), "table": []}
    total = sum(r["locked"] for r in rows)
    return {"reply": lang.say("stuck", code, n=len(rows), locked=lang.rupees(total)), "table": rows,
            "columns": ["name", "stock", "locked", "unsold_days"], "total_locked": total}


def reorder(con, code: str) -> dict:
    sold = _sales(con, WINDOW_DAYS)
    rows = []
    for p in db.products(con):
        s = sold.get(p["id"])
        if not s or s["qty"] <= 0:
            continue
        per_day = s["qty"] / WINDOW_DAYS
        days_left = p["stock"] / per_day
        if days_left < REORDER_DAYS_LEFT and s["profit"] > 0:
            rows.append({"name": p["name"], "stock": p["stock"], "days_left": round(days_left, 1),
                         "order": max(1, round(per_day * 14 - p["stock"])), "profit_30d": round(s["profit"])})
    rows.sort(key=lambda r: -r["profit_30d"])
    if not rows:
        return {"reply": lang.say("reorder_none", code), "table": []}
    items = ", ".join(f"{r['order']} {_short(r['name'])}" for r in rows[:3])
    return {"reply": lang.say("reorder", code, items=items), "table": rows,
            "columns": ["name", "stock", "days_left", "order", "profit_30d"]}


def today(con, code: str) -> dict:
    start = db.now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    r = con.execute("SELECT COUNT(DISTINCT e.id) bills, COALESCE(SUM(l.qty*l.unit_price),0) sales, "
                    "COALESCE(SUM(l.qty*(l.unit_price-l.unit_cost)),0) profit FROM entries e JOIN lines l ON l.entry_id=e.id "
                    "WHERE e.kind='sale' AND e.undone=0 AND e.at>=?", (start,)).fetchone()
    return {"reply": lang.say("today", code, s=lang.rupees(r["sales"]), p=lang.rupees(r["profit"]), b=r["bills"]),
            "table": [{"bills": r["bills"], "sales": round(r["sales"]), "profit": round(r["profit"])}],
            "columns": ["bills", "sales", "profit"]}


def clear(con, code: str, category: str | None) -> dict:
    """A deal for stuck stock in a category: its own price (5% margin kept) and a bundle with the fastest seller."""
    stuck_rows = {r["name"] for r in stuck(con, code)["table"]}
    products = db.products(con)
    pool = [p for p in products if p["name"] in stuck_rows and (not category or p["category"] == category)]
    if not pool:
        return {"reply": lang.say("clear_none", code), "deal": None}
    item = max(pool, key=lambda p: p["stock"] * p["cost"])
    floor = item["cost"] * (1 + MIN_MARGIN)
    price = max(round(floor), _nice(item["price"] * 0.9))
    sold = _sales(con, WINDOW_DAYS)
    # bundle with the best seller of the same kind (shampoo with shampoo), else of any packaged kind (not milk / curd)
    sellers = [p for p in products if p["id"] in sold and p["id"] != item["id"] and p["category"] != "dairy"]
    same = [p for p in sellers if p["category"] == item["category"]]
    fast = max(same or sellers, key=lambda p: sold[p["id"]]["qty"])
    bundle_floor = (item["cost"] + fast["cost"]) * (1 + MIN_MARGIN)
    bundle = max(round(bundle_floor), _nice((item["price"] + fast["price"]) * 0.88))
    deal = {"product_id": item["id"], "name": item["name"], "price": price, "was": item["price"], "mrp": item["mrp"],
            "bundle_with": fast["name"], "bundle_ids": [item["id"], fast["id"]], "bundle_price": bundle,
            "bundle_was": item["price"] + fast["price"], "margin": round((price - item["cost"]) / price * 100)}
    reply = lang.say("clear", code, name=_short(item["name"]), price=lang.rupees(price), fast=_short(fast["name"]),
                     bundle=lang.rupees(bundle))
    return {"reply": reply, "deal": deal}


def _nice(v: float) -> int:
    """Shop prices end in 9 or 0: 783 -> 779, 46 -> 49."""
    v = int(v)
    return v - (v % 10) + 9 if v >= 20 else v


def publish(con, title: str, price: float, ids: list[int]) -> dict:
    did = con.execute("INSERT INTO deals(title,price,product_ids,created_at) VALUES(?,?,?,?)",
                      (title, price, json.dumps(ids), db.now().isoformat())).lastrowid
    return {"id": did, "title": title, "price": price}


def deals(con) -> list[dict]:
    return [dict(r) for r in con.execute("SELECT * FROM deals ORDER BY id DESC LIMIT 20")]
