"""Off-script sentences, the way people really talk at a counter (and the way mentors will test it).
Each was wrong once: a question turned into a sale, a filler word into a product, a pack size into a quantity."""
import os
import tempfile
import unittest

os.environ.setdefault("PICOQ_DB", tempfile.mkdtemp() + "/t.db")

from app import db, parse  # noqa: E402


class OffScript(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        with db.connect() as con:
            cls.products, cls.aliases = db.products(con), db.aliases(con)

    def said(self, text):
        return parse.understand(text, self.products, self.aliases)

    def lines(self, text):
        out = self.said(text)
        return out["intent"], [(l["qty"], l.get("name") or l["heard"]) for l in out.get("lines", [])]

    def test_questions_about_one_product_are_not_sales(self):
        for text, name in [("how many lux left", "Lux Soap 75g"), ("price of colgate", "Colgate Charcoal 240g"),
                           ("is maggi available", "Maggi 70g"), ("how much stock of maggi", "Maggi 70g"),
                           ("is there any colgate", "Colgate Charcoal 240g"), ("kitne lux bache hai", "Lux Soap 75g"),
                           ("maggi eshtu ide", "Maggi 70g"), ("what is the price of head and shoulders", "Head & Shoulders 340ml")]:
            out = self.said(text)
            self.assertEqual((out["intent"], out.get("name")), ("ask_item", name), text)
        self.assertEqual(self.said("how much for 3 lux")["qty"], 3)
        self.assertEqual(self.said("price")["intent"], "unclear")       # "Which item?", not a product called "price"

    def test_counter_filler_is_not_a_product(self):
        self.assertEqual(self.lines("give me three parle g"), ("sale", [(3, "Parle-G 100g")]))
        self.assertEqual(self.lines("customer took 5 lays"), ("sale", [(5, "Lay's 52g")]))
        self.assertEqual(self.lines("add 30 lux"), ("stock_in", [(30, "Lux Soap 75g")]))
        self.assertEqual(self.lines("stock came 50 parle g at 8 each"), ("stock_in", [(50, "Parle-G 100g")]))
        self.assertEqual(self.lines("good day biscuit"), ("sale", [(1, "Good Day 100g")]))

    def test_sizes_and_weights(self):
        self.assertEqual(self.lines("two colgate 100 gram"), ("sale", [(2, "Colgate Strong Teeth 100g")]))
        self.assertEqual(self.lines("half kg sugar"), ("sale", [(0.5, "Sugar 1kg")]))
        self.assertEqual(self.lines("sakkare 500 gram"), ("sale", [(0.5, "Sugar 1kg")]))
        self.assertEqual(self.lines("toor dal 2 kg"), ("sale", [(2, "Toor Dal 1kg")]))
        self.assertEqual(self.lines("atta 5 kg one bag"), ("sale", [(1, "Aashirvaad Atta 5kg")]))
        self.assertEqual(self.lines("1 litre milk"), ("sale", [(2, "Nandini Milk 500ml")]))
        out = self.said("red label tea 250")                             # the pack size, not "you said ₹250"
        self.assertNotIn("mismatch", out)
        self.assertEqual(out["total"], 145)

    def test_rupee_amounts(self):
        out = self.said("nooru rupees sakkare")                          # ₹100 of sugar
        self.assertEqual((out["lines"][0]["name"], out["total"]), ("Sugar 1kg", 100))
        self.assertEqual(self.lines("nooru rupees maggi"), ("sale", [(7, "Maggi 70g")]))

    def test_more_questions(self):
        for text, kind in [("best selling item", "ask_profit"), ("sales this week", "ask_week"), ("yesterday sales", "ask_yesterday"),
                           ("make a deal for stuck items", "clear"), ("no wait", "no"), ("super", "chat_thanks"),
                           ("that is great", "chat_thanks"), ("the weather is nice", "chat_other")]:
            self.assertEqual(self.said(text)["intent"], kind, text)

    def test_what_already_worked_still_works(self):
        self.assertEqual(self.lines("eradu maggi ondu coke"), ("sale", [(2, "Maggi 70g"), (1, "Coca Cola 750ml")]))
        self.assertEqual(self.lines("received 20 colgate at 82 each"), ("stock_in", [(20, "Colgate Charcoal 240g")]))
        out = self.said("do maggi 1 lux 100 total")
        self.assertEqual(out["mismatch"], {"calc": 63, "said": 100})


if __name__ == "__main__":
    unittest.main()
