"""Picoq voice: a shop's numbers by voice. FastAPI app serving the one-screen web app and its API."""
import os
from pathlib import Path

import httpx
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, db, insights, keys, lang, nearby, parse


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
app.include_router(agent.router)   # /mcp: the connector for AI assistants


@app.on_event("startup")
def startup():
    db.init(seed=os.environ.get("PICOQ_SAMPLE", "1") != "0")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status():
    with db.connect() as con:
        n = con.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    return {"ok": True, "products": n, "keys": keys.status()}


@app.get("/api/dashboard")
def dashboard():
    with db.connect() as con:
        con.execute("BEGIN")
        return insights.dashboard(con)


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
        if out["intent"] in ("unclear",) or (out.get("lines") and any(l["status"] == "unknown" for l in out["lines"])):
            better = _ask_ai(con, h.text, code)
            if better:
                return better
        kind = out["intent"]
        if kind == "undo":
            out.update(_undo(con, None, code))
        else:
            out.update(_answer(con, h.text, out, code))
        out["reply_en"] = _english(con, h.text, out)
        return out


def _answer(con, text: str, out: dict, code: str) -> dict:
    """The answer to a question (or the deal for 'clear'), in the given language. Nothing is saved."""
    kind = out["intent"]
    if kind == "ask_stock":
        return insights.stock_of(con, code, out["product_id"])
    if kind == "ask_period":
        return insights.period(con, code, out["period"])
    if kind == "ask_near":
        return nearby.answer(code, out.get("near_kind"), out.get("lat"), out.get("lng"))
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
    en = _understand(con, text, "en")
    en.update(lat=out.get("lat"), lng=out.get("lng"))
    en.update(_answer(con, text, en, "en"))
    return en.get("reply", "")


def _ask_ai(con, text: str, code: str) -> dict | None:
    """With a Claude key: rewrite a sentence the rules couldn't read, then read it again. Without one: None."""
    if not keys.status()["anthropic"]:
        return None
    try:
        line = keys.rewrite(text, [p["name"] for p in db.products(con)])
    except (httpx.HTTPError, ValueError):
        return None
    if not line:
        return None
    out = _understand(con, line, "en")
    if out.get("lines") and all(l["status"] == "matched" for l in out["lines"]):
        out.update(lang=code, heard=text, rewritten=line)
        key = "stock_in" if out["intent"] == "stock_in" else "sale"
        if key == "sale" and not out.get("mismatch"):
            out["reply"] = lang.say("sale", code, total=lang.rupees(out["total"]))
        return out
    return None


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


@app.post("/api/save")
def save(e: Entry):
    with db.connect() as con:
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
        eid = con.execute("INSERT INTO entries(kind,at,payment,total,heard,source) VALUES(?,?,?,?,?,?)",
                          (e.kind, db.now().isoformat(), e.payment, total, e.heard, e.source)).lastrowid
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
    with db.connect() as con:
        return {"products": db.products(con)}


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
    if kind not in ("profit", "stuck", "reorder", "today"):
        raise HTTPException(404, "Unknown question")
    with db.connect() as con:
        return getattr(insights, kind)(con, lang_code)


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
        except httpx.HTTPError as e:
            raise HTTPException(502, f"Bill reader failed: {e}")
        if not items:
            code = lang_code or "en"
            return {"intent": "unclear", "lang": code, "reply": lang.say("again", code)}
        line = ", ".join(f"{i.get('qty', 1)} {i.get('name', '')}" for i in items)
        out = _understand(con, line, lang_code or "en")
        out.update(source="photo", heard="Bill photo: " + line)
        return out
