"""Turn what was said at the counter into an action: a sale, stock coming in, a question, or a deal.

Works with no AI key: spoken numbers in three languages, fuzzy matching against every product's names (including
names the shop has taught it), and a total / payment check. Each item gets a confidence:
  >= 0.80  matched (shown, e.g. "colget -> Colgate Charcoal 240g")
  0.50-0.80  unclear (top 3 offered as buttons)
  <  0.50  unknown (offer to add it as a new product; a near-miss >= 0.45 is offered too)
"""
import re
import unicodedata
from difflib import SequenceMatcher

from . import lang, nearby

SURE, MAYBE, NEAR = 0.80, 0.50, 0.45


def _norm(text: str) -> str:
    text = text.casefold().replace("&", " and ").replace("₹", " ₹ ")
    text = re.sub(r"(\d)([^\d\s.,])", r"\1 \2", text)          # "20colgate" -> "20 colgate"
    text = re.sub(r"([^\d\s.,₹])(\d)", r"\1 \2", text)
    # punctuation and symbols go (a comma stays, as a pause); letters and the vowel signs of Kannada / Telugu /
    # Hindi stay, so "ರೆಂಡು" isn't broken into pieces
    text = "".join(c if c in ",.@₹'-" or not unicodedata.category(c).startswith(("P", "S")) else " " for c in text)
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)            # a full stop ends a sentence; 82.5 keeps its point
    text = text.replace(",", " , ")
    return " ".join(text.split())


def _skeleton(text: str) -> str:
    """Kannada / Telugu / Hindi words without their vowel signs and viramas: "ಹುರುಳಿಕಾಯಿ" -> "ಹರಳಕಯ". The signs
    are shared by almost every word, so comparing them letter by letter made "ಹುರುಳಿಕಾಯಿ" (beans) look 50% like
    "ಹಿಮಾಲಯ" (Himalaya face wash)."""
    return "".join(c for c in text if unicodedata.category(c) not in ("Mn", "Mc"))


def _indic(text: str) -> bool:
    return any("\u0900" <= c <= "\u0d7f" for c in text)


def _ratio(a: str, b: str) -> float:
    r = SequenceMatcher(None, a, b).ratio()
    if _indic(a) or _indic(b):            # both the full spelling and the consonants have to look alike
        a, b = _skeleton(a), _skeleton(b)
        r = min(r, SequenceMatcher(None, a, b).ratio())
    # a weak likeness only counts if the words at least start with the same sound ("beans" isn't "tea")
    if r < 0.65 and a[:1] != b[:1]:
        r *= 0.8
    return r


def _score(words: str, alias: str) -> float:
    if words == alias:
        return 1.0
    ratio = _ratio(words, alias)
    w, a = words.split(), alias.split()
    if a and all(x in w for x in a):                          # every word of the alias was said
        ratio = max(ratio, 0.85 + 0.15 * len(a) / max(len(w), 1))
    elif len(a) == 1:
        # one misheard word ("colget" for "colgate"): only words of 4+ letters that start the same way,
        # so short everyday words ("hai" vs "chai") don't turn into products
        close = [_ratio(x, a[0]) for x in w if len(x) >= 4 and x[0] == a[0][0]]
        if close and max(close) >= 0.8:
            ratio = max(ratio, max(close) * 0.95)
    if len(w) == 1 and len(a) == 1 and max(len(words), len(alias)) <= 6 and ratio < 0.7:
        ratio *= 0.8        # "beans" isn't "bella": in words this short, three letters alike is chance
    return ratio


def match(words: str, aliases: list[tuple[int, str]], products: dict[int, dict]) -> dict:
    """Best products for the words heard: {'status': matched|unclear|unknown, 'product': ..., 'options': [...]}"""
    best: dict[int, float] = {}
    for pid, alias in aliases:
        s = _score(words, alias)
        if s > best.get(pid, 0):
            best[pid] = s
    ranked = sorted(best.items(), key=lambda kv: -kv[1])
    top = ranked[:3]
    options = [{"id": pid, "name": products[pid]["name"], "score": round(s, 2)} for pid, s in top]
    if not top or top[0][1] < MAYBE:
        # not on the list: only near-misses are offered as buttons next to "+ New product", not any product
        return {"status": "unknown", "heard": words, "options": [o for o in options if o["score"] >= NEAR]}
    if top[0][1] >= SURE and (len(top) == 1 or top[0][1] - top[1][1] >= 0.05):
        return {"status": "matched", "heard": words, "product": options[0], "options": options}
    return {"status": "unclear", "heard": words, "options": [o for o in options if o["score"] >= MAYBE]}


def _tokens(text: str) -> list[str]:
    return [t for t in _norm(text).split() if t]


def _has(text: str, words: set[str]) -> bool:
    t = " " + _norm(text).replace(" , ", " ") + " "
    return any(f" {w} " in t or f" {w}s " in t or f" {w}es " in t for w in words)


MISHEARD_YES = {"how do", "how du", "ho du", "how the", "who do", "hold you", "how to"}


def intent(text: str) -> str:
    t = _norm(text)
    if not t:
        return "empty"
    toks = set(t.split()) - {","}         # "ಹೌದು, ಸೇರಿಸಿ" is still a yes
    if t.replace(" ,", "") in MISHEARD_YES:               # the browser hears "houdu" as "how do"
        return "yes"
    if toks and toks - {"it", "this", "that", "please"} and toks - {"it", "this", "that", "please"} <= lang.YES:
        return "yes"                    # "haudu", "ಸೇರಿಸಿ", "add it"
    if toks and toks <= lang.NO:
        return "no"
    if _has(t, lang.UNDO) and len(toks) <= 5:
        return "undo"
    if nearby.asks_near(text):        # "shops near me", "where can I get milk near me", "ಹತ್ತಿರ ಪೆಟ್ರೋಲ್ ಎಲ್ಲಿ"
        return "ask_near"
    if len(toks) <= 8:
        for kind, words in lang.CHAT.items():          # small talk, with no numbers outside the phrase itself
            said = [w for w in words if _has(t, {w})]
            if said:
                rest = (" " + t + " ")
                for w in sorted(said, key=len, reverse=True):
                    rest = rest.replace(" " + w + " ", " ")
                if not any(lang.number(x) is not None for x in rest.split()):
                    return kind
    if _has(t, lang.ASK["gst"]) and not numbers_in(toks):     # "how much GST do I pay?" isn't the customer's bill
        return "ask_gst"
    if (_has(t, lang.BILL_HOW) and _has(t, lang.BILL_WHAT) and len(toks) <= 9 and not numbers_in(toks)
            and not period_of(t) and not _has(t, lang.ASK["today"] | lang.ASK["profit"])):
        return "ask_bill"             # "how much should they pay?": the bill at the counter, not a product
    if _has(t, lang.CREDIT):          # udhaar isn't kept yet: say so, never record it as a sale
        return "credit"
    english_q = bool(toks & {"i", "you", "we", "what", "how", "should", "did"})   # "what do I ..." : "do" isn't two
    numbers = any(lang.number(x) is not None for x in toks if not (english_q and x == "do"))
    if not numbers:
        if _has(t, lang.ASK["best"]):
            return "ask_best"
        if period_of(t) and _has(t, lang.SALES_WORDS) and not _has(t, lang.MOST):
            return "ask_period"
    for kind in ("gst", "close", "profit", "stuck", "reorder", "today"):
        if _has(t, lang.ASK[kind]) and not numbers:
            return "ask_" + kind
    if _has(t, lang.CLEAR):
        return "clear"
    if _has(t, lang.STOCK_IN):
        return "stock_in"
    if _has(t, lang.NEW_PRODUCT):
        return "new_product"
    if _has(t, lang.PRICE) and _number_runs(t.split()) == 1:
        return "price"
    return "sale"


def numbers_in(toks) -> bool:
    return any(lang.number(x) is not None for x in toks if x not in {"do", "ek"})


def period_of(text: str) -> str | None:
    t = _norm(text)
    return next((p for p, words in lang.PERIOD.items() if _has(t, words)), None)


def _number_runs(toks: list[str]) -> int:
    """How many separate numbers were said: "Lux price nalavattu" is one, "2 Colgate price 220" is two."""
    runs, inside = 0, False
    for x in toks:
        is_num = lang.number(x) is not None or x == "₹"
        runs += is_num and not inside
        inside = is_num
    return runs


def _value_and_words(text: str, drop: set[str]) -> tuple[float | None, str]:
    """The one number said, and the remaining words (without the command words in `drop`)."""
    toks = [x for x in _tokens(text) if x != ","]
    nums = [lang.number(x) for x in toks if lang.number(x) is not None]
    words = " ".join(x for x in toks if lang.number(x) is None and x != "₹" and x not in drop)
    return (lang.combine(nums) if nums else None), words


def _product_question(text: str, by_id: dict, aliases) -> dict | None:
    """'how much Colgate do I have' -> the product, when one is named clearly."""
    toks = [x for x in _tokens(text) if x != "," and x not in lang.QUESTION_FILLER and x not in lang.FILLER]
    if not toks:
        return None
    m = match(" ".join(toks), aliases, by_id)
    return by_id[m["product"]["id"]] if m["status"] == "matched" else None


def _question_words(text: str) -> str:
    """The thing asked about, without the question words: 'is Horlicks in stock' -> 'horlicks'."""
    return " ".join(x for x in _tokens(text) if x != "," and x not in lang.QUESTION_FILLER and x not in lang.FILLER
                    and lang.number(x) is None)[:40]


SIZE_UNITS = {"g", "gm", "gms", "gram", "grams", "kg", "kgs", "ml", "l", "ltr", "litre", "liter", "litres", "liters"}


def groups(text: str, kind: str = "sale") -> tuple[list[dict], dict]:
    """'eradu Colgate ondu Lux 475 UPI' -> [{qty 2, words 'colgate'}, {qty 1, words 'lux'}], {said_total 475, payment UPI}.
    A run of numbers followed by product words is a quantity; numbers after the words (or after 'total') belong to
    that item (its cost when stock comes in) or are the bill total."""
    toks = _tokens(text)
    skip = lang.FILLER | lang.AT | lang.STOCK_IN | {","}
    extra = {"payment": "", "said_total": None}
    out: list[dict] = []
    cur: dict | None = None
    i, after_total = 0, False
    while i < len(toks):
        t = toks[i]
        if t in lang.PAYMENT:
            extra["payment"] = lang.PAYMENT[t]
            i += 1
            continue
        if t in lang.TOTAL:
            after_total = True
            i += 1
            continue
        if lang.number(t) is not None or t == "₹":
            run, digits = [], False
            while i < len(toks) and (lang.number(toks[i]) is not None or toks[i] == "₹"):
                is_digit = bool(re.fullmatch(r"\d+(\.\d+)?", toks[i]))
                if run and (is_digit or digits):        # "20 82" is two numbers; only spoken words combine
                    break
                if toks[i] != "₹":
                    run.append(lang.number(toks[i]))
                    digits = is_digit
                i += 1
            value = lang.combine(run) if run else None
            nxt = next((x for x in toks[i:] if x not in skip), None)
            starts_item = (nxt is not None and lang.number(nxt) is None and nxt not in lang.PAYMENT and nxt not in lang.TOTAL
                           and not after_total)
            if value is None:
                continue
            if not starts_item and cur is not None and i < len(toks) and toks[i] in SIZE_UNITS:
                i += 1      # "Lux Soap 75g": the pack size is part of the name, not a price or a total
                continue
            if starts_item:
                cur = {"qty": value, "words": [], "after": [], "said_qty": True}
                out.append(cur)
            elif after_total or cur is None:
                extra["said_total"] = value
            else:
                cur["after"].append(value)
            continue
        if t in skip:
            i += 1
            continue
        if cur is None or cur["after"]:                       # a product named before (or without) its number
            cur = {"qty": 1, "words": [], "after": [], "said_qty": False}
            out.append(cur)
        cur["words"].append(t)
        i += 1
    items = []
    for g in out:
        if not g["words"]:
            continue
        qty, after = g["qty"], list(g["after"])
        if not g["said_qty"] and after:
            # "Colgate ippattu bandide 82" (name first): the first number is how many, the next its cost.
            # "Lux 2" is two Lux; "Lux 475" is a bill total (left in `after`).
            if kind == "stock_in" or len(after) >= 2 or after[0] <= 24:
                qty = after.pop(0)
        items.append({"qty": qty, "words": " ".join(g["words"]), "after": after})
    return items, extra


def understand(text: str, products: list[dict], aliases: list[tuple[int, str]], lang_code: str = "") -> dict:
    """The draft card for what was said. Nothing is saved here."""
    code = lang_code if lang_code in ("kn", "te", "hi", "en") else lang.detect_lang(text)
    kind = intent(text)
    out = {"intent": kind, "lang": code, "heard": text.strip()}
    if kind.startswith("chat_") or kind == "credit":
        out["reply"] = lang.say(kind, code)
        return out
    by_id = {p["id"]: p for p in products}
    if kind == "ask_period":
        out["period"] = period_of(text)
    if kind == "ask_near":
        out["near_kind"] = nearby.kind_of(text)
        if not out["near_kind"]:
            out["near_other"] = nearby.other_kind(text)     # "medical shop near me": a kind of shop not listed
    if kind == "price":
        return _price(out, text, by_id, aliases, code)
    if kind == "new_product":
        return _new_product(out, text, by_id, aliases, code)
    # a question about one product ("how much Colgate do I have": "do" here isn't Hindi for two)
    if kind in ("sale", "stock_in") and _has(text, lang.QUESTION) and not any(
            lang.number(x) is not None for x in _tokens(text) if x not in lang.QUESTION_FILLER):
        p = _product_question(text, by_id, aliases)
        if p:
            out.update(intent="ask_stock", product_id=p["id"])
            return out
        name = _question_words(text)
        name = name.title() if name.isascii() else name
        if name and len(name.split()) <= 3:     # a product name is short; a longer leftover is a sentence the rules missed                                # "do you have iPhone": not on the list, and say how to add it
            out.update(intent="not_listed", name=name, reply=lang.say("not_listed", code, name=name))
            return out
    if kind not in ("sale", "stock_in"):
        return out
    items, extra = groups(text, kind)
    if not items:
        said = [x for x in _tokens(text) if x not in lang.FILLER and x not in {",", "₹"}]
        if said and all(lang.number(x) is not None for x in said):   # just a number: the price asked for, on screen
            out["number"] = lang.combine([lang.number(x) for x in said])
        out.update(intent="unclear", reply=lang.say("again", code))
        return out
    if any(it["qty"] <= 0 for it in items):     # "0 Colgate": nothing to record, ask again
        out.update(intent="unclear", reply=lang.say("again", code))
        return out
    lines = []
    for it in items:
        m = match(it["words"], aliases, by_id)
        line = {"qty": it["qty"], "heard": it["words"], "status": m["status"], "options": m["options"]}
        if m["status"] != "matched":   # asked out loud if the owner says "add it" ("ಸೇರಿಸಿ")
            line.update(ask_price=lang.say("product_noprice", code, name=it["words"]),
                        ask_price_en=lang.say("product_noprice", "en", name=it["words"]))
        if m["status"] == "matched":
            p = by_id[m["product"]["id"]]
            line.update(product_id=p["id"], name=p["name"], score=m["product"]["score"])
            if kind == "stock_in":
                line["unit_cost"] = it["after"][0] if it["after"] else None
                line["unit_price"] = p["price"]
            else:
                line["unit_price"] = p["price"]
                if it["after"] and extra["said_total"] is None:   # "ondu Lux 475": the number after the last item
                    extra["said_total"] = it["after"][-1]
        lines.append(line)
    words_said = [x for x in _tokens(text) if x != ","]
    if (kind == "sale" and not extra["said_total"] and not any(lang.number(x) is not None for x in words_said)
            and not any(l["status"] == "matched" for l in lines)
            and (all(l["status"] == "unknown" for l in lines) or len(words_said) >= 3)):
        # no numbers and nothing like a product: chat Picoq doesn't know, not a new product
        out.update(intent="chat_other", reply=lang.say("not_shop", code))
        return out
    out.update(lines=lines, payment=extra["payment"] or ("cash" if kind == "sale" else ""), said_total=extra["said_total"])
    unclear = next((l for l in lines if l["status"] != "matched"), None)
    if unclear:
        out["reply"] = lang.say("which" if unclear["status"] == "unclear" else "new", code, heard=unclear["heard"])
        return out
    if kind == "stock_in":
        l = lines[0]
        out["reply"] = (lang.say("stock_in", code, qty=_n(l["qty"]), name=_short(l["name"]), cost=_n(l["unit_cost"]))
                        if l.get("unit_cost") else lang.say("stock_in_nocost", code, qty=_n(l["qty"]), name=_short(l["name"])))
        out["total"] = sum(l["qty"] * (l.get("unit_cost") or 0) for l in lines)
        if any(l["qty"] > 5000 for l in lines):
            out["warning"] = lang.say("warn_big", code)
            out["reply"] += out["warning"]
        return out
    calc = sum(l["qty"] * l["unit_price"] for l in lines)
    out["total"] = calc
    said = extra["said_total"]
    if said is not None and abs(said - calc) > 5:
        out["mismatch"] = {"calc": calc, "said": said}
        out["reply"] = lang.say("mismatch", code, calc=lang.rupees(calc), said=lang.rupees(said))
    else:
        if said is not None:        # "2 Maggi for 30": the money taken is what was said (within ₹5 of the list prices)
            out["total"] = said
        out["reply"] = lang.say("sale", code, total=lang.rupees(out["total"]))
    over = next((l for l in lines if l["qty"] > by_id[l["product_id"]]["stock"]), None)
    if over:   # more than the shelf holds: usually a misheard number ("ten" for "two"); still the owner's call
        out["warning"] = lang.say("warn_stock", code, stock=_n(by_id[over["product_id"]]["stock"]))
        out["reply"] += out["warning"]
    return out


def _price(out: dict, text: str, by_id: dict, aliases, code: str) -> dict:
    """'change price of Lux to 40' -> a draft price change for one product (saved only on a yes)."""
    value, words = _value_and_words(text, lang.PRICE_FILLER | lang.FILLER)
    m = match(words, aliases, by_id) if words else {"status": "unknown", "options": []}
    if not value or value > 100000 or m["status"] != "matched":
        out.update(intent="unclear", reply=lang.say("again", code))
        return out
    p = by_id[m["product"]["id"]]
    out.update(product_id=p["id"], name=p["name"], old=p["price"], new=value, cost=p["cost"],
               reply=lang.say("price", code, name=_short(p["name"]), old=lang.rupees(p["price"]), new=lang.rupees(value)))
    return out


def _new_product(out: dict, text: str, by_id: dict, aliases, code: str) -> dict:
    """'add a new product Dettol soap price 45' -> a draft product, unless it's already on the list."""
    value, words = _value_and_words(text, (lang.NEW_FILLER | lang.FILLER) - {"and"})
    words = re.sub(r"^(and )+|( and)+$", "", words).strip()      # "Hide and Seek" keeps its "and"
    if not words:
        out.update(intent="unclear", reply=lang.say("again", code))
        return out
    top = (match(words, aliases, by_id)["options"] or [None])[0]
    if top and top["score"] >= 0.9:            # "Good Day biscuit" is the Good Day already listed
        p = by_id[top["id"]]
        out.update(intent="product_exists", product_id=p["id"],
                   reply=lang.say("product_exists", code, name=p["name"], price=lang.rupees(p["price"])))
        return out
    name = " ".join(w[:1].upper() + w[1:] for w in words.split())
    out.update(name=name, price=value, heard=words,
               reply=lang.say("product_new", code, name=name, price=lang.rupees(value)) if value
               else lang.say("product_noprice", code, name=name))
    return out


def _n(v) -> str:
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


def _short(name: str) -> str:
    return re.sub(r"\s+\d+(\.\d+)?\s*(g|kg|ml|l)$", "", name, flags=re.I)


def category_of(text: str) -> str | None:
    t = _norm(text)
    for cat, words in lang.CATEGORY_WORDS.items():
        if _has(t, {w.casefold() for w in words.split("|")}):
            return cat
    return None


# --- a listening session ---------------------------------------------------------------------------------------------
# From "Start listening" until stop, Picoq only listens. Each piece of speech is turned into item lines for a quiet
# draft list; anything that isn't an item, a stock entry or a question for Picoq is dropped without a word. A line
# that is clearly an item but has one unclear part keeps what was understood and carries one short question
# ("Colgate: which size?", "2 kg of what?"), held until the shopkeeper stops. Nothing is saved here.

def _unit_words(spec: str) -> dict[str, str]:
    return {w: unit for unit, words in spec.items() for w in words.split("|")}


UNITS = _unit_words({
    "kg": "kg|kgs|kilo|kilos|kilogram|kilograms|ಕೆಜಿ|ಕೇಜಿ|ಕಿಲೋ|ಕಿಲೊ|ಕೆ.ಜಿ|కేజీ|కేజి|కిలో|కిలోలు|किलो|केजी",
    "g": "g|gm|gms|gram|grams|gramu|ಗ್ರಾಂ|ಗ್ರಾಮ್|గ్రాము|గ్రాములు|ग्राम",
    "l": "l|ltr|litre|liter|litres|liters|ಲೀಟರ್|లీటర్|लीटर",
    "ml": "ml|ಎಂಎಲ್",
    "packet": "pack|packs|packet|packets|ಪ್ಯಾಕೆಟ್|ప్యాకెట్|पैकेट",
    "dozen": "dozen|ಡಜನ್|డజను|డజన్|दर्जन",
})
MEASURE = {"kg": ("g", 1000), "g": ("g", 1), "l": ("ml", 1000), "ml": ("ml", 1)}
# a question for Picoq, as opposed to talk with a customer ("come today" isn't "how much did I sell today?")
Q_CUE = lang.QUESTION | lang._words("what|how|which|should|did|tell|show|yenu|enu|ಏನು|yaava|ಯಾವ|emi|ఏమి|ఏం|ఏది|"
                                    "kya|क्या|kaun|कौन|batao|बताओ|helu|ಹೇಳು|ಹೇಳಿ|cheppu|చెప్పు")
HELD = {"price", "new_product", "clear"}
# "close the day" said plainly; "tomorrow" alone is just as often "come tomorrow" to a customer
CLOSE_SAID = lang._words("close the day|close day|day summary|daily summary|end of day|briefing|ಇವತ್ತಿನ ಲೆಕ್ಕ|ದಿನದ ಲೆಕ್ಕ|"
                         "ఈరోజు లెక్క|आज का हिसाब|din ka hisaab")            # asked during a session: answered once it ends


def _size_of(name: str) -> tuple[str, float] | None:
    """'Colgate Strong Teeth 100g' -> ('g', 100); 'Tata Salt 1kg' -> ('g', 1000)."""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b", name.casefold())
    if not m:
        return None
    dim, f = MEASURE[m.group(2)]
    return dim, float(m.group(1)) * f


def _session_groups(text: str) -> tuple[list[dict], str]:
    """Number runs, units and words in the order they were said. A number followed by words starts an item; a number
    with a weight after the words ("Colgate 100 grams") is kept as that item's size, checked against the shop's
    list later; a weight with no words ("2 kg") is an item with no name."""
    toks = [t for t in _tokens(text) if t != ","]
    skip = (lang.FILLER | lang.AT | lang.STOCK_IN) - set(UNITS)
    out: list[dict] = []
    cur: dict | None = None
    payment, i, after_total = "", 0, False

    def word_follows(j: int) -> bool:
        nxt = next((x for x in toks[j:] if x not in skip), None)
        return (nxt is not None and lang.number(nxt) is None and nxt not in UNITS and nxt not in lang.PAYMENT
                and nxt not in lang.TOTAL and nxt != "₹")

    while i < len(toks):
        t = toks[i]
        if t in lang.PAYMENT:
            payment = lang.PAYMENT[t]
            i += 1
            continue
        if t in lang.TOTAL:
            after_total = True
            i += 1
            continue
        if lang.number(t) is not None or t == "₹":
            run, digits = [], False
            while i < len(toks) and (lang.number(toks[i]) is not None or toks[i] == "₹"):
                is_digit = bool(re.fullmatch(r"\d+(\.\d+)?", toks[i]))
                if run and (is_digit or digits):        # "20 82" is two numbers; only spoken words combine
                    break
                if toks[i] != "₹":
                    run.append(lang.number(toks[i]))
                    digits = is_digit
                i += 1
            unit = UNITS.get(toks[i]) if i < len(toks) else None
            if unit:
                i += 1
            if not run:
                continue
            value = lang.combine(run)
            if after_total:                     # "total 475": the bill's total, not an item
                after_total = False
                continue
            if word_follows(i):                 # "2 kg salt", "eradu Colgate": a new item starts here
                cur = {"qty": value, "unit": unit, "words": [], "after": [], "size": None}
                out.append(cur)
            elif cur is not None and cur["words"] and unit in MEASURE and cur["size"] is None:
                cur["size"] = (value, unit)     # "2 Colgate 100 grams": the pack, or a weight said after the name
            elif unit in MEASURE or unit in ("packet", "dozen"):
                cur = {"qty": value, "unit": unit, "words": [], "after": [], "size": None}
                out.append(cur)                 # "2 kg" and nothing else: an item without a name
            elif cur is not None and cur["words"]:
                cur["after"].append(value)      # "Lux 2" or "at 82 each"
            continue
        i += 1
        if t in skip:
            continue
        if cur is None or cur["after"] or cur["size"] is not None:
            cur = {"qty": None, "unit": None, "words": [], "after": [], "size": None}   # a name said before (or without) a number
            out.append(cur)
        cur["words"].append(t)
    return out, payment


def _best_prefix(words: list[str], aliases, by_id) -> tuple[dict, int]:
    """The product named at the start of the words, and how many words name it. Talk that runs on after an item
    ("1 Lux soap, Ramesh come tomorrow") is left over and dropped."""
    best, best_k, best_s = None, 0, -1.0
    for k in range(min(len(words), 5), 0, -1):
        m = match(" ".join(words[:k]), aliases, by_id)
        s = m["product"]["score"] if m["status"] == "matched" else (m["options"][0]["score"] if m["options"] else 0)
        if s > best_s + 1e-9:
            best, best_k, best_s = m, k, s
    return best, best_k


def _family(p: dict, products: list[dict]) -> list[dict]:
    """Products of the same brand: 'Colgate Charcoal 240g' and 'Colgate Strong Teeth 100g'."""
    first = p["name"].casefold().split()[0]
    return [q for q in products if q["name"].casefold().split()[0] == first]


def _qty_in(p: dict, value: float, unit: str | None) -> float:
    """How many of the product a spoken amount is: '2 kg' of 'Tata Salt 1kg' is 2; '500 g' of 'Sugar 1kg' is 0.5;
    '2 kg' of tomatoes sold by the kilo is 2."""
    if unit in MEASURE:
        dim, base = MEASURE[unit]
        if (p.get("unit") or "") in ("kg", "l"):
            return round(value * base / 1000, 3)
        size = _size_of(p["name"])
        if size and size[0] == dim and size[1]:
            return round(value * base / size[1], 3)
    return value


def _said(value, unit) -> str:
    return f"{_n(value)} {unit}" if unit else _n(value)


def session(text: str, products: list[dict], aliases: list[tuple[int, str]], lang_code: str = "") -> dict:
    """One piece of speech during a listening session -> {'lines': [...], 'question': text or None, 'control': yes/no}.
    Irrelevant talk gives no lines, no question and no reply. When unsure, it's treated as talk."""
    code = lang_code if lang_code in ("kn", "te", "hi", "en") else lang.detect_lang(text)
    out = {"lang": code, "heard": text.strip(), "lines": [], "question": None, "control": None, "payment": ""}
    t = _norm(text)
    if not t:
        return out
    kind = intent(text)
    toks = [x for x in t.split() if x != ","]
    if kind in ("yes", "no"):
        out["control"] = kind
        return out
    if kind.startswith("ask_") or kind in HELD:
        cue = (_has(t, Q_CUE) or kind in ("ask_best", "ask_period") or kind in HELD
               or (kind == "ask_close" and _has(t, CLOSE_SAID)))
        if kind != "ask_bill" and cue and len(toks) <= 14:     # "how much is it?" at the counter is the customer's
            out["question"] = text.strip()
        return out
    if kind not in ("sale", "stock_in"):
        return out                                  # small talk, credit, undo, greetings: not for this list
    by_id = {p["id"]: p for p in products}
    has_number = any(lang.number(x) is not None for x in toks if x not in lang.QUESTION_FILLER)   # "do I have": not two
    if _has(t, lang.QUESTION) and not has_number:   # "how much Colgate do I have"
        if _product_question(text, by_id, aliases) and len(toks) <= 10:
            out["question"] = text.strip()
        return out
    groups_, out["payment"] = _session_groups(text)
    for g in groups_:
        out["lines"] += _session_lines(g, kind, products, by_id, aliases, code)
    return out


def _session_lines(g: dict, kind: str, products, by_id, aliases, code) -> list[dict]:
    said_qty = g["qty"] is not None
    if not g["words"]:
        if said_qty and g["unit"]:                  # "2 kg": an amount without the item
            said = _said(g["qty"], g["unit"])
            return [{"kind": kind, "status": "ask", "qty": g["qty"], "unit": g["unit"], "said": said, "heard": said,
                     "options": [], "question": lang.say("s_what", code, said=said),
                     "question_en": lang.say("s_what", "en", said=said)}]
        return []
    m, k = _best_prefix(g["words"], aliases, by_id)
    heard = " ".join(g["words"][:k])
    after = list(g["after"])
    if not said_qty:
        # a name with no number: only when the whole phrase is the product ("Lux soap"), never a product word
        # picked out of a sentence ("tea" in "Ramesh, get me tea")
        if m["status"] != "matched" and g["size"] and len(g["words"]) <= 3:   # "rava eradu kg": an item, not on the list
            said = _said(*g["size"])
            heard = " ".join(g["words"])
            return [{"kind": kind, "status": "ask", "qty": g["size"][0], "unit": g["size"][1], "said": said, "heard": heard,
                     "options": m["options"], "question": lang.say("s_new", code, heard=heard),
                     "question_en": lang.say("s_new", "en", heard=heard)}]
        if m["status"] != "matched" or k != len(g["words"]) or len(g["words"]) > 4:
            return []
        names = {w for pid, a in aliases if pid == m["product"]["id"] for w in a.split()}
        if m["product"]["score"] < 0.97 and not set(g["words"]) <= names:
            return []
        qty = after.pop(0) if after and (kind == "stock_in" or len(after) >= 2 or after[0] <= 24) else 1
    else:
        qty = g["qty"]
    unit, size = g["unit"], g["size"]
    line = {"kind": kind, "qty": qty, "unit": unit, "said": _said(qty, unit) if unit else "", "heard": heard,
            "options": m["options"]}
    if kind == "stock_in":
        line["unit_cost"] = after[0] if after else None     # "received 20 Colgate at 82": kept while a size is asked
    extra: list[dict] = []
    if m["status"] == "matched":
        p = by_id[m["product"]["id"]]
        fam = _family(p, products)
        if size:
            dim, base = MEASURE[size[1]]
            fit = [q for q in fam if _size_of(q["name"]) == (dim, size[0] * base)]
            if fit:
                p = fit[0]
                line["heard"] = f"{heard} {_said(*size)}"     # "colgate 100 g": the size picked the pack
            elif not said_qty:                      # "sakkare eradu kg": the weight after the name is how much
                qty, unit = size
                line.update(qty=qty, unit=unit, said=_said(qty, unit))
            elif len(fam) > 1:
                return [_ask_size(line, p, fam, code)]
            elif size[1] in ("kg", "l"):            # "1 Lux soap 2 kg": the 2 kg was another item, unnamed
                said = _said(*size)
                extra.append({"kind": kind, "status": "ask", "qty": size[0], "unit": size[1], "said": said,
                              "heard": said, "options": [], "question": lang.say("s_what", code, said=said),
                              "question_en": lang.say("s_what", "en", said=said)})
        elif len(fam) > 1 and set(heard.split()) <= {fam[0]["name"].casefold().split()[0]}:
            return [_ask_size(line, p, fam, code)]  # "2 Colgate": the shop has two sizes
        line.update(status="ok", product_id=p["id"], name=p["name"], qty=_qty_in(p, qty, unit))
        line["unit_price"] = p["price"]
        if kind == "sale" and after:
            # "2 Maggi for 30": the money taken for that line, when it's near the list price (else it's talk or a total)
            calc = line["qty"] * p["price"]
            if calc and 0.6 * calc <= after[-1] <= 1.5 * calc:
                line.update(unit_price=round(after[-1] / line["qty"], 2), said_amount=after[-1])
        return [line] + extra
    # clearly an item (a number and a unit, or close to a product) but not one Picoq can name for sure
    near = m["options"] and m["options"][0]["score"] >= 0.6
    if m["status"] == "unclear" and (near or unit):
        line.update(status="ask", question=lang.say("s_which", code, heard=heard),
                    question_en=lang.say("s_which", "en", heard=heard))
        return [line]
    if unit and len(g["words"]) <= 3:
        line.update(status="ask", heard=" ".join(g["words"]), question=lang.say("s_new", code, heard=" ".join(g["words"])),
                    question_en=lang.say("s_new", "en", heard=" ".join(g["words"])))
        return [line]
    return []                                       # "2 minutes", "5 o'clock": talk, not an item


def _ask_size(line: dict, p: dict, fam: list[dict], code: str) -> dict:
    brand = p["name"].split()[0]
    line.update(status="ask", question=lang.say("s_size", code, name=brand), question_en=lang.say("s_size", "en", name=brand),
                options=[{"id": q["id"], "name": q["name"], "score": 1.0} for q in fam])
    return line
