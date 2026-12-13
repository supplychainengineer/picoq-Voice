"""The agent order loop: an agent asks (MCP request_order), the owner says yes or no, the agent checks (check_order)."""
import asyncio
import json
import os
import tempfile
import unittest
from datetime import timedelta
from unittest import mock

os.environ.setdefault("PICOQ_DB", tempfile.mkdtemp() + "/t.db")

from fastapi.testclient import TestClient  # noqa: E402
from mcp import Client  # noqa: E402

from app import agent, db, orders  # noqa: E402
from app.main import app  # noqa: E402


def call(name: str, args: dict):
    async def go():
        async with Client(agent.server) as c:
            return await c.call_tool(name, args)
    r = asyncio.run(go())
    text = r.content[0].text
    return r.is_error, (text if r.is_error else json.loads(text))


def order(*items):
    return call("request_order", {"items": [{"item": i, "qty": q} for i, q in items]})


def stock(name: str) -> float:
    with db.connect() as con:
        return con.execute("SELECT stock FROM products WHERE name=?", (name,)).fetchone()[0]


class OrderLoop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()

    def setUp(self):
        with db.connect() as con:
            con.execute("DELETE FROM orders")
        self.web = TestClient(app)

    def test_request_waits_for_the_owner(self):
        err, out = order(("maggi", 2), ("tata salt", 1))
        self.assertFalse(err, out)
        self.assertEqual(out["status"], "pending")
        self.assertEqual(out["total_rupees"], 56)
        self.assertEqual([(i["name"], i["qty"]) for i in out["items"]], [("Maggi 70g", 2), ("Tata Salt 1kg", 1)])
        self.assertRegex(out["order_id"], r"^PQ-[0-9A-F]{6}$")
        self.assertIn("Reddy's Supermart", out["message"])
        waiting = self.web.get("/api/orders/pending?lang_code=kn").json()["orders"]
        self.assertEqual(len(waiting), 1)
        self.assertIn("2 Maggi", waiting[0]["reply"])
        self.assertIn("ಆರ್ಡರ್", waiting[0]["reply"])            # read aloud in the owner's language
        self.assertEqual(waiting[0]["reply_en"], "New order for pickup: 2 Maggi, 1 Tata Salt. ₹56. Accept?")

    def test_accept_records_the_sale_and_tells_the_agent(self):
        before = stock("Maggi 70g")
        _, out = order(("Maggi", 2))
        oid = self.web.get("/api/orders/pending").json()["orders"][0]["id"]
        r = self.web.post(f"/api/orders/{oid}/accept", json={"lang": "en"}).json()
        self.assertTrue(r["ok"])
        self.assertEqual(r["reply"], "Order accepted. Keep it ready.")
        self.assertEqual(stock("Maggi 70g"), before - 2)
        with db.connect() as con:
            e = con.execute("SELECT * FROM entries WHERE id=?", (r["entry_id"],)).fetchone()
        self.assertEqual((e["kind"], e["source"], e["total"]), ("sale", "agent", 28))
        err, check = call("check_order", {"order_id": out["order_id"]})
        self.assertFalse(err)
        self.assertEqual(check["status"], "accepted")
        self.assertIn("ready for pickup at Reddy's Supermart. Pay ₹28 at the counter", check["message"])
        # answering twice does nothing more
        again = self.web.post(f"/api/orders/{oid}/accept", json={"lang": "en"}).json()
        self.assertFalse(again["ok"])
        self.assertEqual(stock("Maggi 70g"), before - 2)

    def test_undo_after_accept_cancels_the_order(self):
        before = stock("Lux Soap 75g")
        _, out = order(("lux", 1))
        oid = self.web.get("/api/orders/pending").json()["orders"][0]["id"]
        self.web.post(f"/api/orders/{oid}/accept", json={})
        self.web.post("/api/undo", json={})
        self.assertEqual(stock("Lux Soap 75g"), before)
        self.assertEqual(call("check_order", {"order_id": out["order_id"]})[1]["status"], "cancelled")

    def test_decline(self):
        before = stock("Maggi 70g")
        _, out = order(("maggi", 1))
        oid = self.web.get("/api/orders/pending").json()["orders"][0]["id"]
        r = self.web.post(f"/api/orders/{oid}/decline", json={"lang": "en"}).json()
        self.assertEqual(r["reply"], "Order declined.")
        self.assertEqual(stock("Maggi 70g"), before)
        check = call("check_order", {"order_id": out["order_id"]})[1]
        self.assertEqual(check["status"], "declined")
        self.assertEqual(self.web.get("/api/orders/pending").json()["orders"], [])

    def test_unanswered_orders_expire(self):
        _, out = order(("maggi", 1))
        later = db.now() + timedelta(minutes=orders.TTL_MINUTES, seconds=1)
        with mock.patch.object(db, "now", return_value=later):
            self.assertEqual(self.web.get("/api/orders/pending").json()["orders"], [])
            check = call("check_order", {"order_id": out["order_id"]})[1]
        self.assertEqual(check["status"], "expired")
        self.assertIn("nothing is held", check["message"])

    def test_requests_the_shop_cant_take(self):
        cases = [
            ([("iphone", 1)], "doesn't stock \"iphone\""),
            ([("maggi", 21)], "between 1 and 20"),
            ([("maggi", 0)], "between 1 and 20"),
            ([("maggi", 15), ("maggi 70g", 10)], "between 1 and 20"),    # same product twice adds up
            ([("lotus sunscreen", 20), ("x", 1)], "needs a name"),
            ([(f"maggi", 1)] * 11, "At most 10"),
        ]
        for items, said in cases:
            err, out = order(*items)
            self.assertTrue(err, items)
            self.assertIn(said, out)
        self.assertEqual(self.web.get("/api/orders/pending").json()["orders"], [])

    def test_out_of_stock(self):
        with db.connect() as con:
            con.execute("UPDATE products SET stock=3 WHERE name='Dove Soap 75g'")
        err, out = order(("dove", 5))
        self.assertTrue(err)
        self.assertIn("Only 3 Dove Soap 75g left", out)

    def test_limit_on_waiting_orders(self):
        for _ in range(orders.MAX_OPEN):
            self.assertFalse(order(("maggi", 1))[0])
        err, out = order(("maggi", 1))
        self.assertTrue(err)
        self.assertIn("already has orders waiting", out)

    def test_unknown_order_id(self):
        err, out = call("check_order", {"order_id": "PQ-000000"})
        self.assertTrue(err)
        self.assertIn("No order", out)

    def test_agent_sees_no_shop_internals(self):
        _, out = order(("maggi", 1))
        text = json.dumps(out)
        for private in ("cost", "stock", "product_id", "entry_id"):
            self.assertNotIn(private, text)


if __name__ == "__main__":
    unittest.main()
