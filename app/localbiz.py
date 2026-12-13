"""Barbers' open times and bakeries' cake menus from Picoq Local (the WhatsApp booking service), read-only.

PICOQ_LOCAL_PUBLIC_URL is Picoq Local's address (e.g. https://picoq-local.onrender.com); its /api/public/local.json
has only public things: open times, cake prices, each shop's advance and cancellation policy, and a WhatsApp link to
book. Cached for a minute. Without it (or when it can't be reached) the demo shops' own policy is shown instead.
"""
import os
import time

import httpx

from . import stores

_cache: dict = {"at": 0.0, "data": None}
TTL = 60


def public() -> dict | None:
    base = os.environ.get("PICOQ_LOCAL_PUBLIC_URL", "").rstrip("/")
    if not base:
        return None
    if _cache["data"] is not None and time.time() - _cache["at"] < TTL:
        return _cache["data"]
    try:
        r = httpx.get(f"{base}/api/public/local.json", timeout=4)
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError):
        return _cache["data"]          # the last good copy, or None
    _cache.update(at=time.time(), data=data)
    return data


def online(kind: str) -> dict | None:
    """What a barber / bakery customer can book online: live from Picoq Local, else the demo shop's policy."""
    if kind not in ("barber", "bakery"):
        return None
    data = public() or {}
    shops = data.get("barbers" if kind == "barber" else "bakeries") or []
    demo = next(s for s in stores.STORES.values() if s["kind"] == kind)
    if shops:
        s = shops[0]
        pol = {k: s.get(k) or 0 for k in ("advance_paise", "advance_pct", "booking_fee_paise", "cancel_fee_paise")}
        return {"live": True, "shop": s["name"], "policy": stores.policy_lines(kind, pol),
                "open_times": [t["label"] for t in s.get("open_times", [])[:6]],
                "cakes": [{"name": c["name"], "price_per_kg": c["price_paise"] / 100} for c in s.get("cakes_per_kg", [])[:8]],
                "book_url": s.get("book_online") or s.get("order_online") or s.get("book_on_whatsapp")
                or s.get("order_on_whatsapp") or "",
                "others": len(shops) - 1}
    return {"live": False, "shop": demo["name"], "policy": stores.policy_lines(kind, demo["policy"]),
            "open_times": [], "cakes": [], "book_url": "", "others": 0}
