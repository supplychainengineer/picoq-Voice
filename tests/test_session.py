"""A listening session: everything said between "Start listening" and stop becomes one quiet list, read back at the
end. These run at the parsing level (and through /api/session); a live microphone can't run in CI."""
import os
import tempfile
import unittest

os.environ.setdefault("PICOQ_DB", tempfile.mkdtemp() + "/t.db")

from fastapi.testclient import TestClient  # noqa: E402

from app import db, parse  # noqa: E402
from app.main import app  # noqa: E402


class ListeningSession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        cls.client = TestClient(app)

    def piece(self, text, code="en"):
        r = self.client.post("/api/session", json={"text": text, "lang": code})
        self.assertEqual(r.status_code, 200, r.text)
        out = r.json()
        self.assertNotIn("reply", out)           # never a spoken or shown reply during a session
        return out

    def session(self, *pieces, code="en"):
        """The pieces of one session (each a pause in speech), as the phone collects them: one list, in order."""
        outs = [self.piece(p, code) for p in pieces]
        return [l for o in outs for l in o["lines"]], [o["question"] for o in outs if o["question"]], outs

    def names(self, lines):
        return [(l.get("name"), l["qty"]) for l in lines]

    def test_five_items_in_one_breath_make_a_five_line_list(self):
        lines, questions, _ = self.session("2 Colgate 100 grams, 1 Lux soap, 1 Mysore Sandal soap, 2 kg salt, 2 kg bella")
        self.assertEqual(self.names(lines), [("Colgate Strong Teeth 100g", 2), ("Lux Soap 75g", 1),
                                             ("Mysore Sandal Soap 75g", 1), ("Tata Salt 1kg", 2), ("Jaggery 1kg", 2)])
        self.assertTrue(all(l["status"] == "ok" and l["unit_price"] > 0 for l in lines))
        self.assertEqual(questions, [])

    def test_the_same_five_items_said_with_pauses_are_the_same_list(self):
        lines, _, _ = self.session("2 Colgate 100 grams", "1 Lux soap", "1 Mysore Sandal soap", "2 kg salt", "2 kg bella")
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[-1]["name"], "Jaggery 1kg")

    def test_one_item(self):
        lines, questions, _ = self.session("1 Lux soap")
        self.assertEqual(self.names(lines), [("Lux Soap 75g", 1)])
        self.assertEqual(questions, [])

    def test_unrelated_talk_between_two_items_is_dropped_silently(self):
        lines, questions, outs = self.session("2 Maggi", "Ramesh, come tomorrow, I'll call you back", "1 Lux soap")
        self.assertEqual(self.names(lines), [("Maggi 70g", 2), ("Lux Soap 75g", 1)])
        self.assertEqual(questions, [])
        self.assertEqual(outs[1], {**outs[1], "lines": [], "question": None, "control": None})
        # and inside one breath
        lines, _, _ = self.session("2 Maggi, hello sir haan bolo, 1 Lux soap")
        self.assertEqual(self.names(lines), [("Maggi 70g", 2), ("Lux Soap 75g", 1)])

    def test_only_unrelated_talk_gives_no_items_and_no_error(self):
        talk = ["hello, haan bolo, I'll call you later", "Ramesh get me tea", "ok sir thank you", "come at 5 o clock",
                "2 minutes wait madam", "what is the time", "order the cake for tomorrow", "ಊಟ ಆಯ್ತಾ", "आप कैसे हो",
                "Ramesh, come tomorrow"]
        lines, questions, outs = self.session(*talk)
        self.assertEqual(lines, [])
        self.assertEqual(questions, [])
        self.assertTrue(all(o["control"] is None for o in outs))

    def test_an_amount_with_no_item_asks_what_it_was(self):
        lines, _, _ = self.session("2 kg")
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["status"], "ask")
        self.assertEqual(lines[0]["question"], "2 kg of what?")
        # next to a named item: that item stays, only the unnamed amount is asked about
        lines, _, _ = self.session("1 Lux soap 2 kg")
        self.assertEqual([(l["status"], l.get("name")) for l in lines], [("ok", "Lux Soap 75g"), ("ask", None)])

    def test_kannada_item_words_map_to_the_right_products(self):
        for said in ["2 kg bella", "eradu kg bella", "ಎರಡು ಕೆಜಿ ಬೆಲ್ಲ"]:
            lines, _, _ = self.session(said, code="kn")
            self.assertEqual(self.names(lines), [("Jaggery 1kg", 2)], said)
        for said in ["2 kg uppu", "eradu kg uppu", "ಎರಡು ಕೆಜಿ ಉಪ್ಪು"]:
            lines, _, _ = self.session(said, code="kn")
            self.assertEqual(self.names(lines), [("Tata Salt 1kg", 2)], said)
        lines, _, _ = self.session("ondu ಲಕ್ಸ್ ಎರಡು ಕೆಜಿ ಉಪ್ಪು ardha kg sakkare", code="kn")
        self.assertEqual(self.names(lines), [("Lux Soap 75g", 1), ("Tata Salt 1kg", 2), ("Sugar 1kg", 0.5)])

    def test_unclear_part_is_asked_on_that_line_only(self):
        lines, _, _ = self.session("2 Colgate, 1 Lux soap")
        self.assertEqual(lines[0]["status"], "ask")
        self.assertEqual(lines[0]["question"], "Colgate: which size?")
        self.assertEqual({o["name"] for o in lines[0]["options"]}, {"Colgate Charcoal 240g", "Colgate Strong Teeth 100g"})
        self.assertEqual(lines[0]["qty"], 2)                     # what was understood is kept
        self.assertEqual(self.names(lines[1:]), [("Lux Soap 75g", 1)])
        lines, _, _ = self.session("2 kg rava")
        self.assertEqual((lines[0]["status"], lines[0]["question"]), ("ask", '"rava" isn\'t on your list.'))

    def test_the_same_item_twice_stays_two_lines(self):
        lines, _, _ = self.session("1 Lux soap", "1 Lux soap")
        self.assertEqual(self.names(lines), [("Lux Soap 75g", 1), ("Lux Soap 75g", 1)])
        lines, _, _ = self.session("1 Lux 1 Lux")
        self.assertEqual(len(lines), 2)

    def test_weights_become_packets_or_kilos(self):
        lines, _, _ = self.session("500 grams sugar", "sakkare eradu kg")
        self.assertEqual(self.names(lines), [("Sugar 1kg", 0.5), ("Sugar 1kg", 2)])

    def test_stock_delivery_and_questions_are_kept_for_the_end(self):
        lines, questions, _ = self.session("received 20 Colgate 100 grams at 52", "how much did I sell today",
                                           "how much Colgate do I have")
        self.assertEqual([(l["kind"], l["name"], l["qty"], l["unit_cost"]) for l in lines],
                         [("stock_in", "Colgate Strong Teeth 100g", 20, 52)])
        self.assertEqual(questions, ["how much did I sell today", "how much Colgate do I have"])

    def test_yes_and_no_are_passed_on_for_the_order_on_screen(self):
        self.assertEqual(self.piece("haudu", "kn")["control"], "yes")
        self.assertEqual(self.piece("beda", "kn")["control"], "no")

    def test_nothing_is_saved_until_the_shopkeeper_confirms(self):
        with db.connect() as con:
            before = con.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
            stock = {p["name"]: p["stock"] for p in db.products(con)}
        lines, _, _ = self.session("2 Colgate 100 grams, 1 Lux soap, 1 Mysore Sandal soap, 2 kg salt, 2 kg bella")
        with db.connect() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM entries").fetchone()[0], before)
            self.assertEqual({p["name"]: p["stock"] for p in db.products(con)}, stock)
        # confirming saves the list as one sale, through the same save every other entry uses
        body = {"kind": "sale", "client_id": "session-test-1", "payment": "cash",
                "lines": [{"product_id": l["product_id"], "qty": l["qty"], "unit_price": l["unit_price"]} for l in lines]}
        r = self.client.post("/api/save", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["total"], sum(l["qty"] * l["unit_price"] for l in lines))
        self.client.post("/api/save", json=body)                 # sent twice: counted once
        with db.connect() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM entries").fetchone()[0], before + 1)
            self.assertEqual({p["name"]: p["stock"] for p in db.products(con)}["Jaggery 1kg"], stock["Jaggery 1kg"] - 2)

    def test_typed_entry_still_works_as_before(self):
        r = self.client.post("/api/understand", json={"text": "eradu Colgate ondu Lux 475 UPI", "lang": "kn"}).json()
        self.assertEqual(r["intent"], "sale")
        self.assertEqual([l["name"] for l in r["lines"]], ["Colgate Charcoal 240g", "Lux Soap 75g"])
        self.assertIn("reply", r)

    def test_parser_needs_no_server(self):
        products = [{"id": 1, "name": "Lux Soap 75g", "price": 35, "unit": ""}, {"id": 2, "name": "Jaggery 1kg", "price": 65, "unit": ""}]
        aliases = [(1, "lux"), (1, "lux soap"), (2, "bella"), (2, "jaggery")]
        out = parse.session("1 Lux soap, akka ondu nimisha, 2 kg bella", products, aliases, "kn")
        self.assertEqual([(l["name"], l["qty"]) for l in out["lines"]], [("Lux Soap 75g", 1), ("Jaggery 1kg", 2)])


if __name__ == "__main__":
    unittest.main()
