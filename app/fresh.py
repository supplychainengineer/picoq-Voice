"""The demo's vegetable and fruit shop: everything spoils, so what to buy each morning is the whole business.

The sample is 60 days of a shop run by gut feel: every morning the owner buys about the same from the market
(a little less if a lot is left over), customers buy more at the weekend, and whatever is past its shelf life at
closing is thrown away and written down as waste. Picoq's close-the-day briefing (app/insights.py, close) then shows
what to order for tomorrow, and how much less would have been thrown away ordering that way.
"""
import math
import random
from datetime import timedelta

# name, category, cost, price (per unit), unit, shelf life in days, sold per day, aliases
FRESH = [
    ("Tomato", "vegetables", 20, 30, "kg", 3, 24, "tomato|tamato|tometo|ಟೊಮೆಟೊ|ಟೊಮ್ಯಾಟೊ|ಟಮೋಟ|టమాటా|టమోటా|टमाटर"),
    ("Onion", "vegetables", 28, 40, "kg", 20, 20, "onion|eerulli|ಈರುಳ್ಳಿ|ನೀರುಳ್ಳಿ|ullipaya|ఉల్లిపాయ|ఉల్లిపాయలు|pyaz|प्याज़|प्याज"),
    ("Potato", "vegetables", 25, 35, "kg", 15, 16, "potato|aloo|aalugadde|ಆಲೂಗಡ್ಡೆ|bangala dumpa|బంగాళాదుంప|आलू"),
    ("Beans", "vegetables", 45, 70, "kg", 2, 6, "beans|huruli|hurulikayi|ಹುರುಳಿಕಾಯಿ|ಬೀನ್ಸ್|బీన్స్|बीन्स"),
    ("Carrot", "vegetables", 40, 60, "kg", 5, 6, "carrot|gajjari|ಕ್ಯಾರೆಟ್|ಗಜ್ಜರಿ|క్యారెట్|गाजर"),
    ("Brinjal", "vegetables", 30, 50, "kg", 3, 7, "brinjal|badanekayi|ಬದನೆಕಾಯಿ|vankaya|వంకాయ|baingan|बैंगन"),
    ("Green Chilli", "vegetables", 50, 80, "kg", 4, 3, "chilli|green chilli|menasinakayi|ಮೆಣಸಿನಕಾಯಿ|mirapakaya|మిరపకాయ|hari mirch|मिर्च"),
    ("Capsicum", "vegetables", 50, 80, "kg", 4, 4, "capsicum|donne menasu|ದೊಣ್ಣೆ ಮೆಣಸು|ಕ್ಯಾಪ್ಸಿಕಂ|క్యాప్సికమ్|शिमला मिर्च"),
    ("Coriander", "greens", 6, 10, "bunch", 1, 40, "coriander|kottambari|ಕೊತ್ತಂಬರಿ|ಕೊತ್ತಂಬರಿ ಸೊಪ್ಪು|kothimeera|కొత్తిమీర|dhaniya|धनिया"),
    ("Palak", "greens", 8, 15, "bunch", 1, 22, "palak|spinach|palya soppu|ಪಾಲಕ್|ಪಾಲಕ್ ಸೊಪ್ಪು|palakura|పాలకూర|पालक"),
    ("Banana", "fruits", 40, 60, "dozen", 3, 14, "banana|bale hannu|ಬಾಳೆಹಣ್ಣು|ಬಾಳೆ ಹಣ್ಣು|arati pandu|అరటి పండు|kela|केला"),
    ("Cucumber", "vegetables", 25, 40, "kg", 3, 6, "cucumber|southekayi|ಸೌತೆಕಾಯಿ|keera|కీర|kheera|खीरा"),
    ("Lemon", "vegetables", 3, 5, "piece", 7, 60, "lemon|nimbe|ನಿಂಬೆ|ನಿಂಬೆಹಣ್ಣು|nimmakaya|నిమ్మకాయ|nimbu|नींबू"),
    ("Ginger", "vegetables", 80, 120, "kg", 10, 1.5, "ginger|shunti|ಶುಂಠಿ|allam|అల్లం|adrak|अदरक"),
]

# the gut rule: buy a busy day and a half, and trust only a third of what's left from before
GUT, GUT_LEFTOVER = 1.5, 0.3
# weekday (Monday = 0) against an average day: the weekend market crowd, a quiet Monday
WEEKDAY = [0.85, 0.95, 1.0, 0.95, 1.05, 1.2, 1.35]
# the hours customers come, 6 am to 9 pm: a morning rush for the day's cooking and an evening one
HOURS = list(range(6, 22))
HOUR_WEIGHT = [3, 8, 10, 8, 5, 3, 2, 2, 2, 3, 5, 8, 10, 9, 5, 2]


def fill(con, days: int = 60) -> None:
    """The sample shop and its last 60 days, run by gut feel (same every time: fixed random seed)."""
    from . import db
    rnd = random.Random(11)
    items = []
    for name, cat, cost, price, unit, shelf, per_day, aliases in FRESH:
        pid = con.execute("INSERT INTO products(name,category,cost,price,mrp,stock,unit,shelf_days) VALUES(?,?,?,?,?,?,?,?)",
                          (name, cat, cost, price, None, 0, unit, shelf)).lastrowid
        words = {name.casefold(), *[a.strip().casefold() for a in aliases.split("|") if a.strip()]}
        con.executemany("INSERT OR IGNORE INTO aliases(product_id,alias) VALUES(?,?)", [(pid, a) for a in words])
        items.append({"id": pid, "cost": cost, "price": price, "unit": unit, "shelf": shelf, "per_day": per_day,
                      "batches": []})   # [day bought, qty left]
    now = db.now()
    today = now.date()
    for d in range(days, -1, -1):
        day = today - timedelta(days=d)
        is_today = d == 0
        # how much of the day has happened (today is only part-way through)
        if is_today:
            done = sum(w for h, w in zip(HOURS, HOUR_WEIGHT) if h < now.hour) / sum(HOUR_WEIGHT)
            if now.hour < 6:
                continue
        else:
            done = 1.0
        morning = db.datetime(day.year, day.month, day.day, 6, rnd.randint(0, 25), tzinfo=db.IST)
        bought, sold = [], {}
        for it in items:
            # by gut: about a busy day's worth, less a bit for what's still on the shelf
            have = sum(q for _, q in it["batches"])
            want = it["per_day"] * GUT - GUT_LEFTOVER * have
            qty = _round(want, it["unit"]) if want > 0 else 0
            if qty:
                it["batches"].append([day, qty])
                bought.append((it, qty))
            demand = it["per_day"] * WEEKDAY[day.weekday()] * rnd.uniform(0.75, 1.25) * done
            demand = _round_down(demand, it["unit"])
            left = demand
            for b in it["batches"]:                  # oldest first
                take = min(b[1], left)
                b[1] -= take
                left -= take
            it["batches"] = [b for b in it["batches"] if b[1] > 0]
            if demand - left > 0:
                sold[it["id"]] = (it, round(demand - left, 2))
        if bought:
            total = sum(it["cost"] * q for it, q in bought)
            eid = con.execute("INSERT INTO entries(kind,at,payment,total,source) VALUES('stock_in',?,?,?,'sample')",
                              (morning.isoformat(), "cash", total)).lastrowid
            con.executemany("INSERT INTO lines(entry_id,product_id,qty,unit_price,unit_cost) VALUES(?,?,?,?,?)",
                            [(eid, it["id"], q, it["cost"], it["cost"]) for it, q in bought])
        _bills(con, rnd, day, sold, now if is_today else None)
        if is_today:
            break
        # closing: what's past its shelf life is thrown away
        evening = db.datetime(day.year, day.month, day.day, 21, 15, tzinfo=db.IST).isoformat()
        for it in items:
            keep = []
            for b in it["batches"]:
                if (day - b[0]).days + 1 >= it["shelf"]:
                    con.execute("INSERT INTO waste(product_id,qty,unit_cost,at,source) VALUES(?,?,?,?,'sample')",
                                (it["id"], b[1], it["cost"], evening))
                else:
                    keep.append(b)
            it["batches"] = keep
    for it in items:
        con.execute("UPDATE products SET stock=? WHERE id=?", (round(sum(q for _, q in it["batches"]), 2), it["id"]))


def _bills(con, rnd, day, sold: dict, until=None) -> None:
    """Split the day's sales into customers' bills (a few things each), at the hours people shop."""
    chunks = []
    for pid, (it, qty) in sold.items():
        step = {"kg": 0.5, "bunch": 1, "dozen": 1, "piece": 2}[it["unit"]]
        while qty > 1e-9:
            q = min(qty, step * rnd.choice([1, 1, 2, 2, 3, 4]))
            chunks.append((it, round(q, 2)))
            qty = round(qty - q, 2)
    rnd.shuffle(chunks)
    from . import db
    hours = HOURS if until is None else [h for h in HOURS if h < until.hour] or [HOURS[0]]
    weights = HOUR_WEIGHT[:len(hours)]
    while chunks:
        n = min(len(chunks), rnd.randint(2, 5))
        lines, chunks = chunks[:n], chunks[n:]
        hour = rnd.choices(hours, weights=weights)[0]
        at = db.datetime(day.year, day.month, day.day, hour, rnd.randint(0, 59), tzinfo=db.IST)
        total = sum(it["price"] * q for it, q in lines)
        eid = con.execute("INSERT INTO entries(kind,at,payment,total,source) VALUES('sale',?,?,?,'sample')",
                          (at.isoformat(), rnd.choice(["UPI", "cash", "cash"]), total)).lastrowid
        con.executemany("INSERT INTO lines(entry_id,product_id,qty,unit_price,unit_cost) VALUES(?,?,?,?,?)",
                        [(eid, it["id"], q, it["price"], it["cost"]) for it, q in lines])


def _round(qty: float, unit: str) -> float:
    """What you'd buy at the market: whole kg, bunches, dozens; lemons by the 10."""
    if unit == "piece":
        return math.ceil(qty / 10) * 10
    return math.ceil(qty)


def _round_down(qty: float, unit: str) -> float:
    step = 0.5 if unit == "kg" else 1
    return math.floor(qty / step) * step
