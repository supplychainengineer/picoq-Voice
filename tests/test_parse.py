import json
import os
import tempfile
import unittest
from unittest import mock

os.environ["PICOQ_DB"] = tempfile.mkdtemp() + "/t.db"

from fastapi.testclient import TestClient  # noqa: E402

from app import db, lang, parse  # noqa: E402
from app.main import app  # noqa: E402


class Numbers(unittest.TestCase):
    def test_spoken_numbers_in_three_languages(self):
        for words, value in [("eradu", 2), ("ರೆಂಡು", None), ("రెండు", 2), ("दो", 2), ("ippattu", 20), ("iravai", 20), ("bees", 20)]:
            self.assertEqual(lang.number(words), value, words)
        self.assertEqual(lang.combine([100, 90]), 190)          # nooru tombattu / vanda tombhai
        self.assertEqual(lang.combine([2, 100]), 200)           # eradu nooru
        self.assertEqual(lang.combine([1.5, 100]), 150)         # dedh sau
        self.assertEqual(lang.combine([400, 75]), 475)          # ನಾನೂರ ಎಪ್ಪತ್ತೈದು
        self.assertEqual(lang.combine([2, 1000, 500]), 2500)    # eradu saavira ainooru

    def test_language_from_script_or_words(self):
        self.assertEqual(lang.detect_lang("ಎರಡು ಕೋಲ್ಗೇಟ್"), "kn")
        self.assertEqual(lang.detect_lang("రెండు కోల్గేట్"), "te")
        self.assertEqual(lang.detect_lang("दो कोलगेट"), "hi")
        self.assertEqual(lang.detect_lang("rendu colgate oka lux"), "te")


class Understanding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        cls.client = TestClient(app)

    def ask(self, text, code=""):
        r = self.client.post("/api/understand", json={"text": text, "lang": code})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_sale_in_kannada_letters_with_total_and_upi(self):
        out = self.ask("eradu Colgate ondu Lux 475 UPI")
        self.assertEqual(out["intent"], "sale")
        self.assertEqual([(l["name"], l["qty"]) for l in out["lines"]], [("Colgate Charcoal 240g", 2), ("Lux Soap 75g", 1)])
        self.assertEqual((out["payment"], out["total"], out["said_total"]), ("UPI", 475, 475))
        self.assertNotIn("mismatch", out)

    def test_total_that_does_not_add_up_is_questioned(self):
        out = self.ask("do Colgate ek Lux total 455 cash")
        self.assertEqual(out["lang"], "hi")
        self.assertEqual(out["mismatch"], {"calc": 475, "said": 455})
        self.assertIn("₹475", out["reply"])

    def test_kannada_script_from_the_mic(self):
        # what Chrome writes when it listens in Kannada (kn-IN)
        out = self.ask("ಎರಡು ಕೋಲ್ಗೇಟ್ ಒಂದು ಲಕ್ಸ್ ನಾನೂರ ಎಪ್ಪತ್ತೈದು ಯುಪಿಐ", "kn")
        self.assertEqual([(l["name"], l["qty"]) for l in out["lines"]], [("Colgate Charcoal 240g", 2), ("Lux Soap 75g", 1)])
        self.assertEqual(out["said_total"], 475)
        self.assertIn("ಒಟ್ಟು", out["reply"])

    def test_sentence_ending_from_sarvam(self):
        # Sarvam ends a sentence with a full stop: "ಯುಪಿಐ." is still UPI; 82.5 keeps its decimal point
        out = self.ask("ಎರಡು ಕೋಲ್ಗೇಟ್ ಒಂದು ಲಕ್ಸ್ ನಾನೂರ ಎಪ್ಪತ್ತೈದು ರೂಪಾಯಿ ಯುಪಿಐ.", "kn")
        self.assertEqual((out["payment"], out["said_total"], len(out["lines"])), ("UPI", 475, 2))
        self.assertEqual(self.ask("Received 10 Colgate at 82.5 each.")["lines"][0]["unit_cost"], 82.5)

    def test_small_talk_is_answered(self):
        for text, kind, code in [("hello", "chat_greet", "en"), ("ನಮಸ್ಕಾರ", "chat_greet", "kn"), ("namaskaram", "chat_greet", "te"),
                                 ("kaise ho", "chat_how", "hi"), ("ಹೇಗಿದ್ದೀರಾ", "chat_how", "kn"), ("thank you", "chat_thanks", "en"),
                                 ("ధన్యవాదాలు", "chat_thanks", "te"), ("bye", "chat_bye", "en"), ("what can you do", "chat_help", "en")]:
            out = self.ask(text)
            self.assertEqual((out["intent"], out["lang"]), (kind, code), text)
            self.assertTrue(out["reply"], text)
        # a greeting before a sale is skipped, and the sale still works
        sale = self.ask("hello, eradu Colgate ondu Lux 475 UPI")
        self.assertEqual([l["name"] for l in sale["lines"]], ["Colgate Charcoal 240g", "Lux Soap 75g"])
        self.assertEqual(self.ask("ಮಾಡ್ತೀರಾ ಹಲೋ 2 lux")["intent"], "sale")   # numbers in it: a sale, not small talk
        other = self.ask("kya chal raha hai")
        self.assertEqual((other["intent"], other["lang"]), ("chat_other", "hi"))
        self.assertEqual(self.ask("2 zebracorn")["lines"][0]["status"], "unknown")   # with a number: offer a new product

    def test_every_reply_also_in_english(self):
        # for browsers with no Kannada or Telugu voice, the same reply in English is spoken
        kn = self.ask("ಎರಡು ಕೋಲ್ಗೇಟ್ ಒಂದು ಲಕ್ಸ್", "kn")
        self.assertIn("ಒಟ್ಟು", kn["reply"])
        self.assertEqual(kn["reply_en"], "Total ₹475. Save?")
        self.assertTrue(self.ask("ಯಾವುದು ಮಾರಾಟವಾಗಿಲ್ಲ", "kn")["reply_en"].endswith("is stuck in them."))
        self.assertEqual(self.ask("hello")["reply_en"], self.ask("hello")["reply"])

    def test_native_script_sale(self):
        out = self.ask("రెండు కోల్గేట్, ఒక లక్స్")
        self.assertEqual(out["lang"], "te")
        self.assertEqual([l["qty"] for l in out["lines"]], [2, 1])
        self.assertTrue(all(l["status"] == "matched" for l in out["lines"]))

    def test_stock_in_three_ways(self):
        for text in ("Received 20 Colgate at 82 each", "Colgate ippattu bandide, 82 rupees", "Bees Colgate aaye, 82 wala"):
            out = self.ask(text)
            self.assertEqual(out["intent"], "stock_in", text)
            l = out["lines"][0]
            self.assertEqual((l["name"], l["qty"], l["unit_cost"]), ("Colgate Charcoal 240g", 20, 82), text)

    def test_misheard_word_matched_unclear_and_unknown(self):
        self.assertEqual(self.ask("2 colget")["lines"][0]["status"], "matched")
        unknown = self.ask("3 zebracorn")["lines"][0]
        self.assertEqual(unknown["status"], "unknown")

    def test_vegetables_not_in_the_shop_are_not_guessed_as_other_products(self):
        # "ಹುರುಳಿಕಾಯಿ" (beans) used to offer Himalaya face wash: Kannada vowel signs made the two look alike
        for said in ("1 ಹುರುಳಿಕಾಯಿ", "2 ಟೊಮೆಟೊ", "1 ಬಾಳೆಹಣ್ಣು", "1 beans"):
            line = self.ask(said, "kn")["lines"][0]
            self.assertEqual(line["status"], "unknown", (said, line))
            self.assertNotIn("Himalaya Neem Face Wash 150ml", [o["name"] for o in line["options"]], said)
        for said, name in (("1 ಮ್ಯಾಗೀ", "Maggi 70g"), ("1 ಕೊಲ್ಗೇಟ್", "Colgate Charcoal 240g"), ("1 ಸಕರೆ", "Sugar 1kg")):
            line = self.ask(said, "kn")["lines"][0]
            self.assertEqual((line["status"], line["name"]), ("matched", name), said)

    def test_questions(self):
        profit = self.ask("What made me the most money this month?")
        self.assertEqual(profit["intent"], "ask_profit")
        self.assertTrue(profit["table"])
        stuck = self.ask("ಯಾವುದು ಮಾರಾಟವಾಗಿಲ್ಲ")
        self.assertEqual(stuck["intent"], "ask_stuck")
        self.assertIn("Head & Shoulders 340ml", [r["name"] for r in stuck["table"]])
        self.assertEqual(self.ask("what should I reorder")["intent"], "ask_reorder")
        self.assertEqual(self.ask("aaj kitna becha")["intent"], "ask_today")

    def test_save_undo_and_learn(self):
        out = self.ask("2 Lux 70 cash")
        before = self.client.get("/api/products").json()["products"]
        lux = next(p for p in before if p["name"] == "Lux Soap 75g")
        saved = self.client.post("/api/save", json={"kind": "sale", "payment": "cash", "lines": [
            {"product_id": l["product_id"], "qty": l["qty"]} for l in out["lines"]]}).json()
        self.assertEqual(saved["stock"]["Lux Soap 75g"], lux["stock"] - 2)
        self.client.post("/api/undo", json={"entry_id": saved["entry_id"]})
        after = next(p for p in self.client.get("/api/products").json()["products"] if p["name"] == "Lux Soap 75g")
        self.assertEqual(after["stock"], lux["stock"])
        self.client.post("/api/learn", json={"heard": "loxu", "product_id": lux["id"]})
        self.assertEqual(self.ask("2 loxu")["lines"][0]["name"], "Lux Soap 75g")

    def test_clear_stuck_shampoo_keeps_margin(self):
        out = self.ask("Clear the shampoos")
        self.assertEqual(out["intent"], "clear")
        d = out["deal"]
        self.assertEqual(d["name"], "Head & Shoulders 340ml")
        self.assertGreaterEqual(d["price"], 380 * 1.05)

    def test_dashboard_has_the_four_areas(self):
        a = self.client.get("/api/dashboard").json()["areas"]
        occ = a["occupancy"]
        self.assertEqual(occ["unit"], "bills")
        self.assertEqual([h["hour"] for h in occ["hours"]], list(range(8, 21)))
        self.assertIsNotNone(occ["peak"])
        self.assertGreater(a["inventory"]["items"], 0)
        self.assertEqual(a["inventory"]["low"], len(a["sourcing"]["buy"]))
        for b in a["sourcing"]["buy"]:
            self.assertGreater(b["qty"], 0)
        self.assertEqual(a["sourcing"]["total"], sum(b["cost"] for b in a["sourcing"]["buy"]))

    def test_dashboard_reflects_the_confirmed_sale_total_and_undo(self):
        before = self.client.get("/api/dashboard").json()
        draft = self.ask("do Colgate ek Lux total 455 cash")
        saved = self.client.post("/api/save", json={
            "kind": "sale", "total": draft["mismatch"]["said"], "payment": "cash",
            "lines": [{"product_id": line["product_id"], "qty": line["qty"]} for line in draft["lines"]],
        })
        self.assertEqual(saved.status_code, 200)
        entry_id = saved.json()["entry_id"]
        try:
            dashboard = self.client.get("/api/dashboard").json()
            self.assertEqual(len(dashboard["days"]), 7)
            self.assertEqual(dashboard["today"]["revenue"], before["today"]["revenue"] + 455)
            self.assertEqual(dashboard["today"]["items"], before["today"]["items"] + 3)
            self.assertEqual(dashboard["today"]["bills"], before["today"]["bills"] + 1)
            self.assertEqual(dashboard["days"][-1]["revenue"], dashboard["today"]["revenue"])
            self.assertEqual(dashboard["recent"][0]["id"], entry_id)
            self.assertEqual(dashboard["recent"][0]["total"], 455)
            today = self.client.get("/api/insights/today").json()["table"][0]
            self.assertEqual(today["sales"], dashboard["today"]["revenue"])
            self.assertEqual(today["profit"], dashboard["today"]["profit"])
        finally:
            self.client.post("/api/undo", json={"entry_id": entry_id})
        self.assertEqual(self.client.get("/api/dashboard").json(), before)

    def test_keys_not_set(self):
        r = self.client.post("/api/tts", json={"text": "hi", "lang": "en"})
        self.assertEqual(r.json()["error"], "key_not_set")
        self.assertEqual(self.client.get("/api/status").json()["keys"]["sarvam"], False)


class ThreeShops(unittest.TestCase):
    """One Picoq, three businesses: the kirana, a barber and a bakery each keep their own book."""

    @classmethod
    def setUpClass(cls):
        db.init()
        cls.c = TestClient(app)

    def ask(self, store, text):
        return self.c.post("/api/understand", json={"text": text}, headers={"X-Picoq-Store": store}).json()

    def test_close_the_day_is_asked_in_four_languages(self):
        for text in ("close the day", "What should I order for tomorrow?", "today's summary", "ನಾಳೆಗೆ ಏನು ತರಿಸಬೇಕು",
                     "ಇವತ್ತಿನ ಲೆಕ್ಕ", "రేపటికి ఏం తెప్పించాలి", "ఈరోజు లెక్క", "कल के लिए क्या मँगाना है", "आज का हिसाब"):
            self.assertEqual(parse.intent(text), "ask_close", text)
        self.assertEqual(parse.intent("what should I reorder"), "ask_reorder")
        self.assertEqual(parse.intent("1 kg tomato"), "sale")

    def test_fresh_shop_briefing_orders_for_tomorrow_and_shows_the_saving(self):
        r = self.ask("fresh", "close the day")
        self.assertEqual(r["intent"], "ask_close")
        self.assertIn("tomorrow", r["reply"].lower())
        brief = self.c.get("/api/insights/close", headers={"X-Picoq-Store": "fresh"}).json()
        self.assertTrue(brief["order"], brief)
        for row in brief["order"]:
            self.assertGreater(row["qty"], 0)
            self.assertGreater(row["cost"], 0)
        self.assertEqual(brief["order_total"], sum(r["cost"] for r in brief["order"]))
        out = brief["outcome"]
        self.assertGreater(out["waste_actual"], out["waste_picoq"])   # the gut-feel shop threw more away
        self.assertGreater(out["saved_month"], 0)                     # and that's after the sales a lean order misses
        self.assertEqual(self.ask("fresh", "ondu kg tomato ardha kg beans 65 UPI")["lines"][1]["name"], "Beans")
        self.assertEqual(self.ask("fresh", "1 kg ಹುರುಳಿಕಾಯಿ")["lines"][0]["name"], "Beans")

    def test_spoiled_stock_is_written_off(self):
        h = {"X-Picoq-Store": "fresh"}
        tomato = next(p for p in self.c.get("/api/products", headers=h).json()["products"] if p["name"] == "Tomato")
        r = self.c.post("/api/waste", json={"product_id": tomato["id"], "qty": 1}, headers=h).json()
        self.assertEqual((r["name"], r["qty"], r["value"]), ("Tomato", 1, 20))
        after = next(p for p in self.c.get("/api/products", headers=h).json()["products"] if p["name"] == "Tomato")
        self.assertEqual(after["stock"], tomato["stock"] - 1)

    def test_barber_occupancy_is_chairs_full(self):
        occ = self.c.get("/api/dashboard", headers={"X-Picoq-Store": "barber"}).json()["areas"]["occupancy"]
        self.assertEqual(occ["unit"], "services")
        self.assertEqual(occ["per_day"], occ["per_hour"] * 13)
        self.assertTrue(0 < occ["typical_pct"] <= 100)

    def test_each_shop_understands_its_own_words(self):
        r = self.ask("barber", "eradu cutting ondu shave 250 UPI")
        self.assertEqual([(l["name"], l["qty"]) for l in r["lines"]], [("Haircut", 2), ("Shave", 1)])
        r = self.ask("bakery", "mooru puff eradu tea 90 cash")
        self.assertEqual([(l["name"], l["qty"]) for l in r["lines"]], [("Veg Puff", 3), ("Tea", 2)])
        kirana = [l.get("name") for l in self.ask("kirana", "eradu cutting").get("lines", [])]
        self.assertNotIn("Haircut", kirana)                                    # the kirana doesn't sell haircuts

    def test_books_are_separate_and_services_have_no_stock_alerts(self):
        before = self.c.get("/api/status", headers={"X-Picoq-Store": "kirana"}).json()["products"]
        self.c.post("/api/products", json={"name": "Hot Towel", "price": 30, "category": "service"},
                    headers={"X-Picoq-Store": "barber"})
        self.assertEqual(self.c.get("/api/status", headers={"X-Picoq-Store": "kirana"}).json()["products"], before)
        stuck = self.c.get("/api/insights/stuck", headers={"X-Picoq-Store": "barber"}).json()
        self.assertFalse(any(r["name"] in ("Haircut", "Facial", "Hot Towel") for r in stuck.get("table", [])))
        self.assertEqual(self.c.get("/api/shop", headers={"X-Picoq-Store": "bakery"}).json()["name"], "Sample Bakery")
        self.assertEqual(self.c.get("/api/shop", headers={"X-Picoq-Store": "nonsense"}).json()["name"], "Sample Kirana")

    def test_switcher_shows_booking_policy_and_live_times(self):
        s = self.c.get("/api/stores", headers={"X-Picoq-Store": "barber"}).json()
        self.assertEqual([x["key"] for x in s["stores"]], ["kirana", "barber", "bakery", "fresh"])
        self.assertFalse(s["online"]["live"])
        self.assertIn("₹50 advance to hold a slot, counted in the bill", s["online"]["policy"])
        self.assertIsNone(self.c.get("/api/stores").json()["online"])          # a kirana takes no bookings
        live = {"barbers": [{"name": "Style Cut", "advance_paise": 5000, "booking_fee_paise": 500, "cancel_fee_paise": 2000,
                             "open_times": [{"label": "Mon 14 Dec, 10:00 am"}], "book_on_whatsapp": "https://wa.me/91900?text=haircut"}],
                "bakeries": [], "how_to_book": "Open the WhatsApp link"}
        with mock.patch("app.localbiz.public", return_value=live):
            o = self.c.get("/api/stores", headers={"X-Picoq-Store": "barber"}).json()["online"]
            self.assertEqual((o["live"], o["shop"], o["open_times"]), (True, "Style Cut", ["Mon 14 Dec, 10:00 am"]))
            self.assertTrue(o["book_url"].startswith("https://wa.me/"))
            r = self.c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                          "params": {"name": "barber_times", "arguments": {}}}).json()
            self.assertEqual(r["result"]["structuredContent"]["barbers"][0]["name"], "Style Cut")
        r = self.c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                      "params": {"name": "bakery_cakes", "arguments": {}}}).json()
        self.assertFalse(r["result"]["structuredContent"]["available"])

    def test_book_page_is_readable_by_search(self):
        live = {"barbers": [{"name": "Style Cut", "address": "BH Road", "policy": "₹50 advance to confirm.",
                             "open_times": [{"label": "Mon 14 Dec, 10:00 am"}], "book_on_whatsapp": "https://wa.me/91900?text=haircut",
                             "book_online": "https://local.example/go/barber/1"}],
                "bakeries": [{"name": "Sri Bakery", "address": "Gandhi Circle", "policy": "30% advance.", "order_hours_ahead": 4,
                              "cakes_per_kg": [{"name": "Honey Cake", "tier": "normal", "price_paise": 38000}],
                              "order_on_whatsapp": "https://wa.me/91900?text=cake", "order_online": "https://local.example/go/bakery/2"}]}
        with mock.patch("app.localbiz.public", return_value=live):
            page = self.c.get("/book").text
        for text in ("Style Cut", "Mon 14 Dec, 10:00 am", "HairSalon", "ReserveAction", "Honey Cake (normal): ₹380 per kg",
                     "OrderAction", "https://local.example/go/bakery/2", "https://local.example/go/barber/1"):
            self.assertIn(text, page)
        self.assertIn("/book", self.c.get("/llms.txt").text)
        self.assertIn("/book</loc>", self.c.get("/sitemap.xml").text)


if __name__ == "__main__":
    unittest.main()


class OffScript(unittest.TestCase):
    """What a visitor might say without a script: answered right, or said plainly that it isn't kept, never a wrong card."""

    @classmethod
    def setUpClass(cls):
        cls.c = TestClient(app)
        cls.c.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.c.__exit__(None, None, None)

    def ask(self, text, code="en"):
        return self.c.post("/api/understand", json={"text": text, "lang": code}).json()

    def test_a_question_about_one_product_is_answered_not_made_a_sale(self):
        for text, code in [("how much Colgate do I have", "en"), ("ಕೋಲ್ಗೇಟ್ ಎಷ್ಟು ಇದೆ", "kn"), ("Colgate kitna hai", "hi"),
                           ("కోల్గేట్ ఎన్ని ఉన్నాయి", "te"), ("stock of colgate", "en"), ("what is the price of colgate", "en")]:
            out = self.ask(text, code)
            self.assertEqual(out["intent"], "ask_stock", text)
            self.assertEqual(out["table"][0]["name"], "Colgate Charcoal 240g", text)

    def test_sales_for_yesterday_a_week_or_a_month(self):
        self.assertEqual(self.ask("total sales yesterday")["reply"].split(":")[0], "Yesterday")
        self.assertEqual(self.ask("what's my profit this week")["reply"].split(":")[0], "Last 7 days")
        self.assertEqual(self.ask("pichle mahine kitna munafa hua", "hi")["intent"], "ask_period")
        self.assertEqual(self.ask("ನಿನ್ನೆ ಲಾಭ ಎಷ್ಟು", "kn")["intent"], "ask_period")
        self.assertEqual(self.ask("What made me the most money this month?")["intent"], "ask_profit")   # a ranking, not a total

    def test_best_seller_and_running_low(self):
        self.assertEqual(self.ask("best selling item")["intent"], "ask_best")
        for text in ("which items are low on stock", "kya khatam hone wala hai", "what do I have to reorder"):
            self.assertEqual(self.ask(text)["intent"], "ask_reorder", text)

    def test_credit_is_never_recorded_as_a_sale(self):
        for text in ("who owes me money", "I gave 2 kg rice on credit to Ramesh", "Ramesh 200 udri"):
            self.assertEqual(self.ask(text)["intent"], "credit", text)

    def test_price_change_is_a_draft_until_saved(self):
        out = self.ask("change price of Lux to 40")
        self.assertEqual((out["intent"], out["name"], out["old"], out["new"]), ("price", "Lux Soap 75g", 35, 40))
        self.assertEqual(self.ask("Lux bele nalavattu maadi", "kn")["new"], 40)
        self.assertEqual(self.ask("2 colgate price 220")["intent"], "sale")            # two numbers: still a sale
        r = self.c.post(f"/api/products/{out['product_id']}/price", json={"price": 40}).json()
        self.assertEqual(r["reply"], "Lux Soap is now ₹40.")
        self.assertEqual(self.ask("1 lux")["total"], 40)
        self.c.post(f"/api/products/{out['product_id']}/price", json={"price": 35})

    def test_new_product_or_already_listed(self):
        self.assertEqual(self.ask("new item Vim bar price 10")["intent"], "product_exists")
        self.assertEqual(self.ask("add a new product Good Day biscuit price 30")["intent"], "product_exists")
        out = self.ask("add a new product Hide and Seek price 30")
        self.assertEqual((out["intent"], out["name"], out["price"]), ("new_product", "Hide And Seek", 30))

    def test_undo_words_and_impossible_numbers(self):
        self.assertEqual(self.ask("delete the last sale")["intent"], "undo")
        self.assertEqual(self.ask("0 colgate")["intent"], "unclear")
        self.assertIn("check the number", self.ask("1000000 lux")["reply"])


class NearMe(unittest.TestCase):
    """'Shops near me' by voice, and the connector AI assistants use."""

    @classmethod
    def setUpClass(cls):
        cls.c = TestClient(app)
        cls.c.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.c.__exit__(None, None, None)

    def ask(self, text, code="en", **where):
        return self.c.post("/api/understand", json={"text": text, "lang": code, **where}).json()

    def test_near_me_in_four_languages_by_type(self):
        for text, code, kind in [("where can I get milk near me", "en", "milk parlour"), ("ಹತ್ತಿರ ಪೆಟ್ರೋಲ್ ಬಂಕ್ ಎಲ್ಲಿ", "kn", "ಪೆಟ್ರೋಲ್ ಬಂಕ್"),
                                 ("దగ్గరలో బేకరీ", "te", "బేకరీ"), ("sabzi kahan milega", "hi", "सब्ज़ी की दुकान")]:
            out = self.ask(text, code)
            self.assertEqual(out["intent"], "ask_near", text)
            self.assertTrue(all(r["kind"] == kind for r in out["table"]), text)
            self.assertTrue(out["table"][0]["map"].startswith("https://maps.google.com/?q="))
        self.assertEqual(self.ask("2 colgate 1 lux")["intent"], "sale")          # sales are untouched

    def test_nearest_from_the_phone_or_from_gandhi_circle(self):
        at_bus_stand = self.ask("nearest petrol bunk", lat=13.6036, lng=77.5125)
        self.assertEqual(at_bus_stand["table"][0]["name"], "Reliance Petrol Bunk")
        self.assertFalse(at_bus_stand["from_centre"])
        nowhere = self.ask("shops near me")
        self.assertTrue(nowhere["from_centre"])
        self.assertIn("Gandhi Circle", nowhere["reply"])
        self.assertTrue(self.ask("shops near me", lat=12.97, lng=77.59)["from_centre"])   # Bengaluru: too far, town centre

    def mcp(self, method, params=None, rid=1):
        r = self.c.post("/mcp", json={"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        self.assertEqual(r.status_code, 200)
        return r.json()["result"]

    def test_connector_for_ai_assistants(self):
        self.assertEqual(self.mcp("initialize", {"protocolVersion": "2025-06-18"})["serverInfo"]["name"], "picoq-gowribidanur")
        self.assertEqual(self.c.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}).status_code, 202)
        tools = {t["name"]: t for t in self.mcp("tools/list")["tools"]}
        self.assertEqual(set(tools), {"find_shops_near", "shop_products", "search", "fetch", "shop_deals", "barber_times", "bakery_cakes"})
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools.values()))
        near = self.mcp("tools/call", {"name": "find_shops_near", "arguments": {"near": "KSRTC Bus Stand", "type": "milk", "limit": 2}})
        self.assertEqual(near["structuredContent"]["shops"][0]["name"], "Nandini Parlour, KSRTC Bus Stand")
        products = self.mcp("tools/call", {"name": "shop_products", "arguments": {"item": "colgate"}})["structuredContent"]
        self.assertEqual(products["products"][0]["product"], "Colgate Charcoal 240g")
        self.assertNotIn("cost", json.dumps(products))                       # what a customer sees, never margins
        self.c.post("/api/deals", json={"title": "Head & Shoulders 340ml", "price": 429, "product_ids": [1]})
        deals = self.mcp("tools/call", {"name": "shop_deals"})["structuredContent"]["deals"]
        self.assertEqual((deals[0]["deal"], deals[0]["price_rupees"]), ("Head & Shoulders 340ml", 429))
        self.assertEqual(self.c.get("/mcp").status_code, 405)


class AddByVoice(unittest.TestCase):
    """'ಎರಡು ಕೆಜಿ ಟೊಮೆಟೊ' -> not on the list -> 'ಸೇರಿಸಿ' opens the new product -> 'ನಲವತ್ತು' is its price."""

    def test_unit_words_in_any_script_are_units_not_names(self):
        for text in ("ಎರಡು ಕೆಜಿ ಟೊಮೆಟೊ", "రెండు కేజీ టమాట", "दो किलो टमाटर", "2 kg tomato"):
            items, _ = parse.groups(text)
            self.assertEqual((items[0]["qty"], len(items[0]["words"].split())), (2, 1), text)

    def test_add_it_is_a_yes_and_a_spoken_price_is_a_number(self):
        for text in ("ಸೇರಿಸಿ.", "add it", "జోడించండి", "जोड़ो", "haudu"):
            self.assertEqual(parse.intent(text), "yes", text)
        out = parse.understand("ನಲವತ್ತು", [], [], "kn")
        self.assertEqual(out["number"], 40)
        line = parse.understand("ಎರಡು ಕೆಜಿ ಟೊಮೆಟೊ", [], [], "kn")["lines"][0]
        self.assertEqual(line["ask_price_en"], "What’s the selling price of ಟೊಮೆಟೊ?")


class Conversational(unittest.TestCase):
    """Rules first; anything they miss goes to Claude (mocked here), which only says what was meant."""

    @classmethod
    def setUpClass(cls):
        db.init()
        cls.client = TestClient(app)

    def ask(self, text, code="kn"):
        r = self.client.post("/api/understand", json={"text": text, "lang": code})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def claude(self, meaning):
        from unittest import mock
        from app import keys
        full = {"intent": "unclear", "items": [], "total": None, "payment": "", "product": "", "price": None,
                "period": "", "near_kind": "", "reply": "", "reply_en": ""}
        if isinstance(meaning, Exception):
            fake = mock.patch.object(keys, "understand", side_effect=meaning)
        else:
            fake = mock.patch.object(keys, "understand", return_value={**full, **meaning})
        env = mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test"})
        return fake, env

    def run_with(self, meaning, text="ond nimisha aa saamaan kodi", code="kn"):
        fake, env = self.claude(meaning)
        with fake, env:
            return self.ask(text, code)

    def test_kannada_yes_and_no_words(self):
        for text in ("ಹೌದು, ಸೇರಿಸಿ.", "ಹೌದು ಸೇರಿಸಿ.", "houdu", "hodu", "ha", "hoon", "ಹೂಂ", "aytu", "ಆಯ್ತು", "save maadi", "sari maadi", "how do", "ok madi"):
            self.assertEqual(parse.intent(text), "yes", text)
        for text in ("beda", "ಬೇಡ", "illa beda", "nahi", "byada"):
            self.assertEqual(parse.intent(text), "no", text)

    def test_without_a_key_the_rules_answer(self):
        os.environ.pop("ANTHROPIC_API_KEY", None)
        out = self.ask("ond nimisha aa saamaan kodi")
        self.assertNotIn("ai", out)

    def test_a_sale_said_any_way_is_priced_from_the_list(self):
        with db.connect() as con:
            lux = next(p for p in db.products(con) if p["name"].startswith("Lux"))
        out = self.run_with({"intent": "sale", "items": [{"product": lux["name"], "qty": 2, "cost": None}]})
        self.assertEqual((out["intent"], out["lang"], out["ai"]), ("sale", "kn", True))
        self.assertEqual(out["lines"][0]["product_id"], lux["id"])
        self.assertEqual(out["total"], 2 * lux["price"])
        with db.connect() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM entries WHERE heard=?", ("ond nimisha aa saamaan kodi",)).fetchone()[0], 0)

    def test_questions_price_changes_and_places(self):
        with db.connect() as con:
            p = db.products(con)[0]
        self.assertEqual(self.run_with({"intent": "ask_stock", "product": p["name"]})["product_id"], p["id"])
        price = self.run_with({"intent": "price", "product": p["name"], "price": 99})
        self.assertEqual((price["intent"], price["new"], price["old"]), ("price", 99, p["price"]))
        self.assertEqual(self.run_with({"intent": "ask_period", "period": "week"})["intent"], "ask_period")
        self.assertEqual(self.run_with({"intent": "ask_profit"})["intent"], "ask_profit")
        near = self.run_with({"intent": "ask_near", "near_kind": "milk"})
        self.assertEqual(near["intent"], "ask_near")
        self.assertTrue(near["table"])
        self.assertEqual(self.run_with({"intent": "yes"})["intent"], "yes")

    def test_small_talk_gets_a_reply_in_their_language(self):
        out = self.run_with({"intent": "chat", "reply": "ನಾನು ಚೆನ್ನಾಗಿದ್ದೀನಿ! ಇವತ್ತು ಏನು ಮಾರಿದ್ರಿ?", "reply_en": "I'm well! What did you sell today?"})
        self.assertEqual((out["intent"], out["reply_en"]), ("chat", "I'm well! What did you sell today?"))

    def test_made_up_products_and_failures_fall_back_to_the_rules(self):
        os.environ.pop("ANTHROPIC_API_KEY", None)
        rules = self.ask("ond nimisha aa saamaan kodi")
        for meaning in ({"intent": "sale", "items": [{"product": "Unicorn Milk", "qty": 2, "cost": None}]},
                        {"intent": "price", "product": "Unicorn Milk", "price": 5},
                        {"intent": "ask_stock", "product": "Unicorn Milk"},
                        {"intent": "unclear"}, RuntimeError("timeout")):
            out = self.run_with(meaning)
            self.assertNotIn("ai", out, meaning)
            self.assertEqual(out["intent"], rules["intent"], meaning)


class FreshScript(unittest.TestCase):
    def test_page_asks_for_the_current_script(self):
        client = TestClient(app)
        r = client.get("/")
        self.assertEqual(r.headers["cache-control"], "no-cache")
        self.assertRegex(r.text, r'/static/app\.js\?v=\d+"')
        self.assertEqual(client.head("/").status_code, 200)     # Render's check no longer logs 405


class RandomProducts(unittest.TestCase):
    """Judges ask for things the shop doesn't list: say so plainly, never treat the question as a product."""

    @classmethod
    def setUpClass(cls):
        db.init()
        cls.client = TestClient(app)

    def ask(self, text, code="en"):
        return self.client.post("/api/understand", json={"text": text, "lang": code}).json()

    def test_questions_about_unlisted_products(self):
        for text, code, name in (("do you have iPhone", "en", "Iphone"), ("is Horlicks in stock", "en", "Horlicks"),
                                 ("ಹಾರ್ಲಿಕ್ಸ್ ಇದೆಯಾ", "kn", "ಹಾರ್ಲಿಕ್ಸ್"), ("Horlicks hai kya", "hi", "Horlicks")):
            out = self.ask(text, code)
            self.assertEqual((out["intent"], out["name"]), ("not_listed", name), text)
        self.assertEqual(self.ask("is Maggi available")["intent"], "ask_stock")

    def test_selling_an_unlisted_product_is_not_a_product_called_sell(self):
        line = self.ask("sell 1 iPhone")["lines"][0]
        self.assertEqual(line["heard"], "iphone")

    def test_a_kind_of_shop_not_listed_says_so(self):
        self.assertTrue(self.ask("medical shop near me")["reply"].startswith("I don’t have medical shops listed yet."))
        self.assertTrue(self.ask("shops near me")["reply"].startswith("Nearest shops"))
        self.assertTrue(self.ask("ಹತ್ತಿರ ಅಂಗಡಿ ಎಲ್ಲಿದೆ", "kn")["reply"].startswith("ಹತ್ತಿರದ ಅಂಗಡಿಗಳು"))


class VoiceFirstUX(unittest.TestCase):
    """What the voice-first screen relies on: the said amount, one save per draft, shop open/closed, stock overview."""

    @classmethod
    def setUpClass(cls):
        db.init()
        cls.client = TestClient(app)

    def ask(self, text):
        return self.client.post("/api/understand", json={"text": text, "lang": "en"}).json()

    def stock(self, name):
        return next(p["stock"] for p in self.client.get("/api/products").json()["products"] if p["name"] == name)

    def test_a_sale_said_with_its_amount_keeps_that_amount(self):
        out = self.ask("Sold two Maggi packets for thirty rupees")
        self.assertEqual((out["intent"], out["total"], out["lines"][0]["qty"]), ("sale", 30, 2))

    def test_a_pack_size_is_not_the_bill_amount(self):
        self.assertEqual(self.ask("2 Lux Soap 75g, 1 Parle-G 100g")["total"], 80)
        self.assertEqual(self.ask("2 Lux 75")["total"], 75)

    def test_the_same_draft_is_saved_once_however_often_it_is_sent(self):
        out = self.ask("1 Maggi")
        line = out["lines"][0]
        body = {"client_id": "draft-test-1", "kind": "sale", "lines": [{"product_id": line["product_id"], "qty": 1, "unit_price": line["unit_price"]}]}
        before = self.stock("Maggi 70g")
        first = self.client.post("/api/save", json=body).json()
        again = self.client.post("/api/save", json=body).json()
        self.assertEqual(first["entry_id"], again["entry_id"])
        self.assertTrue(again["duplicate"])
        self.assertEqual(self.stock("Maggi 70g"), before - 1)
        bad = self.client.post("/api/save", json={**body, "client_id": "no spaces allowed"})
        self.assertEqual(bad.status_code, 422)

    def test_shop_open_and_closed_is_kept(self):
        self.assertTrue(self.client.get("/api/shop").json()["open"])
        self.assertFalse(self.client.post("/api/shop", json={"open": False}).json()["open"])
        self.assertFalse(self.client.get("/api/shop").json()["open"])
        self.client.post("/api/shop", json={"open": True})

    def test_dashboard_lists_low_stock_and_when_stock_last_changed(self):
        d = self.client.get("/api/dashboard").json()
        self.assertLessEqual(len(d["low_stock"]), 3)
        for p in d["low_stock"]:
            self.assertEqual(set(p), {"name", "stock", "days_left"})
        self.assertIn("stock_updated", d)


class BillAtTheCounter(unittest.TestCase):
    """After a sale, "how much should they pay?" is the bill, not a product called "should they pay"."""

    @classmethod
    def setUpClass(cls):
        db.init()
        cls.client = TestClient(app)

    def ask(self, text, code="", before=""):
        return self.client.post("/api/understand", json={"text": text, "lang": code, "before": before}).json()

    def test_asking_what_to_pay_is_the_bill(self):
        for text in ("ಈಗ ಇವರು ಎಷ್ಟು ಪೇ ಮಾಡಬೇಕು?", "how much should he pay now", "ಎಷ್ಟು ಆಯ್ತು", "kitna hua", "ఎంత ఇవ్వాలి"):
            self.assertEqual(self.ask(text)["intent"], "ask_bill", text)
        for text, kind in (("how much did I sell today", "ask_today"), ("total sales this week", "ask_period"),
                           ("how much Colgate do I have", "ask_stock"), ("do you have Horlicks", "not_listed")):
            self.assertEqual(self.ask(text, "en")["intent"], kind, text)

    def test_the_bill_is_the_last_sale_recorded(self):
        line = self.ask("1 Maggi", "en")["lines"][0]
        self.client.post("/api/save", json={"kind": "sale", "total": 15, "lines": [
            {"product_id": line["product_id"], "qty": 1, "unit_price": line["unit_price"]}]})
        out = self.ask("ಈಗ ಇವರು ಎಷ್ಟು ಪೇ ಮಾಡಬೇಕು?", "kn")
        self.assertEqual(out["reply"], "ಈ ಬಿಲ್: 1 Maggi 70g, ₹15.")
        self.assertEqual(out["reply_en"], "This bill: 1 Maggi 70g, ₹15.")

    def test_a_long_question_is_not_taken_for_a_product_name(self):
        self.assertNotEqual(self.ask("is there anything else my customer wants today", "en")["intent"], "not_listed")

    def test_claude_hears_what_picoq_said_before(self):
        from unittest import mock
        from app import keys
        seen = {}

        def meaning(text, names, kinds, before=""):
            seen["before"] = before
            return {"intent": "unclear", "items": [], "total": None, "payment": "", "product": "", "price": None,
                    "period": "", "near_kind": "", "reply": "", "reply_en": ""}
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test"}), mock.patch.object(keys, "understand", side_effect=meaning):
            self.ask("blorp flim", "en", before="2 Maggi, ₹30. Confirm?")
        self.assertEqual(seen["before"], "2 Maggi, ₹30. Confirm?")


class AgentsSeeTheShop(unittest.TestCase):
    """picoq.shop/store, /store.json, /llms.txt and /mcp: live prices, availability and open/closed; never cost."""

    @classmethod
    def setUpClass(cls):
        db.init()
        cls.c = TestClient(app)

    def test_store_json_is_live_and_has_no_cost(self):
        self.c.post("/api/shop", json={"open": False})
        data = self.c.get("/store.json?item=maggi").json()
        self.assertFalse(data["open_now"])
        self.assertEqual(data["products"][0]["product"], "Maggi 70g")
        self.assertIn(data["products"][0]["availability"], {"in_stock", "few_left", "out_of_stock"})
        for word in ("cost", "profit", "margin", '"stock":'):
            self.assertNotIn(word, json.dumps(data))
        self.c.post("/api/shop", json={"open": True})
        self.assertTrue(self.c.get("/store.json").json()["open_now"])

    def test_a_sale_changes_what_agents_see(self):
        line = self.c.post("/api/understand", json={"text": "1 Fortune Sunflower Oil", "lang": "en"}).json()["lines"][0]
        stock = next(p["stock"] for p in self.c.get("/api/products").json()["products"] if p["id"] == line["product_id"])
        self.c.post("/api/save", json={"kind": "sale", "lines": [{"product_id": line["product_id"], "qty": stock, "unit_price": line["unit_price"]}]})
        oil = self.c.get(f"/store.json?item={line['name'].split()[0]}").json()["products"]
        self.assertEqual(next(p for p in oil if p["product"] == line["name"])["availability"], "out_of_stock")

    def test_page_carries_schema_org_offers(self):
        page = self.c.get("/store").text
        ld = json.loads(page.split('<script type="application/ld+json">')[1].split("</script>")[0])
        self.assertEqual(ld["@type"], "GroceryStore")
        offer = ld["hasOfferCatalog"]["itemListElement"][0]
        self.assertEqual(offer["priceCurrency"], "INR")
        self.assertTrue(offer["availability"].startswith("https://schema.org/"))
        self.assertIn('rel="canonical" href="https://picoq.shop/store"', page)
        self.assertNotIn("cost", page.lower())

    def test_llms_txt_sitemap_and_robots(self):
        self.assertIn("https://picoq.shop/mcp", self.c.get("/llms.txt").text)
        self.assertIn("<loc>https://picoq.shop/store</loc>", self.c.get("/sitemap.xml").text)
        self.assertIn("Disallow: /api/", self.c.get("/robots.txt").text)

    def test_owner_product_list_has_no_cost(self):
        self.assertTrue(all("cost" not in p for p in self.c.get("/api/products").json()["products"]))

    def test_connector_reports_open_and_availability(self):
        r = self.c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                      "params": {"name": "shop_products", "arguments": {"item": "colgate"}}}).json()["result"]
        out = r["structuredContent"]
        self.assertIn("open_now", out)
        self.assertIn("availability", out["products"][0])
        self.assertEqual(out["page"], "https://picoq.shop/store")


class StoreSubdomain(unittest.TestCase):
    """store.picoq.si: only the public shop is served there, ChatGPT-style search/fetch work, and changes ping IndexNow."""

    @classmethod
    def setUpClass(cls):
        db.init()
        cls.env = mock.patch.dict(os.environ, {"PICOQ_PUBLIC_URL": "https://store.picoq.si", "INDEXNOW_KEY": "abc123def456"})
        cls.env.start()
        cls.c = TestClient(app)
        cls.store = TestClient(app, base_url="https://store.picoq.si")

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()

    def test_public_address_serves_only_the_store(self):
        home = self.store.get("/")
        self.assertIn('<script type="application/ld+json">', home.text)
        self.assertIn('href="https://store.picoq.si/store"', home.text)
        for path in ("/api/dashboard", "/api/products", "/static/app.js", "/api/insights/profit"):
            self.assertEqual(self.store.get(path).status_code, 404, path)
        self.assertEqual(self.store.post("/api/shop", json={"open": False}).status_code, 404)
        self.assertEqual(self.store.get("/store.json").status_code, 200)
        self.assertEqual(self.store.get("/robots.txt").text.splitlines()[:2], ["User-agent: *", "Allow: /"])
        self.assertEqual(self.store.get("/abc123def456.txt").text, "abc123def456")
        self.assertEqual(self.store.get("/wrong.txt").status_code, 404)
        self.assertIn("<lastmod>", self.store.get("/sitemap.xml").text)
        # the owner's own address still has everything
        self.assertEqual(self.c.get("/api/dashboard").status_code, 200)
        self.assertIn("Disallow: /api/", self.c.get("/robots.txt").text)

    def test_search_and_fetch_for_chatgpt(self):
        def call(name, args):
            return self.store.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                 "params": {"name": name, "arguments": args}}).json()["result"]["structuredContent"]
        hits = call("search", {"query": "maggi noodles"})["results"]
        self.assertTrue(hits[0]["id"].startswith("product:Maggi"))
        item = call("fetch", {"id": hits[0]["id"]})
        self.assertIn("₹", item["text"])
        self.assertIn(item["metadata"]["availability"], {"in_stock", "few_left", "out_of_stock"})
        self.assertNotIn("cost", json.dumps(item))

    def test_owner_changes_ping_search_engines_once_per_window(self):
        from app import storefront
        with mock.patch.object(storefront.threading, "Timer") as timer:
            storefront._ping["timer"] = None
            self.c.post("/api/shop", json={"open": True})
            self.c.post("/api/shop", json={"open": True})
            self.c.post("/api/understand", json={"text": "1 Maggi", "lang": "en"})
        self.assertEqual(timer.call_count, 1)                     # throttled, and asking questions isn't a change
        storefront._ping["timer"] = None
        with mock.patch.object(storefront.urllib.request, "urlopen") as sent:
            storefront._send_ping()
        body = json.loads(sent.call_args[0][0].data)
        self.assertEqual((body["host"], body["key"]), ("store.picoq.si", "abc123def456"))
        self.assertIn("https://store.picoq.si/store", body["urlList"])
