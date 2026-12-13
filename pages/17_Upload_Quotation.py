"""Upload a vendor quotation: read the item prices and update the machinery costs of the open assessment."""
import hashlib

import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.costing.cepci import CEPCI, DEFAULT_TARGET, LATEST_YEAR
from ofa.documents import pdf_extract as px
from ofa.documents import quotation as Q
from ofa.ui.state import get_project, next_steps, omr, page, results, set_project

page("Upload a quotation",
     "Read the item prices from a vendor quotation (PDF, Excel, CSV, Word or text) and use them as the machinery "
     "costs of the assessment. You check every line before anything changes.", "🧾")

p = get_project()
if p is None:
    st.info("Open or create an assessment first (New assessment or Saved projects): the quoted prices update its "
            "equipment.")
    st.stop()

ocr_ok = px.ocr_available()
up = st.file_uploader("Quotation file", type=["pdf", "xlsx", "csv", "docx", "txt"], key="quote_up")
if up is None:
    st.markdown("**How it works**\n"
                "1. The tool reads the currency, date, Incoterm and supplier, then every line with a description and a "
                "price (quantity × unit price = total is checked; specification numbers such as *45 kW* or "
                "*250 t/day* are ignored).\n"
                "2. Each item is matched to your equipment by its words. Change the match where it is wrong, or add "
                "the item as a new cost line.\n"
                "3. Choose whether to add freight (ex-works / FOB prices) and to escalate an older quotation with the "
                "CEPCI.\n"
                "4. Apply: the prices replace the old costs, tagged with the file and page, and the results update.")
    if not ocr_ok:
        st.caption("Scanned PDF pages need the optional OCR package (`pip install rapidocr_onnxruntime pypdfium2`).")
    st.stop()

data = up.getvalue()
key = hashlib.sha1(data).hexdigest()
if st.session_state.get("quote_key") != key:
    with st.spinner("Reading the quotation"):
        try:
            pages = Q.read_file(data, up.name, use_ocr=ocr_ok)
        except Exception as e:  # noqa: BLE001 - damaged or unsupported file
            st.error(f"This file cannot be read: {e}")
            st.stop()
    st.session_state.update(quote_key=key, quote=Q.parse(pages, up.name), quote_log=None)
q: Q.Quotation = st.session_state["quote"]

st.subheader("1 · What was read")
st.markdown(f"**Supplier:** {q.supplier or 'not found'}")
c2, c3, c4 = st.columns(3)
c2.metric("Date", q.date or "not found")
c3.metric("Currency", q.currency or "not stated", help=q.currency_basis)
c4.metric("Incoterm", q.incoterm or "not stated")
chk = q.check_total()
if chk:
    (st.success if chk.startswith("Items add up to the stated") else st.warning)(chk)
with st.expander("Text of the file (to check a value against its source)"):
    for g in q.pages:
        st.markdown(f"**Page {g.page}** · {g.method}")
        st.text(g.text or "(no text)")
if not q.lines:
    st.warning("No priced lines were found. The reader needs a description and a price on the same line "
               "(e.g. `Rotary kiln 1 2,450,000.00 2,450,000.00` or `Hydrator: USD 1,630,000`). For a scanned "
               "quotation install OCR; otherwise type the prices on the Equipment page.")
    st.stop()

st.subheader("2 · Items and where each price goes")
tg = Q.targets(p)
labels = {"new": "➕ Add as a new cost line", "skip": "✖ Do not use"} | {t["key"]: t["label"] for t in tg}
rev = {v: k for k, v in labels.items()}
lines = q.lines
m = Q.match(lines, p)
curs = sorted({"OMR", "USD", "EUR", *p.fx_rates, *(x.currency for x in lines if x.currency)})
df = pd.DataFrame([{"Use": x.kind == "item", "Page": x.page, "Item in the quotation": x.description,
                    "Qty": x.quantity, "Unit price": x.unit_price, "Line total": x.total,
                    "Currency": x.currency or q.currency or "USD",
                    "Update": labels[(mm["key"] or "new") if x.kind == "item" else "new"],
                    "Match score": mm["score"] if mm["key"] else None,
                    "Type": "extra (freight, erection ...)" if x.kind == "extra" else "equipment",
                    "Note": x.note} for x, mm in zip(lines, m)])
ed = st.data_editor(df, hide_index=True, use_container_width=True, key=f"quote_ed_{key[:8]}", column_config={
    "Use": st.column_config.CheckboxColumn("Use?"),
    "Page": st.column_config.NumberColumn(disabled=True, width="small"),
    "Item in the quotation": st.column_config.TextColumn(width="large"),
    "Qty": st.column_config.NumberColumn(min_value=1, step=1, width="small"),
    "Unit price": st.column_config.NumberColumn(format="%.2f", min_value=0.0),
    "Line total": st.column_config.NumberColumn(format="%.2f", disabled=True),
    "Currency": st.column_config.SelectboxColumn(options=curs, width="small"),
    "Update": st.column_config.SelectboxColumn(options=list(labels.values()), width="large",
                                               help="The equipment whose price this item replaces"),
    "Match score": st.column_config.ProgressColumn(min_value=0.0, max_value=1.0, format="%.2f"),
    "Type": st.column_config.TextColumn(disabled=True), "Note": st.column_config.TextColumn(disabled=True)})
st.caption("Extras (freight, erection, commissioning) are not ticked: the installation and indirect-cost factors "
           "already cover them. Tick one only if your factors exclude it. Several items sent to the same line are "
           "added together.")

st.subheader("3 · Price basis")
c1, c2 = st.columns(2)
freight = c1.checkbox(f"Add {round((Q.FREIGHT_FACTOR - 1) * 100)} % freight & insurance to site",
                      value=q.incoterm in Q.FREIGHT_NEEDED,
                      help="Ex-works and FOB prices exclude transport to Oman (Peters, Timmerhaus & West: delivery "
                           "≈ 10 % of the f.o.b. price). Leave off for CIF / DAP / DDP prices or if freight is a "
                           "ticked line.")
can_esc = bool(q.year and q.year in CEPCI and q.year < LATEST_YEAR)
esc = c2.checkbox("Escalate to today's cost level with the CEPCI", value=can_esc, disabled=not can_esc,
                  help=Q.escalation_ratio(q.year)[1])
if not can_esc:
    c2.caption(f"Quotation year {q.year or 'unknown'}: no escalation needed or no CEPCI value "
               f"(CEPCI table runs to {LATEST_YEAR}).")
missing = [c for c in set(ed.Currency) if c not in ("OMR",) and c not in p.fx_rates]
if missing:
    st.warning("Exchange rate needed for " + ", ".join(missing) + " (OMR per unit). Enter it here:")
    rates = {}
    cols = st.columns(len(missing))
    for col, c in zip(cols, missing):
        rates[c] = col.number_input(f"OMR per {c}", min_value=0.0, value=None, format="%.4f", key=f"fx_{c}")
else:
    rates = {}

st.subheader("4 · Apply")
chosen = ed[ed.Use & (ed.Update != labels["skip"])]
r0, _ = results()
if chosen.empty:
    st.caption("Tick at least one line.")
elif st.button(f"Use {len(chosen)} quoted price(s) in '{p.meta.name}'", type="primary",
               disabled=any(not rates.get(c) for c in missing)):
    base = p.copy()
    for c, v in rates.items():
        base.fx_rates[c] = v
        base.provenance[f"fx_rates.{c}"] = "user_supplied"
    rows = [dict(key=rev[x.Update], description=x["Item in the quotation"], quantity=x.Qty,
                 unit_price=x["Unit price"], currency=x.Currency, page=x.Page) for _, x in chosen.iterrows()
            if x["Unit price"] == x["Unit price"] and x["Unit price"] is not None]
    try:
        newp, log = Q.apply_quote(base, rows, q, freight=freight, escalate=esc, target_ce=DEFAULT_TARGET)
    except (ValueError, KeyError) as e:
        st.error(str(e))
        st.stop()
    set_project(newp)
    r1, _ = results()
    msg = ""
    if r0 is not None and r1 is not None:
        msg = (f"\n\nTotal capital investment {omr(r0.value('tci'))} → {omr(r1.value('tci'))}; "
               f"NPV {omr(r0.value('npv'))} → {omr(r1.value('npv'))}.")
    st.session_state["quote_log"] = "\n".join(f"- {x}" for x in log) + msg
if st.session_state.get("quote_log"):
    st.success("Prices applied (each is tagged with the file and page in the assumptions register):\n\n"
               + st.session_state["quote_log"])

next_steps([("pages/3_Results_Dashboard.py", "Results dashboard", "📊"),
            ("pages/14_Equipment_and_3D.py", "Equipment costs & 3D plant", "🏗️"),
            ("pages/8_Report.py", "Generate the PDF / Excel report", "📄")])
