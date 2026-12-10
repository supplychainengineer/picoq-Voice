"""Optional paid services. The app runs fully without them; each feature says "key not set" when its key is missing.

- SARVAM_API_KEY:    Sarvam AI speech-to-text and text-to-speech (Kannada, Telugu, Hindi, code-mixed speech).
                     Without it, the browser's own speech recognition (Chrome) and voices are used.
- ANTHROPIC_API_KEY: Claude reads bill photos and helps with sentences the built-in rules can't parse.
"""
import base64
import json
import os
import re

import httpx

SARVAM_STT = "https://api.sarvam.ai/speech-to-text"
SARVAM_TTS = "https://api.sarvam.ai/text-to-speech"
ANTHROPIC = "https://api.anthropic.com/v1/messages"
LANG_CODES = {"kn": "kn-IN", "te": "te-IN", "hi": "hi-IN", "en": "en-IN"}


class KeyNotSet(Exception):
    pass


def _value(name: str) -> str:
    """A key's value, or "" when unset or still the .env.example placeholder ("your-...-here"): docker compose passes
    .env through as written, so a copied .env.example must not count as keys."""
    k = os.environ.get(name, "").strip()
    return "" if k.startswith("your-") else k


def status() -> dict:
    return {"sarvam": bool(_value("SARVAM_API_KEY")), "anthropic": bool(_value("ANTHROPIC_API_KEY")), "model": model()}


def model() -> str:
    return os.environ.get("PICOQ_MODEL", "claude-sonnet-5-5")


def _key(name: str) -> str:
    k = _value(name)
    if not k:
        raise KeyNotSet(f"{name} not set")
    return k


def transcribe(audio: bytes, content_type: str, lang: str = "") -> dict:
    """Speech -> text with Sarvam (better than the browser for mixed Kannada / Telugu / Hindi)."""
    key = _key("SARVAM_API_KEY")
    content_type = (content_type or "audio/webm").split(";")[0].strip()   # Sarvam refuses "audio/webm;codecs=opus"
    data = {"model": os.environ.get("SARVAM_STT_MODEL", "saarika:v2.5"), "language_code": LANG_CODES.get(lang, "unknown")}
    r = httpx.post(SARVAM_STT, headers={"api-subscription-key": key}, data=data,
                   files={"file": ("speech.webm", audio, content_type or "audio/webm")}, timeout=30)
    r.raise_for_status()
    body = r.json()
    code = (body.get("language_code") or "").split("-")[0]
    return {"text": body.get("transcript", ""), "lang": code if code in LANG_CODES else ""}


def speak(text: str, lang: str) -> str:
    """Text -> speech (base64 WAV) with Sarvam."""
    key = _key("SARVAM_API_KEY")
    r = httpx.post(SARVAM_TTS, headers={"api-subscription-key": key}, timeout=30,
                   json={"text": text, "target_language_code": LANG_CODES.get(lang, "en-IN"),
                         "model": os.environ.get("SARVAM_TTS_MODEL", "bulbul:v3"), "speaker": os.environ.get("SARVAM_SPEAKER", "kavya")})
    r.raise_for_status()
    audios = r.json().get("audios") or []
    return audios[0] if audios else ""


def _claude(content: list, max_tokens: int = 800) -> str:
    key = _key("ANTHROPIC_API_KEY")
    r = httpx.post(ANTHROPIC, timeout=60, headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                   json={"model": model(), "max_tokens": max_tokens, "messages": [{"role": "user", "content": content}]})
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")


def _json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else {}


def read_bill(image: bytes, media_type: str, product_names: list[str]) -> list[dict]:
    """A photo of a bill or a billing-screen screenshot -> [{name, qty, price}] using the shop's product names."""
    prompt = ("This is a photo of a shop bill or a billing screen from an Indian kirana store. List each item sold.\n"
              "Use the closest name from this product list when one fits, otherwise the name as printed:\n"
              + "\n".join(product_names) +
              '\nReply with JSON only: {"items": [{"name": "...", "qty": 1, "price": 0}], "total": 0, "payment": "cash|UPI|"}')
    text = _claude([{"type": "image", "source": {"type": "base64", "media_type": media_type or "image/jpeg",
                                                 "data": base64.b64encode(image).decode()}},
                    {"type": "text", "text": prompt}])
    return _json(text).get("items", [])


def rewrite(text: str, product_names: list[str]) -> str:
    """A sentence the rules couldn't read -> a plain English line they can ("2 Colgate Charcoal 240g, 1 Lux Soap 75g, total 475 UPI")."""
    prompt = ("A shopkeeper in Karnataka said this at the counter, in Kannada, Telugu, Hindi or a mix:\n"
              f"<said>{text}</said>\n"
              "Rewrite it as one plain English line in one of these forms, using names from the product list:\n"
              "  sale: '<qty> <product>, <qty> <product>, total <amount> <UPI|cash>'\n"
              "  stock in: 'received <qty> <product> at <cost>'\n"
              "Product list:\n" + "\n".join(product_names) +
              '\nReply with JSON only: {"line": "..."} or {"line": ""} if it is not a sale or stock.')
    return _json(_claude([{"type": "text", "text": prompt}], 300)).get("line", "")
