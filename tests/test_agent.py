"""The MCP server at /mcp: its read-only tools, with every HTTP call to Picoq Local mocked."""
import asyncio
import json
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("PICOQ_DB", tempfile.mkdtemp() + "/t.db")

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from mcp import Client  # noqa: E402

from app import agent, db  # noqa: E402
from app.main import app  # noqa: E402

ALL_TOOLS = {"find_price", "shop_deals", "shop_insights", "request_order", "check_order"}
SET = {"PICOQ_LOCAL_URL": "http://picoq-local.test", "PICOQ_BOT_KEY": "bot-secret"}
SEARCH = {"status": "results", "product": {"id": 1, "name": "Diet Coke", "unit": "300 ml"},
          "lowest_recorded_price_paise": 3900,
          "offers": [{"id": 1, "shop": "Reddy's Supermart", "address": "MG Road", "price_paise": 3900, "unit": "300 ml",
                      "observed_at": "2026-12-10T09:00:00+00:00", "price_current": True, "availability": "available",
                      "actor": "Ravi (collector)", "trip_id": 4, "lat": 13.59, "lng": 77.52, "minutes": 5,
                      "source": "ops_visit", "recorded_at": "x", "shop_lat": 13.5, "map": "https://maps.google.com/?q=1,2"}]}
DEALS = {"deals": [{"id": 9, "title": "Head & Shoulders 340ml", "shop": "Reddy's Supermart", "mrp_paise": 56000,
                    "price_paise": 42900, "saving_paise": 13100, "offer": "", "ends_on": "2026-12-24", "shown": 31,
                    "shop_id": 2, "active": 1, "created_at": "x", "map": ""}]}


def ok(body: dict, url="http://picoq-local.test/x") -> httpx.Response:
    return httpx.Response(200, json=body, request=httpx.Request("GET", url))


def call(name: str, args: dict | None = None):
    """Calls a tool through a real MCP client session (in-process)."""
    async def go():
        async with Client(agent.server) as c:
            return await c.call_tool(name, args or {})
    r = asyncio.run(go())
    text = r.content[0].text
    return r.is_error, (text if r.is_error else json.loads(text))


def env(**values):
    names = ("PICOQ_LOCAL_URL", "PICOQ_BOT_KEY", "PICOQ_OPS_KEY")
    clean = {k: v for k, v in os.environ.items() if k not in names}
    return mock.patch.dict(os.environ, {**clean, **values}, clear=True)


class Tools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()

    def test_read_only_tools_and_one_request(self):
        async def go():
            async with Client(agent.server) as c:
                return (await c.list_tools()).tools
        tools = {t.name: t for t in asyncio.run(go())}
        self.assertEqual(set(tools), ALL_TOOLS)
        for t in tools.values():
            # request_order only asks: nothing is sold until the owner accepts by voice
            self.assertEqual(t.annotations.read_only_hint, t.name != "request_order", t.name)
            self.assertFalse(t.annotations.destructive_hint, t.name)

    def test_find_price_asks_picoq_local_with_the_bot_key_and_hides_collectors(self):
        get = mock.Mock(return_value=ok(SEARCH))
        with env(**SET), mock.patch("httpx.get", get):
            err, out = call("find_price", {"item": "  Diet Coke "})
        self.assertFalse(err, out)
        self.assertEqual(get.call_args.args[0], "http://picoq-local.test/api/local/search")
        self.assertEqual(get.call_args.kwargs["params"], {"q": "Diet Coke", "quiet": "true"})
        self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer bot-secret"})
        offer = out["offers"][0]
        self.assertEqual((offer["shop"], offer["price_paise"]), ("Reddy's Supermart", 3900))
        for private in ("actor", "trip_id", "lat", "lng", "minutes", "source", "recorded_at"):
            self.assertNotIn(private, offer)
        self.assertNotIn("Ravi", json.dumps(out))
        self.assertIn("map", offer)

    def test_shop_deals_returns_deal_fields_only(self):
        get = mock.Mock(return_value=ok(DEALS))
        with env(**SET), mock.patch("httpx.get", get):
            err, out = call("shop_deals")
        self.assertFalse(err, out)
        self.assertEqual(get.call_args.args[0], "http://picoq-local.test/api/local/deals")
        self.assertEqual(get.call_args.kwargs["params"]["count"], "false")   # an agent's look isn't a buyer's view
        self.assertEqual(out["deals"], [{"title": "Head & Shoulders 340ml", "shop": "Reddy's Supermart", "mrp_paise": 56000,
                                         "price_paise": 42900, "saving_paise": 13100, "offer": "", "ends_on": "2026-12-24",
                                         "map": ""}])

    def test_missing_key_says_key_not_set(self):
        with env(), mock.patch("httpx.get") as get:
            err, text = call("find_price", {"item": "rice"})
        get.assert_not_called()
        self.assertTrue(err)
        self.assertIn("PICOQ_LOCAL_URL not set", text)
        self.assertIn("key not set", text)
        with env(PICOQ_LOCAL_URL="http://picoq-local.test"):
            err, text = call("shop_deals")
        self.assertTrue(err)
        self.assertIn("PICOQ_BOT_KEY not set", text)

    def test_picoq_local_down_or_refusing(self):
        with env(**SET), mock.patch("httpx.get", side_effect=httpx.ConnectError("refused")):
            err, text = call("shop_deals")
        self.assertTrue(err)
        self.assertIn("Picoq Local isn't reachable right now.", text)
        refused = httpx.Response(401, json={}, request=httpx.Request("GET", "http://picoq-local.test/api/local/deals"))
        with env(**SET), mock.patch("httpx.get", return_value=refused):
            err, text = call("shop_deals")
        self.assertTrue(err)
        self.assertIn("Picoq Local answered 401.", text)

    def test_find_price_needs_an_item(self):
        err, text = call("find_price", {"item": " "})
        self.assertTrue(err)

    def test_shop_insights_answers_from_the_shops_own_book(self):
        with mock.patch("httpx.get") as get:
            for question, kind in [("What made me the most money this month?", "profit"), ("what's stuck?", "stuck"),
                                   ("What should I reorder?", "reorder"), ("how are sales today", "today"),
                                   ("which items need restocking", "reorder"), ("ಯಾವುದು ಮಾರಾಟವಾಗಿಲ್ಲ", "stuck")]:
                err, out = call("shop_insights", {"question": question})
                self.assertFalse(err, out)
                self.assertEqual(out["question"], kind, question)
                self.assertTrue(out["reply"], question)
            err, out = call("shop_insights", {"question": "tell me about my shop"})
            self.assertEqual(out["question"], "overview")
            self.assertEqual({"profit", "stuck", "reorder"} <= set(out), True)
        get.assert_not_called()   # the shop's own numbers never leave for Picoq Local


class OverHTTP(unittest.TestCase):
    """The same server through the app, at /mcp (Streamable HTTP, stateless JSON)."""

    def rpc(self, client, method, params=None, id=1):
        r = client.post("/mcp", json={"jsonrpc": "2.0", "id": id, "method": method, "params": params or {}},
                        headers={"accept": "application/json, text/event-stream", "mcp-protocol-version": "2025-06-18"})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["result"]

    def test_initialize_list_and_call(self):
        with TestClient(app) as client:
            init = self.rpc(client, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                                   "clientInfo": {"name": "test", "version": "1"}})
            self.assertEqual(init["serverInfo"]["name"], "picoq")
            names = {t["name"] for t in self.rpc(client, "tools/list", id=2)["tools"]}
            self.assertEqual(names, ALL_TOOLS)
            with env(**SET), mock.patch("httpx.get", return_value=ok(DEALS)):
                res = self.rpc(client, "tools/call", {"name": "shop_deals", "arguments": {}}, id=3)
            self.assertFalse(res.get("isError"))
            self.assertIn("Head & Shoulders", res["content"][0]["text"])
        with TestClient(app) as client:   # the app can start again (tests, reloads): a fresh MCP session manager
            self.assertIn("tools", self.rpc(client, "tools/list"))


if __name__ == "__main__":
    unittest.main()
