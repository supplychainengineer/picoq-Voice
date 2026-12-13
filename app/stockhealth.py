"""Stock health: the dark-store way of running stock (Blinkit / Zepto), sized for one counter.

- Reorder point = expected daily sales x supplier lead time + safety stock (1.65 x day-to-day swing x sqrt(lead
  time), so the shelf runs dry on about 1 day in 20, not every bad week). Below it, the order brings stock up to
  enough for the lead time plus 7 (A), 10 (B) or 14 (C) days.
- A / B / C: the few products that make 80% of the money (A) are never allowed to run out; dark stores find about
  5% of items make 60% of orders.
- Stock-out rate: products that sell but are empty now, against the 3% quick-commerce limit.
- Dead stock: on the shelf, no sale in 30 days: money trapped that earns nothing.
- Shrinkage: what a stock count finds missing (theft, mistakes, expiry), against the ~1% of stock value dark stores
  plan for.
- Turns and days of cover: how many times a year the stock sells through, and how long today's shelf lasts.
- Near the counter: the fastest movers, kept within reach (dark stores keep them within 4 steps of packing).
- Coming up: festivals that move particular items, so the shop stocks up a few days ahead.
Nothing here is saved except a stock count, which the owner makes.
"""
import math
from datetime import date, timedelta

from . import db, lang

LEAD_DAYS, Z, HISTORY = 2, 1.65, 28
COVER = {"A": 7, "B": 10, "C": 14}
STOCKOUT_LIMIT, SHRINK_PLAN = 3.0, 1.0       # % of items, % of stock value a month
DEAD_DAYS = 30

# dates that move a kirana's sales (fixed-date ones; check the year's calendar for the rest)
FESTIVALS = [
    ("12-25", "Christmas", ("cake", "cola", "chips", "lay's", "biscuit"), 1.5),
    ("12-31", "New Year's Eve", ("cola", "coke", "chips", "lay's", "cake", "maggi"), 1.8),
    ("01-14", "Sankranti", ("jaggery", "sugar", "bella", "oil", "dal"), 1.8),
    ("01-26", "Republic Day holiday", ("cola", "chips", "lay's", "maggi"), 1.3),
    ("08-15", "Independence Day holiday", ("cola", "chips", "lay's", "maggi"), 1.3),
]


def _daily(con, days: int) -> dict[int, list[float]]:
    """Units sold per product on each of the last `days` days (zeros included)."""
    today = db.now().date()
    start = today - timedelta(days=days)
    rows = con.execute("""SELECT l.product_id pid, substr(e.at,1,10) d, SUM(l.qty) q FROM lines l JOIN entries e ON e.id=l.entry_id
                          WHERE e.kind='sale' AND e.undone=0 AND e.at>=? AND e.at<? GROUP BY pid, d""",
                       (start.isoformat(), today.isoformat())).fetchall()
    out: dict[int, list[float]] = {}
    for r in rows:
        i = (date.fromisoformat(r["d"]) - start).days
        out.setdefault(r["pid"], [0.0] * days)[i] = r["q"]
    return out


def _abc(products, value: dict[int, float]) -> dict[int, str]:
    total = sum(value.values()) or 1
    run, out = 0.0, {}
    for p in sorted(products, key=lambda p: -value.get(p["id"], 0)):
        v = value.get(p["id"], 0)
        out[p["id"]] = "A" if v and run / total < 0.80 else "B" if v and run / total < 0.95 else "C"
        run += v
    return out


def upcoming(products, today: date, within: int = 10) -> list[dict]:
    out = []
    for md, name, words, lift in FESTIVALS:
        for year in (today.year, today.year + 1):
            d = date.fromisoformat(f"{year}-{md}")
            if 0 <= (d - today).days <= within:
                items = [p["name"] for p in products if any(w in p["name"].casefold() for w in words)]
                if items:
                    out.append({"name": name, "date": d.isoformat(), "days": (d - today).days, "lift": lift, "items": items})
    return sorted(out, key=lambda f: f["days"])


def health(con) -> dict:
    products = [p for p in db.products(con) if p["category"] != "service"]
    if not products:
        return {"items": 0}
    daily = _daily(con, HISTORY)
    sold30 = {r["pid"]: r for r in con.execute(
        """SELECT l.product_id pid, SUM(l.qty) qty, SUM(l.qty*l.unit_price) sales, SUM(l.qty*l.unit_cost) cogs, MAX(e.at) last
           FROM lines l JOIN entries e ON e.id=l.entry_id WHERE e.kind='sale' AND e.undone=0 AND e.at>=? GROUP BY l.product_id""",
        ((db.now() - timedelta(days=DEAD_DAYS)).isoformat(),))}
    abc = _abc(products, {pid: r["sales"] for pid, r in sold30.items()})
    today = db.now().date()
    fest = upcoming(products, today)
    lifted = {n: f for f in fest for n in f["items"]}
    rows, value, cogs30 = [], 0.0, 0.0
    for p in products:
        d = daily.get(p["id"], [0.0] * HISTORY)
        mean = sum(d) / HISTORY
        sd = math.sqrt(sum((x - mean) ** 2 for x in d) / HISTORY)
        f = lifted.get(p["name"])
        demand = mean * (f["lift"] if f else 1)
        lead = 1 if p["shelf_days"] else LEAD_DAYS
        safety = Z * sd * math.sqrt(lead)
        rop = demand * lead + safety
        cls = abc[p["id"]]
        stock = max(0.0, p["stock"])
        value += stock * p["cost"]
        s = sold30.get(p["id"])
        cogs30 += s["cogs"] if s else 0
        order = 0.0
        if mean > 0 and stock <= rop:
            order = demand * (lead + COVER[cls]) + safety - stock
            order = math.ceil(order) if not p["unit"] else round(order, 1)
        rows.append({"id": p["id"], "name": p["name"], "class": cls, "stock": round(stock, 2), "per_day": round(mean, 2),
                     "reorder_at": round(rop, 1), "cover_days": round(stock / mean, 1) if mean else None,
                     "order": max(0, order), "order_cost": round(max(0, order) * p["cost"]), "festival": f["name"] if f else None,
                     "dead": stock > 0 and not s, "value": round(stock * p["cost"]), "unit": p["unit"] or ""})
    selling = [r for r in rows if r["per_day"] > 0]
    out_now = [r for r in selling if r["stock"] <= 0]
    at_risk = [r for r in selling if r["stock"] > 0 and r["order"] > 0]
    demand_units = sum(r["per_day"] for r in selling) or 1
    fill = sum(r["per_day"] for r in selling if r["stock"] > 0) / demand_units * 100
    dead = sorted([r for r in rows if r["dead"]], key=lambda r: -r["value"])
    a = [r for r in rows if r["class"] == "A"]
    turns = (cogs30 * 365 / DEAD_DAYS) / value if value else 0
    # shrinkage: stock counts in the last 30 days, against the stock value
    since = (db.now() - timedelta(days=30)).isoformat()
    counts = con.execute("""SELECT c.*, p.name FROM counts c JOIN products p ON p.id=c.product_id WHERE c.at>=? ORDER BY c.at DESC""",
                         (since,)).fetchall()
    missing = sum(max(0, c["expected"] - c["counted"]) * c["unit_cost"] for c in counts)
    expired = con.execute("SELECT COALESCE(SUM(qty*unit_cost),0) FROM waste WHERE at>=? AND source!='count'", (since,)).fetchone()[0]
    counted_ids = {c["product_id"] for c in counts}
    to_count = [r for r in sorted(a, key=lambda r: -r["value"]) if r["id"] not in counted_ids][:3]
    return {
        "items": len(products), "value": round(value), "turns": round(turns, 1),
        "days_cover": round(value / (cogs30 / DEAD_DAYS)) if cogs30 else None,
        "stockout_rate": round(len(out_now) / len(selling) * 100, 1) if selling else 0.0, "stockout_limit": STOCKOUT_LIMIT,
        "fill_rate": round(fill, 1), "out_now": out_now, "at_risk": sorted(at_risk, key=lambda r: (r["class"], r["cover_days"] or 0)),
        "a_count": len(a), "a_share": round(len(a) / len(products) * 100), "a_items": [r["name"] for r in a],
        "dead": dead[:8], "dead_value": sum(r["value"] for r in dead),
        "shrink": {"counts": len(counts), "missing": round(missing), "expired": round(expired),
                   "pct": round(missing / value * 100, 2) if value else 0, "plan_pct": SHRINK_PLAN,
                   "last": [{"name": c["name"], "expected": c["expected"], "counted": c["counted"], "at": c["at"]} for c in counts[:5]]},
        "to_count": [{"id": r["id"], "name": r["name"], "stock": r["stock"]} for r in to_count],
        "near_counter": [r["name"] for r in sorted(selling, key=lambda r: -r["per_day"])[:5]],
        "festivals": fest, "lead_days": LEAD_DAYS,
        "reorder": sorted([r for r in rows if r["order"] > 0], key=lambda r: ("ABC".index(r["class"]), r["cover_days"] or 0)),
    }


def count(con, product_id: int, counted: float) -> dict:
    """The owner counted the shelf: the difference is recorded (missing stock is shrinkage) and stock is set to the count."""
    p = con.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not p:
        return {}
    expected = max(0.0, p["stock"])
    con.execute("INSERT INTO counts(product_id,expected,counted,unit_cost,at) VALUES(?,?,?,?,?)",
                (product_id, expected, counted, p["cost"], db.now().isoformat()))
    con.execute("UPDATE products SET stock=? WHERE id=?", (counted, product_id))
    diff = counted - expected
    return {"name": p["name"], "expected": expected, "counted": counted, "diff": diff,
            "lost": round(max(0, -diff) * p["cost"]),
            "reply": (f"{p['name']}: {-diff:g} missing, ₹{lang.rupees(round(-diff * p['cost']))} at cost."
                      if diff < 0 else f"{p['name']}: count matches." if diff == 0 else f"{p['name']}: {diff:g} more than the records.")}
