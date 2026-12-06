"""Formal validation against a published textbook example.

Source: Sullivan, W.G., Wicks, E.M., Koelling, C.P. (2019) Engineering Economy, 17th ed.
(Global Edition), Pearson. Example 5-1 (PW method, p. 223), revisited in Example 5-6 (FW,
p. 229), Example 5-8 (AW, p. 231-232), Example 5-13 (IRR, p. 238-239) and Table 5-2
(simple and discounted payback, p. 248).

Problem (Example 5-1): new equipment for a manual welding operation costs $25,000, has a market
value of $5,000 at the end of a five-year study period and gives $8,000 per year of increased
productivity after extra operating costs. MARR = 20 % per year, discrete end-of-year (EOY) cash
flows, no taxes. Is the proposal sound?

How it is fed to the tool: the inputs are entered as an ordinary Project and run through the
same evaluate() used by the app. Nothing below is copied into the engine; the published
answers are kept only in TEXTBOOK and used for the comparison table.

    investment $25,000 at EOY 0      -> construction_years = 0, known fixed capital 25,000
    net annual saving $8,000, EOY 1-5 -> 1,000 units/yr sold at 8.00 per unit, zero operating cost
    market value $5,000 at EOY 5     -> salvage value = 20 % of the depreciable fixed capital
    MARR 20 %                        -> project discount rate 0.20
    no income tax, VAT, duty, debt or working capital

The tool labels money as OMR; the arithmetic is currency-neutral, so 1 OMR here stands for $1.
Run:  python -m validation.textbook_example_5_1
"""
from __future__ import annotations

from ofa.engine import evaluate
from ofa.models import Project

# Published answers (rounded as printed in the book). Payback values are whole EOYs (Table 5-2).
TEXTBOOK = {
    "pw": (934.29, "Example 5-1, p. 223"),
    "fw": (2324.80, "Example 5-6, p. 229"),
    "aw": (312.40, "Example 5-8, p. 232"),
    "irr": (0.2158, "Example 5-13, p. 239 (21.58 %; Fig. 5-8 gives 21.577 %)"),
    "payback_eoy": (4, "Table 5-2, θ = 4 years"),
    "discounted_payback_eoy": (5, "Table 5-2, θ′ = 5 years"),
}
# Table 5-2, EOY 0..5: column 2 (net cash flow), 3 (cumulative at 0 %), 4 (PW of each cash flow
# at 20 %) and 5 (cumulative PW at 20 %). The book prints whole dollars and leaves column 3 blank
# at EOY 5 (None). Column 5 is the running sum of the ROUNDED column-4 values, so it can differ
# from the exact sum by up to 0.5 $ per term: the tolerance below allows exactly that.
TABLE_5_2 = {"cf": [-25000, 8000, 8000, 8000, 8000, 13000],
             "cum_0": [-25000, -17000, -9000, -1000, 7000, None],
             "pw_20": [-25000, 6667, 5556, 4630, 3858, 5223],
             "cum_20": [-25000, -18333, -12777, -8147, -4289, 934]}

# Differences that are understood and do not indicate an error in the tool.
EXPLAINED = {
    ("pw_20", 5): "Book prints 5,223 so that column 5 adds up to its rounded total (−4,289 + 5,223 "
                  "= 934). Exact value: 13,000 × (P/F, 20 %, 5) = 13,000 × 0.401878 = 5,224.41.",
}


def build_project() -> Project:
    p = Project()
    p.meta.name = "Validation: Sullivan et al. Example 5-1 (welding equipment)"
    p.meta.product = "Increased welding output (net saving)"
    s = p.spec
    s.capacity_value, s.capacity_unit = 1000.0, "t/year"
    s.utilization, s.ramp_up, s.saleable_yield = 1.0, [], 1.0
    s.lifetime_years, s.construction_years = 5, 0
    c = p.capex
    c.fci_lump_sum = 25_000.0
    c.wc_method, c.wc_value = "value", 0.0
    c.vat_applicable_share = 0.0
    p.revenue.price = 8.0                       # 1,000 units × 8.00 = 8,000 per year
    t = p.tax
    t.cit_rate, t.vat_rate, t.customs_duty_rate = 0.0, 0.0, 0.0
    t.salvage_pct = 5_000.0 / 25_000.0          # market value at end of year 5
    p.financing.discount_rate = 0.20
    p.financing.debt_share = 0.0
    return p


def run():
    """Return (rows, results). Each row: quantity, textbook, tool, difference, note."""
    r = evaluate(build_project())
    tool = {"pw": r.value("npv"), "fw": r.value("fw"), "aw": r.value("aw"), "irr": r.value("irr"),
            "payback_eoy": r.value("payback_eoy"),
            "discounted_payback_eoy": r.value("discounted_payback_eoy")}
    names = {"pw": "Present worth PW(20 %)", "fw": "Future worth FW(20 %)",
             "aw": "Annual worth AW(20 %)", "irr": "Internal rate of return",
             "payback_eoy": "Simple payback θ (EOY)",
             "discounted_payback_eoy": "Discounted payback θ′ (EOY)"}
    tol = {"pw": 0.01, "fw": 0.01, "aw": 0.01, "irr": 0.00005, "payback_eoy": 0,
           "discounted_payback_eoy": 0}
    rows = []
    for k, (book, ref) in TEXTBOOK.items():
        v = tool[k]
        diff = None if v is None else v - book
        ok = v is not None and abs(diff) <= tol[k] + 1e-12
        rows.append({"quantity": names[k], "textbook": book, "tool": v, "difference": diff,
                     "tolerance": tol[k], "pass": ok, "reference": ref, "explanation": ""})
    df = r.table
    cols = (("project_cash_flow", "cf", "Net cash flow", lambda k: 0.0),
            ("cumulative_project_cf", "cum_0", "Cumulative CF at 0 %", lambda k: 0.0),
            ("discounted_project_cf", "pw_20", "PW of cash flow at 20 %", lambda k: 0.5),
            ("cumulative_discounted_project_cf", "cum_20", "Cumulative PW at 20 %",
             lambda k: 0.5 * k))
    for col, key, label, tol_k in cols:
        for i, eoy in enumerate(df.year):
            book = TABLE_5_2[key][i]
            if book is None:
                continue
            v = float(df[col].iloc[i])
            t = tol_k(int(eoy)) + 1e-6
            ok = abs(v - book) <= t
            rows.append({"quantity": f"{label}, EOY {int(eoy)}", "textbook": book, "tool": v,
                         "difference": v - book, "tolerance": t, "pass": ok,
                         "reference": "Table 5-2, p. 248 (whole dollars)",
                         "explanation": "" if ok else EXPLAINED.get((key, int(eoy)), "")})
    return rows, r


if __name__ == "__main__":
    rows, r = run()
    for x in rows:
        print(f"{x['quantity']:36s} book {x['textbook']:>12,.4f}  tool {x['tool']:>14,.4f}  "
              f"{'PASS' if x['pass'] else ('EXPLAINED' if x['explanation'] else 'FAIL')}")
    print("cash flows:", list(r.table.project_cash_flow.round(2)))
    print("interpolated paybacks (years from start-up):", r.value("payback"),
          r.value("discounted_payback"))
