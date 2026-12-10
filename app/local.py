"""Picoq Local (picoq-v3): the town's live prices and deals, which the WhatsApp bot shows to buyers.

All optional. Each call says "<NAME> not set" (keys.KeyNotSet) when its setting is missing, and the app carries on.

- PICOQ_LOCAL_URL:       Picoq Local's address, e.g. http://host.docker.internal:8000
- PICOQ_OPS_KEY:         ops key: publishes this shop's deals (POST /api/ops/deals) and reads the shop's id
- PICOQ_BOT_KEY:         bot key: read-only search and deals (the ops key also works there)
- PICOQ_SHOP_NAME:       this shop's name on Picoq Local (default Reddy's Supermart)
- PICOQ_SHOP_ID:         its id, to skip looking it up by name
- PICOQ_WHATSAPP_NUMBER: the Picoq WhatsApp bot's number (for the deal QR), e.g. 919876543210
"""
import base64
import io
import os
import re
from urllib.parse import quote

import httpx

from .keys import KeyNotSet

DEFAULT_SHOP = "Reddy's Supermart"
DEAL_DAYS = 14
TIMEOUT = httpx.Timeout(8.0, connect=3.0)
_shop_ids: dict[str, int] = {}     # shop name -> id on Picoq Local, looked up once


def _env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v or v.startswith("your-"):
        raise KeyNotSet(f"{name} not set")
    return v


def base_url() -> str:
    return _env("PICOQ_LOCAL_URL").rstrip("/")


def shop_name() -> str:
    return os.environ.get("PICOQ_SHOP_NAME", "").strip() or DEFAULT_SHOP


def status() -> dict:
    has = lambda n: bool(os.environ.get(n, "").strip()) and not os.environ[n].strip().startswith("your-")
    return {"url": has("PICOQ_LOCAL_URL"), "ops": has("PICOQ_OPS_KEY"), "bot": has("PICOQ_BOT_KEY"),
            "whatsapp": has("PICOQ_WHATSAPP_NUMBER"), "shop": shop_name()}


def _get(path: str, key_name: str, params: dict | None = None) -> dict:
    url, key = base_url(), _env(key_name)
    r = httpx.get(url + path, params=params, headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def _same_name(a: str, b: str) -> bool:
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.casefold().replace("’", "'"))
    return norm(a) == norm(b)


def shop_id() -> int:
    """This shop's id on Picoq Local: PICOQ_SHOP_ID, else found by name among the shops (ops key)."""
    if os.environ.get("PICOQ_SHOP_ID", "").strip().isdigit():
        return int(os.environ["PICOQ_SHOP_ID"])
    name = shop_name()
    if name not in _shop_ids:
        shops = _get("/api/ops/workspace", "PICOQ_OPS_KEY").get("shops", [])
        match = next((s for s in shops if s.get("active", 1) and _same_name(s.get("name", ""), name)), None)
        if not match:
            raise LookupError(f"{name} is not a shop on Picoq Local")
        _shop_ids[name] = int(match["id"])
    return _shop_ids[name]


def deal_line(title: str, mrp: float, price: float) -> str:
    """Picoq Local's deal line: 'name, MRP, deal price' (commas, pipes and tabs separate its fields)."""
    clean = " ".join(re.sub(r"[,|\t\r\n]", " ", title).split())[:120]
    return f"{clean}, {round(mrp, 2):g}, {round(price, 2):g}"


def publish_deal(title: str, mrp: float, price: float, days: int = DEAL_DAYS) -> dict:
    """Send one deal live on Picoq Local. Raises KeyNotSet, httpx.HTTPError, LookupError or ValueError on failure."""
    if mrp <= price:
        raise ValueError("the deal price must be below MRP to show a saving")
    url, key = base_url(), _env("PICOQ_OPS_KEY")
    body = {"shop_id": shop_id(), "days": days, "lines": deal_line(title, mrp, price)}
    r = httpx.post(url + "/api/ops/deals", json=body, headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT)
    r.raise_for_status()
    out = r.json()
    if not out.get("added"):
        raise ValueError("Picoq Local skipped the deal: " + "; ".join(out.get("skipped", [])))
    return {"shop": shop_name(), "ends_on": out.get("ends_on", ""), "title": (out.get("titles") or [title])[0]}


def whatsapp_link() -> str:
    """Opens the Picoq bot with this shop's deals ("<shop> offers" is the bot's own phrase; #voice tags the source)."""
    number = re.sub(r"\D", "", _env("PICOQ_WHATSAPP_NUMBER"))
    return f"https://wa.me/{number}?text=" + quote(f"{shop_name()} offers #voice")


def qr_svg(text: str) -> str:
    """A QR code as an SVG data URI, big and plain enough to scan off a projector."""
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathFillImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()


# --- read-only (bot key) ---------------------------------------------------------------------------------------------

def search(q: str) -> dict:
    # quiet: an AI agent's lookup isn't counted as a buyer asking (keeps the pilot's demand numbers honest)
    return _get("/api/local/search", "PICOQ_BOT_KEY", {"q": q, "quiet": "true"})


def deals(limit: int = 10) -> list[dict]:
    # count=false: not counted as shown to a buyer
    return _get("/api/local/deals", "PICOQ_BOT_KEY", {"limit": limit, "count": "false"}).get("deals", [])


# --- the pitch screen (ops key; counts only) -------------------------------------------------------------------------

_pitch_cache: dict = {}
PITCH_SECONDS = 10


def pitch_counts() -> dict:
    """Shops, live deals and items priced on Picoq Local, for /pitch. Only three integers leave this function:
    the workspace also holds people's names, phone numbers and messages, and none of that is passed on."""
    import time
    if _pitch_cache and time.monotonic() - _pitch_cache["at"] < PITCH_SECONDS:
        return dict(_pitch_cache["counts"])
    ws = _get("/api/ops/workspace", "PICOQ_OPS_KEY")
    shops = ws.get("summary", {}).get("shops")
    if shops is None:
        shops = sum(1 for s in ws.get("shops", []) if s.get("active", 1))
    counts = {"shops": int(shops),
              "live_deals": len(ws.get("deals", [])),
              "items_priced": len({o.get("product_id") for o in ws.get("listings", []) if o.get("product_id") is not None})}
    _pitch_cache.update(at=time.monotonic(), counts=counts)
    return dict(counts)
