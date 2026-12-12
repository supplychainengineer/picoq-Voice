"""Turn what was said at the counter into an action: a sale, stock coming in, a question, or a deal.

Works with no AI key: spoken numbers in three languages, fuzzy matching against every product's names (including
names the shop has taught it), and a total / payment check. Each item gets a confidence:
  >= 0.80  matched (shown, e.g. "colget -> Colgate Charcoal 240g")
  0.50-0.80  unclear (top 3 offered as buttons)
  <  0.50  unknown (offer to add it as a new product)
"""
import re
import unicodedata
from difflib import SequenceMatcher

from . import lang

SURE, MAYBE = 0.80, 0.50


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


def _score(words: str, alias: str) -> float:
    if words == alias:
        return 1.0
    ratio = SequenceMatcher(None, words, alias).ratio()
    w, a = words.split(), alias.split()
    if a and all(x in w for x in a):                          # every word of the alias was said
        ratio = max(ratio, 0.85 + 0.15 * len(a) / max(len(w), 1))
    elif len(a) == 1:
        # one misheard word ("colget" for "colgate"): only words of 4+ letters that start the same way,
        # so short everyday words ("hai" vs "chai") don't turn into products
        close = [SequenceMatcher(None, x, a[0]).ratio() for x in w if len(x) >= 4 and x[0] == a[0][0]]
        if close and max(close) >= 0.8:
            ratio = max(ratio, max(close) * 0.95)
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
        return {"status": "unknown", "heard": words, "options": options}
    if top[0][1] >= SURE and (len(top) == 1 or top[0][1] - top[1][1] >= 0.05 - 1e-9):
        return {"status": "matched", "heard": words, "product": options[0], "options": options}
    return {"status": "unclear", "heard": words, "options": [o for o in options if o["score"] >= MAYBE]}


def _tokens(text: str) -> list[str]:
    return [t for t in _norm(text).split() if t]


def _has(text: str, words: set[str]) -> bool:
    t = " " + _norm(text).replace(" , ", " ") + " "
    return any(f" {w} " in t or f" {w}s " in t or f" {w}es " in t for w in words)


def intent(text: str) -> str:
    t = _norm(text)
    if not t:
        return "empty"
    toks = set(t.split())
    if toks and toks <= lang.YES:
        return "yes"
    if toks and toks <= lang.NO:
        return "no"
    if _has(t, lang.UNDO) and len(toks) <= 5:
        return "undo"
    if len(toks) <= 4 and toks <= lang.PRAISE and toks - {"very", "so", "that", "thats", "that's", "its", "it's", "is"}:
        return "chat_thanks"                           # "super!", "that's great": said on its own
    if len(toks) <= 8:
        for kind, words in lang.CHAT.items():          # small talk, with no numbers outside the phrase itself
            said = [w for w in words if _has(t, {w})]
            if said:
                rest = (" " + t + " ")
                for w in sorted(said, key=len, reverse=True):
                    rest = rest.replace(" " + w + " ", " ")
                if not any(lang.number(x) is not None for x in rest.split()):
                    return kind
    if _has(t, lang.CLEAR):                             # "make a deal for the stuck items": a deal, not the stuck list
        return "clear"
    for kind in ("profit", "stuck", "reorder", "yesterday", "week", "today"):
        if _has(t, lang.ASK[kind]) and not any(lang.number(x) for x in toks):
            return "ask_" + kind
    if _has(t, lang.ITEM_Q):                            # "how many Lux left?", "price of Colgate": a question, not a sale
        return "ask_item"
    if _has(t, lang.STOCK_IN):
        return "stock_in"
    return "sale"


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
            run, digits, money = [], False, False
            while i < len(toks) and (lang.number(toks[i]) is not None or toks[i] == "₹"):
                is_digit = bool(re.fullmatch(r"\d+(\.\d+)?", toks[i]))
                if run and (is_digit or digits):        # "20 82" is two numbers; only spoken words combine
                    break
                if toks[i] != "₹":
                    run.append(lang.number(toks[i]))
                    digits = is_digit
                else:
                    money = True
                i += 1
            value = lang.combine(run) if run else None
            unit = lang.UNITS.get(toks[i]) if i < len(toks) else None
            if unit or (i < len(toks) and toks[i] in lang.RUPEE):
                money = money or not unit
                i += 1
            nxt = next((x for x in toks[i:] if x not in skip), None)
            starts_item = (nxt is not None and lang.number(nxt) is None and nxt not in lang.PAYMENT and nxt not in lang.TOTAL
                           and not after_total)
            if value is None:
                continue
            if unit:
                amount = (value * unit[1], unit[0])
                if cur is not None and cur["words"] and not cur["after"] and "size" not in cur:
                    cur["size"] = amount               # "Colgate 100 gram", "toor dal 2 kg": after the name
                    continue
                if starts_item:                         # "2 kg toor dal", "half kg sugar": how much, by weight
                    cur = {"qty": value, "words": [], "after": [], "said_qty": True, "measure": amount}
                    out.append(cur)
                    continue
            if money and starts_item:                   # "nooru rupees sakkare": ₹100 worth
                cur = {"qty": 1, "words": [], "after": [], "said_qty": False, "amount": value}
                out.append(cur)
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
        item = {"qty": qty, "words": " ".join(g["words"]), "after": after, "said_qty": g["said_qty"] or qty != g["qty"]}
        for k in ("size", "measure", "amount"):
            if k in g:
                item[k] = g[k]
        items.append(item)
    return items, extra


_SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b", re.I)


def pack_size(name: str) -> tuple[float, str, float] | None:
    """'Toor Dal 1kg' -> (1000, 'g', 1): grams or millilitres, and the number as written."""
    m = _SIZE.search(name)
    if not m:
        return None
    fam, mult = lang.UNITS[m.group(2).casefold()]
    return float(m.group(1)) * mult, fam, float(m.group(1))


def _pick(it: dict, aliases: list[tuple[int, str]], by_id: dict[int, dict]) -> dict:
    """The product for an item, preferring one of the size that was said ("Colgate 100 gram" = Colgate 100g)."""
    want = it.get("size") or it.get("measure")
    if want:
        same = {pid for pid, p in by_id.items() if (pack_size(p["name"]) or (0, ""))[:2] == want}
        if same:
            m = match(it["words"], [a for a in aliases if a[0] in same], by_id)
            if m["status"] == "matched":
                return m
            said = set(it["words"].split())   # "Colgate" + 100 g: the one 100 g product whose name has every word said
            hits = {pid for pid, a in aliases if pid in same and said <= set(_norm(a).split())}
            if len(hits) == 1:
                pid = hits.pop()
                option = {"id": pid, "name": by_id[pid]["name"], "score": 0.9}
                return {"status": "matched", "heard": it["words"], "product": option, "options": [option]}
    return match(it["words"], aliases, by_id)


def _quantity(it: dict, p: dict) -> tuple[float, float | None]:
    """How many of the product, from a weight ("2 kg" of a 1 kg pack = 2), a size, or a rupee amount; and the amount
    in rupees when one was said."""
    qty, ps = it["qty"], pack_size(p["name"])
    same = lambda a: ps and a and a[1] == ps[1]
    if same(it.get("measure")):
        qty = round(it["measure"][0] / ps[0], 3)
    elif same(it.get("size")) and it["size"][0] != ps[0] and not it["said_qty"]:
        qty = round(it["size"][0] / ps[0], 3)
    if ps and ps[2] > 24:                               # "Red Label 250": the pack size, not a price or a total
        it["after"] = [a for a in it["after"] if a != ps[2]]
    amount = it.get("amount")
    if amount and p["price"]:
        q = amount / p["price"]
        loose = ps and ps[0] >= 1000                    # sugar, atta, dal, oil: sold by the rupee
        qty = round(q) if abs(q - round(q)) < 0.05 and round(q) >= 1 else (round(q, 3) if loose else max(1, int(q)))
    return qty, amount


def understand(text: str, products: list[dict], aliases: list[tuple[int, str]], lang_code: str = "") -> dict:
    """The draft card for what was said. Nothing is saved here."""
    code = lang_code if lang_code in ("kn", "te", "hi", "en") else lang.detect_lang(text)
    kind = intent(text)
    out = {"intent": kind, "lang": code, "heard": text.strip()}
    if kind.startswith("chat_"):
        out["reply"] = lang.say(kind, code)
        return out
    by_id = {p["id"]: p for p in products}
    if kind == "ask_item":
        asked = " " + _norm(text) + " "
        for w in sorted(lang.ITEM_Q, key=len, reverse=True):   # the question words go; the product is what's left
            asked = re.sub(rf" {re.escape(w)}(?= )", " ", asked)
        items, _ = groups(asked, "sale")
        for it in items:
            m = _pick(it, aliases, by_id)
            if m["status"] == "matched":
                p = by_id[m["product"]["id"]]
                out.update(product_id=p["id"], name=p["name"], qty=_quantity(it, p)[0] if it["said_qty"] or it.get("amount") else None)
                return out
        heard = items[0]["words"] if items else ""
        out.update(intent="unclear", reply=lang.say("which", code, heard=heard) if heard else lang.say("which_item", code))
        return out
    if kind not in ("sale", "stock_in"):
        return out
    items, extra = groups(text, kind)
    if not items:
        out.update(intent="unclear", reply=lang.say("again", code))
        return out
    lines = []
    for it in items:
        m = _pick(it, aliases, by_id)
        line = {"qty": it["qty"], "heard": it["words"], "status": m["status"], "options": m["options"]}
        if m["status"] == "matched":
            p = by_id[m["product"]["id"]]
            line["qty"], amount = _quantity(it, p)
            if amount and kind == "sale" and extra["said_total"] is None and len(items) == 1:
                extra["said_total"] = amount            # "₹100 of Maggi" checks against 7 x ₹14 = ₹98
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
        return out
    calc = round(sum(l["qty"] * l["unit_price"] for l in lines), 2)
    out["total"] = calc
    said = extra["said_total"]
    if said is not None and abs(said - calc) > 5:
        out["mismatch"] = {"calc": calc, "said": said}
        out["reply"] = lang.say("mismatch", code, calc=lang.rupees(calc), said=lang.rupees(said))
    else:
        out["reply"] = lang.say("sale", code, total=lang.rupees(calc))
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
