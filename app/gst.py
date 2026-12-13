"""GST for a small shop, worked out from the sales and deliveries Picoq already records.

Shop prices include GST, so every sale is split back into its taxable value and the tax in it, rate by rate. From that:
  none         not registered: turnover this financial year against the registration limit (Rs 40 lakh for goods in
               Karnataka, Rs 20 lakh for services), and the date it would be crossed at today's pace
  composition  CMP-08 every quarter: 1% of the turnover of taxable goods (0.5% CGST + 0.5% SGST), paid by the shop,
               not charged to customers; GSTR-4 once a year
  regular      GSTR-1 (sales: B2C rate-wise and the HSN summary) and GSTR-3B (tax on sales minus input tax credit on
               purchases), monthly or quarterly
Picoq prepares the numbers and the sheet to enter on the GST portal; it does not file (that needs the owner's portal
login and OTP). Input tax credit is an estimate from recorded deliveries: only purchases on a tax invoice from a
registered supplier, shown in GSTR-2B, can be claimed. Rates are defaults after the September 2025 GST changes; the
owner can change any product's rate and HSN code.
"""
import calendar
import csv
import io
from datetime import date, datetime, timedelta

from . import db, lang

LIMIT = {"goods": 4_000_000, "services": 2_000_000}       # registration limits in Karnataka
COMPOSITION_LIMIT = 15_000_000
COMPOSITION_RATE = 0.01

# first match on the product name (lower case) -> rate %, HSN / SAC, unit for the HSN summary
SALON = ("haircut", "shave", "beard", "massage", "facial", "hair colour")
RATES = [
    (("colgate", "toothpaste"), 5, "3306", "NOS"),
    (("soap", "medimix", "lux", "dove", "mysore sandal"), 5, "3401", "NOS"),
    (("rin",), 18, "3401", "NOS"),
    (("shampoo", "pantene", "clinic plus", "head & shoulders"), 5, "3305", "NOS"),
    (("hair colour", "garnier"), 18, "3305", "NOS"),
    (("gel", "beard oil"), 18, "3305", "NOS"),
    (("razor", "gillette"), 18, "8212", "NOS"),
    (("powder", "pond"), 5, "3304", "NOS"),
    (("face wash", "sunscreen", "himalaya", "lotus"), 18, "3304", "NOS"),
    (("salt",), 0, "2501", "KGS"),
    (("atta",), 5, "1101", "KGS"),
    (("oil",), 5, "1512", "LTR"),
    (("dal",), 5, "0713", "KGS"),
    (("jaggery",), 5, "1701", "KGS"),
    (("sugar",), 5, "1701", "KGS"),
    (("milk",), 0, "0401", "LTR"),
    (("curd",), 5, "0403", "KGS"),
    (("maggi",), 5, "1902", "NOS"),
    (("parle", "good day", "biscuit", "rusk", "cashew"), 5, "1905", "NOS"),
    (("bread",), 0, "1905", "NOS"),
    (("puff", "cake", "pastry"), 5, "1905", "NOS"),
    (("red label",), 5, "0902", "NOS"),
    (("coffee", "bru"), 5, "2101", "NOS"),
    (("surf", "vim"), 18, "3402", "NOS"),
    (("coca cola", "cola", "coke"), 40, "2202", "NOS"),
    (("lay's", "chips"), 5, "2106", "NOS"),
    (("dettol",), 18, "3808", "NOS"),
]
CATEGORY_RATES = {"vegetables": (0, "0709", "KGS"), "greens": (0, "0709", "KGS"), "fruits": (0, "0803", "KGS")}


def default_rate(name: str, category: str) -> tuple[float, str, str]:
    n = name.casefold()
    if category == "service":       # salon work at 18%; a cup of tea at the bakery counter is a restaurant service
        return (18, "999721", "OTH") if any(w in n for w in SALON) else (5, "996331", "OTH")
    if category in CATEGORY_RATES:
        return CATEGORY_RATES[category]
    for words, rate, hsn, uqc in RATES:
        if any(w in n for w in words):
            return rate, hsn, uqc
    return 18, "", "NOS"            # unknown: the standard rate, and the HSN left for the owner to fill in


def fill_rates(con) -> None:
    """Products without a GST rate get the default for their name (a shop's own change is never overwritten)."""
    for p in con.execute("SELECT id, name, category FROM products WHERE gst_rate IS NULL").fetchall():
        rate, hsn, uqc = default_rate(p["name"], p["category"])
        con.execute("UPDATE products SET gst_rate=?, hsn=?, uqc=? WHERE id=?", (rate, hsn, uqc, p["id"]))


# --- settings -----------------------------------------------------------------------------------------------------------
SETTINGS = {"gst_scheme": "none", "gst_filing": "quarterly", "ca_fee": "0", "gstin": ""}


def settings(con) -> dict:
    out = dict(SETTINGS)
    for r in con.execute("SELECT key, value FROM settings WHERE key IN (%s)" % ",".join("?" * len(SETTINGS)), list(SETTINGS)):
        out[r["key"]] = r["value"]
    out["ca_fee"] = float(out["ca_fee"] or 0)
    return out


def save_settings(con, **values) -> dict:
    for k, v in values.items():
        if k in SETTINGS and v is not None:
            con.execute("INSERT INTO settings(key,value,at) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, at=excluded.at",
                        (k, str(v), db.now().isoformat()))
    return settings(con)


# --- periods ------------------------------------------------------------------------------------------------------------
def fy_start(d: date) -> date:
    return date(d.year if d.month >= 4 else d.year - 1, 4, 1)


def quarter_of(d: date) -> tuple[date, date]:
    """Indian GST quarters: Apr-Jun, Jul-Sep, Oct-Dec, Jan-Mar."""
    first = ((d.month - 1) // 3) * 3 + 1
    start = date(d.year, first, 1)
    end = date(d.year, first + 2, calendar.monthrange(d.year, first + 2)[1])
    return start, end


def month_of(d: date) -> tuple[date, date]:
    return date(d.year, d.month, 1), date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def _next_month(d: date, day: int) -> date:
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return date(y, m, day)


def period_for(scheme: str, filing: str, when: date) -> tuple[date, date]:
    return quarter_of(when) if scheme == "composition" or (scheme == "regular" and filing == "quarterly") else month_of(when)


def label(start: date, end: date) -> str:
    return start.strftime("%b %Y") if start.month == end.month else f"{start.strftime('%b')}–{end.strftime('%b %Y')}"


# --- what was sold and bought ---------------------------------------------------------------------------------------------
def _lines(con, kind: str, start: date, end: date) -> list[dict]:
    """Every line of every sale (or delivery) in the dates, at what was actually taken: a sale said with its total
    ("2 Maggi for 30") spreads that total over its lines."""
    rows = con.execute("""
        SELECT e.id, e.total, l.qty, l.unit_price, l.unit_cost, p.name, p.gst_rate, p.hsn, p.uqc, p.category
        FROM entries e JOIN lines l ON l.entry_id=e.id JOIN products p ON p.id=l.product_id
        WHERE e.kind=? AND e.undone=0 AND e.at>=? AND e.at<?""",
        (kind, start.isoformat(), (end + timedelta(days=1)).isoformat())).fetchall()
    if kind != "sale":
        return [{**dict(r), "value": r["qty"] * r["unit_cost"]} for r in rows]
    listed: dict[int, float] = {}
    for r in rows:
        listed[r["id"]] = listed.get(r["id"], 0) + r["qty"] * r["unit_price"]
    out = []
    for r in rows:
        value = r["qty"] * r["unit_price"]
        if listed[r["id"]] and r["total"]:
            value *= r["total"] / listed[r["id"]]
        out.append({**dict(r), "value": value})
    return out


def _split(value: float, rate: float) -> tuple[float, float]:
    taxable = value / (1 + rate / 100)
    return taxable, value - taxable


def _r(x: float) -> float:
    return round(x, 2)


def rate_table(lines: list[dict]) -> list[dict]:
    by: dict[float, dict] = {}
    for l in lines:
        rate = l["gst_rate"] or 0
        taxable, tax = _split(l["value"], rate)
        b = by.setdefault(rate, {"rate": rate, "value": 0.0, "taxable": 0.0, "tax": 0.0})
        b["value"] += l["value"]; b["taxable"] += taxable; b["tax"] += tax
    return [{"rate": b["rate"], "value": _r(b["value"]), "taxable": _r(b["taxable"]),
             "cgst": _r(b["tax"] / 2), "sgst": _r(b["tax"] / 2)} for b in sorted(by.values(), key=lambda b: b["rate"])]


def hsn_table(lines: list[dict]) -> list[dict]:
    by: dict[tuple, dict] = {}
    for l in lines:
        rate = l["gst_rate"] or 0
        key = (l["hsn"] or "", rate)
        taxable, tax = _split(l["value"], rate)
        b = by.setdefault(key, {"hsn": key[0], "rate": rate, "uqc": l["uqc"] or "NOS", "qty": 0.0, "value": 0.0,
                                "taxable": 0.0, "tax": 0.0, "items": set()})
        b["qty"] += l["qty"]; b["value"] += l["value"]; b["taxable"] += taxable; b["tax"] += tax
        b["items"].add(l["name"])
    return [{"hsn": b["hsn"] or "—", "rate": b["rate"], "uqc": b["uqc"], "qty": round(b["qty"], 3), "value": _r(b["value"]),
             "taxable": _r(b["taxable"]), "cgst": _r(b["tax"] / 2), "sgst": _r(b["tax"] / 2),
             "items": ", ".join(sorted(b["items"]))[:120]} for b in sorted(by.values(), key=lambda b: (b["hsn"], b["rate"]))]


# --- the return for a period ------------------------------------------------------------------------------------------------
def summary(con, when: date | None = None) -> dict:
    s = settings(con)
    scheme, filing = s["gst_scheme"], s["gst_filing"]
    today = db.now().date()
    when = when or today
    start, end = period_for(scheme, filing, when)
    sales, buys = _lines(con, "sale", start, end), _lines(con, "stock_in", start, end)
    rates = rate_table(sales)
    turnover = sum(r["value"] for r in rates)
    taxable_goods = sum(r["value"] for r in rates if r["rate"] > 0)
    nil = sum(r["value"] for r in rates if r["rate"] == 0)
    services = any(l["category"] == "service" for l in sales) or con.execute(
        "SELECT 1 FROM products WHERE category='service' LIMIT 1").fetchone() is not None
    out = {"scheme": scheme, "filing": filing, "period": label(start, end), "start": start.isoformat(), "end": end.isoformat(),
           "complete": end < today, "turnover": _r(turnover), "rates": rates, "nil_rated": _r(nil),
           "ca_fee": s["ca_fee"], "gstin": s["gstin"], "returns": [], "notes": []}

    # the year so far, against the registration (or composition) limit
    fy = fy_start(today)
    year_lines = _lines(con, "sale", fy, today)
    year = sum(l["value"] for l in year_lines)
    days = (today - fy).days + 1
    pace = year / days * 365 if days else 0
    # a salon is a service business (Rs 20 lakh limit) when most of its money comes from services
    kind = "services" if services and sum(l["value"] for l in year_lines if l["category"] == "service") > year / 2 else "goods"
    limit = COMPOSITION_LIMIT if scheme == "composition" else LIMIT[kind]
    cross = None
    if year < limit and year and pace > limit:
        cross = (fy + timedelta(days=int(limit / (year / days)))).isoformat()
    out["year"] = {"from": fy.isoformat(), "turnover": round(year), "pace": round(pace), "limit": limit, "kind": kind,
                   "share": round(year / limit * 100, 1), "cross_on": cross}

    if scheme == "composition":
        tax = taxable_goods * COMPOSITION_RATE
        out.update(tax=_r(tax), cgst=_r(tax / 2), sgst=_r(tax / 2), payable=_r(tax))
        out["returns"] = [{"form": "CMP-08", "what": f"Pay 1% of taxable sales for {label(start, end)}",
                           "due": _next_month(end, 18).isoformat(), "amount": _r(tax)},
                          {"form": "GSTR-4", "what": f"Yearly return for FY {fy.year}-{str(fy.year + 1)[2:]}",
                           "due": date(fy.year + 1, 4, 30).isoformat(), "amount": None}]
        out["notes"].append("Composition shops can't charge GST on the bill or claim input tax credit. Write “composition taxable person” on bills.")
    elif scheme == "regular":
        itc_rates = rate_table(buys)
        out_tax = sum(r["cgst"] + r["sgst"] for r in rates)
        itc = sum(r["cgst"] + r["sgst"] for r in itc_rates)
        net = out_tax - itc
        out.update(tax=_r(out_tax), itc=_r(itc), itc_rates=itc_rates, payable=_r(max(0, net)), carry=_r(max(0, -net)),
                   cgst=_r(max(0, net) / 2), sgst=_r(max(0, net) / 2), hsn=hsn_table(sales),
                   gstr3b={"3.1(a) taxable value": _r(sum(r["taxable"] for r in rates if r["rate"] > 0)),
                           "3.1(a) CGST": _r(sum(r["cgst"] for r in rates)), "3.1(a) SGST": _r(sum(r["sgst"] for r in rates)),
                           "3.1(c) nil-rated": _r(nil),
                           "4(A)(5) ITC CGST": _r(itc / 2), "4(A)(5) ITC SGST": _r(itc / 2),
                           "6.1 cash CGST": _r(max(0, net) / 2), "6.1 cash SGST": _r(max(0, net) / 2)})
        q = filing == "quarterly"
        out["returns"] = [{"form": "GSTR-1", "what": f"Sales for {label(start, end)}: B2C by rate and HSN summary",
                           "due": _next_month(end, 13 if q else 11).isoformat(), "amount": None},
                          {"form": "GSTR-3B", "what": f"Tax on sales minus input credit, {label(start, end)}",
                           "due": _next_month(end, 22 if q else 20).isoformat(), "amount": _r(max(0, net))}]
        if q:
            out["notes"].append("Quarterly (QRMP): in the first two months of the quarter, pay by the 25th with PMT-06.")
        out["notes"].append("Input credit is an estimate from your deliveries. Claim only what's on your suppliers’ tax "
                            "invoices and shows in GSTR-2B.")
        if not sales and not buys:
            mm = end.strftime("%m%Y")
            out["notes"].append(f"Nothing sold or bought: a nil GSTR-3B can be filed by SMS to 14409: NIL 3B <your GSTIN> {mm}.")
    else:
        out.update(tax=0, payable=0)
        left = limit - year
        msg = (f"You don't need GST registration yet: ₹{lang.rupees(round(year))} of ₹{lang.rupees(limit)} this year."
               if year < limit else "Your sales this year are past the GST limit: register within 30 days.")
        if cross:
            msg += f" At this pace you'd cross the limit around {datetime.fromisoformat(cross).strftime('%d %b %Y')}."
        elif year < limit:
            msg += f" ₹{lang.rupees(round(left))} to go."
        out["notes"].append(msg)
    if s["ca_fee"]:
        out["saving_year"] = round(s["ca_fee"] * 12)
    out["unrated"] = [p["name"] for p in db.products(con) if not p["hsn"]][:8]
    return out


def answer(con, code: str) -> dict:
    """'how much GST do I pay?': this period's amount and the next due date, said in the shop's language."""
    s = summary(con)
    due = next((r for r in s["returns"] if r["amount"] is not None), s["returns"][0] if s["returns"] else None)
    if s["scheme"] == "none":
        reply = lang.say("gst_none", code, t=lang.rupees(s["year"]["turnover"]), limit=lang.rupees(s["year"]["limit"]))
    else:
        when = datetime.fromisoformat(due["due"]).strftime("%d %b")
        reply = lang.say("gst_due", code, period=s["period"], amount=lang.rupees(s["payable"]), form=due["form"], due=when)
    rows = [{"rate": f"{r['rate']:g}%", "sales": r["value"], "taxable": r["taxable"], "gst": _r(r["cgst"] + r["sgst"])} for r in s["rates"]]
    return {"reply": reply, "table": rows, "columns": ["rate", "sales", "taxable", "gst"]}


def export_csv(con, when: date | None = None) -> str:
    """The period's numbers as a sheet to copy onto the GST portal (or send to the CA)."""
    s = summary(con, when)
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow(["Picoq GST sheet", s["period"], s["scheme"], "Prepared from recorded sales; check before filing"])
    w.writerow([])
    if s["scheme"] == "regular":
        w.writerow(["GSTR-3B box", "Amount"])
        for k, v in s["gstr3b"].items():
            w.writerow([k, v])
        w.writerow([])
    w.writerow(["GSTR-1 Table 7 (B2C others): rate %", "Sales incl. GST", "Taxable value", "CGST", "SGST"])
    for r in s["rates"]:
        w.writerow([r["rate"], r["value"], r["taxable"], r["cgst"], r["sgst"]])
    if s.get("hsn"):
        w.writerow([])
        w.writerow(["GSTR-1 Table 12 HSN", "Rate %", "UQC", "Quantity", "Total value", "Taxable value", "CGST", "SGST", "Items"])
        for h in s["hsn"]:
            w.writerow([h["hsn"], h["rate"], h["uqc"], h["qty"], h["value"], h["taxable"], h["cgst"], h["sgst"], h["items"]])
    if s["scheme"] == "composition":
        w.writerow([])
        w.writerow(["CMP-08", "Taxable turnover", "CGST 0.5%", "SGST 0.5%"])
        w.writerow(["", sum(r["value"] for r in s["rates"] if r["rate"] > 0), s["cgst"], s["sgst"]])
    w.writerow([])
    for r in s["returns"]:
        w.writerow([r["form"], r["what"], "due " + r["due"], r["amount"] if r["amount"] is not None else ""])
    return f.getvalue()
