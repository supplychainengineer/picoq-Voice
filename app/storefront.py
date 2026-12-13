"""The shop as AI agents and AI search see it: a live catalogue (prices, what's in stock, open or closed) built from the
same records the owner keeps by voice. Served at /store (a page with schema.org data that AI search can read), /store.json,
/llms.txt and /sitemap.xml. Point a subdomain (e.g. store.picoq.si) at this app and set PICOQ_PUBLIC_URL to it: on that
address only these public pages and /mcp are served, with the store at "/". With INDEXNOW_KEY set, every change to stock,
prices, deals or open/closed tells Bing and other IndexNow engines (throttled to one ping per 10 minutes).

Only what a customer at the counter could see is shared: selling price, in stock / only a few left / out of stock,
open or closed, deals. Never cost, margin, profit, exact stock counts or customers.
"""
import html
import json
import os
import threading
import time
import urllib.request
from email.utils import format_datetime
from urllib.parse import urlparse

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response

from . import db, insights, nearby

router = APIRouter()
FEW = 10           # at or below this many, the catalogue says "only a few left"
LIVE = {"Cache-Control": "no-cache", "Access-Control-Allow-Origin": "*"}


def public_url() -> str:
    return os.environ.get("PICOQ_PUBLIC_URL", "https://picoq.shop").rstrip("/")


def public_host() -> str:
    return (urlparse(public_url()).hostname or "").lower()


# On the public address (e.g. store.picoq.si) only the shop's public face is served: the owner's screens and API are not.
PUBLIC_PATHS = {"/", "/store", "/store.json", "/book", "/mcp", "/llms.txt", "/sitemap.xml", "/robots.txt"}


def is_public_host(request: Request) -> bool:
    host = (request.headers.get("host") or "").split(":")[0].lower()
    return bool(host) and host == public_host()


def allowed_on_public_host(path: str) -> bool:
    key = os.environ.get("INDEXNOW_KEY", "")
    return path in PUBLIC_PATHS or bool(key and path == f"/{key}.txt")


# --- telling search engines the stock changed (IndexNow: Bing, which ChatGPT search reads, Yandex, Seznam...) -----------
PING_EVERY = 600          # at most one ping per 10 minutes; a change inside the window is sent when it ends
_ping = {"last": 0.0, "timer": None}
_ping_lock = threading.Lock()


def _send_ping() -> None:
    key = os.environ.get("INDEXNOW_KEY", "")
    with _ping_lock:
        _ping["last"], _ping["timer"] = time.time(), None
    if not key:
        return
    base = public_url()
    body = json.dumps({"host": public_host(), "key": key, "keyLocation": f"{base}/{key}.txt",
                       "urlList": [f"{base}/store", f"{base}/store.json", f"{base}/llms.txt"]}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        urllib.request.urlopen(req, timeout=10).close()
    except Exception:                       # a search engine being slow never affects the shop
        pass


def changed() -> None:
    """Stock, prices, deals or open/closed changed: let search engines know (throttled, in the background)."""
    if not os.environ.get("INDEXNOW_KEY"):
        return
    with _ping_lock:
        if _ping["timer"] is not None:
            return
        wait = max(0.0, _ping["last"] + PING_EVERY - time.time())
        _ping["timer"] = threading.Timer(wait, _send_ping)
        _ping["timer"].daemon = True
        _ping["timer"].start()


def availability(stock: float) -> str:
    return "out_of_stock" if stock <= 0 else "few_left" if stock <= FEW else "in_stock"


def shop_open(con) -> tuple[bool, str | None]:
    row = con.execute("SELECT value, at FROM settings WHERE key='open'").fetchone()
    return (row is None or row["value"] == "1"), (row["at"] if row else None)


def shop_name(store: str) -> str:
    """The kirana is this app's own shop (PICOQ_SHOP_NAME for a real one); the others are the sample shops."""
    from .stores import STORES
    return nearby.own_shop()[0] if store == "kirana" else STORES[store]["name"]


def catalogue(item: str = "", store: str = "kirana") -> dict:
    """One shop's public shelf: what a customer at the counter could see (never costs or margins)."""
    token = db.STORE.set(store)
    try:
        return _catalogue(item, store)
    finally:
        db.STORE.reset(token)


def _catalogue(item: str, store: str) -> dict:
    _n, _t, lat, lng = nearby.own_shop()
    name = shop_name(store)
    asked = [w for w in item.casefold().split() if w not in {"price", "of", "the", "a", "an"}]
    with db.connect() as con:
        is_open, open_at = shop_open(con)
        names: dict[int, set[str]] = {}
        for pid, alias in db.aliases(con):
            names.setdefault(pid, set()).add(alias)
        products = []
        for p in db.products(con):
            text = " ".join([p["name"], p["category"], *names.get(p["id"], ())]).casefold()
            if all(w in text for w in asked):
                products.append({"product": p["name"], "category": p["category"], "price_rupees": p["price"],
                                 "availability": availability(p["stock"]), "in_stock": p["stock"] > 0})
        updated = con.execute("SELECT MAX(at) FROM entries WHERE undone=0").fetchone()[0]
        deals = [{"deal": d["title"], "price_rupees": d["price"], "published": d["created_at"][:16]} for d in insights.deals(con)]
    return {"shop": name, "place": "Gowribidanur, Karnataka, India", "lat": lat, "lng": lng,
            "map": f"https://maps.google.com/?q={lat:.6f},{lng:.6f}", "open_now": is_open, "open_changed_at": open_at,
            "stock_updated_at": updated, "page": f"{public_url()}/store" + ("" if store == "kirana" else f"?shop={store}"), "products": products, "deals": deals,
            "note": "Live from the shop's own records, updated as the owner records sales and deliveries by voice."}


def _json_ld(c: dict) -> dict:
    schema = {"in_stock": "InStock", "few_left": "LimitedAvailability", "out_of_stock": "OutOfStock"}
    return {
        "@context": "https://schema.org", "@type": "GroceryStore", "name": c["shop"], "url": c["page"],
        "address": {"@type": "PostalAddress", "addressLocality": "Gowribidanur", "addressRegion": "Karnataka", "addressCountry": "IN"},
        "geo": {"@type": "GeoCoordinates", "latitude": c["lat"], "longitude": c["lng"]}, "hasMap": c["map"],
        "currenciesAccepted": "INR", "paymentAccepted": "Cash, UPI",
        "additionalProperty": [{"@type": "PropertyValue", "name": "openNow", "value": c["open_now"]},
                               {"@type": "PropertyValue", "name": "stockUpdatedAt", "value": c["stock_updated_at"] or ""}],
        "hasOfferCatalog": {"@type": "OfferCatalog", "name": f"{c['shop']} products", "itemListElement": [
            {"@type": "Offer", "priceCurrency": "INR", "price": p["price_rupees"],
             "availability": f"https://schema.org/{schema[p['availability']]}",
             "itemOffered": {"@type": "Product", "name": p["product"], "category": p["category"]}} for p in c["products"]]},
    }


def _when(iso: str | None) -> str:
    if not iso:
        return "not yet"
    from datetime import datetime
    t = datetime.fromisoformat(iso)
    return t.strftime("%-d %b, %-I:%M %p IST").replace("AM", "am").replace("PM", "pm")


def _live(c: dict) -> dict:
    """Headers for a live page: never cached stale, and when the shop's data last changed."""
    headers = dict(LIVE)
    times = [t for t in (c.get("stock_updated_at"), c.get("open_changed_at")) if t]
    if times:
        from datetime import datetime
        headers["Last-Modified"] = format_datetime(max(datetime.fromisoformat(t) for t in times).astimezone(), usegmt=False)
    return headers


LABEL = {"in_stock": "In stock", "few_left": "Only a few left", "out_of_stock": "Out of stock"}


def _shop(shop: str) -> str:
    from .stores import STORES
    return shop if shop in STORES else "kirana"


@router.get("/store")
def store_page(shop: str = "kirana"):
    c = catalogue(store=_shop(shop))
    e = html.escape
    rows = "".join(f"<tr id=\"{e(p['product'].replace(' ', '-'))}\"><td>{e(p['product'])}</td><td>{e(p['category'])}</td><td class=n>₹{p['price_rupees']:g}</td>"
                   f"<td class='{p['availability']}'>{LABEL[p['availability']]}</td></tr>" for p in c["products"])
    deals = "".join(f"<li>{e(d['deal'])}: ₹{d['price_rupees']:g}</li>" for d in c["deals"]) or "<li>No deals right now.</li>"
    ld = json.dumps(_json_ld(c), ensure_ascii=False).replace("</", "<\\/")
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(c['shop'])}, Gowribidanur: live prices and stock</title>
<meta name="description" content="What {e(c['shop'])} in Gowribidanur sells today: prices in rupees, what is in stock, and whether the shop is open. Updated live.">
<link rel="canonical" href="{e(c['page'])}">
<link rel="alternate" type="application/json" href="{public_url()}/store.json">
<script type="application/ld+json">{ld}</script>
<style>
:root{{color-scheme:light dark;--bg:#fff;--ink:#141a33;--muted:#5a6078;--line:#e2e4ee;--ok:#2f7d4f;--few:#9a6200;--out:#b3261e}}
@media (prefers-color-scheme:dark){{:root{{--bg:#111;--ink:#eee;--muted:#aaa;--line:#333;--ok:#6fcf97;--few:#f2c14e;--out:#ff8a80}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}}main{{max-width:760px;margin:auto;padding:16px}}
h1{{margin:.2em 0;font-size:26px}}p{{color:var(--muted);margin:.3em 0}}table{{width:100%;border-collapse:collapse;margin-top:12px}}
td,th{{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line)}}.n{{text-align:right}}
td:last-child{{white-space:nowrap}}.in_stock{{color:var(--ok)}}.few_left{{color:var(--few)}}.out_of_stock{{color:var(--out)}}.status{{font-weight:700}}
</style></head><body><main>
<h1>{e(c['shop'])}</h1>
<p>{e(c['place'])} · <a href="{e(c['map'])}">Map</a></p>
<p class="status">{"Open now" if c['open_now'] else "Closed now"}</p>
<p>Stock last updated {e(_when(c['stock_updated_at']))}. Live from the shop's own records.</p>
<h2>Deals</h2><ul>{deals}</ul>
<h2>Products</h2>
<table><thead><tr><th>Product</th><th>Type</th><th class=n>Price</th><th>Stock</th></tr></thead><tbody>{rows}</tbody></table>
<p><a href="{public_url()}/book">Book a haircut or order a cake in Gowribidanur</a></p>
<p>For AI assistants: <a href="{public_url()}/store.json">store.json</a> · MCP connector at {public_url()}/mcp · <a href="{public_url()}/llms.txt">llms.txt</a></p>
</main></body></html>"""
    return HTMLResponse(page, headers=_live(c))


@router.get("/book")
def book_page():
    """Barbers and bakeries in Gowribidanur that take bookings on WhatsApp: a page search engines and AI search can
    read (schema.org HairSalon / Bakery with a reserve / order link). From Picoq Local's public list."""
    from . import localbiz
    e = html.escape
    data = localbiz.public() or {}
    barbers, bakeries = data.get("barbers") or [], data.get("bakeries") or []
    ld, parts = [], []
    for b in barbers:
        times = "".join(f"<li>{e(t['label'])}</li>" for t in b.get("open_times", [])) or "<li>No open times right now.</li>"
        link = b.get("book_online") or b.get("book_on_whatsapp") or ""
        parts.append(f"<section><h3>💈 {e(b['name'])}</h3><p>{e(b.get('locality', ''))} · {e(b.get('address', ''))}"
                     + (f" · <a href=\"{e(b['map'])}\">Map</a>" if b.get("map") else "") + f"</p><p>{e(b.get('policy', ''))}</p>"
                     f"<p>Next open times:</p><ul>{times}</ul>"
                     + (f"<p><a class=btn href=\"{e(link)}\">Book and pay the advance</a></p>" if link else "") + "</section>")
        ld.append({"@type": "HairSalon", "name": b["name"], "address": {"@type": "PostalAddress", "streetAddress": b.get("address", ""),
                   "addressLocality": "Gowribidanur", "addressRegion": "Karnataka", "addressCountry": "IN"},
                   **({"potentialAction": {"@type": "ReserveAction", "target": link}} if link else {})})
    for k in bakeries:
        cakes = "".join(f"<li>{e(c['name'])} ({e(c['tier'])}): ₹{c['price_paise'] / 100:g} per kg</li>" for c in k.get("cakes_per_kg", []))
        link = k.get("order_online") or k.get("order_on_whatsapp") or ""
        parts.append(f"<section><h3>🎂 {e(k['name'])}</h3><p>{e(k.get('locality', ''))} · {e(k.get('address', ''))}</p>"
                     f"<p>{e(k.get('policy', ''))} Order at least {k.get('order_hours_ahead', 4)} hours ahead.</p><ul>{cakes}</ul>"
                     + (f"<p><a class=btn href=\"{e(link)}\">Order a cake</a></p>" if link else "") + "</section>")
        ld.append({"@type": "Bakery", "name": k["name"], "address": {"@type": "PostalAddress", "streetAddress": k.get("address", ""),
                   "addressLocality": "Gowribidanur", "addressRegion": "Karnataka", "addressCountry": "IN"},
                   **({"potentialAction": {"@type": "OrderAction", "target": link}} if link else {})})
    ld_json = json.dumps({"@context": "https://schema.org", "@graph": ld}, ensure_ascii=False).replace("</", "<\\/")
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Book a haircut or order a cake in Gowribidanur</title>
<meta name="description" content="Barbers' open times and bakeries' cake prices in Gowribidanur, live. Book or order on WhatsApp with a small advance.">
<link rel="canonical" href="{public_url()}/book">
<script type="application/ld+json">{ld_json}</script>
<style>:root{{color-scheme:light dark}}body{{margin:0;font:16px/1.5 system-ui,sans-serif}}main{{max-width:760px;margin:auto;padding:16px}}
section{{border-top:1px solid #8884;padding:8px 0}}.btn{{display:inline-block;padding:10px 14px;border-radius:8px;background:#1d2b6b;color:#fff;text-decoration:none;font-weight:700}}</style>
</head><body><main><h1>Book a haircut or order a cake in Gowribidanur</h1>
<p>Live from the shops through Picoq. Pick a time or a cake and pay a small advance online; the shop hears about it once it's paid.</p>
<h2>Barbers</h2>{"".join(p for p in parts if "💈" in p) or "<p>None right now.</p>"}
<h2>Bakeries</h2>{"".join(p for p in parts if "🎂" in p) or "<p>None right now.</p>"}
<p><a href="{public_url()}/store">Grocery prices and stock</a> · MCP connector at {public_url()}/mcp</p>
</main></body></html>"""
    return HTMLResponse(page, headers=LIVE)


@router.get("/store.json")
def store_json(item: str = "", shop: str = "kirana"):
    c = catalogue(item[:60], _shop(shop))
    return JSONResponse(c, headers=_live(c))


@router.get("/llms.txt")
def llms_txt():
    name = nearby.own_shop()[0]
    base = public_url()
    return PlainTextResponse(f"""# {name}, Gowribidanur

> A kirana (grocery) shop in Gowribidanur, Karnataka, India. Its prices, what is in stock and whether it is open are
> published live from the shop's own records, which the owner keeps by voice with Picoq.

## Live data
- [Shop page]({base}/store): products, prices in rupees, in stock / only a few left / out of stock, open or closed, deals
- [Catalogue as JSON]({base}/store.json): the same data; add ?item=maggi to filter
- [Barbers and bakeries]({base}/book): barbers' open times and bakeries' cake prices per kg, with each shop's advance
  and cancellation policy and a booking link where the person books or orders and pays the advance (assistants
  can't book or pay; give the person the link)
- MCP connector (streamable HTTP, read-only, no key): {base}/mcp. Tools: shop_products, shop_deals, find_shops_near,
  barber_times, bakery_cakes, search, fetch

## Notes
- Prices are selling prices in Indian rupees. Payment: cash or UPI.
- Stock is shown as availability, not exact counts.
""", headers=LIVE)


@router.get("/sitemap.xml")
def sitemap():
    base = public_url()
    c = catalogue()
    from datetime import datetime
    times = [datetime.fromisoformat(t) for t in (c["stock_updated_at"], c["open_changed_at"]) if t]
    lastmod = f"<lastmod>{max(times).isoformat(timespec='seconds')}</lastmod>" if times else ""
    xml = (f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           f"<url><loc>{base}/store</loc>{lastmod}<changefreq>hourly</changefreq></url>"
           f"<url><loc>{base}/store.json</loc>{lastmod}<changefreq>hourly</changefreq></url>"
           f"<url><loc>{base}/book</loc><changefreq>hourly</changefreq></url></urlset>")
    return Response(xml, media_type="application/xml", headers=LIVE)


@router.get("/robots.txt")
def robots(request: Request):
    """On the public address everything served is public; on the app's own address only the shop pages may be read."""
    if is_public_host(request):
        return PlainTextResponse(f"User-agent: *\nAllow: /\n\nSitemap: {public_url()}/sitemap.xml\n")
    return PlainTextResponse(f"User-agent: *\nAllow: /store\nAllow: /book\nAllow: /llms.txt\nDisallow: /api/\nDisallow: /\n\n"
                             f"Sitemap: {public_url()}/sitemap.xml\n")


@router.get("/{name}.txt")
def indexnow_key(name: str):
    """IndexNow proves the site is ours with a file named after the key, holding the key."""
    key = os.environ.get("INDEXNOW_KEY", "")
    if not key or name != key:
        return Response(status_code=404)
    return PlainTextResponse(key)
