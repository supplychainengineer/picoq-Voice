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
    # parts of a kilo, for vegetables and fruit ("ardha kg beans", "pav kilo mirchi", "ondoovare kg tomato")
    "half": 0.5, "ardha": 0.5, "arda": 0.5, "ಅರ್ಧ": 0.5, "ara": 0.5, "అర": 0.5, "aadha": 0.5, "adha": 0.5, "आधा": 0.5,
    "आधी": 0.5, "quarter": 0.25, "kaal": 0.25, "ಕಾಲು": 0.25, "pav": 0.25, "paav": 0.25, "पाव": 0.25, "పావు": 0.25,
    "paavu": 0.25, "mukkaal": 0.75, "mukkalu": 0.75, "ಮುಕ್ಕಾಲು": 0.75, "ముప్పావు": 0.75, "paune": 0.75, "पौना": 0.75,
    "ondoovare": 1.5, "onduvare": 1.5, "ಒಂದೂವರೆ": 1.5, "okatinnara": 1.5, "ఒకటిన్నర": 1.5, "डेढ़ा": 1.5,
}
NUMBER_WORDS = {k: v for k, v in NUMBER_WORDS.items() if v is not None}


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


STOCK_IN = _words("received|receive|got|arrived|stock|maal|delivery",
                  "bandide|bantu|bandu|banthu|ಬಂದಿದೆ|ಬಂತು|ಬಂದವು",
                  "vachayi|vacchayi|vachindi|వచ్చాయి|వచ్చింది",
                  "aaye|aaya|aayi|aya|आए|आया|आई")
PAYMENT = {"ಯುಪಿಐ": "UPI", "యూపీఐ": "UPI", "यूपीआई": "UPI", "upi": "UPI", "gpay": "UPI", "phonepe": "UPI", "paytm": "UPI", "online": "UPI", "scan": "UPI",
           "cash": "cash", "nagadu": "cash", "ನಗದು": "cash", "nagadhu": "cash", "నగదు": "cash", "nakad": "cash",
           "नकद": "cash", "कैश": "cash", "ಕ್ಯಾಶ್": "cash", "క్యాష్": "cash"}
TOTAL = _words("total|ottu|ಒಟ್ಟು|motham|mottam|మొత్తం|kul|कुल|टोटल|ಟೋಟಲ್|టోటల్")
AT = _words("at|@|each|rate|ge|ಗೆ|ki|ka|के|की|ku|కు|wala|wale|वाला|वाले|per")
YES = _words("add|serisi|ಸೇರಿಸಿ|ಸೇರಿಸು|jodinchu|జోడించు|జోడించండి|jodo|jod|जोड़ो|जोड़|जोडो|"
             "yes|yeah|yep|ya|ok|okay|save|correct|right|done|haudu|howdu|houdu|hodu|haudhu|houdhu|ಹೌದು|ಹೌದ|ha|haa|haan|hoon|hoo|hu|ಹೂಂ|ಹೂ|ಹಾ|ಹಾಂ|"
             "aytu|aythu|aitu|aithu|ಆಯ್ತು|ಆಯಿತು|sari|ಸರಿ|maadi|madi|ಮಾಡಿ|haaku|ಹಾಕು|ಹಾಕಿ|haki|"
             "avunu|అవును|sare|సరే|cheyyi|చెయ్యి|chey|చేయి|han|हाँ|हां|हा|ठीक|theek|thik|kar|karo|करो|kardo|करदो|कर")
NO = _words("no|nope|nah|dont|don't|illa|ಇಲ್ಲ|beda|bedi|byada|byeda|ಬೇಡ|ಬೇಡಿ|ಬ್ಯಾಡ|ledu|లేదు|vaddu|వద్దు|vaddhu|"
            "nahi|nahin|nai|na|naa|mat|मत|ना|नहीं|नही|बेकार|wrong")
UNDO = _words("undo|cancel|delete|remove|galat|गलत|tappu|ತಪ್ಪು|తప్పు|hindakke|ಹಿಂದಕ್ಕೆ|rad|venakki|వెనక్కి|wapas|vapas|वापस|रद्द")
FILLER = _words("hi|hello|hey|namaste|namaskara|namaskaram|ನಮಸ್ಕಾರ|నమస్కారం|नमस्ते|thanks|please|","rupees|rupee|rs|rupaya|rupayi|ರೂಪಾಯಿ|rupayalu|రూపాయలు|రూపాయి|rupaye|रुपये|रुपए|and|mattu|ಮತ್ತು|inka|ఇంకా|"
                "aur|और|the|of|for|sold|sale|sell|sells|selling|maaride|ಮಾರಿದೆ|ammanu|అమ్మాను|becha|बेचा|bill|bills|piece|pieces|pcs|"
                "pack|packet|packets|kg|kgs|kilo|kilos|g|gm|grams|ml|l|litre|liter|ಕೆಜಿ|ಕೇಜಿ|ಕಿಲೋ|ಕಿಲೊ|ಗ್ರಾಂ|ಲೀಟರ್|ಪ್ಯಾಕೆಟ್|"
                "కేజీ|కేజి|కిలో|కిలోలు|గ్రాములు|లీటర్|ప్యాకెట్|किलो|केजी|ग्राम|लीटर|पैकेट|each|to|is|was|it|please|madam|sir|anna|akka|"
                "bhaiya|ಅಣ್ಣ|అన్న|भैया|kodi|ಕೊಡಿ|ivvandi|ఇవ్వండి|dijiye|दीजिए|beku|ಬೇಕು|kavali|కావాలి|chahiye|चाहिए")

# questions the owner asks (any one word, or phrase, is enough)
ASK = {
    "profit": _words("profit|money|earned|earn|labha|laabha|ಲಾಭ|labham|laabham|లాభం|munafa|मुनाफा|मुनाफ़ा|fayda|फायदा|kamai|कमाई"),
    "stuck": _words("stuck|dead|not selling|slow|hogilla|ಹೋಗಿಲ್ಲ|maaratavagilla|ಮಾರಾಟವಾಗಿಲ್ಲ|ammaledu|అమ్మలేదు|"
                    "ammudavaledu|అమ్ముడవలేదు|bik nahi|nahi bika|नहीं बिका|नहीं बिके|फँसा|phansa"),
    "reorder": _words("reorder|re-order|order|tarisu|ತರಿಸು|tarisabeku|ತರಿಸಬೇಕು|teppinchu|తెప్పించు|konali|కొనాలి|"
                      "mangana|mangao|मँगाना|मंगाना|मँगाऊँ"),
    "today": _words("today|indu|ivattu|ಇಂದು|ಇವತ್ತು|eeroju|ee roju|ఈరోజు|ఈ రోజు|aaj|आज"),
    "best": _words("best selling|best seller|best sellers|most sold|sold most|sold the most|top selling|top seller|fast moving|"
                   "fast selling|jaasti maarata|ಜಾಸ್ತಿ ಮಾರಾಟ|ಹೆಚ್ಚು ಮಾರಾಟ|ekkuva ammudaindi|ఎక్కువ అమ్ముడైంది|ఎక్కువగా అమ్ముడైంది|"
                   "sabse zyada bika|zyada bika|सबसे ज्यादा बिका|सबसे ज़्यादा बिका|ज़्यादा बिका|ज्यादा बिका"),
}
# the evening briefing: today's summary and tomorrow's order
ASK["close"] = _words("close the day|close day|closing|day summary|daily summary|summary|end of day|briefing|tomorrow|"
                      "for tomorrow|naale|naalege|ನಾಳೆ|ನಾಳೆಗೆ|ಇವತ್ತಿನ ಲೆಕ್ಕ|ಲೆಕ್ಕ|ದಿನದ ಲೆಕ್ಕ|lekka|"
                      "repu|repatiki|రేపు|రేపటికి|ఈరోజు లెక్క|లెక్క|lekka chudu|"
                      "kal ke liye|कल के लिए|आज का हिसाब|हिसाब|hisaab|hisab|din ka hisaab")
# GST: what to pay and when ("tax" alone is enough at a shop counter)
ASK["gst"] = _words("gst|g s t|tax|taxes|gstr|ಜಿಎಸ್ಟಿ|ಜಿ ಎಸ್ ಟಿ|ತೆರಿಗೆ|ಟ್ಯಾಕ್ಸ್|జీఎస్టీ|పన్ను|టాక్స్|"
                    "जीएसटी|टैक्स|कर कितना")
# running low: answered with the reorder list
ASK["reorder"] |= _words("low|running out|run out|finishing|khatam|खत्म|ख़त्म|mugiyutte|ಮುಗಿಯುತ್ತೆ|ಮುಗಿತಾ ಇದೆ|"
                         "aipotundi|అయిపోతుంది|అయిపోతున్నాయి|తక్కువగా ఉంది")
# a sales summary for a stretch of days ("total sales yesterday", "profit this week")
PERIOD = {
    "yesterday": _words("yesterday|ninne|ನಿನ್ನೆ|ninna|నిన్న|kal|कल"),
    "week": _words("week|weekly|vaara|ವಾರ|varam|వారం|hafta|hafte|हफ्ते|हफ़्ते|हफ्ता|हफ़्ता"),
    "month": _words("month|monthly|tingalu|ತಿಂಗಳು|ತಿಂಗಳ|nela|నెల|mahina|mahine|महीने|महीना"),
}
SALES_WORDS = ASK["profit"] | _words("sales|sale|sell|sold|total|business|bills|bill|bikri|बिक्री|becha|बेचा|dhanda|धंधा|"
                                     "vyapara|ವ್ಯಾಪಾರ|maarata|ಮಾರಾಟ|ammakalu|అమ్మకాలు|అమ్మాను|vyaparam|వ్యాపారం")
MOST = _words("most|top|best|which|highest|jaasti|ಜಾಸ್ತಿ|ಹೆಚ್ಚು|ekkuva|ఎక్కువ|sabse|सबसे")
# "how much Colgate is there", "Colgate eshtu ide", "Colgate kitna bacha": stock and price of one product
# "how much should they pay?", "ಎಷ್ಟು ಆಯ್ತು?", "kitna dena hai": the bill for the customer at the counter
BILL_HOW = _words("how much|what is the total|whats the total|what's the total|total|eshtu|yeshtu|estu|ಎಷ್ಟು|ಒಟ್ಟು|ottu|"
                  "kitna|kitne|कितना|कितने|enta|entha|ఎంత|ఎంతా")
BILL_WHAT = _words("pay|paid|to pay|give|bill|amount|aaytu|aaythu|ಆಯ್ತು|ಆಯಿತು|kodabeku|kodbeku|ಕೊಡಬೇಕು|ಕೊಡ್ಬೇಕು|ಕೊಡಲಿ|"
                   "ಪೇ|ಬಿಲ್|ಒಟ್ಟು|dena|dena hai|देना|देने|देना है|hua|हुआ|bill hua|ivvali|ఇవ్వాలి|ఇవ్వాల|ayyindi|అయ్యింది|బిల్లు")

QUESTION = _words("how much|how many|what is the price|price of|stock of|in stock|do i have|do we have|do you have|have you got|"
                  "is there|any|available|left|eshtu|estu|ಎಷ್ಟು|ideya|ಇದೆಯಾ|ideyaa|sigutta|ಸಿಗುತ್ತಾ|undaa|ఉందా|hai kya|है क्या|milega|मिलेगा|"
                  "ide|ಇದೆ|ಉಳಿದಿದೆ|entha|enta|ఎంత|ఎన్ని|undi|ఉంది|kitna|kitne|kitni|कितना|कितने|कितनी|bacha|bache|बचा|बचे")
QUESTION_FILLER = _words("how|much|many|what|whats|what's|is|are|there|the|price|of|stock|in|do|i|we|have|left|rate|"
                         "eshtu|estu|ಎಷ್ಟು|ide|ಇದೆ|ಉಳಿದಿದೆ|bele|ಬೆಲೆ|entha|enta|ఎంత|ఎన్ని|undi|ఉంది|dhara|ధర|kitna|kitne|kitni|"
                         "कितना|कितने|कितनी|bacha|bache|बचा|बचे|hai|है|hain|हैं|ka|का|ki|की|daam|दाम|keemat|कीमत|my|our|with|me|you|got|any|available|"
                         "ideya|ಇದೆಯಾ|ideyaa|sigutta|ಸಿಗುತ್ತಾ|undaa|ఉందా|kya|क्या|milega|मिलेगा")
# udhaar / udri: who owes the shop. Not kept yet: said plainly, never answered with profit.
CREDIT = _words("owe|owes|owed|credit|udhaar|udhar|उधार|udri|ಉದ್ರಿ|baaki|baki|ಬಾಕಿ|saala|ಸಾಲ|appu|అప్పు|khata|खाता")
# "Lux price 40", "change Colgate rate to 115", "Lux bele nalavattu maadi"
PRICE = _words("price|rate|bele|ಬೆಲೆ|dhara|ధర|vela|daam|दाम|keemat|कीमत|mrp")
PRICE_FILLER = PRICE | _words("change|set|make|update|now|new|to|is|of|the|per|piece|each|maadi|ಮಾಡಿ|madi|cheyyi|చేయి|చెయ్యి|"
                              "karo|करो|kar|कर|do|दो|rupees|rupee|rs|ರೂಪಾಯಿ|రూపాయలు|रुपये|रुपए|ge|ಗೆ|ki|ka|को|ko")
# "add a new product Dettol soap price 45"
NEW_PRODUCT = _words("new product|new item|add product|add item|add a product|add an item|add a new|hosa item|hosa product|"
                     "ಹೊಸ ಐಟಂ|ಹೊಸ ಪ್ರಾಡಕ್ಟ್|kotha item|కొత్త ఐటమ్|కొత్త వస్తువు|naya item|naya product|नया आइटम|नया सामान|नया प्रोडक्ट")
NEW_FILLER = PRICE_FILLER | _words("add|a|an|new|product|item|items|called|named|hosa|ಹೊಸ|ಐಟಂ|ಪ್ರಾಡಕ್ಟ್|kotha|కొత్త|ఐటమ్|వస్తువు|"
                                   "naya|नया|आइटम|सामान|प्रोडक्ट|selling|sell|at|for|and")
# small talk: answered warmly, then back to the shop
CHAT = {
    "chat_how": _words("how are you|how r u|how are u|hegiddira|hegiddiri|ಹೇಗಿದ್ದೀರಾ|ಹೇಗಿದ್ದೀರಿ|ಹೇಗಿದ್ದೀಯಾ|chennagiddira|ಚೆನ್ನಾಗಿದ್ದೀರಾ|"
                       "ela unnaru|ela unnav|ఎలా ఉన్నారు|ఎలా ఉన్నావు|bagunnara|బాగున్నారా|kaise ho|kaise hain|kaisa hai|कैसे हो|कैसे हैं|"
                       "क्या हाल है|kya haal hai"),
    "chat_thanks": _words("thanks|thank you|thank u|thankyou|thx|dhanyavaad|dhanyavada|dhanyavadagalu|ಧನ್ಯವಾದ|ಧನ್ಯವಾದಗಳು|"
                          "dhanyavadalu|ధన్యవాదాలు|ధన్యవాదం|धन्यवाद|shukriya|शुक्रिया|thanks a lot|super|nice|great|ಸೂಪರ್|సూపర్|बढ़िया"),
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
        "kn": len(words & {"namaskara", "hegiddira", "chennagiddira", "dhanyavadagalu", "barthini", "ondu", "eradu", "mooru", "bandide", "haudu", "illa", "ottu", "nooru", "hattu", "ippattu", "indu", "ivattu", "beku"}),
        "te": len(words & {"namaskaram", "unnaru", "bagunnara", "dhanyavadalu", "vellosta", "oka", "okati", "rendu", "moodu", "vachayi", "avunu", "ledu", "motham", "vanda", "padi", "iravai", "eeroju", "kavali"}),
        "hi": len(words & {"kya", "hai", "raha", "kaise", "shukriya", "milenge", "dhanyavaad", "ek", "do", "teen", "aaye", "haan", "nahi", "kul", "sau", "das", "bees", "aaj", "wala", "chahiye"}),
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
    # a listening session: questions held until the shopkeeper stops, one per unclear line
    "s_size": {"en": "{name}: which size?", "kn": "{name}: ಯಾವ ಸೈಜ್?", "te": "{name}: ఏ సైజ్?", "hi": "{name}: कौन सा साइज़?"},
    "s_which": {"en": "\"{heard}\": which one?", "kn": "\"{heard}\": ಯಾವುದು?", "te": "\"{heard}\": ఏది?", "hi": "\"{heard}\": कौन सा?"},
    "s_what": {"en": "{said} of what?", "kn": "{said} ಏನು?", "te": "{said} ఏమిటి?", "hi": "{said} क्या?"},
    "s_new": {"en": "\"{heard}\" isn't on your list.", "kn": "\"{heard}\" ನಿಮ್ಮ ಲಿಸ್ಟ್‌ನಲ್ಲಿ ಇಲ್ಲ.",
              "te": "\"{heard}\" మీ లిస్ట్‌లో లేదు.", "hi": "\"{heard}\" आपकी लिस्ट में नहीं है."},
    "s_none": {"en": "No items heard.", "kn": "ಯಾವ ಐಟಂ ಕೇಳಿಸಲಿಲ್ಲ.", "te": "ఏ ఐటమ్ వినబడలేదు.", "hi": "कोई आइटम नहीं सुना."},
    "s_read": {"en": "{n} items, {total}. Check the list and confirm.", "kn": "{n} ಐಟಂ, {total}. ಲಿಸ್ಟ್ ನೋಡಿ ಕನ್ಫರ್ಮ್ ಮಾಡಿ.",
               "te": "{n} ఐటమ్స్, {total}. లిస్ట్ చూసి కన్ఫర్మ్ చేయండి.", "hi": "{n} आइटम, {total}. लिस्ट देखकर कन्फ़र्म कीजिए."},
    "s_check": {"en": "{n} items. {q} need an answer.", "kn": "{n} ಐಟಂ. {q} ಕ್ಕೆ ಉತ್ತರ ಬೇಕು.",
                "te": "{n} ఐటమ్స్. {q} కి జవాబు కావాలి.", "hi": "{n} आइटम. {q} का जवाब चाहिए."},
    "gst_due": {"en": "GST for {period}: ₹{amount} to pay. File {form} by {due}.",
                "kn": "{period} ಜಿಎಸ್ಟಿ: ₹{amount} ಕಟ್ಟಬೇಕು. {due} ಒಳಗೆ {form} ಫೈಲ್ ಮಾಡಿ.",
                "te": "{period} జీఎస్టీ: ₹{amount} కట్టాలి. {due} లోపు {form} ఫైల్ చేయండి.",
                "hi": "{period} का जीएसटी: ₹{amount} भरना है. {due} तक {form} फ़ाइल कीजिए."},
    "gst_none": {"en": "No GST to pay: sales this year are ₹{t}, under the ₹{limit} limit.",
                 "kn": "ಜಿಎಸ್ಟಿ ಕಟ್ಟಬೇಕಿಲ್ಲ: ಈ ವರ್ಷದ ಮಾರಾಟ ₹{t}, ₹{limit} ಮಿತಿಗಿಂತ ಕಡಿಮೆ.",
                 "te": "జీఎస్టీ కట్టక్కర్లేదు: ఈ ఏడాది అమ్మకాలు ₹{t}, ₹{limit} పరిమితి కంటే తక్కువ.",
                 "hi": "जीएसटी नहीं भरना: इस साल की बिक्री ₹{t}, ₹{limit} की सीमा से कम."},
    "again": {"en": "Didn't catch that. Say it again?", "kn": "ಸರಿಯಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ. ಮತ್ತೆ ಹೇಳಿ?",
              "te": "సరిగ్గా వినబడలేదు. మళ్ళీ చెప్పండి?", "hi": "ठीक से सुनाई नहीं दिया. फिर से बोलिए?"},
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
    "stock_of": {"en": "{name}: {stock} in stock, ₹{price} each. Sold {sold} in the last 30 days.",
                 "kn": "{name}: {stock} ಸ್ಟಾಕ್ ಇದೆ, ಒಂದಕ್ಕೆ ₹{price}. ಕಳೆದ 30 ದಿನದಲ್ಲಿ {sold} ಮಾರಾಟ.",
                 "te": "{name}: {stock} స్టాక్ ఉంది, ఒక్కొక్కటి ₹{price}. గత 30 రోజుల్లో {sold} అమ్ముడైంది.",
                 "hi": "{name}: {stock} स्टॉक में है, ₹{price} का एक. पिछले 30 दिन में {sold} बिके."},
    "days_left": {"en": " About {d} days left.", "kn": " ಸುಮಾರು {d} ದಿನಕ್ಕೆ ಸಾಕು.", "te": " సుమారు {d} రోజులకు సరిపోతుంది.",
                  "hi": " लगभग {d} दिन का माल बचा है."},
    "period": {"en": "{label}: ₹{s} sales, ₹{p} profit, {b} bills.", "kn": "{label}: ₹{s} ಮಾರಾಟ, ₹{p} ಲಾಭ, {b} ಬಿಲ್.",
               "te": "{label}: ₹{s} అమ్మకాలు, ₹{p} లాభం, {b} బిల్లులు.", "hi": "{label}: ₹{s} बिक्री, ₹{p} मुनाफ़ा, {b} बिल."},
    "yesterday": {"en": "Yesterday", "kn": "ನಿನ್ನೆ", "te": "నిన్న", "hi": "कल"},
    "week": {"en": "Last 7 days", "kn": "ಕಳೆದ 7 ದಿನ", "te": "గత 7 రోజులు", "hi": "पिछले 7 दिन"},
    "month": {"en": "Last 30 days", "kn": "ಕಳೆದ 30 ದಿನ", "te": "గత 30 రోజులు", "hi": "पिछले 30 दिन"},
    "best": {"en": "{top} sold the most in 30 days: {q}.", "kn": "ಕಳೆದ 30 ದಿನದಲ್ಲಿ {top} ಹೆಚ್ಚು ಮಾರಾಟವಾಗಿದೆ: {q}.",
             "te": "గత 30 రోజుల్లో {top} ఎక్కువగా అమ్ముడైంది: {q}.", "hi": "पिछले 30 दिन में {top} सबसे ज़्यादा बिका: {q}."},
    "best_vs_profit": {"en": " But {earn} earned the most.", "kn": " ಆದರೆ {earn} ಹೆಚ್ಚು ಲಾಭ ಕೊಟ್ಟಿದೆ.",
                       "te": " కానీ {earn} ఎక్కువ లాభం ఇచ్చింది.", "hi": " पर सबसे ज़्यादा मुनाफ़ा {earn} से हुआ."},
    "credit": {"en": "I don’t keep udhaar (credit) yet. For now, tell me sales and stock.",
               "kn": "ನಾನು ಇನ್ನೂ ಉದ್ರಿ ಲೆಕ್ಕ ಇಡುವುದಿಲ್ಲ. ಸದ್ಯಕ್ಕೆ ಮಾರಾಟ ಮತ್ತು ಸ್ಟಾಕ್ ಹೇಳಿ.",
               "te": "నేను ఇంకా అప్పు లెక్కలు ఉంచను. ప్రస్తుతానికి అమ్మకాలు, స్టాక్ చెప్పండి.",
               "hi": "मैं अभी उधार का हिसाब नहीं रखता. अभी के लिए बिक्री और माल बताइए."},
    "price": {"en": "{name}: ₹{old} now. Change to ₹{new}?", "kn": "{name}: ಈಗ ₹{old}. ₹{new} ಮಾಡಲೇ?",
              "te": "{name}: ఇప్పుడు ₹{old}. ₹{new} చేయనా?", "hi": "{name}: अभी ₹{old}. ₹{new} कर दूँ?"},
    "price_saved": {"en": "{name} is now ₹{new}.", "kn": "{name} ಈಗ ₹{new}.", "te": "{name} ఇప్పుడు ₹{new}.", "hi": "{name} अब ₹{new}."},
    "product_new": {"en": "Add {name} at ₹{price}?", "kn": "{name} ₹{price}ಕ್ಕೆ ಸೇರಿಸಲೇ?", "te": "{name} ₹{price}కి జోడించనా?",
                    "hi": "{name} ₹{price} में जोड़ूँ?"},
    "product_noprice": {"en": "What’s the selling price of {name}?", "kn": "{name} ಮಾರಾಟ ಬೆಲೆ ಎಷ್ಟು?",
                        "te": "{name} అమ్మకం ధర ఎంత?", "hi": "{name} किस दाम में बिकता है?"},
    "bill": {"en": "This bill: {items}, ₹{t}.", "kn": "ಈ ಬಿಲ್: {items}, ₹{t}.", "te": "ఈ బిల్లు: {items}, ₹{t}.",
             "hi": "यह बिल: {items}, ₹{t}."},
    "no_bill": {"en": "No sale yet today. Tell me what they’re buying and I’ll add it up.",
                "kn": "ಇವತ್ತು ಇನ್ನೂ ಮಾರಾಟ ಇಲ್ಲ. ಏನು ತಗೊಳ್ತಾರೆ ಹೇಳಿ, ನಾನು ಲೆಕ್ಕ ಹಾಕ್ತೀನಿ.",
                "te": "ఈరోజు ఇంకా అమ్మకం లేదు. వాళ్ళు ఏమి తీసుకుంటున్నారో చెప్పండి, నేను లెక్క వేస్తాను.",
                "hi": "आज अभी कोई बिक्री नहीं। बताइए क्या ले रहे हैं, मैं जोड़ दूँगा।"},
    "not_listed": {"en": "{name} isn’t on your list yet. To add it, say: new product {name}, price 40.",
                   "kn": "{name} ಪಟ್ಟಿಯಲ್ಲಿ ಇಲ್ಲ. ಸೇರಿಸಲು ಹೇಳಿ: ಹೊಸ ಐಟಂ {name}, ಬೆಲೆ 40.",
                   "te": "{name} జాబితాలో లేదు. జోడించడానికి చెప్పండి: కొత్త ఐటమ్ {name}, ధర 40.",
                   "hi": "{name} अभी लिस्ट में नहीं है. जोड़ने के लिए बोलिए: नया प्रोडक्ट {name}, दाम 40."},
    "near_unknown": {"en": "I don’t have {what} shops listed yet. ", "kn": "{what} ಅಂಗಡಿಗಳು ಇನ್ನೂ ಪಟ್ಟಿಯಲ್ಲಿ ಇಲ್ಲ. ",
                     "te": "{what} దుకాణాలు ఇంకా జాబితాలో లేవు. ", "hi": "{what} की दुकानें अभी लिस्ट में नहीं हैं. "},
    "product_exists": {"en": "{name} is already on your list at ₹{price}.", "kn": "{name} ಈಗಾಗಲೇ ಪಟ್ಟಿಯಲ್ಲಿ ಇದೆ, ₹{price}.",
                       "te": "{name} ఇప్పటికే జాబితాలో ఉంది, ₹{price}.", "hi": "{name} पहले से लिस्ट में है, ₹{price}."},
    "product_added": {"en": "Added {name} at ₹{price}.", "kn": "{name} ₹{price}ಕ್ಕೆ ಸೇರಿಸಿದೆ.", "te": "{name} ₹{price}కి జోడించాను.",
                      "hi": "{name} ₹{price} में जोड़ दिया."},
    "warn_stock": {"en": " Only {stock} in stock: check the number.", "kn": " ಸ್ಟಾಕ್‌ನಲ್ಲಿ {stock} ಮಾತ್ರ ಇದೆ, ಸಂಖ್ಯೆ ನೋಡಿ.",
                   "te": " స్టాక్‌లో {stock} మాత్రమే ఉంది, సంఖ్య చూడండి.", "hi": " स्टॉक में सिर्फ़ {stock} हैं, गिनती देख लीजिए."},
    "warn_big": {"en": " That’s a lot: check the number.", "kn": " ತುಂಬಾ ಜಾಸ್ತಿ, ಸಂಖ್ಯೆ ನೋಡಿ.", "te": " చాలా ఎక్కువ, సంఖ్య చూడండి.",
                 "hi": " बहुत ज़्यादा है, गिनती देख लीजिए."},
    "near": {"en": "Nearest {kind}: {name}, {dist} away.", "kn": "ಹತ್ತಿರದ {kind}: {name}, {dist} ದೂರ.",
             "te": "దగ్గరి {kind}: {name}, {dist} దూరం.", "hi": "सबसे पास {kind}: {name}, {dist} दूर."},
    "near_also": {"en": " Next: {name}, {dist}.", "kn": " ನಂತರ: {name}, {dist}.", "te": " తర్వాత: {name}, {dist}.",
                  "hi": " उसके बाद: {name}, {dist}."},
    "near_any": {"en": "Nearest shops: {list}.", "kn": "ಹತ್ತಿರದ ಅಂಗಡಿಗಳು: {list}.", "te": "దగ్గరి దుకాణాలు: {list}.",
                 "hi": "सबसे पास की दुकानें: {list}."},
    "near_centre": {"en": " Distances are from Gandhi Circle.", "kn": " ದೂರ ಗಾಂಧಿ ವೃತ್ತದಿಂದ.", "te": " దూరం గాంధీ సర్కిల్ నుండి.",
                    "hi": " दूरी गांधी सर्किल से है."},
    "close_today": {"en": "Today ₹{s} from {b} bills, {cmp}.", "kn": "ಇವತ್ತು {b} ಬಿಲ್, ₹{s} ವ್ಯಾಪಾರ, {cmp}.",
                    "te": "ఈరోజు {b} బిల్లులు, ₹{s} అమ్మకాలు, {cmp}.", "hi": "आज {b} बिल, ₹{s} की बिक्री, {cmp}."},
    "close_more": {"en": "{pct}% more than a usual {wd}", "kn": "ಸಾಮಾನ್ಯ {wd}ಕ್ಕಿಂತ {pct}% ಜಾಸ್ತಿ",
                   "te": "సాధారణ {wd} కంటే {pct}% ఎక్కువ", "hi": "आम {wd} से {pct}% ज़्यादा"},
    "close_less": {"en": "{pct}% less than a usual {wd}", "kn": "ಸಾಮಾನ್ಯ {wd}ಕ್ಕಿಂತ {pct}% ಕಡಿಮೆ",
                   "te": "సాధారణ {wd} కంటే {pct}% తక్కువ", "hi": "आम {wd} से {pct}% कम"},
    "close_same": {"en": "about the same as a usual {wd}", "kn": "ಸಾಮಾನ್ಯ {wd}ದಷ್ಟೇ", "te": "సాధారణ {wd} లాగే",
                   "hi": "आम {wd} जितनी ही"},
    "close_none_yet": {"en": "No sales recorded yet today.", "kn": "ಇವತ್ತು ಇನ್ನೂ ಯಾವ ಮಾರಾಟನೂ ಬರೆದಿಲ್ಲ.",
                       "te": "ఈరోజు ఇంకా అమ్మకాలు నమోదు కాలేదు.", "hi": "आज अभी तक कोई बिक्री दर्ज नहीं हुई."},
    "close_spoil": {"en": "{items} will spoil tonight: sell at a discount before closing.",
                    "kn": "{items} ಇವತ್ತು ರಾತ್ರಿ ಹಾಳಾಗುತ್ತೆ: ಅಂಗಡಿ ಮುಚ್ಚುವ ಮುಂಚೆ ಕಡಿಮೆ ಬೆಲೆಗೆ ಮಾರಿ.",
                    "te": "{items} ఈ రాత్రికి పాడవుతాయి: షాప్ మూసే ముందు తక్కువ ధరకు అమ్మండి.",
                    "hi": "{items} आज रात ख़राब हो जाएगा: दुकान बंद करने से पहले सस्ते में बेच दीजिए."},
    "close_order": {"en": "For tomorrow, {wd}, order {items}: about ₹{c}.", "kn": "ನಾಳೆ {wd}ಕ್ಕೆ {items} ತರಿಸಿ: ಸುಮಾರು ₹{c}.",
                    "te": "రేపటికి ({wd}) {items} తెప్పించండి: సుమారు ₹{c}.", "hi": "कल {wd} के लिए {items} मँगाइए: लगभग ₹{c}."},
    "close_no_order": {"en": "Nothing to order for tomorrow.", "kn": "ನಾಳೆಗೆ ಏನೂ ತರಿಸಬೇಕಿಲ್ಲ.",
                       "te": "రేపటికి ఏమీ తెప్పించక్కర్లేదు.", "hi": "कल के लिए कुछ मँगाने की ज़रूरत नहीं."},
    "close_saved": {"en": "Ordering this way would have saved about ₹{m} a month.",
                    "kn": "ಹೀಗೆ ತರಿಸಿದ್ರೆ ತಿಂಗಳಿಗೆ ಸುಮಾರು ₹{m} ಉಳಿಯುತ್ತಿತ್ತು.",
                    "te": "ఇలా తెప్పిస్తే నెలకు సుమారు ₹{m} మిగిలేవి.", "hi": "ऐसे मँगाते तो महीने में लगभग ₹{m} बचते."},
    "cancelled": {"en": "OK, not saved.", "kn": "ಸರಿ, ಸೇವ್ ಮಾಡಿಲ್ಲ.", "te": "సరే, సేవ్ చేయలేదు.", "hi": "ठीक है, सेव नहीं किया."},
}


def say(key: str, lang: str, **values) -> str:
    template = SAY[key].get(lang) or SAY[key]["en"]
    return template.format(**values)


WEEKDAYS = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            "kn": ["ಸೋಮವಾರ", "ಮಂಗಳವಾರ", "ಬುಧವಾರ", "ಗುರುವಾರ", "ಶುಕ್ರವಾರ", "ಶನಿವಾರ", "ಭಾನುವಾರ"],
            "te": ["సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"],
            "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]}


def weekday(n: int, lang: str) -> str:
    return (WEEKDAYS.get(lang) or WEEKDAYS["en"])[n]


def rupees(paise_or_rupees: float) -> str:
    """1640 -> '1,640' (Indian grouping)."""
    n = round(paise_or_rupees)
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = head + "," + tail
    return ("-" if n < 0 else "") + s
