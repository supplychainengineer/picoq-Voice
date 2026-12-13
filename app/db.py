"""The shop's book: products (with the names people actually say), stock moves, sales, deals.

A fresh database is filled with a sample kirana store and 60 days of made-up sales, so the questions ("what made me
the most money?", "what's stuck?") have answers on first run. Prices are invented for the demo.
"""
import os
import random
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

SCHEMA = """
CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, category TEXT NOT NULL, cost REAL NOT NULL, price REAL NOT NULL,
  mrp REAL, stock REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS aliases(
  id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id), alias TEXT NOT NULL,
  learnt INTEGER NOT NULL DEFAULT 0, UNIQUE(product_id, alias));
CREATE TABLE IF NOT EXISTS entries(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('sale','stock_in')), at TEXT NOT NULL,
  payment TEXT NOT NULL DEFAULT '', total REAL NOT NULL DEFAULT 0, heard TEXT NOT NULL DEFAULT '',
  source TEXT NOT NULL DEFAULT 'voice', undone INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS lines(
  id INTEGER PRIMARY KEY, entry_id INTEGER NOT NULL REFERENCES entries(id), product_id INTEGER NOT NULL REFERENCES products(id),
  qty REAL NOT NULL, unit_price REAL NOT NULL, unit_cost REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS waste(
  id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id), qty REAL NOT NULL, unit_cost REAL NOT NULL,
  at TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'owner');
CREATE TABLE IF NOT EXISTS deals(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, price REAL NOT NULL, product_ids TEXT NOT NULL, created_at TEXT NOT NULL);
"""

# name, category, cost, price, MRP, stock, sold per day (0 = stuck), aliases (English letters, Kannada, Telugu, Hindi)
SAMPLE = [
    ("Colgate Charcoal 240g", "toothpaste", 160, 220, 260, 112, 1.2, "colgate|colget|kolgate|paste|ಕೋಲ್ಗೇಟ್|కోల్గేట్|कोलगेट"),
    ("Colgate Strong Teeth 100g", "toothpaste", 52, 58, 62, 80, 3.0, "colgate strong|colgate small|small colgate|chinna colgate"),
    ("Lux Soap 75g", "soap", 30, 35, 38, 125, 6.0, "lux|lux soap|laks|ಲಕ್ಸ್|ಲಕ್ಷ|లక్స్|లక్ష|लक्स"),
    ("Dove Soap 75g", "soap", 55, 65, 70, 40, 1.5, "dove|dove soap|ಡವ್|డవ్|डव"),
    ("Medimix Soap 125g", "soap", 38, 45, 48, 60, 2.0, "medimix|medimiks|ಮೆಡಿಮಿಕ್ಸ್|మెడిమిక్స్|मेडिमिक्स"),
    ("Pantene Shampoo 1L", "shampoo", 700, 870, 1431, 45, 0.35, "pantene|panteen|ಪ್ಯಾಂಟೀನ್|పాంటీన్|पैंटीन"),
    ("Clinic Plus Shampoo 355ml", "shampoo", 210, 250, 340, 86, 0.9, "clinic plus|clinic|ಕ್ಲಿನಿಕ್ ಪ್ಲಸ್|క్లినిక్ ప్లస్|क्लिनिक प्लस"),
    ("Head & Shoulders 340ml", "shampoo", 380, 470, 560, 16, 0, "head and shoulders|head shoulders|h&s|ಹೆಡ್ ಅಂಡ್ ಶೋಲ್ಡರ್ಸ್|హెడ్ అండ్ షోల్డర్స్"),
    ("Himalaya Neem Face Wash 150ml", "cosmetics", 140, 180, 279, 105, 0.6, "himalaya|face wash|facewash|neem face wash|ಹಿಮಾಲಯ|హిమాలయ|हिमालय"),
    ("Pond's Powder 400g", "cosmetics", 160, 230, 415, 60, 0, "ponds|pond's|powder|ಪಾಂಡ್ಸ್|పాండ్స్|पॉन्ड्स"),
    ("Tata Salt 1kg", "grocery", 24, 28, 28, 90, 9.0, "salt|tata salt|uppu|ಉಪ್ಪು|ఉప్పు|namak|नमक"),
    ("Aashirvaad Atta 5kg", "grocery", 240, 265, 290, 30, 1.2, "atta|aashirvaad|godhi hittu|ಹಿಟ್ಟು|आटा|గోధుమ పిండి"),
    ("Fortune Sunflower Oil 1L", "grocery", 140, 150, 175, 70, 5.0, "oil|sunflower oil|fortune|enne|ಎಣ್ಣೆ|నూనె|तेल"),
    ("Toor Dal 1kg", "grocery", 140, 160, 170, 50, 2.5, "toor dal|dal|togari bele|ಬೇಳೆ|ತೊಗರಿ ಬೇಳೆ|kandi pappu|కంది పప్పు|अरहर|दाल"),
    ("Sugar 1kg", "grocery", 42, 46, 46, 80, 6.0, "sugar|sakkare|ಸಕ್ಕರೆ|chakkera|చక్కెర|cheeni|चीनी"),
    ("Nandini Milk 500ml", "dairy", 26, 27, 27, 60, 30.0, "milk|haalu|ಹಾಲು|nandini|ನಂದಿನಿ|paalu|పాలు|doodh|दूध"),
    ("Nandini Curd 500g", "dairy", 28, 32, 32, 30, 8.0, "curd|mosaru|ಮೊಸರು|perugu|పెరుగు|dahi|दही"),
    ("Maggi 70g", "snacks", 12, 14, 14, 150, 12.0, "maggi|ಮ್ಯಾಗಿ|మ్యాగీ|मैगी"),
    ("Parle-G 100g", "snacks", 8, 10, 10, 200, 15.0, "parle|parle g|biscuit|ಬಿಸ್ಕತ್|బిస్కెట్|बिस्कुट"),
    ("Good Day 100g", "snacks", 25, 30, 30, 60, 3.0, "good day|goodday|ಗುಡ್ ಡೇ|గుడ్ డే|गुड डे"),
    ("Red Label Tea 250g", "beverages", 125, 145, 160, 40, 1.5, "tea|red label|chai|ಟೀ|టీ|चाय|chaha pudi"),
    ("Bru Coffee 100g", "beverages", 260, 310, 330, 25, 0.5, "bru|coffee|ಕಾಫಿ|కాఫీ|कॉफी|ब्रू"),
    ("Surf Excel 1kg", "household", 120, 140, 150, 35, 1.5, "surf|surf excel|ಸರ್ಫ್|సర్ఫ్|सर्फ"),
    ("Vim Bar 200g", "household", 18, 20, 20, 70, 3.0, "vim|vim bar|ವಿಮ್|విమ్|विम"),
    ("Coca Cola 750ml", "beverages", 32, 40, 40, 48, 2.5, "coke|coca cola|cola|ಕೋಕ್|కోక్|कोक"),
    ("Lay's 52g", "snacks", 16, 20, 20, 90, 6.0, "lays|lay's|chips|ಚಿಪ್ಸ್|చిప్స్|चिप्स"),
    ("Lotus Sunscreen 100g", "cosmetics", 220, 350, 555, 33, 0, "lotus|sunscreen|ಸನ್‌ಸ್ಕ್ರೀನ್|సన్‌స్క్రీన్|सनस्क्रीन"),
    ("Garnier Hair Colour", "hair colour", 80, 110, 219, 72, 0, "garnier|hair colour|hair color|ಗಾರ್ನಿಯರ್|గార్నియర్|गार्नियर"),
    ("Dettol 250ml", "household", 95, 120, 130, 30, 0.8, "dettol|ಡೆಟಾಲ್|డెటాల్|डेटॉल"),
    ("Rin Bar 250g", "household", 18, 22, 22, 60, 2.5, "rin|rin bar|ರಿನ್|రిన్|रिन"),
]

# Added after the sample's history was made, so its 60 days of sales stay the same. Shops that already have a database
# get them too (once, by name). Jaggery is "bella" at a Kannada counter; Mysore Sandal is the local soap.
SAMPLE_MORE = [
    ("Jaggery 1kg", "grocery", 55, 65, 70, 40, 0, "jaggery|bella|bellam|ಬೆಲ್ಲ|బెల్లం|gud|gur|गुड़|गुड"),
    ("Mysore Sandal Soap 75g", "soap", 42, 50, 55, 48, 0, "mysore sandal|mysore sandal soap|sandal soap|sandal|"
     "ಮೈಸೂರು ಸ್ಯಾಂಡಲ್|ಮೈಸೂರ್ ಸ್ಯಾಂಡಲ್|మైసూర్ శాండల్|मैसूर सैंडल"),
]


def add_products(con, items: list) -> None:
    """Products a shop doesn't have yet (matched by name), with their aliases. No history."""
    for name, cat, cost, price, mrp, stock, _per_day, aliases in items:
        if con.execute("SELECT 1 FROM products WHERE name=?", (name,)).fetchone():
            continue
        pid = con.execute("INSERT INTO products(name,category,cost,price,mrp,stock) VALUES(?,?,?,?,?,?)",
                          (name, cat, cost, price, mrp, stock)).lastrowid
        words = {name.casefold(), *[a.strip().casefold() for a in aliases.split("|") if a.strip()]}
        con.executemany("INSERT OR IGNORE INTO aliases(product_id,alias) VALUES(?,?)", [(pid, a) for a in words])


# Which demo business this request is for (app/stores.py); set per request from the X-Picoq-Store header
STORE: ContextVar[str] = ContextVar("store", default="kirana")


def path(store: str | None = None) -> str:
    """The kirana's book is PICOQ_DB itself (so an existing shop keeps its data); the others sit beside it."""
    base = os.environ.get("PICOQ_DB", "data/picoq.db")
    key = store or STORE.get()
    if key == "kirana":
        return base
    root, ext = os.path.splitext(base)
    return f"{root}-{key}{ext or '.db'}"


def now() -> datetime:
    return datetime.now(IST)


@contextmanager
def connect():
    p = path()
    os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init(seed: bool = True) -> None:
    from . import stores
    for key in stores.STORES:
        token = STORE.set(key)
        try:
            _init_one(seed, stores.sample(key))
        finally:
            STORE.reset(token)


def _init_one(seed: bool, sample: list) -> None:
    with connect() as con:
        con.executescript(SCHEMA)
        cols = {r["name"] for r in con.execute("PRAGMA table_info(entries)")}
        if "client_id" not in cols:     # one id per draft on the phone, so a retried save is never counted twice
            con.execute("ALTER TABLE entries ADD COLUMN client_id TEXT")
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS entries_client_id ON entries(client_id) WHERE client_id IS NOT NULL")
        pcols = {r["name"] for r in con.execute("PRAGMA table_info(products)")}
        if "shelf_days" not in pcols:     # perishables: days a batch stays good (NULL: keeps)
            con.execute("ALTER TABLE products ADD COLUMN shelf_days INTEGER")
        if "unit" not in pcols:           # kg, bunch, dozen, piece; '' for packets
            con.execute("ALTER TABLE products ADD COLUMN unit TEXT NOT NULL DEFAULT ''")
        if "gst_rate" not in pcols:       # GST %, HSN / SAC code and the unit for the HSN summary (see gst.py)
            con.execute("ALTER TABLE products ADD COLUMN gst_rate REAL")
            con.execute("ALTER TABLE products ADD COLUMN hsn TEXT NOT NULL DEFAULT ''")
            con.execute("ALTER TABLE products ADD COLUMN uqc TEXT NOT NULL DEFAULT 'NOS'")
        con.execute("CREATE TABLE IF NOT EXISTS counts(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id), "
                    "expected REAL NOT NULL, counted REAL NOT NULL, unit_cost REAL NOT NULL, at TEXT NOT NULL)")
        if seed and not con.execute("SELECT 1 FROM products LIMIT 1").fetchone():
            if STORE.get() == "fresh":
                from . import fresh
                fresh.fill(con)
            else:
                fill_sample(con, sample=sample)
        if seed and STORE.get() == "kirana":
            add_products(con, SAMPLE_MORE)
        from . import gst, stores
        gst.fill_rates(con)
        for name, days in stores.SHELF.items():
            con.execute("UPDATE products SET shelf_days=? WHERE name=? AND shelf_days IS NULL", (days, name))


# how busy each hour from 8 am to 8 pm is in the sample: school and office rush, a quiet afternoon, the evening crowd
BUSY_HOURS = [7, 9, 8, 5, 4, 3, 2, 2, 4, 7, 10, 9, 6]


def fill_sample(con, days: int = 60, sample: list | None = None) -> None:
    """The sample shop and its last 60 days of sales (same every time: fixed random seed)."""
    rnd = random.Random(42)
    busy = random.Random(7)   # the hour of each bill: a morning and an evening rush, like a real street
    rates = {}
    for name, cat, cost, price, mrp, stock, per_day, aliases in (sample or SAMPLE):
        pid = con.execute("INSERT INTO products(name,category,cost,price,mrp,stock) VALUES(?,?,?,?,?,?)",
                          (name, cat, cost, price, mrp, stock)).lastrowid
        words = {name.casefold(), *[a.strip().casefold() for a in aliases.split("|") if a.strip()]}
        con.executemany("INSERT OR IGNORE INTO aliases(product_id,alias) VALUES(?,?)", [(pid, a) for a in words])
        rates[pid] = (per_day, price, cost)
    start = now() - timedelta(days=days)
    for d in range(days):
        day = start + timedelta(days=d)
        for _ in range(rnd.randint(18, 30)):   # bills that day
            picks = rnd.sample(list(rates), k=rnd.randint(1, 4))
            lines = []
            for pid in picks:
                per_day, price, cost = rates[pid]
                if per_day == 0 and d >= days - 30:   # stuck: nothing sold in the last month
                    continue
                if rnd.random() < min(1.0, (per_day or 0.15) / 6):
                    lines.append((pid, max(1, round(rnd.random() * per_day / 3)) if per_day > 6 else 1, price, cost))
            if not lines:
                continue
            rnd.randint(8, 20)   # kept so the rest of the sample stays the same
            hour = busy.choices(range(8, 21), weights=BUSY_HOURS)[0]
            at = (day.replace(hour=hour, minute=rnd.randint(0, 59))).isoformat()
            total = sum(q * p for _, q, p, _ in lines)
            eid = con.execute("INSERT INTO entries(kind,at,payment,total,source) VALUES('sale',?,?,?,'sample')",
                              (at, rnd.choice(["UPI", "UPI", "cash"]), total)).lastrowid
            con.executemany("INSERT INTO lines(entry_id,product_id,qty,unit_price,unit_cost) VALUES(?,?,?,?,?)",
                            [(eid, pid, q, p, c) for pid, q, p, c in lines])
    _sample_deliveries(con, start, days)


def _sample_deliveries(con, start, days: int) -> None:
    """The sample's suppliers: every Monday and Thursday the shop restocks what it sold since the last delivery
    (history only: today's stock is already set). Three recent shelf counts, two of them a little short."""
    from .stores import SHELF          # perishables (milk, curd, puffs) come daily: the close-the-day plan covers them
    goods = {r["id"]: r["cost"] for r in con.execute("SELECT id, name, cost FROM products WHERE category!='service'")
             if r["name"] not in SHELF}
    last = start
    for d in range(1, days):
        day = start + timedelta(days=d)
        if day.weekday() not in (0, 3):
            continue
        sold = con.execute("""SELECT l.product_id pid, SUM(l.qty) q FROM lines l JOIN entries e ON e.id=l.entry_id
                              WHERE e.kind='sale' AND e.at>=? AND e.at<? GROUP BY l.product_id""",
                           (last.isoformat(), day.isoformat())).fetchall()
        lines = [(r["pid"], float(r["q"]), goods[r["pid"]]) for r in sold if r["pid"] in goods and r["q"] > 0]
        last = day
        if not lines:
            continue
        at = day.replace(hour=10, minute=15).isoformat()
        eid = con.execute("INSERT INTO entries(kind,at,payment,total,source) VALUES('stock_in',?,'',?,'sample')",
                          (at, sum(q * c for _, q, c in lines))).lastrowid
        con.executemany("INSERT INTO lines(entry_id,product_id,qty,unit_price,unit_cost) VALUES(?,?,?,?,?)",
                        [(eid, pid, q, 0, c) for pid, q, c in lines])
    top = con.execute("""SELECT p.id, p.stock, p.cost FROM products p JOIN lines l ON l.product_id=p.id JOIN entries e ON e.id=l.entry_id
                         WHERE e.kind='sale' AND p.category!='service' GROUP BY p.id ORDER BY SUM(l.qty*l.unit_price) DESC LIMIT 3""").fetchall()
    for i, (p, short) in enumerate(zip(top, (2, 0, 1))):
        at = (now() - timedelta(days=4 + 6 * i)).replace(hour=19, minute=40).isoformat()
        con.execute("INSERT INTO counts(product_id,expected,counted,unit_cost,at) VALUES(?,?,?,?,?)",
                    (p["id"], p["stock"] + short, p["stock"], p["cost"], at))


def products(con) -> list[dict]:
    return [dict(r) for r in con.execute("SELECT * FROM products ORDER BY name")]


def aliases(con) -> list[tuple[int, str]]:
    return [(r["product_id"], r["alias"]) for r in con.execute("SELECT product_id, alias FROM aliases")]
