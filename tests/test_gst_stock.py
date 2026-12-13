"""GST returns prepared from recorded sales, and stock health (reorder points, A-B-C, stock-outs, dead stock, shrinkage)."""
import csv
import io
import os
import tempfile
import unittest
from datetime import date

os.environ.setdefault("PICOQ_DB", tempfile.mkdtemp() + "/t.db")

from fastapi.testclient import TestClient  # noqa: E402

from app import db, gst, parse, stockhealth  # noqa: E402
from app.main import app  # noqa: E402


class Gst(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        cls.client = TestClient(app)

    def tearDown(self):
        self.client.post("/api/gst/settings", json={"gst_scheme": "none", "gst_filing": "quarterly", "ca_fee": 0})

    def test_default_rates_follow_the_product(self):
        self.assertEqual(gst.default_rate("Colgate Strong Teeth 100g", "toothpaste")[:2], (5, "3306"))
        self.assertEqual(gst.default_rate("Coca Cola 750ml", "beverages")[0], 40)
        self.assertEqual(gst.default_rate("Tata Salt 1kg", "grocery")[0], 0)
        self.assertEqual(gst.default_rate("Surf Excel 1kg", "household")[0], 18)
        self.assertEqual(gst.default_rate("Haircut", "service")[:2], (18, "999721"))
        self.assertEqual(gst.default_rate("Tomato", "vegetables")[0], 0)
        with db.connect() as con:
            self.assertFalse([p["name"] for p in db.products(con) if p["gst_rate"] is None])

    def test_prices_include_gst_and_are_split_back(self):
        lines = [{"value": 105, "gst_rate": 5, "qty": 1, "hsn": "3306", "uqc": "NOS", "name": "a"},
                 {"value": 118, "gst_rate": 18, "qty": 2, "hsn": "3402", "uqc": "NOS", "name": "b"},
                 {"value": 28, "gst_rate": 0, "qty": 1, "hsn": "2501", "uqc": "KGS", "name": "c"}]
        rows = {r["rate"]: r for r in gst.rate_table(lines)}
        self.assertEqual((rows[5]["taxable"], rows[5]["cgst"], rows[5]["sgst"]), (100, 2.5, 2.5))
        self.assertEqual((rows[18]["taxable"], rows[18]["cgst"]), (100, 9))
        self.assertEqual(rows[0]["cgst"], 0)
        self.assertEqual(len(gst.hsn_table(lines)), 3)

    def test_periods_and_due_dates(self):
        self.assertEqual(gst.fy_start(date(2027, 2, 1)), date(2026, 4, 1))
        self.assertEqual(gst.quarter_of(date(2026, 12, 13)), (date(2026, 10, 1), date(2026, 12, 31)))
        self.client.post("/api/gst/settings", json={"gst_scheme": "regular", "gst_filing": "monthly"})
        g = self.client.get("/api/gst?period=2026-11").json()
        self.assertEqual(g["period"], "Nov 2026")
        self.assertEqual({r["form"]: r["due"] for r in g["returns"]}, {"GSTR-1": "2026-12-11", "GSTR-3B": "2026-12-20"})
        self.client.post("/api/gst/settings", json={"gst_filing": "quarterly"})
        g = self.client.get("/api/gst?period=2026-11").json()
        self.assertEqual({r["form"]: r["due"] for r in g["returns"]}, {"GSTR-1": "2027-01-13", "GSTR-3B": "2027-01-22"})
        self.client.post("/api/gst/settings", json={"gst_scheme": "composition"})
        g = self.client.get("/api/gst?period=2026-11").json()
        self.assertEqual({r["form"]: r["due"] for r in g["returns"]}, {"CMP-08": "2027-01-18", "GSTR-4": "2027-04-30"})

    def test_regular_return_is_output_tax_minus_input_credit(self):
        self.client.post("/api/gst/settings", json={"gst_scheme": "regular"})
        g = self.client.get("/api/gst").json()
        self.assertGreater(g["tax"], 0)
        self.assertGreater(g["itc"], 0)                              # the sample's deliveries
        self.assertAlmostEqual(g["payable"] + g["carry"], abs(g["tax"] - g["itc"]), places=1)
        self.assertAlmostEqual(g["gstr3b"]["3.1(a) CGST"] + g["gstr3b"]["3.1(a) SGST"], g["tax"], places=1)
        self.assertAlmostEqual(sum(r["value"] for r in g["rates"]), g["turnover"], places=1)
        self.assertTrue(g["hsn"])
        self.assertTrue(any("GSTR-2B" in n for n in g["notes"]))     # input credit is an estimate, and says so

    def test_composition_is_one_percent_of_taxable_sales(self):
        self.client.post("/api/gst/settings", json={"gst_scheme": "composition"})
        g = self.client.get("/api/gst").json()
        taxable_sales = sum(r["value"] for r in g["rates"] if r["rate"] > 0)
        self.assertAlmostEqual(g["payable"], round(taxable_sales * 0.01, 2), places=1)
        self.assertEqual(g["cgst"], g["sgst"])

    def test_not_registered_tracks_the_limit(self):
        g = self.client.get("/api/gst").json()
        self.assertEqual(g["scheme"], "none")
        self.assertEqual(g["year"]["limit"], 4_000_000)
        self.assertEqual(g["payable"], 0)
        self.assertIn("don't need GST registration", g["notes"][0])

    def test_sheet_for_the_portal(self):
        self.client.post("/api/gst/settings", json={"gst_scheme": "regular"})
        r = self.client.get("/api/gst/sheet.csv")
        self.assertEqual(r.status_code, 200)
        rows = list(csv.reader(io.StringIO(r.text)))
        self.assertTrue(any(row and row[0] == "3.1(a) CGST" for row in rows))
        self.assertTrue(any(row and row[0].startswith("GSTR-1 Table 12 HSN") for row in rows))

    def test_owner_changes_a_rate_and_bad_input_is_refused(self):
        with db.connect() as con:
            pid = next(p["id"] for p in db.products(con) if p["name"] == "Dettol 250ml")
        self.assertEqual(self.client.post(f"/api/products/{pid}/gst", json={"rate": 5, "hsn": "3004"}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/products/{pid}/gst", json={"rate": 7}).status_code, 400)
        self.assertEqual(self.client.post(f"/api/products/{pid}/gst", json={"rate": 5, "hsn": "30a4"}).status_code, 422)
        self.assertEqual(self.client.post("/api/gst/settings", json={"gst_scheme": "fancy"}).status_code, 422)
        with db.connect() as con:
            self.assertEqual(con.execute("SELECT gst_rate, hsn FROM products WHERE id=?", (pid,)).fetchone()[:], (5, "3004"))
            gst.fill_rates(con)                                    # a shop's own change is never overwritten
            self.assertEqual(con.execute("SELECT gst_rate FROM products WHERE id=?", (pid,)).fetchone()[0], 5)
        self.client.post(f"/api/products/{pid}/gst", json={"rate": 18, "hsn": "3808"})

    def test_asked_by_voice_in_four_languages(self):
        for said in ("how much GST do I pay", "GST eshtu kattabeku", "ಜಿಎಸ್ಟಿ ಎಷ್ಟು", "జీఎస్టీ ఎంత", "जीएसटी कितना"):
            self.assertEqual(parse.intent(said), "ask_gst", said)
        self.client.post("/api/gst/settings", json={"gst_scheme": "regular"})
        out = self.client.post("/api/understand", json={"text": "GST eshtu kattabeku", "lang": "kn"}).json()
        self.assertEqual(out["intent"], "ask_gst")
        self.assertIn("GSTR-3B", out["reply"])
        self.assertEqual(parse.intent("2 Lux 1 Colgate"), "sale")   # sales are still sales


class StockHealth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init()
        cls.client = TestClient(app)

    def test_kpis_and_abc(self):
        h = self.client.get("/api/stock/health").json()
        for key in ("stockout_rate", "fill_rate", "days_cover", "turns", "dead_value", "a_items", "near_counter", "shrink"):
            self.assertIn(key, h)
        self.assertLess(h["a_count"], h["items"])                   # a few items make most of the money
        self.assertGreaterEqual(h["shrink"]["counts"], 3)           # the sample's shelf counts
        self.assertTrue(all(d["value"] > 0 for d in h["dead"]))

    def test_an_empty_shelf_is_a_stockout_with_a_reorder(self):
        with db.connect() as con:
            p = next(p for p in db.products(con) if p["name"] == "Maggi 70g")
            con.execute("UPDATE products SET stock=0 WHERE id=?", (p["id"],))
        try:
            h = self.client.get("/api/stock/health").json()
            self.assertIn("Maggi 70g", [r["name"] for r in h["out_now"]])
            r = next(r for r in h["reorder"] if r["name"] == "Maggi 70g")
            self.assertGreater(r["order"], r["per_day"] * 2)          # lead time plus days of cover plus safety stock
            self.assertGreater(h["stockout_rate"], 0)
            self.assertLess(h["fill_rate"], 100)
        finally:
            with db.connect() as con:
                con.execute("UPDATE products SET stock=? WHERE id=?", (p["stock"], p["id"]))

    def test_a_count_records_shrinkage_and_sets_stock(self):
        with db.connect() as con:
            p = next(p for p in db.products(con) if p["name"] == "Lux Soap 75g")
        r = self.client.post("/api/stock/count", json={"product_id": p["id"], "counted": p["stock"] - 3}).json()
        self.assertEqual((r["diff"], r["lost"]), (-3, round(3 * p["cost"])))
        h = self.client.get("/api/stock/health").json()
        self.assertGreaterEqual(h["shrink"]["missing"], round(3 * p["cost"]))
        with db.connect() as con:
            self.assertEqual(con.execute("SELECT stock FROM products WHERE id=?", (p["id"],)).fetchone()[0], p["stock"] - 3)
        self.assertEqual(self.client.post("/api/stock/count", json={"product_id": 99999, "counted": 1}).status_code, 404)

    def test_festivals_ahead(self):
        with db.connect() as con:
            products = db.products(con)
        f = stockhealth.upcoming(products, date(2027, 1, 10))
        self.assertEqual(f[0]["name"], "Sankranti")
        self.assertIn("Jaggery 1kg", f[0]["items"])
        self.assertEqual(stockhealth.upcoming(products, date(2027, 3, 1)), [])


if __name__ == "__main__":
    unittest.main()
