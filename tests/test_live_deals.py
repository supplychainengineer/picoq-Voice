"""Publishing a deal sends it live to Picoq Local; every HTTP call to Picoq Local is mocked here."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("PICOQ_DB", tempfile.mkdtemp() + "/t.db")

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, local  # noqa: E402
from app.main import app  # noqa: E402

LOCAL_ENV = ["PICOQ_LOCAL_URL", "PICOQ_OPS_KEY", "PICOQ_BOT_KEY", "PICOQ_SHOP_NAME", "PICOQ_SHOP_ID", "PICOQ_WHATSAPP_NUMBER"]
FULL = {"PICOQ_LOCAL_URL": "http://picoq-local.test/", "PICOQ_OPS_KEY": "ops-secret", "PICOQ_BOT_KEY": "bot-secret",
        "PICOQ_WHATSAPP_NUMBER": "+91 98000 00000"}
SHOPS = {"shops": [{"id": 3, "name": "Fresh World", "active": 1}, {"id": 7, "name": "Reddy’s Supermart", "active": 1}]}


def _resp(method: str, url: str, code: int = 200, body: dict | None = None) -> httpx.Response:
    return httpx.Response(code, json=body or {}, request=httpx.Request(method, url))


def env(**values):
    """Only the given Picoq Local settings are set; the rest are removed for the test."""
    clean = {k: v for k, v in os.environ.items() if k not in LOCAL_ENV}
    return mock.patch.dict(os.environ, {**clean, **values}, clear=True)


class LiveDeals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        cls.client = TestClient(app)
        products = cls.client.get("/api/products").json()["products"]
        cls.product = products[0]
        cls.pair = [products[0]["id"], products[1]["id"]]

    def setUp(self):
        local._shop_ids.clear()

    def publish(self, title="Clinic Plus shampoo 340 ml", price=None, ids=None):
        price = price if price is not None else max(1, round(self.product["price"] * 0.8))
        r = self.client.post("/api/deals", json={"title": title, "price": price, "product_ids": ids or [self.product["id"]]})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def local_deal_count(self):
        return len(self.client.get("/api/deals").json()["deals"])

    def test_no_settings_keeps_the_deal_and_says_key_not_set(self):
        before = self.local_deal_count()
        with env(), mock.patch("httpx.post") as post, mock.patch("httpx.get") as get:
            out = self.publish()
        post.assert_not_called()
        get.assert_not_called()
        self.assertFalse(out["live"])
        self.assertEqual(out["reply"], "Saved here, not live yet.")
        self.assertEqual(out["live_error"], "PICOQ_LOCAL_URL not set")
        self.assertEqual(self.local_deal_count(), before + 1)

    def test_published_live_to_reddys_supermart_with_a_whatsapp_qr(self):
        get = mock.Mock(return_value=_resp("GET", "http://picoq-local.test/api/ops/workspace", body=SHOPS))
        post = mock.Mock(return_value=_resp("POST", "http://picoq-local.test/api/ops/deals", 201,
                                            {"added": 1, "titles": ["Clinic Plus shampoo 340 ml"], "skipped": [], "ends_on": "2026-12-24"}))
        with env(**FULL), mock.patch("httpx.get", get), mock.patch("httpx.post", post):
            out = self.publish(price=100, title="Clinic Plus, shampoo 340 ml")
            self.publish(price=100)   # the shop's id is looked up once
        self.assertTrue(out["live"], out)
        self.assertEqual(out["shop"], "Reddy's Supermart")
        self.assertEqual(out["ends_on"], "2026-12-24")
        self.assertEqual(out["reply"], "Deal published. Nearby buyers will see it.")
        self.assertEqual(get.call_count, 1)
        self.assertEqual(get.call_args.args[0], "http://picoq-local.test/api/ops/workspace")
        self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer ops-secret"})
        url, body = post.call_args_list[0].args[0], post.call_args_list[0].kwargs["json"]
        self.assertEqual(url, "http://picoq-local.test/api/ops/deals")
        self.assertEqual(post.call_args_list[0].kwargs["headers"], {"Authorization": "Bearer ops-secret"})
        mrp = self.product["mrp"] or self.product["price"]
        # Picoq Local's own line format: name, MRP, deal price (the comma in the title would split its fields)
        self.assertEqual(body, {"shop_id": 7, "days": 14, "lines": f"Clinic Plus shampoo 340 ml, {mrp:g}, 100"})
        self.assertEqual(out["whatsapp"], "https://wa.me/919800000000?text=Reddy%27s%20Supermart%20offers%20%23voice")
        self.assertTrue(out["qr"].startswith("data:image/svg+xml;base64,"))

    def test_bundle_mrp_is_both_products(self):
        products = {p["id"]: p for p in self.client.get("/api/products").json()["products"]}
        post = mock.Mock(return_value=_resp("POST", "http://x/api/ops/deals", 201, {"added": 1, "titles": ["b"], "ends_on": "d"}))
        with env(**FULL, PICOQ_SHOP_ID="7"), mock.patch("httpx.get") as get, mock.patch("httpx.post", post):
            out = self.publish(title="Bundle", price=10, ids=self.pair)
        get.assert_not_called()   # PICOQ_SHOP_ID skips the lookup
        self.assertEqual(out["mrp"], sum(products[i]["mrp"] or products[i]["price"] for i in self.pair))
        self.assertEqual(post.call_args.kwargs["json"]["shop_id"], 7)

    def test_unreachable_picoq_local_keeps_the_deal_here(self):
        before = self.local_deal_count()
        boom = mock.Mock(side_effect=httpx.ConnectError("refused"))
        with env(**FULL, PICOQ_SHOP_ID="7"), mock.patch("httpx.post", boom):
            out = self.publish()
        self.assertFalse(out["live"])
        self.assertEqual(out["reply"], "Saved here, not live yet.")
        self.assertEqual(out["live_error"], "Picoq Local isn't reachable")
        self.assertEqual(self.local_deal_count(), before + 1)

    def test_wrong_key_is_not_live(self):
        post = mock.Mock(return_value=_resp("POST", "http://x/api/ops/deals", 401, {"detail": "Ops authentication required"}))
        with env(**FULL, PICOQ_SHOP_ID="7"), mock.patch("httpx.post", post):
            out = self.publish()
        self.assertFalse(out["live"])
        self.assertEqual(out["live_error"], "Picoq Local answered 401")

    def test_shop_missing_on_picoq_local(self):
        get = mock.Mock(return_value=_resp("GET", "http://x/api/ops/workspace", body={"shops": [{"id": 3, "name": "Fresh World"}]}))
        with env(**FULL), mock.patch("httpx.get", get), mock.patch("httpx.post") as post:
            out = self.publish()
        post.assert_not_called()
        self.assertFalse(out["live"])
        self.assertIn("Reddy's Supermart is not a shop on Picoq Local", out["live_error"])

    def test_skipped_by_picoq_local_is_not_live(self):
        post = mock.Mock(return_value=_resp("POST", "http://x/api/ops/deals", 201, {"added": 0, "skipped": ["x, 1, 2"]}))
        with env(**FULL, PICOQ_SHOP_ID="7"), mock.patch("httpx.post", post):
            out = self.publish()
        self.assertFalse(out["live"])
        self.assertIn("skipped", out["live_error"])

    def test_live_without_whatsapp_number_says_key_not_set_for_the_qr(self):
        post = mock.Mock(return_value=_resp("POST", "http://x/api/ops/deals", 201, {"added": 1, "titles": ["t"], "ends_on": "d"}))
        settings = {k: v for k, v in FULL.items() if k != "PICOQ_WHATSAPP_NUMBER"}
        with env(**settings, PICOQ_SHOP_ID="7"), mock.patch("httpx.post", post):
            out = self.publish()
        self.assertTrue(out["live"])
        self.assertNotIn("qr", out)
        self.assertEqual(out["qr_error"], "PICOQ_WHATSAPP_NUMBER not set")

    def test_placeholder_values_count_as_not_set(self):
        with env(**{**FULL, "PICOQ_OPS_KEY": "your-picoq-ops-key-here"}, PICOQ_SHOP_ID="7"), mock.patch("httpx.post") as post:
            out = self.publish()
        post.assert_not_called()
        self.assertEqual(out["live_error"], "PICOQ_OPS_KEY not set")

    def test_deal_line_matches_picoq_local_format(self):
        self.assertEqual(local.deal_line("Sunsilk | shampoo,\t650 ml", 840, 700.5), "Sunsilk shampoo 650 ml, 840, 700.5")
        with self.assertRaises(ValueError):
            with env(**FULL, PICOQ_SHOP_ID="7"):
                local.publish_deal("No saving", 100, 100)


if __name__ == "__main__":
    unittest.main()
