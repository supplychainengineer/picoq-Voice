"""/pitch: live counts from Picoq Local (mocked), and nothing but counts."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("PICOQ_DB", tempfile.mkdtemp() + "/t.db")

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import local  # noqa: E402
from app.main import app  # noqa: E402

# What Picoq Local's ops workspace holds: people's names, numbers, messages and prices sit beside the counts.
WORKSPACE = {
    "summary": {"shops": 5, "items": 100, "items_priced_7d": 40},
    "shops": [{"id": 2, "name": "Reddy's Supermart", "phone": "+919845012345", "owner_whatsapp": "+919845099999"}],
    "listings": [{"product_id": 1, "price_paise": 3900, "actor": "Ravi Kumar", "phone": "+919845012345"},
                 {"product_id": 1, "price_paise": 4000}, {"product_id": 2, "price_paise": 5500}],
    "deals": [{"title": "Head & Shoulders", "shop": "Reddy's Supermart"}, {"title": "Sunsilk", "shop": "Fresh World"}],
    "reports": [{"detail": "Customer Lakshmi said the price was wrong", "customer_phone": "+919800000001"}],
    "wanted": [{"query": "paneer", "customer_phone": "+919800000002"}],
}
SET = {"PICOQ_LOCAL_URL": "http://picoq-local.test", "PICOQ_OPS_KEY": "ops-secret"}


class Pitch(unittest.TestCase):
    def setUp(self):
        local._pitch_cache.clear()
        self.client = TestClient(app)

    def test_page_is_served(self):
        r = self.client.get("/pitch")
        self.assertEqual(r.status_code, 200)
        self.assertIn("live deals", r.text)

    def test_counts_only(self):
        get = mock.Mock(return_value=httpx.Response(200, json=WORKSPACE, request=httpx.Request("GET", "http://x")))
        with mock.patch.dict(os.environ, SET), mock.patch("httpx.get", get):
            r = self.client.get("/api/pitch")
            self.client.get("/api/pitch")   # cached for a few seconds: a projector doesn't hammer Picoq Local
        out = r.json()
        self.assertEqual(get.call_count, 1)
        self.assertEqual(get.call_args.kwargs["headers"], {"Authorization": "Bearer ops-secret"})
        self.assertEqual(out, {"ok": True, "shops": 5, "live_deals": 2, "items_priced": 2, "shop": local.shop_name()})
        for secret in ("+91", "Ravi", "Lakshmi", "3900", "paneer", "Head & Shoulders"):
            self.assertNotIn(secret, r.text)

    def test_no_key_says_key_not_set(self):
        clean = {k: v for k, v in os.environ.items() if k not in ("PICOQ_LOCAL_URL", "PICOQ_OPS_KEY")}
        with mock.patch.dict(os.environ, {**clean, "PICOQ_LOCAL_URL": "http://picoq-local.test"}, clear=True), \
                mock.patch("httpx.get") as get:
            out = self.client.get("/api/pitch").json()
        get.assert_not_called()
        self.assertEqual(out, {"ok": False, "error": "PICOQ_OPS_KEY not set: key not set"})

    def test_picoq_local_down(self):
        with mock.patch.dict(os.environ, SET), mock.patch("httpx.get", side_effect=httpx.ConnectError("no")):
            self.assertEqual(self.client.get("/api/pitch").json(), {"ok": False, "error": "Picoq Local isn't reachable"})


if __name__ == "__main__":
    unittest.main()
