"""Picoq voice: a shop's numbers by voice. FastAPI app serving the one-screen web app and its API."""
import os
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, db, gst, insights, keys, lang, localbiz, nearby, parse, stockhealth, storefront, stores


def _load_env_file(path: Path) -> None:
    """KEY=value lines from .env, for `python -m uvicorn` runs. Variables already set win."""
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and v and not v.startswith("your-") and k not in os.environ:
                os.environ[k] = v
    except FileNotFoundError:
        pass


_load_env_file(Path(__file__).resolve().parent.parent / ".env")

STATIC = Path(__file__).resolve().parent.parent / "static"
app = FastAPI(title="Picoq voice")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.include_router(agent.router)        # /mcp: the connector for AI assistants
app.include_router(storefront.router)   # /store, /store.json, /llms.txt: the shop as AI agents and AI search see it


@app.middleware("http")
async def which_store(request: Request, call_next):
    """The demo has three businesses (app/stores.py); the page says which one with the X-Picoq-Store header."""
    key = request.headers.get("x-picoq-store") or request.query_params.get("store") or stores.DEFAULT
    token = db.STORE.set(key if key in stores.STORES else stores.DEFAULT)
    try:
        return await call_next(request)
    finally:
        db.STORE.reset(token)


@app.middleware("http")
async def public_face(request: Request, call_next):
    """On the store's public address only the public pages are served ("/" is the store). Changes made through the
    owner's API let search engines know the shop's stock changed."""
    if storefront.is_public_host(request):
        if not storefront.allowed_on_public_host(request.url.path):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        if request.url.path == "/":
            return storefront.store_page()
        return await call_next(request)
    response = await call_next(request)
    if request.method == "POST" and request.url.path.startswith("/api/") and response.status_code < 400 \
            and request.url.path not in ("/api/understand", "/api/session", "/api/stt", "/api/tts", "/api/bill", "/api/learn") \
            and db.STORE.get() == stores.DEFAULT:   # the public store page is the kirana's
        storefront.changed()
    return response


@app.on_event("startup")
def startup():
    db.init(seed=os.environ.get("PICOQ_SAMPLE", "1") != "0")


def _version() -> str:
    """Changes whenever the script or styles change, so phones load the new ones instead of a cached copy."""
    return str(int(max((STATIC / f).stat().st_mtime for f in ("app.js", "style.css"))))


@app.api_route("/", methods=["GET", "HEAD"])
def index():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    v = _version()
    html = html.replace('/static/app.js"', f'/static/app.js?v={v}"').replace('/static/style.css"', f'/static/style.css?v={v}"')
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/api/status")
def status():
    with db.connect() as con:
        n = con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    return {"ok": True, "products": n, "keys": keys.status()}


@app.get("/api/dashboard")
def dashboard():
    with db.connect() as con:
        con.execute("BEGIN")
        out = insights.dashboard(con)
        out["areas"] = insights.areas(con, stores.STORES[db.STORE.get()].get("capacity"))
        out["kind"] = stores.STORES[db.STORE.get()]["kind"]
        return out


class ShopState(BaseModel):
    open: bool


@app.get("/api/shop")
def shop_state():
    """Is the shop open? Set by the owner in Picoq; AI assistants see it through /store and /mcp."""
    with db.connect() as con:
        row = con.execute("SELECT value, at FROM settings WHERE key='open'").fetchone()
    return {"open": row is None or row["value"] == "1", "at": row["at"] if row else None,
            "name": _shop_name(), "place": "Gowribidanur", "page": f"{storefront.public_url()}/store"}


def _shop_name() -> str:
    key = db.STORE.get()
    return nearby.own_shop()[0] if key == stores.DEFAULT else stores.STORES[key]["name"]


@app.get("/api/stores")
def list_stores():
    """The demo's businesses for the switcher, and for a barber / bakery what customers can book online."""
    key = db.STORE.get()
    cur = stores.STORES[key]
    return {"current": key,
            "stores": [{"key": k, "name": nearby.own_shop()[0] if k == stores.DEFAULT else v["name"], "emoji": v["emoji"],
                        "kind": v["kind"], "tagline": v["tagline"]} for k, v in stores.STORES.items()],
            "name": _shop_name(), "tagline": cur["tagline"], "emoji": cur["emoji"], "kind": cur["kind"],
            "examples": cur["examples"], "placeholder": cur["placeholder"], "online": localbiz.online(cur["kind"])}


@app.post("/api/shop")
def set_shop_state(s: ShopState):
    with db.connect() as con:
        con.execute("INSERT INTO settings(key,value,at) VALUES('open',?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, at=excluded.at",
                    ("1" if s.open else "0", db.now().isoformat()))
    return shop_state()


@app.exception_handler(keys.KeyNotSet)
def key_not_set(_, e: keys.KeyNotSet):
    return JSONResponse(status_code=400, content={"error": "key_not_set", "detail": f"{e}. Add it to .env to use this."})


# --- understanding -----------------------------------------------------------------------------------------------------

class Heard(BaseModel):
    text: str = Field(max_length=1000)
    lang: str = ""
    mode: str = "talk"          # talk | counter (counter listening keeps sales only)
    lat: float | None = Field(default=None, ge=-90, le=90)      # the phone's location, for "shops near me" (optional)
    lng: float | None = Field(default=None, ge=-180, le=180)
    before: str = Field(default="", max_length=400)   # what Picoq said just before, so a follow-up can be read


def _understand(con, text: str, code: str) -> dict:
    return parse.understand(text, db.products(con), db.aliases(con), code)


@app.post("/api/understand")
def understand(h: Heard):
    if len(h.text.strip()) < 2:
        code = h.lang if h.lang in lang.SAY["again"] else "en"
        return {"intent": "unclear", "lang": code, "reply": lang.say("again", code), "reply_en": lang.say("again", "en"), "heard": h.text}
    with db.connect() as con:
        out = _understand(con, h.text, h.lang)
        out.update(lat=h.lat, lng=h.lng)
        code = out["lang"]
        if h.mode == "counter" and out["intent"] != "sale":
            return {"intent": "ignored", "lang": code, "heard": h.text}   # counter talk that isn't a sale is dropped
        if _needs_ai(out):
            out = _ask_ai(con, h.text, code, out, h.before) or out
            if h.mode == "counter" and out["intent"] != "sale":
                return {"intent": "ignored", "lang": code, "heard": h.text}
        kind = out["intent"]
        if kind == "undo":
            out.update(_undo(con, None, code))
        else:
            out.update(_answer(con, h.text, out, code))
        out["reply_en"] = _english(con, h.text, out)
        return out


class Said(BaseModel):
    text: str = Field(max_length=1000)
    lang: str = ""


@app.post("/api/session")
def session_piece(s: Said):
    """One piece of speech during a listening session: item lines for the quiet draft list, a question held for the
    end, or nothing at all (talk with a customer, a phone call). Never a reply, never an error. Nothing is saved."""
    with db.connect() as con:
        return parse.session(s.text, db.products(con), db.aliases(con), s.lang)


def _answer(con, text: str, out: dict, code: str) -> dict:
    """The answer to a question (or the deal for 'clear'), in the given language. Nothing is saved."""
    kind = out["intent"]
    if kind == "ask_stock":
        return insights.stock_of(con, code, out["product_id"])
    if kind == "ask_period":
        return insights.period(con, code, out["period"])
    if kind == "ask_near":
        return nearby.answer(code, out.get("near_kind"), out.get("lat"), out.get("lng"), out.get("near_other", ""))
    if kind.startswith("ask_"):
        return getattr(insights, kind[4:])(con, code)
    if kind == "clear":
        return insights.clear(con, code, parse.category_of(text))
    return {}


def _english(con, text: str, out: dict) -> str:
    """The same reply in English (nothing is saved): spoken when the browser has no voice for the language."""
    if out.get("lang") == "en" or not out.get("reply"):
        return out.get("reply", "")
    kind = out["intent"]
    if kind == "undo":
        return lang.say("undone" if out.get("undone") else "nothing_to_undo", "en")
    if kind == "chat":
        return out.get("reply_en") or out["reply"]
    en = _understand(con, out.get("rewritten") or text, "en")
    en.update(lat=out.get("lat"), lng=out.get("lng"))
    en.update(_answer(con, text, en, "en"))
    return en.get("reply", "")


def _needs_ai(out: dict) -> bool:
    """The rules didn't get it: a sentence they couldn't read, or an item they couldn't place."""
    if out.get("number") is not None:          # a bare number answers the question on screen
        return False
    if out["intent"] in ("unclear", "chat_other"):
        return True
    return any(l["status"] != "matched" for l in out.get("lines") or [])


SIMPLE = {"ask_gst": "gst", "ask_close": "close the day", "ask_profit": "profit", "ask_stuck": "what is stuck", "ask_reorder": "what to reorder", "ask_today": "today",
          "ask_best": "best seller", "ask_bill": "how much to pay", "credit": "credit", "yes": "yes", "no": "no", "undo": "undo"}
PERIOD_LINE = {"yesterday": "sales yesterday", "week": "sales this week", "month": "sales this month"}


def _n(x) -> str:
    return f"{float(x):g}"


def _ask_ai(con, text: str, code: str, rules: dict, before: str = "") -> dict | None:
    """With a Claude key: work out what was meant, turn it into a line the rules read, and read that.
    Prices, totals and stock still come from the shop's list, and nothing is saved without a yes. Without a key: None."""
    if not keys.status()["anthropic"]:
        return None
    products = db.products(con)
    try:
        m = keys.understand(text, [p["name"] for p in products], nearby.TYPES, before)
    except Exception:                          # no answer in time, network, a bad reply: keep what the rules said
        return None
    kind = m.get("intent")
    by_name = {p["name"].lower(): p for p in products}
    p = by_name.get((m.get("product") or "").strip().lower())
    base = {"lang": code, "heard": text, "ai": True, "lat": rules.get("lat"), "lng": rules.get("lng")}
    if kind == "chat":
        reply = (m.get("reply") or "").strip()[:400]
        return {**base, "intent": "chat", "reply": reply, "reply_en": (m.get("reply_en") or "").strip()[:400]} if reply else None
    if kind == "ask_stock":
        return {**base, "intent": "ask_stock", "product_id": p["id"]} if p else None
    if kind == "price":
        new = m.get("price")
        if not p or not new or not 0 < new <= 100000:
            return None
        return {**base, "intent": "price", "product_id": p["id"], "name": p["name"], "old": p["price"], "new": new,
                "cost": p["cost"], "reply": lang.say("price", code, name=parse._short(p["name"]), old=lang.rupees(p["price"]),
                                                     new=lang.rupees(new))}
    items = [i for i in m.get("items") or [] if (i.get("qty") or 0) > 0]
    if any((i.get("product") or "").strip().lower() not in by_name for i in items):
        return None                            # only names from the shop's own list; the rules handle new items
    if kind == "sale" and items:
        line = ", ".join(f"{_n(i['qty'])} {i['product']}" for i in items)
        line += (f", total {_n(m['total'])}" if m.get("total") else "") + (f" {m['payment']}" if m.get("payment") else "")
    elif kind == "stock_in" and items:
        line = "received " + ", ".join(f"{_n(i['qty'])} {i['product']}" + (f" at {_n(i['cost'])}" if i.get("cost") else "")
                                       for i in items)
    elif kind == "ask_period" and m.get("period") in PERIOD_LINE:
        line = PERIOD_LINE[m["period"]]
    elif kind == "new_product" and m.get("product"):
        line = f"add new product {m['product']}" + (f" price {_n(m['price'])}" if m.get("price") else "")
    elif kind == "ask_near":
        line = f"{m['near_kind']} near me" if m.get("near_kind") in nearby.TYPES else "shops near me"
    elif kind == "clear":
        line = "clear " + text
    elif kind in SIMPLE:
        line = SIMPLE[kind]
    else:
        return None
    out = _understand(con, line, code)
    want = {"new_product": ("new_product", "product_exists")}.get(kind, (kind,))
    if out["intent"] not in want:
        return None
    if kind in ("sale", "stock_in") and not all(l["status"] == "matched" for l in out.get("lines") or []):
        return None
    out.update(base, rewritten=line)
    return out


# --- saving, undo, learning ------------------------------------------------------------------------------------------

class Line(BaseModel):
    product_id: int
    qty: float = Field(gt=0, le=100000)
    unit_price: float | None = Field(default=None, ge=0)
    unit_cost: float | None = Field(default=None, ge=0)


class Entry(BaseModel):
    kind: str = Field(pattern="^(sale|stock_in)$")
    lines: list[Line] = Field(min_length=1, max_length=50)
    payment: str = ""
    total: float | None = None
    heard: str = Field(default="", max_length=1000)
    source: str = "voice"
    lang: str = "en"
    client_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


def _saved(con, entry_id: int, code: str) -> dict:
    """What a save answers, for an entry already in the books (a retried save gets the same answer, saved once)."""
    row = con.execute("SELECT total FROM entries WHERE id=?", (entry_id,)).fetchone()
    stock = {r["name"]: r["stock"] for r in con.execute(
        "SELECT p.name, p.stock FROM lines l JOIN products p ON p.id=l.product_id WHERE l.entry_id=?", (entry_id,))}
    return {"entry_id": entry_id, "stock": stock, "total": row["total"], "duplicate": True,
            "reply": lang.say("saved", code), "reply_en": lang.say("saved", "en")}


@app.post("/api/save")
def save(e: Entry):
    with db.connect() as con:
        if e.client_id:
            seen = con.execute("SELECT id FROM entries WHERE client_id=?", (e.client_id,)).fetchone()
            if seen:
                return _saved(con, seen["id"], e.lang)
        products = {p["id"]: p for p in db.products(con)}
        rows = []
        for l in e.lines:
            p = products.get(l.product_id)
            if not p:
                raise HTTPException(404, f"No product {l.product_id}")
            price = l.unit_price if l.unit_price is not None else p["price"]
            cost = l.unit_cost if (e.kind == "stock_in" and l.unit_cost) else p["cost"]
            rows.append((p, l.qty, price, cost))
        total = e.total if e.total is not None else sum(q * (pr if e.kind == "sale" else c) for _, q, pr, c in rows)
        eid = con.execute("INSERT INTO entries(kind,at,payment,total,heard,source,client_id) VALUES(?,?,?,?,?,?,?)",
                          (e.kind, db.now().isoformat(), e.payment, total, e.heard, e.source, e.client_id)).lastrowid
        stock = {}
        for p, q, price, cost in rows:
            con.execute("INSERT INTO lines(entry_id,product_id,qty,unit_price,unit_cost) VALUES(?,?,?,?,?)",
                        (eid, p["id"], q, price, cost))
            if e.kind == "sale":
                con.execute("UPDATE products SET stock=MAX(0, stock-?) WHERE id=?", (q, p["id"]))
            else:
                # the shop's cost becomes the average of what's on the shelf and what just came in
                avg = (p["stock"] * p["cost"] + q * cost) / (p["stock"] + q) if p["stock"] + q > 0 else cost
                con.execute("UPDATE products SET stock=stock+?, cost=? WHERE id=?", (q, round(avg, 2), p["id"]))
            stock[p["name"]] = con.execute("SELECT stock FROM products WHERE id=?", (p["id"],)).fetchone()[0]
        return {"entry_id": eid, "stock": stock, "total": total, "reply": lang.say("saved", e.lang), "reply_en": lang.say("saved", "en")}


def _undo(con, entry_id: int | None, code: str) -> dict:
    row = (con.execute("SELECT * FROM entries WHERE id=? AND undone=0", (entry_id,)).fetchone() if entry_id else
           con.execute("SELECT * FROM entries WHERE undone=0 AND source!='sample' ORDER BY id DESC LIMIT 1").fetchone())
    if not row:
        return {"reply": lang.say("nothing_to_undo", code), "reply_en": lang.say("nothing_to_undo", "en"), "undone": None}
    for l in con.execute("SELECT * FROM lines WHERE entry_id=?", (row["id"],)).fetchall():
        sign = 1 if row["kind"] == "sale" else -1
        con.execute("UPDATE products SET stock=MAX(0, stock+?) WHERE id=?", (sign * l["qty"], l["product_id"]))
    con.execute("UPDATE entries SET undone=1 WHERE id=?", (row["id"],))
    return {"reply": lang.say("undone", code), "reply_en": lang.say("undone", "en"), "undone": row["id"]}


class Undo(BaseModel):
    entry_id: int | None = None
    lang: str = "en"


@app.post("/api/undo")
def undo(u: Undo):
    with db.connect() as con:
        return _undo(con, u.entry_id, u.lang)


class Learn(BaseModel):
    heard: str = Field(min_length=1, max_length=80)
    product_id: int
    lang: str = "en"


@app.post("/api/learn")
def learn(l: Learn):
    """The owner picked the right product for a word Picoq misheard: remember the word for next time."""
    heard = " ".join(parse._norm(l.heard).split())
    with db.connect() as con:
        p = con.execute("SELECT name FROM products WHERE id=?", (l.product_id,)).fetchone()
        if not p:
            raise HTTPException(404, "No such product")
        con.execute("INSERT OR IGNORE INTO aliases(product_id,alias,learnt) VALUES(?,?,1)", (l.product_id, heard))
    return {"reply": lang.say("learnt", l.lang, heard=heard, name=p["name"])}


class NewProduct(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    price: float = Field(gt=0)
    cost: float | None = Field(default=None, gt=0)
    category: str = "other"
    heard: str = ""
    lang: str = "en"


@app.post("/api/products")
def add_product(n: NewProduct):
    with db.connect() as con:
        try:
            pid = con.execute("INSERT INTO products(name,category,cost,price,stock) VALUES(?,?,?,?,0)",
                              (n.name.strip(), n.category, n.cost or round(n.price * 0.85, 2), n.price)).lastrowid
        except Exception:
            raise HTTPException(409, f"{n.name} already exists")
        gst.fill_rates(con)          # the default GST rate for its name; the owner can change it
        for a in {n.name.casefold().strip(), parse._norm(n.heard)} - {""}:
            con.execute("INSERT OR IGNORE INTO aliases(product_id,alias,learnt) VALUES(?,?,1)", (pid, a))
        name, price = n.name.strip(), lang.rupees(n.price)
        return {"id": pid, "name": name, "reply": lang.say("product_added", n.lang, name=name, price=price),
                "reply_en": lang.say("product_added", "en", name=name, price=price)}


class PriceChange(BaseModel):
    price: float = Field(gt=0, le=100000)
    lang: str = "en"


@app.post("/api/products/{product_id}/price")
def change_price(product_id: int, c: PriceChange):
    """A price the owner confirmed ('Lux price 40', then yes). Past sales keep the price they were sold at."""
    with db.connect() as con:
        row = con.execute("SELECT name FROM products WHERE id=?", (product_id,)).fetchone()
        if not row:
            raise HTTPException(404, "No such product")
        con.execute("UPDATE products SET price=? WHERE id=?", (c.price, product_id))
        name = parse._short(row["name"])
        return {"id": product_id, "price": c.price, "reply": lang.say("price_saved", c.lang, name=name, new=lang.rupees(c.price)),
                "reply_en": lang.say("price_saved", "en", name=name, new=lang.rupees(c.price))}


@app.get("/api/products")
def list_products():
    """The products for the owner's screens. Cost stays on the server (saving a delivery without a cost uses it there)."""
    with db.connect() as con:
        return {"products": [{k: v for k, v in p.items() if k != "cost"} for p in db.products(con)]}


# --- stock health and GST ------------------------------------------------------------------------------------------------

@app.get("/api/stock/health")
def stock_health():
    with db.connect() as con:
        return stockhealth.health(con)


class Count(BaseModel):
    product_id: int
    counted: float = Field(ge=0, le=100000)


@app.post("/api/stock/count")
def stock_count(c: Count):
    """A shelf count: stock is set to what was counted, and anything missing is kept as shrinkage."""
    with db.connect() as con:
        out = stockhealth.count(con, c.product_id, c.counted)
        if not out:
            raise HTTPException(404, f"No product {c.product_id}")
        return out


def _gst_date(period: str | None):
    if not period:
        return None
    try:
        return datetime.strptime(period + "-01", "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(400, "period is YYYY-MM")


@app.get("/api/gst")
def gst_summary(period: str | None = None):
    """This period's GST: what to file, what to pay and by when. Prepared from recorded sales; Picoq doesn't file."""
    with db.connect() as con:
        out = gst.summary(con, _gst_date(period))
        out["products"] = [{"id": p["id"], "name": p["name"], "rate": p["gst_rate"], "hsn": p["hsn"]} for p in db.products(con)]
        return out


@app.get("/api/gst/sheet.csv")
def gst_sheet(period: str | None = None):
    with db.connect() as con:
        body = gst.export_csv(con, _gst_date(period))
    name = f"picoq-gst-{period or db.now().strftime('%Y-%m')}.csv"
    return Response(body, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})


class GstSettings(BaseModel):
    gst_scheme: str | None = Field(default=None, pattern="^(none|composition|regular)$")
    gst_filing: str | None = Field(default=None, pattern="^(monthly|quarterly)$")
    ca_fee: float | None = Field(default=None, ge=0, le=100000)


@app.post("/api/gst/settings")
def gst_settings(s: GstSettings):
    with db.connect() as con:
        gst.save_settings(con, **s.model_dump())
        return gst.summary(con)


class GstRate(BaseModel):
    rate: float = Field(ge=0, le=40)
    hsn: str = Field(default="", max_length=8, pattern=r"^\d*$")


@app.post("/api/products/{pid}/gst")
def product_gst(pid: int, r: GstRate):
    if r.rate not in (0, 0.25, 3, 5, 18, 40):
        raise HTTPException(400, "GST rate must be 0, 0.25, 3, 5, 18 or 40")
    with db.connect() as con:
        if not con.execute("UPDATE products SET gst_rate=?, hsn=? WHERE id=?", (r.rate, r.hsn, pid)).rowcount:
            raise HTTPException(404, f"No product {pid}")
        return {"id": pid, "rate": r.rate, "hsn": r.hsn}


# --- deals -----------------------------------------------------------------------------------------------------------

class Deal(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    price: float = Field(gt=0)
    product_ids: list[int] = Field(min_length=1, max_length=5)
    lang: str = "en"


@app.post("/api/deals")
def publish(d: Deal):
    with db.connect() as con:
        deal = insights.publish(con, d.title, d.price, d.product_ids)
    return {**deal, "reply": lang.say("published", d.lang), "reply_en": lang.say("published", "en")}


@app.get("/api/deals")
def deals():
    with db.connect() as con:
        return {"deals": insights.deals(con)}


@app.get("/api/insights/{kind}")
def insight(kind: str, lang_code: str = "en"):
    if kind not in ("profit", "stuck", "reorder", "today", "close", "gst"):
        raise HTTPException(404, "Unknown question")
    with db.connect() as con:
        return getattr(insights, kind)(con, lang_code)


class Thrown(BaseModel):
    product_id: int
    qty: float = Field(gt=0)


@app.post("/api/waste")
def waste(t: Thrown):
    """The owner throws spoiled stock away: it leaves the stock and goes in the waste book."""
    with db.connect() as con:
        if not con.execute("SELECT 1 FROM products WHERE id=?", (t.product_id,)).fetchone():
            raise HTTPException(404, "No such product")
        return insights.throw(con, t.product_id, t.qty)


# --- optional services -------------------------------------------------------------------------------------------------

@app.post("/api/stt")
async def stt(audio: UploadFile = File(...), lang_code: str = Form("")):
    data = await audio.read()
    if len(data) > 5_000_000:
        raise HTTPException(413, "Audio too long")
    try:
        return keys.transcribe(data, audio.content_type or "audio/webm", lang_code)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Speech service failed: {e}")


class Speak(BaseModel):
    text: str = Field(max_length=600)
    lang: str = "en"


@app.post("/api/tts")
def tts(s: Speak):
    try:
        return {"audio": keys.speak(s.text, s.lang)}
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Speech service failed: {e}")


@app.post("/api/bill")
async def bill(photo: UploadFile = File(...), lang_code: str = Form("")):
    """A bill photo or billing-screen screenshot -> the same sale card as speech (needs ANTHROPIC_API_KEY)."""
    data = await photo.read()
    if len(data) > 8_000_000:
        raise HTTPException(413, "Photo too large")
    with db.connect() as con:
        names = [p["name"] for p in db.products(con)]
        try:
            items = keys.read_bill(data, photo.content_type or "image/jpeg", names)
        except keys.KeyNotSet:
            raise
        except Exception as e:                 # Claude unreachable or a reply that isn't JSON
            raise HTTPException(502, f"Bill reader failed: {e}")
        if not items:
            code = lang_code or "en"
            return {"intent": "unclear", "lang": code, "reply": lang.say("again", code)}
        line = ", ".join(f"{i.get('qty', 1)} {i.get('name', '')}" for i in items)
        out = _understand(con, line, lang_code or "en")
        out.update(source="photo", heard="Bill photo: " + line)
        return out
