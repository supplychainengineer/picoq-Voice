"""The demo's three businesses: one Picoq, switched with the buttons at the top of the page.

Each has its own book (a separate SQLite file next to PICOQ_DB) with made-up sample sales, so the same voice commands
and questions work for a kirana, a barber and a bakery. The barber and the bakery also take bookings and cake orders
on WhatsApp with an advance (Picoq Local); their policy and open times are shown from PICOQ_LOCAL_PUBLIC_URL when set.
"""

# name, category, cost, price, MRP, stock, sold per day, aliases. Services: category 'service', a large stock
# (there's no stock to count) and are left out of the stock insights.
BARBER = [
    ("Haircut", "service", 10, 100, None, 9999, 14.0, "haircut|hair cut|cutting|katting|cut|ಕಟಿಂಗ್|ಕಟ್ಟಿಂಗ್|ಹೇರ್ ಕಟ್|కటింగ్|हेयर कट|कटिंग"),
    ("Shave", "service", 5, 50, None, 9999, 8.0, "shave|shaving|ಶೇವ್|ಶೇವಿಂಗ್|షేవ్|शेव"),
    ("Beard Trim", "service", 5, 60, None, 9999, 6.0, "beard|beard trim|trim|gaddha|ಗಡ್ಡ|ಬಿಯರ್ಡ್|గడ్డం|दाढ़ी"),
    ("Haircut + Beard", "service", 15, 140, None, 9999, 5.0, "haircut beard|cutting beard|combo|ಕಟಿಂಗ್ ಗಡ್ಡ"),
    ("Kids Haircut", "service", 8, 80, None, 9999, 3.0, "kids|kids haircut|baby cutting|ಮಕ್ಕಳ ಕಟಿಂಗ್|పిల్లల కటింగ్"),
    ("Head Massage", "service", 10, 80, None, 9999, 2.0, "massage|head massage|ಮಸಾಜ್|మసాజ్|मालिश|champi"),
    ("Facial", "service", 80, 300, None, 9999, 0.8, "facial|ಫೇಶಿಯಲ್|ఫేషియల్|फेशियल"),
    ("Hair Colour", "service", 90, 250, None, 9999, 1.0, "hair colour|hair color|colour|dye|ಹೇರ್ ಕಲರ್|ಡೈ|హెయిర్ కలర్|डाई"),
    ("Set Wet Gel 100ml", "products", 65, 90, 99, 14, 0.5, "gel|set wet|hair gel|ಜೆಲ್|జెల్|जेल"),
    ("Beardo Beard Oil 30ml", "products", 180, 240, 299, 9, 0, "beard oil|beardo|ಬಿಯರ್ಡ್ ಆಯಿಲ್"),
    ("Gillette Guard Razor", "products", 22, 30, 32, 6, 1.0, "razor|gillette|blade|ರೇಜರ್|బ్లేడ్|रेज़र"),
]

BAKERY = [
    ("Veg Puff", "snacks", 9, 20, None, 60, 25.0, "puff|veg puff|paf|ಪಫ್|ವೆಜ್ ಪಫ್|పఫ్|पफ"),
    ("Egg Puff", "snacks", 12, 25, None, 40, 15.0, "egg puff|motte puff|ಮೊಟ್ಟೆ ಪಫ್|ఎగ్ పఫ్|अंडा पफ"),
    ("Honey Cake (piece)", "cakes", 9, 20, None, 50, 18.0, "honey cake|honey|ಹನಿ ಕೇಕ್|హనీ కేక్|हनी केक"),
    ("Cup Cake", "cakes", 18, 40, None, 30, 6.0, "cup cake|cupcake|ಕಪ್ ಕೇಕ್|కప్ కేక్"),
    ("Black Forest Pastry", "cakes", 22, 50, None, 24, 7.0, "black forest|pastry|ಪೇಸ್ಟ್ರಿ|ಬ್ಲ್ಯಾಕ್ ಫಾರೆಸ್ಟ್|పేస్ట్రీ|पेस्ट्री"),
    ("Birthday Cake 1kg", "cakes", 220, 450, None, 6, 1.2, "birthday cake|cake|ಕೇಕ್|ಬರ್ತ್‌ಡೇ ಕೇಕ್|కేక్|केक"),
    ("Big Bread", "bread", 32, 50, 50, 25, 8.0, "bread|big bread|ಬ್ರೆಡ್|బ్రెడ్|ब्रेड"),
    ("Rusk 250g", "bread", 38, 60, 60, 30, 4.0, "rusk|ರಸ್ಕ್|రస్క్|रस्क"),
    ("Masala Cashew 250g", "biscuits", 260, 350, None, 12, 0.6, "cashew|masala cashew|godambi|ಗೋಡಂಬಿ|జీడిపప్పు|काजू"),
    ("Coconut Biscuit 250g", "biscuits", 35, 55, None, 20, 0, "coconut biscuit|kobbari|ಕೊಬ್ಬರಿ ಬಿಸ್ಕತ್|కొబ్బరి బిస్కెట్"),
    ("Tea", "service", 5, 15, None, 9999, 20.0, "tea|chai|ಟೀ|టీ|चाय"),
]

# how many days these keep (the vegetable shop's own list is in app/fresh.py): milk is sold the day it comes,
# puffs the day they're baked. Tomorrow's order and the spoiling list in the close-the-day briefing use it.
SHELF = {"Nandini Milk 500ml": 1, "Nandini Curd 500g": 3, "Veg Puff": 1, "Egg Puff": 1, "Cup Cake": 2,
         "Black Forest Pastry": 2, "Honey Cake (piece)": 3, "Big Bread": 3, "Birthday Cake 1kg": 2}

STORES = {
    "kirana": {"name": "Sample Kirana", "kind": "kirana", "emoji": "🛒", "tagline": "Voice for kirana shops",
               "examples": [["Record a sale", "eradu Colgate ondu Lux 475 UPI"],
                            ["Add stock", "Received 20 Colgate at 82 each"],
                            ["Ask about profit", "What made me the most money this month?"]],
               "placeholder": "e.g. 2 Lux, 70 cash"},
    "barber": {"name": "Sample Salon", "kind": "barber", "emoji": "💈", "tagline": "Voice for barber shops",
               "examples": [["Record services", "eradu cutting ondu shave 250 UPI"],
                            ["Add stock", "Received 10 gel at 65 each"],
                            ["Ask about earnings", "What made me the most money this month?"]],
               "placeholder": "e.g. 1 haircut 1 beard, 160 UPI",
               # shown when Picoq Local isn't connected; the same numbers to set there for a real shop
               "policy": {"advance_paise": 5000, "booking_fee_paise": 500, "cancel_fee_paise": 2000},
               # chairs, and services a chair does in an hour: the busy-hours chart shows how full the chairs are
               "capacity": {"chairs": 2, "per_chair_hour": 2}},
    "bakery": {"name": "Sample Bakery", "kind": "bakery", "emoji": "🎂", "tagline": "Voice for bakeries",
               "examples": [["Record a sale", "mooru puff eradu tea 90 cash"],
                            ["Add stock", "Received 40 puff at 9 each"],
                            ["Ask what sells", "What made me the most money this month?"]],
               "placeholder": "e.g. 4 puff 2 tea, 110 cash",
               "policy": {"advance_pct": 30, "booking_fee_paise": 500, "cancel_fee_paise": 5000}},
    "fresh": {"name": "Sample Fresh", "kind": "fresh", "emoji": "🥬", "tagline": "Voice for vegetable shops",
              "examples": [["Record a sale", "ondu kg tomato ardha kg beans 65 UPI"],
                           ["Close the day", "Close the day"],
                           ["Tomorrow's order", "What should I order for tomorrow?"]],
              "placeholder": "e.g. 1 kg tomato, 30 cash"},
}
DEFAULT = "kirana"


def sample(key: str):
    from . import db
    from .fresh import FRESH
    return {"kirana": db.SAMPLE, "barber": BARBER, "bakery": BAKERY, "fresh": FRESH}[key]


def rupees(paise: int) -> str:
    return f"₹{paise / 100:,.0f}"


def policy_lines(kind: str, p: dict) -> list[str]:
    """The advance policy as short lines for the page."""
    out = []
    if kind == "bakery" and p.get("advance_pct"):
        out.append(f"{p['advance_pct']}% advance to confirm a cake order, the rest at pickup")
    elif p.get("advance_paise"):
        out.append(f"{rupees(p['advance_paise'])} advance to hold a slot, counted in the bill")
    if p.get("booking_fee_paise"):
        out.append(f"{rupees(p['booking_fee_paise'])} booking charge")
    if p.get("cancel_fee_paise"):
        out.append(f"Customer cancels: advance back minus {rupees(p['cancel_fee_paise'])}")
    if p.get("advance_paise") or p.get("advance_pct"):
        out.append("Shop cancels: everything back. Not paid in 30 min: "
                   + ("the order lapses" if kind == "bakery" else "the slot is freed"))
    return out
