"""Shops near me in Gowribidanur: the town's shops on Picoq, nearest first, by type ("milk", "petrol", "vegetables").

The list is the shops Picoq's collectors have pinned on the map in Gowribidanur (public details only: name, type, map
point). This app's own shop is on it too, so its deals can be found. Without the phone's location, distances are from
Gandhi Circle, the town centre; a phone more than 30 km away is also measured from there.
"""
import math
import re
import os
import unicodedata

from . import lang

# name, type, lat, lng
SHOPS = [
    ("Reddy's Supermart", "supermarket", 13.610887, 77.514391),
    ("Vishal Mega Mart", "supermarket", 13.620440, 77.519327),
    ("Daily Zone Supermarket", "supermarket", 13.606688, 77.526928),
    ("Jai Jawan Jai Kisan", "grocery", 13.619842, 77.520990),
    ("Kumar Provision Stores", "grocery", 13.613624, 77.517539),
    ("Arun Stores", "grocery", 13.617282, 77.516623),
    ("Nandini Milk Parlour, Nagappa Block", "milk", 13.620632, 77.519070),
    ("Nandini Parlour, Abhilash Theatre", "milk", 13.607969, 77.516386),
    ("Nandini Parlour, Gandhi Circle", "milk", 13.609530, 77.518492),
    ("Nandini Parlour, KSRTC Bus Stand", "milk", 13.609215, 77.519217),
    ("Nandini Milk Parlour, Madhugiri Road", "milk", 13.610472, 77.515667),
    ("Amul Parlour", "milk", 13.611381, 77.514840),
    ("Tirumala Milk Parlour", "milk", 13.613912, 77.516995),
    ("Vegetables, BH Road", "vegetables", 13.614446, 77.517852),
    ("Vegetable Market", "vegetables", 13.609688, 77.518803),
    ("Vegetable Shop, Bengaluru Road", "vegetables", 13.603307, 77.512330),
    ("Vegetables, Nagappa Block", "vegetables", 13.620570, 77.518782),
    ("Fruit Market", "fruits", 13.609594, 77.518626),
    ("Flower Market", "flowers", 13.609459, 77.518398),
    ("Shwetha Bakery", "bakery", 13.611473, 77.517532),
    ("Sagar Cake Palace", "bakery", 13.616738, 77.517948),
    ("Reliance Petrol Bunk", "petrol", 13.604411, 77.512139),
    ("Indian Oil Petrol Bunk", "petrol", 13.605700, 77.511718),
    ("Bharat Petroleum", "petrol", 13.604545, 77.512185),
    ("Hindustan Petroleum", "petrol", 13.614773, 77.517889),
    ("Shell Petrol Bunk", "petrol", 13.628366, 77.517550),
    ("MRPL Petrol Bunk, Tondebhavi", "petrol", 13.494780, 77.514362),
]
CENTRE = (13.609530, 77.518492)          # Gandhi Circle
FAR_KM = 30


def own_shop() -> tuple:
    """This app's shop, on the same map (set PICOQ_SHOP_NAME / PICOQ_SHOP_LAT / PICOQ_SHOP_LNG for a real one)."""
    try:
        lat, lng = float(os.environ.get("PICOQ_SHOP_LAT", "")), float(os.environ.get("PICOQ_SHOP_LNG", ""))
    except ValueError:
        lat, lng = 13.612300, 77.518100   # the sample shop: on BH Road, near the centre
    return (os.environ.get("PICOQ_SHOP_NAME", "Sample Kirana"), "grocery", lat, lng)


def _w(*groups: str) -> set[str]:
    return {w.casefold() for g in groups for w in g.split("|")}


# what the customer says -> the type of shop; product words point to the shop that sells them
KIND_WORDS = {
    "milk": _w("milk|curd|ghee|paneer|butter|dairy|parlour|nandini|amul|haalu|halu|ಹಾಲು|ಹಾಲಿನ|ಮೊಸರು|mosaru|paalu|పాలు|perugu|పెరుగు|"
               "doodh|दूध|dahi|दही"),
    "petrol": _w("petrol|diesel|fuel|bunk|pump|ಪೆಟ್ರೋಲ್|ಡೀಸೆಲ್|పెట్రోల్|డీజిల్|पेट्रोल|डीजल"),
    "vegetables": _w("vegetable|vegetables|veg|tomato|tomatoes|onion|onions|potato|potatoes|beans|carrot|tarkari|ತರಕಾರಿ|"
                     "ಟೊಮೆಟೊ|ಈರುಳ್ಳಿ|kuragayalu|కూరగాయలు|టమాట|ఉల్లిపాయ|sabzi|sabji|सब्ज़ी|सब्जी|टमाटर|प्याज"),
    "fruits": _w("fruit|fruits|banana|bananas|apple|apples|mango|mangoes|orange|hannu|ಹಣ್ಣು|ಹಣ್ಣಿನ|ಬಾಳೆಹಣ್ಣು|pandlu|పండ్లు|"
                 "phal|फल|केला|सेब"),
    "flowers": _w("flower|flowers|hoovu|hoo|ಹೂವು|ಹೂ|ಹೂವಿನ|poolu|పూలు|phool|फूल"),
    "bakery": _w("bakery|cake|cakes|bread|puff|puffs|ಬೇಕರಿ|ಕೇಕ್|బేకరీ|కేక్|बेकरी|केक"),
    "grocery": _w("grocery|groceries|kirana|provision|provisions|supermarket|mart|store|rice|dal|atta|oil|sugar|soap|shampoo|"
                  "toothpaste|colgate|biscuit|biscuits|maggi|dinasi|ದಿನಸಿ|ಅಕ್ಕಿ|ಎಣ್ಣೆ|ಸಕ್ಕರೆ|ಸೋಪ್|ಕಿರಾಣಿ|kirana|కిరాణా|"
                  "బియ్యం|నూనె|సబ్బు|किराना|चावल|तेल|चीनी|साबुन"),
}
NEAR = _w("near|nearby|near me|nearest|closest|close by|around me|around here|shops near|hattira|hatra|ಹತ್ತಿರ|ಹತ್ರ|ಹತ್ತಿರದ|"
          "daggara|dhaggara|దగ్గర|దగ్గరలో|దగ్గరి|paas|पास|nazdeek|nazdik|नज़दीक|नजदीक|"
          "where can i buy|where can i get|where do i get|where to buy|where to get|elli sigutte|elli siguthe|ಎಲ್ಲಿ ಸಿಗುತ್ತೆ|"
          "ಎಲ್ಲಿ ಸಿಗುತ್ತದೆ|ekkada dorukutundi|ఎక్కడ దొరుకుతుంది|ఎక్కడ దొరుకుతాయి|kahan milega|kahan milta|कहाँ मिलेगा|"
          "कहां मिलेगा|कहाँ मिलता|कहां मिलता")
LABEL = {
    "milk": {"en": "milk parlour", "kn": "ಹಾಲಿನ ಅಂಗಡಿ", "te": "పాల దుకాణం", "hi": "दूध की दुकान"},
    "petrol": {"en": "petrol bunk", "kn": "ಪೆಟ್ರೋಲ್ ಬಂಕ್", "te": "పెట్రోల్ బంక్", "hi": "पेट्रोल पंप"},
    "vegetables": {"en": "vegetable shop", "kn": "ತರಕಾರಿ ಅಂಗಡಿ", "te": "కూరగాయల దుకాణం", "hi": "सब्ज़ी की दुकान"},
    "fruits": {"en": "fruit shop", "kn": "ಹಣ್ಣಿನ ಅಂಗಡಿ", "te": "పండ్ల దుకాణం", "hi": "फल की दुकान"},
    "flowers": {"en": "flower market", "kn": "ಹೂವಿನ ಮಾರುಕಟ್ಟೆ", "te": "పూల మార్కెట్", "hi": "फूल बाज़ार"},
    "bakery": {"en": "bakery", "kn": "ಬೇಕರಿ", "te": "బేకరీ", "hi": "बेकरी"},
    "grocery": {"en": "grocery shop", "kn": "ದಿನಸಿ ಅಂಗಡಿ", "te": "కిరాణా దుకాణం", "hi": "किराना दुकान"},
    "supermarket": {"en": "supermarket", "kn": "ಸೂಪರ್ ಮಾರ್ಕೆಟ್", "te": "సూపర్ మార్కెట్", "hi": "सुपरमार्केट"},
}
TYPES = sorted(KIND_WORDS)   # the types a question can ask for ("grocery" includes supermarkets)


def _has(text: str, words: set[str]) -> bool:
    # punctuation and symbols become spaces; letters and the vowel signs of Kannada / Telugu / Hindi stay
    t = "".join(" " if unicodedata.category(c).startswith(("P", "S")) else c for c in text.casefold())
    t = " " + " ".join(t.split()) + " "
    return any(f" {w} " in t for w in words)


def asks_near(text: str) -> bool:
    return _has(text, NEAR)


GENERIC = {"shop", "shops", "store", "stores", "me", "where", "can", "i", "we", "buy", "get", "find", "a", "an", "the", "is",
           "there", "any", "some", "here", "please", "do", "to", "from", "for", "in", "of", "and", "near", "nearby", "nearest",
           "closest", "close", "by", "around", "best", "good", "open", "now", "show", "list", "all", "which", "what", "one"}


def other_kind(text: str) -> str:
    """English words naming a kind of shop we don't list ('medical', 'mobile phone'), or ''. Other scripts: ''."""
    t = " " + re.sub(r"[^a-z ]", " ", text.lower()) + " "
    for phrase in sorted((w for w in NEAR if w.isascii()), key=len, reverse=True):
        t = t.replace(" " + phrase + " ", " ")
    words = [w for w in t.split() if w not in GENERIC]
    return " ".join(words)[:30] if words and len(words) <= 3 else ""


def kind_of(text: str) -> str | None:
    return next((k for k, words in KIND_WORDS.items() if _has(text, words)), None)


def km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def distance(d: float) -> str:
    return f"{max(50, round(d * 1000 / 10) * 10):.0f} m" if d < 1 else f"{d:.1f} km"   # under 50 m reads as 50 m


def where_from(lat: float | None, lng: float | None) -> tuple[float, float, bool]:
    """(lat, lng, from_centre): the phone's point, or Gandhi Circle when there's none or it's far from the town."""
    if lat is None or lng is None or not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return (*CENTRE, True)
    if km(lat, lng, *CENTRE) > FAR_KM:
        return (*CENTRE, True)
    return lat, lng, False


def near(lat: float | None = None, lng: float | None = None, kind: str | None = None, limit: int = 5) -> dict:
    """The nearest shops (of one type when asked), with distances and map links."""
    at_lat, at_lng, from_centre = where_from(lat, lng)
    want = {"grocery", "supermarket"} if kind == "grocery" else ({kind} if kind else None)
    rows = []
    for name, typ, s_lat, s_lng in [own_shop(), *SHOPS]:
        if want and typ not in want:
            continue
        d = km(at_lat, at_lng, s_lat, s_lng)
        rows.append({"name": name, "type": typ, "km": round(d, 2), "dist": distance(d),
                     "map": f"https://maps.google.com/?q={s_lat:.6f},{s_lng:.6f}"})
    rows.sort(key=lambda r: r["km"])
    return {"shops": rows[:max(1, min(limit, 30))], "from_centre": from_centre,
            "from": "Gandhi Circle, Gowribidanur" if from_centre else "your location"}


def answer(code: str, kind: str | None, lat: float | None, lng: float | None, other: str = "") -> dict:
    """The spoken answer and the table for 'shops near me' / 'where can I get milk near me'."""
    found = near(lat, lng, kind, limit=5)
    shops = found["shops"]
    if kind:
        first = shops[0]
        reply = lang.say("near", code, kind=LABEL[kind].get(code, LABEL[kind]["en"]), name=first["name"], dist=first["dist"])
        if len(shops) > 1:
            reply += lang.say("near_also", code, name=shops[1]["name"], dist=shops[1]["dist"])
    else:
        reply = (lang.say("near_unknown", code, what=other) if other else "") + \
            lang.say("near_any", code, list=", ".join(f"{s['name']} ({s['dist']})" for s in shops[:3]))
    if found["from_centre"]:
        reply += lang.say("near_centre", code)
    table = [{"name": s["name"], "kind": LABEL[s["type"]].get(code, LABEL[s["type"]]["en"]), "dist": s["dist"], "map": s["map"]}
             for s in shops]
    columns = ["name", "dist", "map"] if kind else ["name", "kind", "dist", "map"]   # one type asked: no type column
    return {"reply": reply, "table": table, "columns": columns, "from_centre": found["from_centre"]}
