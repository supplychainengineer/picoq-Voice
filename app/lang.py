"""Kannada, Telugu and Hindi for a shop counter: spoken numbers, command words, and Picoq's replies.

Speech-to-text returns either the native script ("ಎರಡು ಕೋಲ್ಗೇಟ್") or Latin letters ("eradu Colgate"), often mixed with
English product names, so every word list has both. Numbers can be digits, words, or both ("nooru tombattu" = 190).
"""
import re

# --- numbers -----------------------------------------------------------------------------------------------------
NUMBER_WORDS = {
    # Kannada (Latin)
    "ondu": 1, "ond": 1, "eradu": 2, "yeradu": 2, "mooru": 3, "muru": 3, "naalku": 4, "nalku": 4, "aidu": 5, "aaru": 6,
    "elu": 7, "yelu": 7, "entu": 8, "ombattu": 9, "hattu": 10, "ippattu": 20, "moovattu": 30, "nalavattu": 40,
    "aivattu": 50, "aravattu": 60, "eppattu": 70, "embattu": 80, "tombattu": 90, "nooru": 100, "nuru": 100,
    # Kannada (script)
    "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9,
    "ಹತ್ತು": 10, "ಇಪ್ಪತ್ತು": 20, "ಮೂವತ್ತು": 30, "ನಲವತ್ತು": 40, "ಐವತ್ತು": 50, "ಅರವತ್ತು": 60, "ಎಪ್ಪತ್ತು": 70,
    "ಎಂಬತ್ತು": 80, "ತೊಂಬತ್ತು": 90, "ನೂರು": 100, "ನೂರ": 100,
    # Telugu (Latin)
    "oka": 1, "okati": 1, "rendu": 2, "moodu": 3, "mudu": 3, "naalugu": 4, "nalugu": 4, "ayidu": 5, "edu": 7,
    "enimidi": 8, "tommidi": 9, "padi": 10, "iravai": 20, "muppai": 30, "nalabhai": 40, "yabhai": 50, "aravai": 60,
    "debbai": 70, "enabhai": 80, "tombhai": 90, "vanda": 100, "vandala": 100,
    # Telugu (script)
    "ఒకటి": 1, "ఒక": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8,
    "తొమ్మిది": 9, "పది": 10, "ఇరవై": 20, "ముప్పై": 30, "నలభై": 40, "యాభై": 50, "అరవై": 60, "డెబ్బై": 70,
    "ఎనభై": 80, "తొంభై": 90, "వంద": 100, "నూరు": 100,
    # Hindi (Latin)
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10, "bees": 20, "tees": 30, "chalis": 40, "pachas": 50, "saath": 60,
    "sattar": 70, "assi": 80, "nabbe": 90, "sau": 100, "dedh": 1.5, "dhai": 2.5,
    # Hindi (script)
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "बीस": 20, "तीस": 30, "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90, "सौ": 100,
    "डेढ़": 1.5, "ढाई": 2.5,
    # English
    # hundreds and thousands
    "innooru": 200, "munnooru": 300, "naanooru": 400, "nanuru": 400, "ainooru": 500, "aaru nooru": 600, "saavira": 1000,
    "ಇನ್ನೂರು": 200, "ಇನ್ನೂರ": 200, "ಮುನ್ನೂರು": 300, "ಮುನ್ನೂರ": 300, "ನಾನೂರು": 400, "ನಾನೂರ": 400, "ಐನೂರು": 500,
    "ಐನೂರ": 500, "ಆರುನೂರು": 600, "ಏಳುನೂರು": 700, "ಎಂಟುನೂರು": 800, "ಒಂಬೈನೂರು": 900, "ಸಾವಿರ": 1000,
    "రెండువందలు": 200, "మూడువందలు": 300, "నాలుగువందలు": 400, "ఐదువందలు": 500, "వందలు": 100, "వేయి": 1000, "వెయ్యి": 1000,
    "రెండు వందల": 200, "hazaar": 1000, "hazar": 1000, "हज़ार": 1000, "हजार": 1000, "thousand": 1000,
    # Kannada tens + ones said as one word (25, 75 ...): ippattaidu, eppattaidu
    "ಇಪ್ಪತ್ತೈದು": 25, "ಮೂವತ್ತೈದು": 35, "ನಲವತ್ತೈದು": 45, "ಐವತ್ತೈದು": 55, "ಅರವತ್ತೈದು": 65, "ಎಪ್ಪತ್ತೈದು": 75,
    "ಎಂಬತ್ತೈದು": 85, "ತೊಂಬತ್ತೈದು": 95, "ippattaidu": 25, "aivattaidu": 55, "eppattaidu": 75,
    "ఇరవై ఐదు": 25, "డెబ్బై ఐదు": 75, "पच्चीस": 25, "पचहत्तर": 75, "pachees": 25, "pachattar": 75,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100, "a": None,
}
# half and quarter: "half kg sugar", "ardha kg sakkare", "aadha kilo cheeni"
NUMBER_WORDS.update({"half": 0.5, "ardha": 0.5, "ಅರ್ಧ": 0.5, "ara": 0.5, "అర": 0.5, "aadha": 0.5, "adha": 0.5, "आधा": 0.5,
                     "quarter": 0.25, "paav": 0.25, "pav": 0.25, "पाव": 0.25, "kaal": 0.25, "ಕಾಲು": 0.25})
NUMBER_WORDS = {k: v for k, v in NUMBER_WORDS.items() if v is not None}

# pack sizes and weights: grams or millilitres per unit word ("2 kg toor dal", "Colgate 100 gram", "1 litre oil")
UNITS = {**{w: ("g", 1) for w in ("g", "gm", "gms", "gram", "grams", "gramu", "ग्राम", "ಗ್ರಾಂ", "గ్రాము")},
         **{w: ("g", 1000) for w in ("kg", "kgs", "kilo", "kilos", "kilogram", "ಕೆಜಿ", "ಕಿಲೋ", "కేజీ", "కిలో", "किलो")},
         **{w: ("ml", 1) for w in ("ml", "mls", "मिली", "ಎಂಎಲ್")},
         **{w: ("ml", 1000) for w in ("l", "ltr", "ltrs", "litre", "litres", "liter", "liters", "ಲೀಟರ್", "లీటర్", "लीटर")}}
RUPEE = {"rupees", "rupee", "rs", "rupaya", "rupayi", "ರೂಪಾಯಿ", "rupayalu", "రూపాయలు", "రూపాయి", "rupaye", "रुपये", "रुपए", "₹"}


def number(token: str) -> float | None:
    """'12' / '82.5' / 'eradu' / 'ಎರಡು' -> a number; anything else -> None."""
    t = token.strip("₹,.").casefold()
    if re.fullmatch(r"\d+(\.\d+)?", t):
        return float(t)
    return NUMBER_WORDS.get(t)


def combine(values: list[float]) -> float:
    """Spoken numbers in a row: 'nooru tombattu' -> 190, 'eradu nooru' -> 200, 'dedh sau' -> 150."""
    total, current = 0.0, 0.0
    for v in values:
        if v == 1000:
            total, current = (total + (current or 1)) * 1000, 0.0
        elif v == 100:
            current = (current or 1) * 100
            total, current = total + current, 0.0
        else:
            current += v
    return total + current


# --- command words ---------------------------------------------------------------------------------------------------
def _words(*groups: str) -> set[str]:
    return {w.casefold() for g in groups for w in g.split("|")}


STOCK_IN = _words("received|receive|got|arrived|stock|maal|delivery|came|add|added|restock|restocked",
                  "bandide|bantu|bandu|banthu|ಬಂದಿದೆ|ಬಂತು|ಬಂದವು",
                  "vachayi|vacchayi|vachindi|వచ్చాయి|వచ్చింది",
                  "aaye|aaya|aayi|aya|आए|आया|आई")
PAYMENT = {"ಯುಪಿಐ": "UPI", "యూపీఐ": "UPI", "यूपीआई": "UPI", "upi": "UPI", "gpay": "UPI", "phonepe": "UPI", "paytm": "UPI", "online": "UPI", "scan": "UPI",
           "cash": "cash", "nagadu": "cash", "ನಗದು": "cash", "nagadhu": "cash", "నగదు": "cash", "nakad": "cash",
           "नकद": "cash", "कैश": "cash", "ಕ್ಯಾಶ್": "cash", "క్యాష్": "cash"}
TOTAL = _words("total|ottu|ಒಟ್ಟು|motham|mottam|మొత్తం|kul|कुल|टोटल|ಟೋಟಲ್|టోటల్")
AT = _words("at|@|each|rate|ge|ಗೆ|ki|ka|के|की|ku|కు|wala|wale|वाला|वाले|per")
YES = _words("yes|yeah|ok|okay|save|correct|right|haudu|howdu|ಹೌದು|sari|ಸರಿ|avunu|అవును|sare|సరే|haan|han|हाँ|हां|ठीक")
NO = _words("no|nope|illa|ಇಲ್ಲ|ledu|లేదు|vaddu|వద్దు|nahi|nahin|नहीं|बेकार|wait|stop|ruko|ruk|रुको|nillu|ನಿಲ್ಲು|beda|ಬೇಡ|aapu|ఆపు|chodo|छोड़ो")
UNDO = _words("undo|cancel|hindakke|ಹಿಂದಕ್ಕೆ|rad|venakki|వెనక్కి|wapas|vapas|वापस|रद्द")
FILLER = _words("hi|hello|hey|namaste|namaskara|namaskaram|ನಮಸ್ಕಾರ|నమస్కారం|नमस्ते|thanks|please|","rupees|rupee|rs|rupaya|rupayi|ರೂಪಾಯಿ|rupayalu|రూపాయలు|రూపాయి|rupaye|रुपये|रुपए|and|mattu|ಮತ್ತು|inka|ఇంకా|"
                "aur|और|the|of|for|sold|sale|maaride|ಮಾರಿದೆ|ammanu|అమ్మాను|becha|बेचा|bill|bills|piece|pieces|pcs|"
                "pack|packet|packets|kg|g|gm|grams|ml|l|litre|liter|each|to|is|was|it|please|madam|sir|anna|akka|"
                "bhaiya|ಅಣ್ಣ|అన్న|भैया|kodi|ಕೊಡಿ|ivvandi|ఇవ్వండి|dijiye|दीजिए|beku|ಬೇಕು|kavali|కావాలి|chahiye|चाहिए|",
                # how people around the counter say it: "give me 3 Parle-G", "customer took 5 Lays", "one bag atta"
                "give|me|customer|took|take|takes|taken|bought|buy|buys|purchased|need|needs|want|wants|just|also|"
                "bag|bags|box|boxes|bottle|bottles|tin|tins|carton|cartons|dabba|ಡಬ್ಬ|packet|pouch|kgs|ltr|gram|gms|"
                "litres|liters|kilo|ಕೆಜಿ|కేజీ|किलो")

# questions the owner asks (any one word, or phrase, is enough)
ASK = {
    "profit": _words("profit|money|earned|earn|labha|laabha|ಲಾಭ|labham|laabham|లాభం|munafa|मुनाफा|मुनाफ़ा|fayda|फायदा|kamai|कमाई"),
    "stuck": _words("stuck|dead|not selling|slow|hogilla|ಹೋಗಿಲ್ಲ|maaratavagilla|ಮಾರಾಟವಾಗಿಲ್ಲ|ammaledu|అమ్మలేదు|"
                    "ammudavaledu|అమ్ముడవలేదు|bik nahi|nahi bika|नहीं बिका|नहीं बिके|फँसा|phansa"),
    "reorder": _words("reorder|re-order|order|tarisu|ತರಿಸು|tarisabeku|ತರಿಸಬೇಕು|teppinchu|తెప్పించు|konali|కొనాలి|"
                      "mangana|mangao|मँगाना|मंगाना|मँगाऊँ"),
    "today": _words("today|indu|ivattu|ಇಂದು|ಇವತ್ತು|eeroju|ee roju|ఈరోజు|ఈ రోజు|aaj|आज"),
    "yesterday": _words("yesterday|ninne|ನಿನ್ನೆ|ninna|నిన్న|kal|कल"),
    "week": _words("week|weekly|this week|last 7 days|vaara|ವಾರ|ಈ ವಾರ|vaaram|వారం|ఈ వారం|hafta|hafte|हफ्ता|हफ़्ता|हफ्ते|हफ़्ते"),
}
# "best selling item?" is the profit answer: it names the top earner and the fastest seller
ASK["profit"] |= _words("best selling|best seller|bestseller|top selling|most sold|fast moving|best item|top item|selling most")
# a question about one product: how many are left, its price, is it there ("how many Lux left?", "Maggi eshtu ide?")
ITEM_Q = _words("is there|are there|do you have|have you got|got any|how many|how much|left|remaining|available|availability|in stock|stock of|price|price of|rate of|mrp|"
                "kitna|kitne|kitni|कितना|कितने|कितनी|bacha|bache|बचा|बचे|hai kya|है क्या|eshtu|estu|yeshtu|ಎಷ್ಟು|ulidide|ಉಳಿದಿದೆ|"
                "ideya|ಇದೆಯಾ|entha|enta|ఎంత|enni|ఎన్ని|migilindi|మిగిలింది|unda|ఉందా")
# praise is small talk only when it's said on its own ("super!"), not inside a sentence
PRAISE = _words("super|nice|great|awesome|good|wow|ಸೂಪರ್|సూపర్|बढ़िया|very|so|that|thats|that's|its|it's|is")
# small talk: answered warmly, then back to the shop
CHAT = {
    "chat_how": _words("how are you|how r u|how are u|hegiddira|hegiddiri|ಹೇಗಿದ್ದೀರಾ|ಹೇಗಿದ್ದೀರಿ|ಹೇಗಿದ್ದೀಯಾ|chennagiddira|ಚೆನ್ನಾಗಿದ್ದೀರಾ|"
                       "ela unnaru|ela unnav|ఎలా ఉన్నారు|ఎలా ఉన్నావు|bagunnara|బాగున్నారా|kaise ho|kaise hain|kaisa hai|कैसे हो|कैसे हैं|"
                       "क्या हाल है|kya haal hai"),
    "chat_thanks": _words("thanks|thank you|thank u|thankyou|thx|dhanyavaad|dhanyavada|dhanyavadagalu|ಧನ್ಯವಾದ|ಧನ್ಯವಾದಗಳು|"
                          "dhanyavadalu|ధన్యవాదాలు|ధన్యవాదం|धन्यवाद|shukriya|शुक्रिया|thanks a lot"),
    "chat_bye": _words("bye|goodbye|good bye|see you|tata|good night|hogi barthini|barthini|ಬರ್ತೀನಿ|ಹೋಗಿ ಬರ್ತೀನಿ|ಶುಭ ರಾತ್ರಿ|"
                       "vellosta|వెళ్ళొస్తా|వెళ్తాను|శుభరాత్రి|phir milenge|फिर मिलेंगे|alvida|अलविदा|शुभ रात्रि"),
    "chat_help": _words("help|what can you do|what do you do|who are you|sahaya|ಸಹಾಯ|ನೀವು ಯಾರು|ಏನು ಮಾಡ್ತೀರಾ|sahayam|సహాయం|"
                        "మీరు ఎవరు|madad|मदद|आप कौन हो|आप क्या करते हो|tum kaun ho"),
    "chat_greet": _words("hi|hii|hello|hey|namaste|namaskara|namaskar|namaskaram|ನಮಸ್ಕಾರ|ನಮಸ್ತೆ|నమస్కారం|నమస్తే|నమస్కారాలు|"
                         "नमस्ते|नमस्कार|good morning|good evening|good afternoon|shubhodaya|suprabhata|ಶುಭೋದಯ|ಸುಪ್ರಭಾತ|"
                         "శుభోదయం|సుప్రభాతం|सुप्रभात|ram ram|राम राम|salaam|सलाम"),
}

CLEAR = _words("clear|discount|offer|deal|sell off|khali|ಖಾಲಿ|kaali|ಡಿಸ್ಕೌಂಟ್|tagginchu|తగ్గించు|డిస్కౌంట్|"
               "nikalo|निकालो|छूट|discount do")

CATEGORY_WORDS = {
    "shampoo": "shampoo|shampu|ಶಾಂಪೂ|షాంపూ|शैम्पू|शेम्पू",
    "soap": "soap|sabun|saabun|ಸೋಪ್|సబ్బు|సోప్|साबुन",
    "toothpaste": "toothpaste|paste|ಪೇಸ್ಟ್|పేస్ట్|पेस्ट|मंजन",
    "cosmetics": "cream|powder|sunscreen|facewash|face wash|ಪೌಡರ್|పౌడర్|पाउडर|क्रीम|ಕ್ರೀಮ್|క్రీమ్",
    "hair colour": "hair colour|hair color|dye|colour|ಡೈ|డై|मेहंदी",
}


def detect_lang(text: str) -> str:
    """kn / te / hi from the script (or from Latin words), else en."""
    if re.search(r"[ಀ-೿]", text):
        return "kn"
    if re.search(r"[ఀ-౿]", text):
        return "te"
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    words = set(re.findall(r"[a-z]+", text.casefold()))
    score = {
        "kn": len(words & {"namaskara", "hegiddira", "chennagiddira", "dhanyavadagalu", "barthini", "ondu", "eradu", "mooru", "bandide", "haudu", "illa", "ottu", "nooru", "hattu", "ippattu", "indu", "ivattu", "beku", "ninne", "vyapara", "eshtu", "estu", "ide", "ideya", "ardha", "sakkare"}),
        "te": len(words & {"namaskaram", "unnaru", "bagunnara", "dhanyavadalu", "vellosta", "oka", "okati", "rendu", "moodu", "vachayi", "avunu", "ledu", "motham", "vanda", "padi", "iravai", "eeroju", "kavali", "ninna", "entha", "enni", "undi", "unda", "ara"}),
        "hi": len(words & {"kya", "hai", "raha", "kaise", "shukriya", "milenge", "dhanyavaad", "ek", "do", "teen", "aaye", "haan", "nahi", "kul", "sau", "das", "bees", "aaj", "wala", "chahiye", "kitna", "kitne", "kitni", "bacha", "bache", "kal", "hafta", "aadha"}),
    }
    english = len(words & {"what", "can", "you", "how", "are", "thank", "thanks", "the", "is", "made", "most", "money", "should",
                           "received", "each", "at", "bye", "hello", "help", "me", "my", "today", "much", "did", "sell", "stuck"})
    best = max(score, key=score.get)
    return best if score[best] > english else "en"


# --- what Picoq says back --------------------------------------------------------------------------------------------
SAY = {
    "stock_in": {"en": "{qty} {name} at ₹{cost} each. Save?", "kn": "{qty} {name}, ₹{cost} ದರದಲ್ಲಿ. ಸೇವ್ ಮಾಡಲೇ?",
                 "te": "{qty} {name}, ₹{cost} చొప్పున. సేవ్ చేయనా?", "hi": "{qty} {name}, ₹{cost} वाले. सेव करूँ?"},
    "stock_in_nocost": {"en": "{qty} {name} in. Save?", "kn": "{qty} {name} ಬಂದಿದೆ. ಸೇವ್ ಮಾಡಲೇ?",
                        "te": "{qty} {name} వచ్చాయి. సేవ్ చేయనా?", "hi": "{qty} {name} आए. सेव करूँ?"},
    "sale": {"en": "Total ₹{total}. Save?", "kn": "ಒಟ್ಟು ₹{total}. ಸೇವ್ ಮಾಡಲೇ?", "te": "మొత్తం ₹{total}. సేవ్ చేయనా?",
             "hi": "कुल ₹{total}. सेव करूँ?"},
    "mismatch": {"en": "I make it ₹{calc}, you said ₹{said}. Which is right?",
                 "kn": "ನನ್ನ ಲೆಕ್ಕ ₹{calc}, ನೀವು ₹{said} ಅಂದಿರಿ. ಯಾವುದು ಸರಿ?",
                 "te": "నా లెక్క ₹{calc}, మీరు ₹{said} అన్నారు. ఏది సరైనది?",
                 "hi": "मेरे हिसाब से ₹{calc}, आपने ₹{said} कहा. कौन सा सही है?"},
    "saved": {"en": "Saved.", "kn": "ಸೇವ್ ಆಯಿತು.", "te": "సేవ్ అయింది.", "hi": "सेव हो गया."},
    "again": {"en": "Didn't catch that. Say it again?", "kn": "ಸರಿಯಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ. ಮತ್ತೆ ಹೇಳಿ?",
              "te": "సరిగ్గా వినబడలేదు. మళ్ళీ చెప్పండి?", "hi": "ठीक से सुनाई नहीं दिया. फिर से बोलिए?"},
    "which_item": {"en": "Which item?", "kn": "ಯಾವ ಐಟಂ?", "te": "ఏ ఐటమ్?", "hi": "कौन सा आइटम?"},
    "which": {"en": "Which {heard}?", "kn": "ಯಾವ {heard}?", "te": "ఏ {heard}?", "hi": "कौन सा {heard}?"},
    "new": {"en": "I don't know \"{heard}\". Add it as a new product?", "kn": "\"{heard}\" ಗೊತ್ತಿಲ್ಲ. ಹೊಸ ಐಟಂ ಸೇರಿಸಲೇ?",
            "te": "\"{heard}\" తెలియదు. కొత్త ఐటమ్ జోడించనా?", "hi": "\"{heard}\" नहीं पता. नया आइटम जोड़ूँ?"},
    "undone": {"en": "Cancelled the last entry.", "kn": "ಕೊನೆಯ ಎಂಟ್ರಿ ರದ್ದು ಮಾಡಿದೆ.", "te": "చివరి ఎంట్రీ రద్దు చేశాను.",
               "hi": "आखिरी एंट्री रद्द कर दी."},
    "nothing_to_undo": {"en": "Nothing to cancel.", "kn": "ರದ್ದು ಮಾಡಲು ಏನೂ ಇಲ್ಲ.", "te": "రద్దు చేయడానికి ఏమీ లేదు.",
                        "hi": "रद्द करने को कुछ नहीं है."},
    "profit": {"en": "{top} made you the most this month: ₹{p} profit.", "kn": "ಈ ತಿಂಗಳು {top} ಹೆಚ್ಚು ಲಾಭ ಕೊಟ್ಟಿದೆ: ₹{p}.",
               "te": "ఈ నెల {top} ఎక్కువ లాభం ఇచ్చింది: ₹{p}.", "hi": "इस महीने {top} से सबसे ज़्यादा मुनाफ़ा हुआ: ₹{p}."},
    "profit_vs_fast": {"en": " {fast} sold more, but earned less.", "kn": " {fast} ಹೆಚ್ಚು ಮಾರಾಟವಾದರೂ ಲಾಭ ಕಡಿಮೆ.",
                       "te": " {fast} ఎక్కువ అమ్ముడైనా లాభం తక్కువ.", "hi": " {fast} ज़्यादा बिका, पर मुनाफ़ा कम."},
    "stuck": {"en": "{n} items haven't sold in 21 days. ₹{locked} is stuck in them.",
              "kn": "{n} ಐಟಂಗಳು 21 ದಿನದಿಂದ ಮಾರಾಟವಾಗಿಲ್ಲ. ₹{locked} ಸಿಕ್ಕಿಹಾಕಿಕೊಂಡಿದೆ.",
              "te": "{n} ఐటమ్స్ 21 రోజులుగా అమ్ముడవలేదు. ₹{locked} ఇరుక్కుపోయింది.",
              "hi": "{n} आइटम 21 दिन से नहीं बिके. ₹{locked} फँसे हुए हैं."},
    "stuck_none": {"en": "Nothing is stuck. Everything sold in the last 21 days.", "kn": "ಏನೂ ಸಿಕ್ಕಿಹಾಕಿಕೊಂಡಿಲ್ಲ.",
                   "te": "ఏదీ ఇరుక్కుపోలేదు.", "hi": "कुछ भी फँसा नहीं है."},
    "reorder": {"en": "Reorder {items}.", "kn": "{items} ಮತ್ತೆ ತರಿಸಿ.", "te": "{items} మళ్ళీ తెప్పించండి.",
                "hi": "{items} फिर से मँगाइए."},
    "reorder_none": {"en": "Nothing urgent to reorder.", "kn": "ಈಗ ತರಿಸುವ ಅಗತ್ಯ ಇಲ್ಲ.", "te": "ఇప్పుడు తెప్పించాల్సిన అవసరం లేదు.",
                     "hi": "अभी कुछ मँगाने की ज़रूरत नहीं."},
    "yesterday": {"en": "Yesterday: ₹{s} sales, ₹{p} profit, {b} bills.", "kn": "ನಿನ್ನೆ: ₹{s} ಮಾರಾಟ, ₹{p} ಲಾಭ, {b} ಬಿಲ್.",
                  "te": "నిన్న: ₹{s} అమ్మకాలు, ₹{p} లాభం, {b} బిల్లులు.", "hi": "कल: ₹{s} बिक्री, ₹{p} मुनाफ़ा, {b} बिल."},
    "week": {"en": "Last 7 days: ₹{s} sales, ₹{p} profit, {b} bills. Best day: {day}.",
             "kn": "ಕಳೆದ 7 ದಿನ: ₹{s} ಮಾರಾಟ, ₹{p} ಲಾಭ, {b} ಬಿಲ್. ಉತ್ತಮ ದಿನ: {day}.",
             "te": "గత 7 రోజులు: ₹{s} అమ్మకాలు, ₹{p} లాభం, {b} బిల్లులు. మంచి రోజు: {day}.",
             "hi": "पिछले 7 दिन: ₹{s} बिक्री, ₹{p} मुनाफ़ा, {b} बिल. सबसे अच्छा दिन: {day}."},
    "item": {"en": "{name}: {stock} in stock, ₹{price} each.", "kn": "{name}: {stock} ಸ್ಟಾಕ್ ಇದೆ, ಒಂದಕ್ಕೆ ₹{price}.",
             "te": "{name}: {stock} స్టాక్ ఉంది, ఒక్కటి ₹{price}.", "hi": "{name}: {stock} स्टॉक में, ₹{price} एक का."},
    "item_out": {"en": "{name} is out of stock. Price ₹{price}.", "kn": "{name} ಸ್ಟಾಕ್ ಖಾಲಿ. ಬೆಲೆ ₹{price}.",
                 "te": "{name} స్టాక్ అయిపోయింది. ధర ₹{price}.", "hi": "{name} का स्टॉक ख़त्म. दाम ₹{price}."},
    "item_days": {"en": " Enough for about {days} days.", "kn": " ಸುಮಾರು {days} ದಿನಕ್ಕೆ ಸಾಕು.", "te": " సుమారు {days} రోజులకు సరిపోతుంది.",
                  "hi": " लगभग {days} दिन चलेगा."},
    "item_qty": {"en": "{qty} {name}: ₹{total}.", "kn": "{qty} {name}: ₹{total}.", "te": "{qty} {name}: ₹{total}.",
                 "hi": "{qty} {name}: ₹{total}."},
    "today": {"en": "Today: ₹{s} sales, ₹{p} profit, {b} bills.", "kn": "ಇಂದು: ₹{s} ಮಾರಾಟ, ₹{p} ಲಾಭ, {b} ಬಿಲ್.",
              "te": "ఈరోజు: ₹{s} అమ్మకాలు, ₹{p} లాభం, {b} బిల్లులు.", "hi": "आज: ₹{s} बिक्री, ₹{p} मुनाफ़ा, {b} बिल."},
    "clear": {"en": "{name} at ₹{price}, or with {fast} for ₹{bundle}. Publish the deal?",
              "kn": "{name} ₹{price}ಕ್ಕೆ, ಅಥವಾ {fast} ಜೊತೆ ₹{bundle}. ಡೀಲ್ ಪ್ರಕಟಿಸಲೇ?",
              "te": "{name} ₹{price}కి, లేదా {fast}తో ₹{bundle}. డీల్ ప్రచురించనా?",
              "hi": "{name} ₹{price} में, या {fast} के साथ ₹{bundle}. डील पब्लिश करूँ?"},
    "clear_none": {"en": "Nothing in that is stuck right now.", "kn": "ಅದರಲ್ಲಿ ಏನೂ ಸಿಕ್ಕಿಹಾಕಿಕೊಂಡಿಲ್ಲ.",
                   "te": "అందులో ఏదీ ఇరుక్కుపోలేదు.", "hi": "उसमें अभी कुछ फँसा नहीं है."},
    "published": {"en": "Deal published. Nearby buyers will see it.", "kn": "ಡೀಲ್ ಪ್ರಕಟವಾಯಿತು.", "te": "డీల్ ప్రచురించబడింది.",
                  "hi": "डील पब्लिश हो गई."},
    "saved_not_live": {"en": "Saved here, not live yet.", "kn": "ಇಲ್ಲಿ ಉಳಿಸಲಾಗಿದೆ, ಇನ್ನೂ ಲೈವ್ ಆಗಿಲ್ಲ.",
                       "te": "ఇక్కడ సేవ్ అయింది, ఇంకా లైవ్ కాలేదు.", "hi": "यहाँ सेव हो गई, अभी लाइव नहीं है."},
    "order_new": {"en": "New order for pickup: {items}. ₹{total}. Accept?",
                  "kn": "ಹೊಸ ಆರ್ಡರ್, ಪಿಕಪ್‌ಗೆ: {items}. ₹{total}. ಒಪ್ಪಿಕೊಳ್ಳಲೇ?",
                  "te": "కొత్త ఆర్డర్, పికప్ కోసం: {items}. ₹{total}. ఒప్పుకోనా?",
                  "hi": "नया ऑर्डर, पिकअप के लिए: {items}. ₹{total}. मंज़ूर करूँ?"},
    "order_accepted": {"en": "Order accepted. Keep it ready.", "kn": "ಆರ್ಡರ್ ಒಪ್ಪಿಕೊಂಡೆ. ತಯಾರಿಟ್ಟುಕೊಳ್ಳಿ.",
                       "te": "ఆర్డర్ ఒప్పుకున్నాను. సిద్ధంగా ఉంచండి.", "hi": "ऑर्डर मंज़ूर. तैयार रखिए."},
    "order_declined": {"en": "Order declined.", "kn": "ಆರ್ಡರ್ ಬೇಡ ಅಂದೆ.", "te": "ఆర్డర్ వద్దన్నాను.",
                       "hi": "ऑर्डर मना कर दिया."},
    "order_gone": {"en": "That order is no longer waiting.", "kn": "ಆ ಆರ್ಡರ್ ಈಗ ಕಾಯುತ್ತಿಲ್ಲ.",
                   "te": "ఆ ఆర్డర్ ఇప్పుడు వేచి లేదు.", "hi": "वह ऑर्डर अब इंतज़ार में नहीं है."},
    "learnt": {"en": "Learnt: \"{heard}\" = {name}.", "kn": "ಕಲಿತೆ: \"{heard}\" = {name}.", "te": "నేర్చుకున్నాను: \"{heard}\" = {name}.",
               "hi": "सीख लिया: \"{heard}\" = {name}."},
    "chat_greet": {"en": "Namaskara! I’m Picoq, your shop helper. Tell me a sale or a delivery, or ask what made money today.",
                   "kn": "ನಮಸ್ಕಾರ! ನಾನು ಪಿಕೋಕ್, ನಿಮ್ಮ ಅಂಗಡಿ ಸಹಾಯಕ. ಮಾರಾಟ ಅಥವಾ ಬಂದ ಸ್ಟಾಕ್ ಹೇಳಿ, ಇಲ್ಲವೇ ಇವತ್ತು ಲಾಭ ಎಷ್ಟು ಅಂತ ಕೇಳಿ.",
                   "te": "నమస్కారం! నేను పికోక్, మీ షాప్ సహాయకుడిని. అమ్మకం లేదా వచ్చిన స్టాక్ చెప్పండి, లేదా ఈరోజు లాభం ఎంత అని అడగండి.",
                   "hi": "नमस्ते! मैं पिकोक हूँ, आपकी दुकान का साथी. बिक्री या आया माल बताइए, या पूछिए आज कितना मुनाफ़ा हुआ."},
    "chat_how": {"en": "I’m good, thank you! How’s business today? Tell me what sold, or ask how today went.",
                 "kn": "ನಾನು ಚೆನ್ನಾಗಿದ್ದೇನೆ, ಧನ್ಯವಾದ! ಇವತ್ತು ವ್ಯಾಪಾರ ಹೇಗಿದೆ? ಏನು ಮಾರಾಟ ಆಯಿತು ಹೇಳಿ.",
                 "te": "నేను బాగున్నాను, ధన్యవాదాలు! ఈరోజు వ్యాపారం ఎలా ఉంది? ఏమి అమ్ముడైందో చెప్పండి.",
                 "hi": "मैं ठीक हूँ, धन्यवाद! आज धंधा कैसा है? बताइए क्या बिका."},
    "chat_thanks": {"en": "You’re welcome! Anything else for the shop?", "kn": "ಪರವಾಗಿಲ್ಲ! ಅಂಗಡಿಗೆ ಇನ್ನೇನಾದರೂ ಬೇಕಾ?",
                    "te": "పర్వాలేదు! షాప్ కోసం ఇంకేమైనా కావాలా?", "hi": "कोई बात नहीं! दुकान के लिए और कुछ?"},
    "chat_bye": {"en": "Bye! Have a good day at the shop.", "kn": "ಸರಿ, ಹೋಗಿ ಬನ್ನಿ! ಒಳ್ಳೆಯ ವ್ಯಾಪಾರ ಆಗಲಿ.",
                 "te": "సరే, వెళ్ళిరండి! మంచి వ్యాపారం జరగాలి.", "hi": "अच्छा, फिर मिलेंगे! आज अच्छा धंधा हो."},
    "chat_help": {"en": "I can record a sale (“2 Colgate, 1 Lux, UPI”), add stock (“received 20 Colgate at 82”), and tell you what made money, what’s stuck and what to reorder.",
                  "kn": "ನಾನು ಮಾರಾಟ ಬರೆಯುತ್ತೇನೆ (“ಎರಡು ಕೋಲ್ಗೇಟ್, ಒಂದು ಲಕ್ಸ್, ಯುಪಿಐ”), ಬಂದ ಸ್ಟಾಕ್ ಸೇರಿಸುತ್ತೇನೆ, ಮತ್ತು ಯಾವುದು ಲಾಭ, ಯಾವುದು ಮಾರಾಟವಾಗಿಲ್ಲ, ಏನು ತರಿಸಬೇಕು ಅಂತ ಹೇಳುತ್ತೇನೆ.",
                  "te": "నేను అమ్మకం రాస్తాను (“రెండు కోల్గేట్, ఒక లక్స్, యూపీఐ”), వచ్చిన స్టాక్ జోడిస్తాను, ఏది లాభం, ఏది అమ్ముడవలేదు, ఏమి తెప్పించాలో చెబుతాను.",
                  "hi": "मैं बिक्री लिखता हूँ (“दो कोलगेट, एक लक्स, यूपीआई”), आया माल जोड़ता हूँ, और बताता हूँ किससे मुनाफ़ा हुआ, क्या फँसा है, क्या मँगाना है."},
    "not_shop": {"en": "Sorry, I didn’t follow that. Tell me a sale like “2 Colgate, 1 Lux”, or ask “what made money today?”",
                 "kn": "ಕ್ಷಮಿಸಿ, ಅರ್ಥ ಆಗಲಿಲ್ಲ. “ಎರಡು ಕೋಲ್ಗೇಟ್, ಒಂದು ಲಕ್ಸ್” ಅಂತ ಮಾರಾಟ ಹೇಳಿ, ಅಥವಾ “ಇವತ್ತು ಲಾಭ ಎಷ್ಟು?” ಅಂತ ಕೇಳಿ.",
                 "te": "క్షమించండి, అర్థం కాలేదు. “రెండు కోల్గేట్, ఒక లక్స్” అని అమ్మకం చెప్పండి, లేదా “ఈరోజు లాభం ఎంత?” అని అడగండి.",
                 "hi": "माफ़ कीजिए, समझ नहीं आया. “दो कोलगेट, एक लक्स” जैसी बिक्री बताइए, या पूछिए “आज कितना मुनाफ़ा हुआ?”"},
    "cancelled": {"en": "OK, not saved.", "kn": "ಸರಿ, ಸೇವ್ ಮಾಡಿಲ್ಲ.", "te": "సరే, సేవ్ చేయలేదు.", "hi": "ठीक है, सेव नहीं किया."},
}


def say(key: str, lang: str, **values) -> str:
    template = SAY[key].get(lang) or SAY[key]["en"]
    return template.format(**values)


def rupees(paise_or_rupees: float) -> str:
    """1640 -> '1,640' (Indian grouping)."""
    n = round(paise_or_rupees)
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = head + "," + tail
    return ("-" if n < 0 else "") + s
