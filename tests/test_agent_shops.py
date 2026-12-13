"""AI assistants (MCP at /mcp) see every Picoq shop, not only the kirana: tomatoes come from the vegetable shop."""
import json
import os
import tempfile
import unittest

os.environ.setdefault("PICOQ_DB", tempfile.mkdtemp() + "/t.db")

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402


class EveryShop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        cls.c = TestClient(app)

    def call(self, name, args=None):
        r = self.c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                      "params": {"name": name, "arguments": args or {}}}).json()["result"]
        self.assertFalse(r.get("isError"), r)
        return r["structuredContent"]

    def test_vegetables_found_without_naming_the_shop(self):
        out = self.call("shop_products", {"item": "tomato"})
        self.assertEqual(out["shop"], "Sample Fresh")
        self.assertEqual(out["products"][0]["product"], "Tomato")
        self.assertTrue(out["page"].endswith("/store?shop=fresh"))
        self.assertNotIn("cost", json.dumps(out))

    def test_one_shop_or_every_shop(self):
        fresh = self.call("shop_products", {"shop": "fresh"})
        self.assertTrue(fresh["products"] and all(p["shop_id"] == "fresh" for p in fresh["products"]))
        every = self.call("shop_products")
        self.assertEqual({s["shop_id"] for s in every["shops"]}, {"kirana", "barber", "bakery", "fresh"})
        self.assertEqual(self.call("shop_products", {"item": "zzqx"})["matched"], 0)

    def test_search_and_fetch_reach_the_vegetable_shop(self):
        hits = self.call("search", {"query": "onion"})["results"]
        self.assertEqual(hits[0]["id"], "product:fresh:Onion")
        item = self.call("fetch", {"id": hits[0]["id"]})
        self.assertIn("Sample Fresh", item["text"])
        self.assertTrue(self.call("search", {"query": "maggi"})["results"][0]["id"].startswith("product:Maggi"))

    def test_tool_lists_every_shop(self):
        tools = {t["name"]: t for t in self.c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).json()["result"]["tools"]}
        self.assertIn("Sample Fresh", tools["shop_products"]["description"])
        self.assertEqual(tools["shop_products"]["inputSchema"]["properties"]["shop"]["enum"], ["kirana", "barber", "bakery", "fresh"])

    def test_store_page_per_shop(self):
        self.assertIn("Sample Fresh", self.c.get("/store?shop=fresh").text)
        self.assertIn("Sample Kirana", self.c.get("/store?shop=unknown").text)
