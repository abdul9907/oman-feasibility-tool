"""12 Dec 2026 additions: EBITDA, free-zone tax-holiday rules, database update files, quotation upload,
the marble-waste calcium carbonate process."""
import csv
import io
import json
import sqlite3
from pathlib import Path

import openpyxl
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from ofa.ai.drafter import apply_review, draft_project
from ofa.data import updates as upd
from ofa.data import zone_rules
from ofa.data.apply import apply_location
from ofa.data.registry import Registry
from ofa.defaults import INDUSTRIES
from ofa.documents import quotation as Q
from ofa.documents.pdf_extract import PageText
from ofa.engine.cashflow import evaluate
from ofa.knowledge import equipment as eq
from ofa.knowledge.processes import M, STOICH, TEMPLATES, find_template
from ofa.storage.projects import SAMPLES, load

ROOT = Path(__file__).resolve().parents[1]
CASE_D = sorted(SAMPLES.glob("case_d*.json"))[0]


@pytest.fixture()
def reg():
    return Registry(":memory:")


def case_d():
    return load(CASE_D)


# ------------------------------------------------------------------------------------------- EBITDA
def test_ebitda_is_revenue_minus_cash_operating_cost():
    r = evaluate(case_d())
    df = r.table
    s = df[df.operating_year == r.steady_year].iloc[0]
    assert r.value("ebitda") == pytest.approx(s.revenue - s.opex)
    assert r.value("ebitda_margin") == pytest.approx((s.revenue - s.opex) / s.revenue)
    op = df[df.operating_year > 0]
    assert r.value("avg_ebitda") == pytest.approx((op.revenue - op.opex).mean())
    # net profit is EBITDA − depreciation − interest − tax (no salvage in the steady year)
    assert s.net_profit == pytest.approx(s.ebitda - s.depreciation - s.interest - s.corporate_tax)


def test_ebitda_absent_without_price():
    p = case_d()
    p.revenue.price = None
    r = evaluate(p, compute_msp=False)
    assert r.value("ebitda") is None and r.value("ebitda_margin") is None


# ------------------------------------------------------------------------------------------- zone rules
def _at(reg, loc, **terms):
    p = case_d()
    p.zone_terms = terms
    p.user_values.update({"land_sohar_fz": 0.4, "land_salalah_fz": 0.4, "land_mazunah_fz": 0.4})
    return apply_location(p, reg, loc)[0]


@pytest.mark.parametrize("om,years", [(10, 0), (15, 10), (24.9, 10), (25, 15), (35, 20), (50, 20)])
def test_sohar_freezone_old_regime_holiday_follows_omanisation(reg, om, years):
    q = _at(reg, "sohar_fz", licence_date="2023-06-01", omanisation_pct=om)
    # 25 years at 50 % is capped at the 20-year operating life of Case D
    assert q.tax.tax_holiday_years == min(years if om < 50 else 25, q.spec.lifetime_years)
    assert zone_rules.is_locked(q)


def test_new_law_gives_ten_years_and_extensions_only_for_special_activities(reg):
    q = _at(reg, "sohar_fz", licence_date="2027-01-01", omanisation_pct=20)
    assert q.tax.tax_holiday_years == 10
    q = _at(reg, "sohar_fz", licence_date="2027-01-01", omanisation_pct=20, extensions_assumed=2)
    assert q.tax.tax_holiday_years == 10                       # not a special activity: no extension
    q = _at(reg, "sohar_fz", licence_date="2027-01-01", omanisation_pct=20, special_activity="Recycling",
            extensions_assumed=1)
    assert q.tax.tax_holiday_years == 20
    q = _at(reg, "sohar_fz", licence_date="2027-01-01", omanisation_pct=10)
    assert q.tax.tax_holiday_years == 0                        # below the zone minimum
    q = _at(reg, "salalah_fz", licence_date="2027-01-01", omanisation_pct=30, excluded_sector=True)
    assert q.tax.tax_holiday_years == 0


def test_rules_override_typed_holiday_and_claims(reg):
    p = case_d()
    p.tax.tax_holiday_years = 3
    p.provenance["tax.tax_holiday_years"] = "user_supplied"
    p.incentives_claimed["sezad_duqm"] = ["tax_holiday"]
    p.zone_terms = {"licence_date": "2026-10-01", "omanisation_pct": 30}
    q = apply_location(p, reg, "sezad_duqm")[0]
    assert q.tax.tax_holiday_years == 10
    assert q.provenance["tax.tax_holiday_years"].startswith("rule:")


def test_without_terms_the_old_claim_behaviour_is_unchanged(reg):
    p = case_d()
    p.incentives_claimed["sohar_fz"] = ["tax_holiday"]
    p.user_values["land_sohar_fz"] = 0.4
    q = apply_location(p, reg, "sohar_fz")[0]
    assert q.tax.tax_holiday_years == 20                       # 25-year incentive capped at the life
    assert not zone_rules.is_locked(q)


def test_moving_to_a_mainland_site_clears_rule_values(reg):
    q = _at(reg, "sohar_fz", licence_date="2027-01-01", omanisation_pct=20, strategic=True, rent_free_years=5)
    assert q.tax.tax_holiday_years == 10 and q.opex.land_rent_free_years == 5
    m = apply_location(q, reg, "sohar_ic")[0]
    assert m.tax.tax_holiday_years == 0 and m.opex.land_rent_free_years == 0
    assert not zone_rules.is_locked(m)


def test_rent_free_years_remove_land_rent_in_those_years(reg):
    q = _at(reg, "sohar_fz", licence_date="2027-01-01", omanisation_pct=20, strategic=True, rent_free_years=4)
    df = evaluate(q).table
    op = df[df.operating_year > 0]
    assert (op[op.operating_year <= 4]["fix: Land rental"] == 0).all()
    assert (op[op.operating_year > 4]["fix: Land rental"] > 0).all()


def test_zone_rule_values_come_from_the_database(reg):
    reg.update("omanisation_sohar_fz_ext1", {"value": 30.0}, "test")
    q = _at(reg, "sohar_fz", licence_date="2023-06-01", omanisation_pct=27)
    assert q.tax.tax_holiday_years == 10                       # 27 % no longer reaches the 15-year tier


# ------------------------------------------------------------------------------------------- database sync
def test_existing_database_receives_new_seed_parameters(tmp_path):
    db = tmp_path / "old.sqlite"
    Registry(db)
    con = sqlite3.connect(db)
    con.execute("DELETE FROM parameters WHERE id LIKE 'omanisation_%'")
    loc = json.loads(con.execute("SELECT data FROM locations WHERE id='sohar_fz'").fetchone()[0])
    loc.pop("zone_rules")
    con.execute("UPDATE locations SET data=? WHERE id='sohar_fz'", (json.dumps(loc),))
    con.execute("UPDATE parameters SET value=7 WHERE id='vat_standard_rate'")
    con.commit()
    con.close()
    r = Registry(db)
    assert r.get("omanisation_min_sohar_fz")["value"] == 15
    assert "zone_rules" in r.location("sohar_fz")
    assert r.get("vat_standard_rate")["value"] == 7            # the user's edit is kept


# ------------------------------------------------------------------------------------------- database updates
def test_update_workbook_round_trip(reg):
    wb = openpyxl.load_workbook(io.BytesIO(upd.update_workbook(reg)))
    ws = wb["Parameters"]
    for r in range(2, ws.max_row + 1):
        pid = ws.cell(r, 1).value
        if pid == "vat_standard_rate":
            ws.cell(r, 5).value = 0.07
            ws.cell(r, 6).value = "fraction"
        if pid == "elec_cost_reflective":
            ws.cell(r, 5).value = 24
            ws.cell(r, 6).value = "baisa/kWh"
    ws2 = wb["Incentives"]
    for r in range(2, ws2.max_row + 1):
        if ws2.cell(r, 1).value == "salalah_fz/tax_holiday":
            ws2.cell(r, 7).value = 25
    buf = io.BytesIO()
    wb.save(buf)
    ch = {c.id: c for c in upd.read_update_file(reg, buf.getvalue(), "u.xlsx")}
    assert set(ch) == {"vat_standard_rate", "elec_cost_reflective", "salalah_fz/tax_holiday"}
    assert ch["vat_standard_rate"].new_value == pytest.approx(7.0)
    assert ch["elec_cost_reflective"].new_value == pytest.approx(0.024)
    assert ch["elec_cost_reflective"].fields["status"] == "user_supplied"     # no source given
    done, errs = upd.apply_changes(reg, list(ch.values()), "test")
    assert len(done) == 3 and not errs
    assert reg.get("vat_standard_rate")["value"] == pytest.approx(7.0)
    assert next(i for i in reg.location("salalah_fz")["incentives"] if i["id"] == "tax_holiday")["value"] == 25
    assert any(x["param_id"] == "location:salalah_fz" for x in reg.change_log())


def test_csv_by_name_and_open_project_picks_up_the_change(reg):
    p = case_d()
    p, _ = apply_location(p, reg, p.spec.location_id)
    npv0 = evaluate(p).value("npv")
    rows = [{"name": "Corporate income tax, standard rate", "value": "20", "unit": "%",
             "source organisation": "Tax Authority", "source link": "https://tms.taxoman.gov.om",
             "date retrieved": "2027-01-05"}]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    ch = upd.read_update_file(reg, buf.getvalue().encode(), "u.csv")
    assert len(ch) == 1 and ch[0].id == "cit_standard_rate" and not ch[0].error
    upd.apply_changes(reg, ch, "test")
    q, _ = apply_location(p, reg, p.spec.location_id)
    assert q.tax.cit_rate == pytest.approx(0.20)
    assert evaluate(q).value("npv") < npv0


def test_update_refuses_bad_rows_but_keeps_good_ones(reg):
    data = json.dumps({"parameters": [{"id": "vat_standard_rate", "value": 6},
                                      {"id": "no_such_param", "value": 1},
                                      {"id": "water_commercial", "value": 2, "unit": "furlongs"}]})
    ch = upd.read_update_file(reg, data.encode(), "u.json")
    errors = [c for c in ch if c.error]
    assert len(errors) == 2
    done, errs = upd.apply_changes(reg, ch, "t")
    assert len(done) == 1 and len(errs) == 2 and reg.get("vat_standard_rate")["value"] == 6


def test_full_export_reimport_shows_no_changes(reg):
    assert upd.read_update_file(reg, reg.export_json().encode(), "db.json") == []


def test_document_scan_finds_known_parameters(reg):
    txt = ("Circular on tariffs\nThe standard VAT rate shall be 7% from 1 January 2027.\n"
           "Cost Reflective Tariff for industrial customers: 22 baisa/kWh\n"
           "Land lease in Sohar Freezone: 450 baisa per m2 per year\n"
           "Omanisation in Sohar Freezone must not be less than 20 %\n")
    ch = {c.id: c for c in upd.scan_document(reg, [PageText(1, txt, "text")])}
    assert ch["vat_standard_rate"].new_value == 7
    assert ch["elec_cost_reflective"].new_value == pytest.approx(0.022)
    assert ch["land_sohar_fz"].new_value == pytest.approx(0.45)
    assert ch["omanisation_min_sohar_fz"].new_value == 20
    c = upd.document_fields(ch["vat_standard_rate"], "Tax Authority", "https://example.org/circular.pdf", "c.pdf")
    done, errs = upd.apply_changes(reg, [c], "doc")
    assert not errs and reg.get("vat_standard_rate")["status"] == "verified"


# ------------------------------------------------------------------------------------------- quotations
TABLE_QUOTE = """ACME Process Equipment GmbH
Quotation No. Q-2021-118   Date: 14.03.2021
Prices: FOB Hamburg. All prices in EUR.
Item Description Qty Unit price Total
1 Hydrator, paddle type with dust scrubber, 30 t/h 1 1,450,000.00 1,450,000.00
2 Air classifier, 45 kW fan 2 185,000.00 370,000.00
3 Reject mill (ball mill), 90 kW 1 410,000.00 410,000.00
4 Product silos 500 m3 3 95,000.00 285,000.00
Packing and sea freight to Sohar 1 120,000.00 120,000.00
Sub-total 2,635,000.00
Total EUR 2,635,000.00
"""


def _pdf(text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in text.splitlines():
        c.drawString(40, y, line)
        y -= 16
    c.save()
    return buf.getvalue()


def test_quotation_table_is_read_with_quantities_and_total_check():
    q = Q.parse(Q.read_file(_pdf(TABLE_QUOTE), "acme.pdf"), "acme.pdf")
    assert (q.currency, q.incoterm, q.year) == ("EUR", "FOB", 2021)
    assert "ACME" in q.supplier
    items = {x.description.split(",")[0]: x for x in q.items}
    assert items["Air classifier"].quantity == 2 and items["Air classifier"].unit_price == 185_000
    assert items["Product silos 500 m3"].quantity == 3
    assert [x.description for x in q.extras] == ["Packing and sea freight to Sohar"]
    assert q.check_total().startswith("Items add up to the stated total")


def test_quotation_formats_excel_and_text():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Supplier: Gulf Industrial Supplies LLC"])
    ws.append(["Currency: USD"])
    ws.append(["Description", "Qty", "Unit price", "Amount"])
    ws.append(["Bucket elevator", 2, 40000, 80000])
    ws.append(["Filter press", 1, 260000, 260000])
    buf = io.BytesIO()
    wb.save(buf)
    q = Q.parse(Q.read_file(buf.getvalue(), "q.xlsx"), "q.xlsx")
    got = {(x.description, x.quantity, x.unit_price, x.currency) for x in q.items}
    assert got == {("Bucket elevator", 2, 40000, "USD"), ("Filter press", 1, 260000, "USD")}
    t = "Date: 5 June 2026\n2 x Air classifier ..... USD 210,000 each\nHydrator: OMR 145,000\n"
    q = Q.parse([PageText(1, t, "text")], "t.txt")
    by = {x.description: x for x in q.items}
    assert by["Air classifier"].quantity == 2 and by["Air classifier"].total == 420_000
    assert by["Hydrator"].currency == "OMR"


def test_existing_sample_pdf_still_reads():
    q = Q.parse(Q.read_file((ROOT / "tests/fixtures/sample_quotation.pdf").read_bytes(), "s.pdf", use_ocr=False),
                "s.pdf")
    assert [round(x.total) for x in q.items] == [1_630_000, 1_090_000, 1_220_000]


def test_quotation_updates_matching_equipment_prices():
    p = case_d()
    p.fx_rates["EUR"] = 0.42
    q = Q.parse([PageText(1, TABLE_QUOTE, "text")], "acme.pdf")
    m = Q.match(q.items, p)
    keys = {x.description.split(",")[0]: mm["key"] for x, mm in zip(q.items, m)}
    assert keys["Hydrator"] == "capex:0"                     # Hydrator with dust scrubber
    assert keys["Air classifier"] == "capex:1"               # Air classifier & reject mill
    rows = [dict(key=mm["key"] or "new", description=x.description, quantity=x.quantity, unit_price=x.unit_price,
                 currency=x.currency, page=1) for x, mm in zip(q.items, m)]
    r0 = evaluate(p)
    p2, log = Q.apply_quote(p, rows, q, freight=True, escalate=True)
    e1 = p2.capex.equipment[1]
    # two quoted items (classifier × 2 and reject mill) go to the same line and are added together
    assert e1.currency == "EUR" and e1.quantity == 1
    assert e1.cost == pytest.approx((2 * 185_000 + 410_000) * Q.FREIGHT_FACTOR)
    assert e1.cost_index_ratio == pytest.approx(797.9 / 708.8)   # CEPCI 2021 → 2023
    assert p2.provenance["capex.equipment[1].cost"].startswith("document:acme.pdf")
    assert evaluate(p2).value("tci") != r0.value("tci")
    with pytest.raises(ValueError):
        Q.apply_quote(case_d(), rows, q)                     # no EUR exchange rate in the project


def test_quotation_updates_typed_equipment_list_item():
    p = case_d()
    p.equipment_design = eq.new_design(p)
    i = next(k for k, it in enumerate(p.equipment_design["items"]) if it["kind"] == "silo")
    q = Q.parse([PageText(1, "Currency: USD\nProduct silo 200 m3 2 60,000 120,000", "t")], "s.txt")
    p2, _ = Q.apply_quote(p, [dict(key=f"design:{i}", description="Product silo", quantity=2, unit_price=60000,
                                   currency="USD", page=1)], q)
    it = p2.equipment_design["items"][i]
    assert it["quote_usd"] == 60000 and it["quantity"] == 2


# ------------------------------------------------------------------------------------------- marble waste PCC
@pytest.mark.parametrize("typed", ["Calcium Carbonate production from marble waste powder",
                                   "calcium carbonate from marble waste", "Calcium carbonate", "PCC",
                                   "Precipitated calcium carbonate"])
def test_marble_case_is_recognised_when_typed(typed):
    assert find_template(typed)[0] == "calcium_carbonate_marble"
    assert eq.recognize(typed)["family"] == "pcc_marble"


def test_ground_calcium_carbonate_keeps_the_mineral_route():
    assert find_template("Ground calcium carbonate")[0] == "cat_ground_calcium_carbonate"
    assert eq.recognize("Ground calcium carbonate")["family"] == "mineral_grinding"


def test_marble_case_is_not_a_listed_option_or_sample():
    listed = " ".join(x.lower() for ps in INDUSTRIES.values() for x in ps)
    assert "marble waste" not in listed                  # found by typing it, never offered in the list
    assert not any("marble" in f.name or "carbonate" in f.name for f in SAMPLES.glob("*.json"))


def test_marble_template_balance_and_draft(reg):
    T = TEMPLATES["calcium_carbonate_marble"]
    feed = T["materials"][0]
    assert feed["basis"] == STOICH and feed["sc"] == pytest.approx(1 / 0.95 / 0.90, rel=1e-4)
    co2 = T["emissions"][0]
    assert co2[1] == pytest.approx(M["CO2"] / M["CaCO3"] * (1 / 0.9 - 1), abs=1e-3)
    assert len(T["references"]) >= 3 and all("http" in r for r in T["references"])
    d = draft_project("Other", "Calcium Carbonate production from marble waste powder", 100, "t/day", "sohar_ic", reg)
    assert d.template_id == "calcium_carbonate_marble" and d.project.revenue.price is None
    rows = [dict(r, include=True) for r in d.proposals]
    p = apply_review(d, rows, {m["id"]: {"elec_cost_reflective": 0.03, "natural_gas_industrial": 3.0}.get(m["id"], 1.0)
                               for m in d.missing})
    p, _ = apply_location(p, reg, p.spec.location_id)
    r = evaluate(p)
    assert r.value("msp") > 0 and r.value("tci") > 0
    assert "process_references" in p.notes
    design = eq.design_for(p)
    assert design["family"] == "pcc_marble"
    from ofa.costing.equipment_list import cost_items
    rows = cost_items(design["items"])
    assert all(r["status"] in ("Correlation", "Screening reference cost", "Allowance", "Inside the plant factors") for r in rows)


# ------------------------------------------------------------------------------------------- UI
def test_inputs_page_locks_the_tax_holiday_set_by_zone_rules():
    from streamlit.testing.v1 import AppTest
    reg = Registry(":memory:")
    p = case_d()
    p.zone_terms = {"licence_date": "2023-06-01", "omanisation_pct": 30}
    p.user_values["land_sohar_fz"] = 0.4
    p, _ = apply_location(p, reg, "sohar_fz")
    at = AppTest.from_file(str(ROOT / "pages" / "2_Project_Inputs.py"), default_timeout=120)
    at.session_state["project"] = p
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    box = [n for n in at.number_input if n.label == "Tax holiday (years)"][0]
    assert box.disabled and box.value == 15


# ---- PDF reader fallbacks -------------------------------------------------------------------------

def _block(monkeypatch, *names):
    import builtins
    real = builtins.__import__

    def fake(name, *a, **k):
        if name.split(".")[0] in names:
            raise ImportError(f"No module named '{name}'")
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", fake)


def _sample_pdf():
    import pathlib
    return pathlib.Path("/mnt/project-files/deliverables/Sample_Quotation_Case_D_Hydration_Plant.pdf")


def _tiny_pdf():
    from reportlab.pdfgen import canvas
    import io
    b = io.BytesIO()
    c = canvas.Canvas(b)
    c.drawString(72, 750, "Quotation Q-1 Currency: USD")
    c.drawString(72, 730, "1 Mixer 1 50,000 50,000")
    c.drawString(72, 710, "Total ex works 50,000")
    c.save()
    return b.getvalue()


def test_pdf_falls_back_to_pypdf_without_pdfplumber(monkeypatch):
    from ofa.documents import quotation as Qt
    _block(monkeypatch, "pdfplumber")
    q = Qt.parse(Qt.read_file(_tiny_pdf(), "t.pdf", use_ocr=False), "t.pdf")
    assert [l.total for l in q.lines if l.kind == "item"] == [50000.0]


def test_pdf_without_any_reader_gives_install_hint(monkeypatch):
    from ofa.documents import pdf_extract as px
    _block(monkeypatch, "pdfplumber", "pypdf", "pypdfium2")
    with pytest.raises(px.PdfReaderMissing) as e:
        px.read_pdf(_tiny_pdf(), use_ocr=False)
    assert "pip install" in str(e.value)
