"""Answers to the owner's questions, from what was actually sold and what it cost.

- profit:  the top products by profit (sales minus cost) over 30 days, not by how many sold
- stuck:   in stock but unsold for 21 days, and the cash locked in them (stock x cost)
- reorder: products that earn well and have under 7 days of stock left, with a quantity for 14 days
- today:   sales, profit and number of bills since midnight
- yesterday, week: the same for yesterday and the last 7 days (with the best day)
- item:    one product: stock, price, and how many days the stock will last at the last 30 days' pace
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
    day = db.now().date()
    totals = _daily_sales(con, day, day + timedelta(days=1)).get(day.isoformat(), EMPTY_SALES)
    sales, profit, bills = totals["revenue"], totals["profit"], totals["bills"]
    return {"reply": lang.say("today", code, s=lang.rupees(sales), p=lang.rupees(profit), b=bills),
            "table": [{"bills": bills, "sales": sales, "profit": profit}],
            "columns": ["bills", "sales", "profit"]}


EMPTY_SALES = {"revenue": 0, "bills": 0, "items": 0, "profit": 0}


def yesterday(con, code: str) -> dict:
    day = db.now().date() - timedelta(days=1)
    t = _daily_sales(con, day, day + timedelta(days=1)).get(day.isoformat(), EMPTY_SALES)
    return {"reply": lang.say("yesterday", code, s=lang.rupees(t["revenue"]), p=lang.rupees(t["profit"]), b=t["bills"]),
            "table": [{"bills": t["bills"], "sales": t["revenue"], "profit": t["profit"]}], "columns": ["bills", "sales", "profit"]}


def week(con, code: str) -> dict:
    end = db.now().date() + timedelta(days=1)
    days = [end - timedelta(days=n) for n in range(7, 0, -1)]
    totals = _daily_sales(con, days[0], end)
    rows = [{"day": d.strftime("%a %d %b"), **{k: totals.get(d.isoformat(), EMPTY_SALES)[k] for k in ("bills", "profit")},
             "sales": totals.get(d.isoformat(), EMPTY_SALES)["revenue"]} for d in days]
    best = max(rows, key=lambda r: r["sales"])
    return {"reply": lang.say("week", code, s=lang.rupees(sum(r["sales"] for r in rows)), p=lang.rupees(sum(r["profit"] for r in rows)),
                              b=sum(r["bills"] for r in rows), day=best["day"] if best["sales"] else "-"),
            "table": rows, "columns": ["day", "bills", "sales", "profit"]}


def item(con, code: str, product_id: int, qty: float | None = None) -> dict:
    """'How many Lux left?', 'price of Colgate', '2 Maggi kitna?': stock, price, days of stock at the recent pace."""
    p = next(x for x in db.products(con) if x["id"] == product_id)
    sold = _sales(con, WINDOW_DAYS).get(product_id)
    per_day = (sold["qty"] / WINDOW_DAYS) if sold else 0
    days = int(p["stock"] / per_day) if per_day and p["stock"] else None
    name, stock = _short(p["name"]), f"{p['stock']:g}"
    reply = lang.say("item" if p["stock"] > 0 else "item_out", code, name=name, stock=stock, price=lang.rupees(p["price"]))
    if days is not None:
        reply += lang.say("item_days", code, days=days)
    if qty and qty != 1:
        reply = lang.say("item_qty", code, qty=f"{qty:g}", name=name, total=lang.rupees(qty * p["price"])) + " " + reply
    return {"reply": reply, "product_id": product_id,
            "table": [{"name": p["name"], "stock": p["stock"], "price": p["price"], "days_left": days if days is not None else "-"}],
            "columns": ["name", "stock", "price", "days_left"]}


def _daily_sales(con, start, end) -> dict:
    rows = con.execute("""
        WITH sales AS (
            SELECT substr(e.at, 1, 10) AS day, e.total AS revenue,
                   COALESCE(SUM(l.qty), 0) AS items,
                   e.total - COALESCE(SUM(l.qty * l.unit_cost), 0) AS profit
            FROM entries e LEFT JOIN lines l ON l.entry_id = e.id
            WHERE e.kind = 'sale' AND e.undone = 0 AND e.at >= ? AND e.at < ?
            GROUP BY e.id
        )
        SELECT day, SUM(revenue) AS revenue, COUNT(*) AS bills,
               SUM(items) AS items, SUM(profit) AS profit
        FROM sales GROUP BY day
    """, (start.isoformat(), end.isoformat()))
    return {
        r["day"]: {"revenue": round(r["revenue"], 2), "bills": r["bills"],
                   "items": r["items"], "profit": round(r["profit"], 2)}
        for r in rows
    }


def dashboard(con) -> dict:
    today = db.now().date()
    first_day = today - timedelta(days=6)
    totals = _daily_sales(con, first_day, today + timedelta(days=1))
    dates = [(first_day + timedelta(days=offset)).isoformat() for offset in range(7)]

    rows = con.execute("""
        WITH recent AS (
            SELECT id, kind, at, total, payment, source FROM entries
            WHERE undone = 0 ORDER BY at DESC, id DESC LIMIT 4
        )
        SELECT e.*, l.qty, p.name FROM recent e
        LEFT JOIN lines l ON l.entry_id = e.id LEFT JOIN products p ON p.id = l.product_id
        ORDER BY e.at DESC, e.id DESC, l.id
    """)
    recent = {}
    for row in rows:
        entry = recent.setdefault(row["id"], {
            "id": row["id"], "kind": row["kind"], "at": row["at"], "total": row["total"],
            "payment": row["payment"], "sample": row["source"] == "sample", "items": [],
        })
        if row["name"] is not None:
            entry["items"].append({"name": row["name"], "qty": row["qty"]})

    return {
        "today": totals.get(dates[-1], EMPTY_SALES),
        "previous": totals.get(dates[-2], EMPTY_SALES),
        "days": [{"date": day, "revenue": totals.get(day, EMPTY_SALES)["revenue"]} for day in dates],
        "product_count": con.execute("SELECT COUNT(*) FROM products").fetchone()[0],
        "recent": list(recent.values()),
    }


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
