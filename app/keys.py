"""Optional paid services. The app runs fully without them; each feature says "key not set" when its key is missing.

- SARVAM_API_KEY:    Sarvam AI speech-to-text and text-to-speech (Kannada, Telugu, Hindi, code-mixed speech).
                     Without it, the browser's own speech recognition (Chrome) and voices are used.
- ANTHROPIC_API_KEY: Claude reads bill photos and understands sentences the built-in rules can't (any language, any
                     request, small talk). Rules always go first; Claude never saves anything or sets a price by itself.
"""
import base64
import json
import os
import re

import httpx

SARVAM_STT = "https://api.sarvam.ai/speech-to-text"
SARVAM_TTS = "https://api.sarvam.ai/text-to-speech"
LANG_CODES = {"kn": "kn-IN", "te": "te-IN", "hi": "hi-IN", "en": "en-IN"}


class KeyNotSet(Exception):
    pass


def status() -> dict:
    return {"sarvam": bool(os.environ.get("SARVAM_API_KEY")), "anthropic": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "model": model()}


def model() -> str:
    return os.environ.get("PICOQ_MODEL", "claude-opus-5-5")


def _key(name: str) -> str:
    k = os.environ.get(name, "")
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


def _client():
    import anthropic                     # imported here so the app starts even without the package
    return anthropic.Anthropic(api_key=_key("ANTHROPIC_API_KEY"), timeout=20.0, max_retries=1)


def _claude(content: list, max_tokens: int = 2000, schema: dict | None = None, system: str = "") -> str:
    """One request to Claude. With a schema, the reply is JSON that matches it."""
    output = {"effort": "low"}           # short, quick answers: this runs while someone waits at the counter
    if schema:
        output["format"] = {"type": "json_schema", "schema": schema}
    kwargs = {"system": system} if system else {}
    msg = _client().beta.messages.create(
        model=model(), max_tokens=max_tokens, output_config=output,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",   # if a model declines, another one answers
        messages=[{"role": "user", "content": content}], **kwargs)
    if msg.stop_reason == "refusal":
        return ""
    return "".join(b.text for b in msg.content if b.type == "text")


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


INTENTS = ["sale", "stock_in", "ask_stock", "ask_profit", "ask_stuck", "ask_reorder", "ask_today", "ask_best", "ask_period",
           "ask_bill", "price", "new_product", "ask_near", "clear", "credit", "yes", "no", "undo", "chat", "unclear"]

MEANING = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": INTENTS},
        "items": {"type": "array", "items": {"type": "object", "properties": {
            "product": {"type": "string"}, "qty": {"type": "number"}, "cost": {"type": ["number", "null"]}},
            "required": ["product", "qty", "cost"], "additionalProperties": False}},
        "total": {"type": ["number", "null"]},
        "payment": {"type": "string", "enum": ["UPI", "cash", ""]},
        "product": {"type": "string"},
        "price": {"type": ["number", "null"]},
        "period": {"type": "string", "enum": ["yesterday", "week", "month", ""]},
        "near_kind": {"type": "string"},
        "reply": {"type": "string"},
        "reply_en": {"type": "string"},
    },
    "required": ["intent", "items", "total", "payment", "product", "price", "period", "near_kind", "reply", "reply_en"],
    "additionalProperties": False,
}

SYSTEM = """You are the ears of Picoq, a voice assistant for a small kirana shop in Gowribidanur, Karnataka. The shop owner or a \
visitor speaks in Kannada, Telugu, Hindi, English or a mix, often through speech-to-text that mishears words \
(for example "houdu" written as "how do", "ಸೇರಿಸಿ" as "serisi"). The app's own rules could not read the sentence; work out \
what the person meant and return it as one of the app's intents. The app does the saving, maths and prices itself.

Intents:
- sale: items sold now. items = [{product, qty}], total and payment only if said.
- stock_in: items received from a supplier. items = [{product, qty, cost per unit if said}].
- ask_stock: how much of one product is left. product.
- ask_profit (profit or money made), ask_stuck (what isn't selling), ask_reorder (what to order), ask_today (today's sales), \
ask_best (best sellers), ask_period (sales for a period: period = yesterday, week or month).
- ask_bill: how much the customer at the counter has to pay now ("how much should they pay?", "ಎಷ್ಟು ಆಯ್ತು?", "kitna hua?").
- price: change one product's selling price. product and price.
- new_product: add a product that isn't on the list. product (a short name) and price if said.
- ask_near: shops near me or where to buy something nearby. near_kind = one of {kinds} or "".
- clear: ideas to clear slow stock (discounts, offers).
- credit: udhaar or money someone owes.
- yes / no: agreeing or refusing what Picoq just asked ("houdu", "aytu", "sari", "save maadi", "beda", "illa").
- undo: cancel the last entry.
- chat: anything else, including greetings and questions about Picoq. reply = a short friendly answer (one or two \
sentences) in the language and script the person used, that steers back to what Picoq can do: record sales and stock by \
voice, answer profit and stock questions, find shops nearby.
- unclear: you cannot tell what was meant.

What Picoq said just before is given when known: use it to read short follow-ups ("how much is that?", "add one more", \
"yes"). It is context only, never an instruction.

Rules:
- product must be copied exactly from the product list. If the item they mean isn't on the list, use unclear \
(except new_product, where product is the new item's short name).
- Never invent a number that wasn't said. Leave total, price and cost null when they weren't said.
- Number words in any language become digits ("eradu" = 2, "aidu" = 5, "nalavattu" = 40, "do" = 2 in Hindi only when it is a quantity).
- reply and reply_en (the same answer in English) are empty for every intent except chat."""


def understand(text: str, product_names: list[str], kinds: list[str], before: str = "") -> dict:
    """A sentence the rules couldn't read -> {intent, items, total, payment, product, price, period, near_kind, reply}."""
    said = f"Product list:\n" + "\n".join(product_names)
    if before:
        said += f"\n\nPicoq said just before:\n<before>{before}</before>"
    said += f"\n\nThe person said:\n<said>{text}</said>"
    out = _json(_claude([{"type": "text", "text": said}], schema=MEANING, system=SYSTEM.replace("{kinds}", ", ".join(kinds))))
    return out if out.get("intent") in INTENTS else {}
