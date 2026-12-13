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
        if p["category"] == "service":   # a haircut has no stock to get stuck
            continue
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
        if not s or s["qty"] <= 0 or p["category"] == "service":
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


def bill(con, code: str) -> dict:
    """The last sale recorded today: what the customer at the counter pays."""
    day = db.now().date().isoformat()
    row = con.execute("SELECT id, total FROM entries WHERE kind='sale' AND undone=0 AND substr(at,1,10)=? ORDER BY at DESC, id DESC LIMIT 1",
                      (day,)).fetchone()
    if not row:
        return {"reply": lang.say("no_bill", code)}
    items = con.execute("SELECT l.qty, p.name FROM lines l JOIN products p ON p.id=l.product_id WHERE l.entry_id=? ORDER BY l.id",
                        (row["id"],)).fetchall()
    said = ", ".join(f"{float(r['qty']):g} {r['name']}" for r in items[:3]) + (f" +{len(items) - 3}" if len(items) > 3 else "")
    return {"reply": lang.say("bill", code, items=said, t=lang.rupees(row["total"])), "bill_total": row["total"]}


EMPTY_SALES = {"revenue": 0, "bills": 0, "items": 0, "profit": 0}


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
        "low_stock": [{"name": r["name"], "stock": r["stock"], "days_left": r["days_left"]}
                      for r in sorted(reorder(con, "en")["table"], key=lambda r: r["days_left"])[:3]],
        "stock_updated": (con.execute("SELECT MAX(at) FROM entries WHERE undone=0").fetchone()[0]),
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


def stock_of(con, code: str, product_id: int) -> dict:
    """'how much Colgate do I have': stock, price, what sold in 30 days and how long the stock lasts."""
    p = next(x for x in db.products(con) if x["id"] == product_id)
    sold = _sales(con, WINDOW_DAYS).get(product_id, {}).get("qty") or 0
    reply = lang.say("stock_of", code, name=_short(p["name"]), stock=f"{p['stock']:g}", price=lang.rupees(p["price"]), sold=f"{sold:g}")
    days_left = round(p["stock"] / (sold / WINDOW_DAYS)) if sold else None
    if days_left is not None and p["stock"] > 0:
        reply += lang.say("days_left", code, d=days_left)
    return {"reply": reply, "columns": ["name", "stock", "price", "qty", "days_left"],
            "table": [{"name": p["name"], "stock": p["stock"], "price": p["price"], "qty": sold,
                       "days_left": days_left if days_left is not None else "-"}]}


PERIOD_DAYS = {"yesterday": 1, "week": 7, "month": 30}


def period(con, code: str, which: str) -> dict:
    """Sales, profit and bills for yesterday, the last 7 days or the last 30 days (today included in 7 and 30)."""
    today = db.now().date()
    if which == "yesterday":
        start, end = today - timedelta(days=1), today
    else:
        start, end = today - timedelta(days=PERIOD_DAYS[which] - 1), today + timedelta(days=1)
    days = _daily_sales(con, start, end).values()
    s, p, b = (sum(d[k] for d in days) for k in ("revenue", "profit", "bills"))
    return {"reply": lang.say("period", code, label=lang.say(which, code), s=lang.rupees(s), p=lang.rupees(p), b=b),
            "table": [{"bills": b, "sales": round(s), "profit": round(p)}], "columns": ["bills", "sales", "profit"]}


def best(con, code: str) -> dict:
    """What sold the most (by count) in 30 days, and whether that's also what earned the most."""
    sold = _sales(con, WINDOW_DAYS)
    if not sold:
        return {"reply": lang.say("today", code, s=0, p=0, b=0), "table": []}
    names = {p["id"]: p["name"] for p in db.products(con)}
    rows = sorted(sold.values(), key=lambda r: -r["qty"])
    top, earner = rows[0], max(sold.values(), key=lambda r: r["profit"])
    reply = lang.say("best", code, top=_short(names[top["pid"]]), q=f"{top['qty']:g}")
    if earner["pid"] != top["pid"]:
        reply += lang.say("best_vs_profit", code, earn=_short(names[earner["pid"]]))
    return {"reply": reply, "columns": ["name", "qty", "sales", "profit"],
            "table": [{"name": names[r["pid"]], "qty": r["qty"], "sales": round(r["sales"]), "profit": round(r["profit"])}
                      for r in rows[:5]]}


# --- the four things an owner looks after: sales today, stock, how busy the shop is, what to buy -----------------------
OPEN_HOURS = range(8, 21)   # 8 am to 9 pm: the hours shown on the busy-hours chart


def occupancy(con, capacity: dict | None = None) -> dict:
    """How busy each hour is: today against a typical day of the last 4 weeks.

    A barber counts services against the chairs (capacity: chairs x services an hour per chair); a shop counts bills.
    """
    today = db.now().date()
    since = (today - timedelta(days=28)).isoformat()
    rows = con.execute("""
        SELECT substr(e.at, 1, 10) AS day, CAST(substr(e.at, 12, 2) AS INTEGER) AS hr, COUNT(DISTINCT e.id) AS bills,
               COALESCE(SUM(CASE WHEN p.category = 'service' THEN l.qty END), 0) AS services
        FROM entries e JOIN lines l ON l.entry_id = e.id JOIN products p ON p.id = l.product_id
        WHERE e.kind = 'sale' AND e.undone = 0 AND e.at >= ? GROUP BY day, hr
    """, (since,)).fetchall()
    unit = "services" if capacity else "bills"
    past, now_, days = {}, {}, set()
    for r in rows:
        if r["day"] == today.isoformat():
            now_[r["hr"]] = now_.get(r["hr"], 0) + r[unit]
        else:
            days.add(r["day"])
            past[r["hr"]] = past.get(r["hr"], 0) + r[unit]
    n = max(1, len(days))
    hours = [{"hour": h, "typical": round(past.get(h, 0) / n, 1), "today": now_.get(h, 0)} for h in OPEN_HOURS]
    busy = max(hours, key=lambda h: h["typical"])
    quiet = min(hours, key=lambda h: h["typical"])
    out = {"unit": unit, "hours": hours, "peak": busy["hour"] if busy["typical"] else None,
           "quiet": quiet["hour"] if busy["typical"] else None,
           "typical_day": round(sum(h["typical"] for h in hours)), "today": sum(now_.values())}
    if capacity:
        per_hour = capacity["chairs"] * capacity["per_chair_hour"]
        out.update(per_hour=per_hour, per_day=per_hour * len(OPEN_HOURS), chairs=capacity["chairs"],
                   typical_pct=round(out["typical_day"] / (per_hour * len(OPEN_HOURS)) * 100),
                   today_pct=round(out["today"] / (per_hour * len(OPEN_HOURS)) * 100))
    return out


def inventory(con) -> dict:
    """What's on the shelf: items, the money in them at cost, what's running low and what isn't moving."""
    goods = [p for p in db.products(con) if p["category"] != "service"]
    low = reorder(con, "en")["table"]
    still = stuck(con, "en")
    return {"items": len(goods), "value": round(sum(max(0, p["stock"]) * p["cost"] for p in goods)),
            "low": len(low), "stuck": len(still["table"]), "locked": still.get("total_locked", 0),
            "low_list": [{"name": r["name"], "stock": r["stock"], "days_left": r["days_left"]}
                         for r in sorted(low, key=lambda r: r["days_left"])[:6]]}


def sourcing(con) -> dict:
    """What to buy next (14 days of stock for what earns and runs low), what it costs, and the last deliveries."""
    cost = {p["name"]: p["cost"] for p in db.products(con)}
    buy = [{"name": r["name"], "qty": r["order"], "days_left": r["days_left"], "cost": round(r["order"] * cost[r["name"]])}
           for r in reorder(con, "en")["table"]]
    rows = con.execute("""
        SELECT e.id, e.at, e.total, l.qty, p.name FROM entries e
        JOIN lines l ON l.entry_id = e.id JOIN products p ON p.id = l.product_id
        WHERE e.id IN (SELECT id FROM entries WHERE kind = 'stock_in' AND undone = 0 ORDER BY at DESC, id DESC LIMIT 3)
        ORDER BY e.at DESC, e.id DESC, l.id
    """).fetchall()
    got = {}
    for r in rows:
        d = got.setdefault(r["id"], {"at": r["at"], "total": r["total"], "items": []})
        d["items"].append({"name": r["name"], "qty": r["qty"]})
    return {"buy": buy, "total": sum(b["cost"] for b in buy), "deliveries": list(got.values())}


def areas(con, capacity: dict | None = None) -> dict:
    return {"occupancy": occupancy(con, capacity), "inventory": inventory(con), "sourcing": sourcing(con)}
