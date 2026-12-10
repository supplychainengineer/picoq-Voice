import os
import tempfile
import unittest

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

    def test_env_example_placeholders_are_not_keys(self):
        # docker compose passes a copied .env.example through as written: its placeholders must not be used as keys
        from unittest import mock
        with mock.patch.dict(os.environ, {"SARVAM_API_KEY": "your-sarvam-key-here", "ANTHROPIC_API_KEY": "your-anthropic-key-here"}):
            self.assertEqual(self.client.post("/api/tts", json={"text": "hi", "lang": "en"}).json()["error"], "key_not_set")
            keys = self.client.get("/api/status").json()["keys"]
            self.assertEqual((keys["sarvam"], keys["anthropic"]), (False, False))


if __name__ == "__main__":
    unittest.main()
