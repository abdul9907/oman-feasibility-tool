"""Browse, check and maintain the Oman parameter database with its source metadata."""
import datetime as dt

import pandas as pd
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # never run a new page with modules from before an update

from ofa.data import updates as upd
from ofa.data.guidance import BASIS_EXPLAINED, how_to_obtain
from ofa.data.registry import STATUS_LABEL, DataIntegrityError
from ofa.ui.state import get_project, page, registry, set_project

page("Oman data sources", "Every Oman-specific value the tool uses, with its source, retrieval date and "
     "status. Values marked unavailable are never guessed: the assessment asks you for them.", "📚")
reg = registry()
params = reg.parameters()

counts = pd.Series([p["status"] for p in params]).value_counts()
cols = st.columns(len(STATUS_LABEL))
for c, (k, label) in zip(cols, STATUS_LABEL.items()):
    c.metric(label, int(counts.get(k, 0)))

tab_p, tab_up, tab_h, tab_l, tab_e, tab_log, tab_io = st.tabs(
    ["Parameters", "Update from a file", "How to obtain a value", "Locations & incentives", "Update a value",
     "Change log", "Export / import"])

with tab_up:
    st.markdown("Regulations, tariffs and incentives change. Upload a file with the new figures and the database "
                "is updated in one step; every open assessment then recalculates with the new values (values you "
                "typed yourself in a project are kept).")
    st.markdown("- **Update workbook** (`.xlsx`): download it below with today's values, type the new figure and its "
                "source in the yellow column, upload it.\n"
                "- **CSV** or **JSON** with an `id` (or `name`) column and a `value` column; a full database export "
                "also works.\n"
                "- **PDF or text** of a circular, decision or tariff schedule: the tool finds the parameters it "
                "knows (e.g. *VAT 7 %*, *22 baisa/kWh*, *Omanisation in Sohar Freezone 20 %*) and lists them with "
                "the page and line for you to tick.")
    st.download_button("⬇ Update workbook with current values (.xlsx)", upd.update_workbook(reg),
                       f"oman_database_update_{dt.date.today().isoformat()}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    upf = st.file_uploader("Upload the update file", type=["xlsx", "csv", "json", "pdf", "txt"], key="db_upd")
    if upf is not None:
        name = upf.name
        is_doc = name.lower().endswith((".pdf", ".txt"))
        try:
            if is_doc:
                from ofa.documents import pdf_extract as px
                if name.lower().endswith(".pdf"):
                    pages = px.read_pdf(upf.getvalue(), use_ocr=px.ocr_available())
                else:
                    pages = [px.PageText(1, upf.getvalue().decode("utf-8", "replace"), "text")]
                changes = upd.scan_document(reg, pages)
            else:
                changes = upd.read_update_file(reg, upf.getvalue(), name)
        except Exception as e:  # noqa: BLE001 - unreadable upload
            st.error(f"This file cannot be read: {e}")
            changes = None
        if changes is not None and not changes:
            st.info("No changes found: every value in the file equals the database, or no known parameter with a "
                    "value in a recognised unit was found.")
        elif changes:
            if is_doc:
                c1, c2 = st.columns(2)
                org = c1.text_input("Issuing organisation of this document (e.g. APSR, Tax Authority, OPAZ)",
                                    key="db_doc_org")
                url = c2.text_input("Link to the document", key="db_doc_url",
                                    help="With an organisation and a link the values are stored as official; "
                                         "without, as user-supplied estimates.")
            df = pd.DataFrame([{"Apply": not c.error and c.new_value != c.old_value, "Parameter": c.name,
                                "Current": c.old_value, "New": c.new_value, "Unit": c.unit,
                                "New status": STATUS_LABEL.get(c.fields.get("status", ""), "unchanged"),
                                "Found in": c.origin, "Note": c.note, "Problem": c.error} for c in changes])
            ed = st.data_editor(df, hide_index=True, use_container_width=True, key=f"db_upd_ed_{name}",
                                disabled=[c for c in df.columns if c not in ("Apply", "New")],
                                column_config={"Apply": st.column_config.CheckboxColumn("Apply?"),
                                               "New": st.column_config.NumberColumn(format="%.6g")})
            chosen = []
            for (_, row), ch in zip(ed.iterrows(), changes):
                if row["Apply"] and not ch.error:
                    if row["New"] != ch.new_value and row["New"] == row["New"]:
                        ch.new_value = float(row["New"])
                        ch.fields["value"] = ch.new_value
                    if is_doc:
                        ch = upd.document_fields(ch, org, url, name)
                    chosen.append(ch)
            n_err = sum(1 for c in changes if c.error)
            if n_err:
                st.warning(f"{n_err} row(s) cannot be applied (see *Problem*). The others can.")
            reason = st.text_input("Reason (goes into the change log)", value=f"Update file {name}", key="db_upd_note")
            if st.button(f"Apply {len(chosen)} change(s) to the database", type="primary", disabled=not chosen):
                p = get_project()
                before = after = None
                if p is not None:
                    from ofa.engine.cashflow import evaluate
                    try:
                        before = evaluate(p, compute_msp=False).value("npv")
                    except Exception:  # noqa: BLE001
                        before = None
                done, errs = upd.apply_changes(reg, chosen, reason)
                if p is not None:
                    set_project(p, reapply_location=True)
                    try:
                        after = evaluate(get_project(), compute_msp=False).value("npv")
                    except Exception:  # noqa: BLE001
                        after = None
                st.success(f"{len(done)} change(s) written and logged:\n\n" + "\n".join(f"- {x}" for x in done))
                for e in errs:
                    st.error(e)
                if p is not None:
                    st.info(f"The open assessment '{p.meta.name}' now uses the updated values"
                            + (f": NPV {before:,.0f} → {after:,.0f} OMR." if before is not None and after is not None
                               else "."))

with tab_p:
    f1, f2, f3 = st.columns(3)
    cats = sorted({p["category"] or "" for p in params})
    cat = f1.multiselect("Category", cats)
    stat = f2.multiselect("Status", list(STATUS_LABEL), format_func=STATUS_LABEL.get)
    q = f3.text_input("Search", placeholder="e.g. electricity, SEZAD, tax")
    rows = [p for p in params if (not cat or p["category"] in cat) and (not stat or p["status"] in stat)
            and (not q or q.lower() in (p["name"] + " " + (p["conditions"] or "")).lower())]
    df = pd.DataFrame([{"Parameter": p["name"], "Value": p["value"], "Unit": p["unit"],
                        "Status": STATUS_LABEL[p["status"]], "Applies to": p["location"],
                        "Source": p["source_org"], "Link": p["source_url"],
                        "Retrieved": p["date_retrieved"], "Effective": p["effective"],
                        "Conditions": p["conditions"], "Limitations": p["limitations"]} for p in rows])
    st.dataframe(df, hide_index=True, use_container_width=True, height=520,
                 column_config={"Link": st.column_config.LinkColumn(display_text="open source")})
    with st.expander("What the status labels mean"):
        for k, txt in BASIS_EXPLAINED.items():
            st.markdown(f"- **{STATUS_LABEL[k]}**: {txt}")
    st.caption("No value in this database is presented as official unless it was read from the "
               "responsible authority's own publication. Everything else is labelled, and every value "
               "can be replaced by your own in the project inputs.")

with tab_h:
    st.markdown("Where to get, or whom to ask for, the correct current figure. Use this before relying "
                "on any value that is not marked *Official source*, and for every value marked *Not "
                "published*.")
    hrows = []
    for p_ in params:
        h = how_to_obtain(p_)
        hrows.append({"Parameter": p_["name"], "Status": STATUS_LABEL[p_["status"]],
                      "Ask / check with": h["who"], "What to ask for": h["what"], "Link": h["link"]})
    st.dataframe(pd.DataFrame(hrows), hide_index=True, use_container_width=True, height=520,
                 column_config={"Link": st.column_config.LinkColumn(display_text="open")})

with tab_l:
    for loc in reg.locations():
        with st.expander(f"{loc['name']} — {loc.get('kind', '')}, {loc.get('governorate', '')}"):
            st.markdown(f"Operator: {loc.get('operator', 'n/a')} · Nearest port: {loc.get('nearest_port', 'n/a')}"
                        + (f" · [source]({loc['source_url']})" if loc.get("source_url") else ""))
            zr = loc.get("zone_rules")
            if zr:
                st.markdown(f"**Tax-holiday rules.** Licence on or after {zr['regime_cutoff']}: {zr['new_law']}. "
                            f"Earlier licences: {zr['legacy']['basis']}. Minimum Omanisation: parameter "
                            f"`{zr['omanisation_param']}` "
                            f"({(reg.get(zr['omanisation_param']) or {}).get('value')} %). Enter your licence date "
                            "and Omanisation on *Review and edit inputs → Location data* and the holiday is set "
                            "automatically.")
            inc = loc.get("incentives") or []
            if inc:
                st.dataframe(pd.DataFrame([{"Incentive": i["name"], "Value": i["value"], "Unit": i["unit"],
                                            "Conditions": i["conditions"], "Source": i["source_org"],
                                            "Link": i["source_url"], "Retrieved": i["date_retrieved"]}
                                           for i in inc]), hide_index=True, use_container_width=True,
                             column_config={"Link": st.column_config.LinkColumn(display_text="open")})
                st.caption("Incentives are applied only when you claim them in the project inputs; "
                           "eligibility depends on licence and approval.")
            else:
                st.info("No location-specific incentives recorded.")

with tab_e:
    st.markdown("Update a parameter when you have a newer official figure. A verified or dated status "
                "needs a source organisation, URL and retrieval date; the change is logged.")
    names = {p["id"]: p["name"] for p in params}
    pid = st.selectbox("Parameter", list(names), format_func=names.get)
    cur = reg.get(pid)
    with st.form("edit_param"):
        a, b = st.columns(2)
        no_val = a.checkbox("No value available", value=cur["value"] is None)
        val = a.number_input("Value", value=float(cur["value"] or 0.0), format="%.6g", disabled=False)
        status = b.selectbox("Status", list(STATUS_LABEL), index=list(STATUS_LABEL).index(cur["status"]),
                             format_func=STATUS_LABEL.get)
        org = a.text_input("Source organisation", cur["source_org"] or "")
        url = b.text_input("Source URL", cur["source_url"] or "")
        retrieved = a.text_input("Date retrieved (YYYY-MM-DD)", cur["date_retrieved"] or dt.date.today().isoformat())
        effective = b.text_input("Effective date", cur["effective"] or "")
        cond = st.text_area("Conditions", cur["conditions"] or "")
        lim = st.text_area("Limitations", cur["limitations"] or "")
        note = st.text_input("Reason for change (required)")
        ok = st.form_submit_button("Save change", type="primary")
    if ok:
        if not note.strip():
            st.error("Give a reason for the change; it goes into the change log.")
        else:
            changes = {"value": None if no_val else val, "status": status, "source_org": org,
                       "source_url": url, "date_retrieved": retrieved, "effective": effective,
                       "conditions": cond, "limitations": lim}
            try:
                reg.update(pid, changes, note)
                p = get_project()
                if p is not None:
                    set_project(p, reapply_location=True)
                st.success("Saved. Open assessments pick up the new value (your own entered values are kept).")
            except DataIntegrityError as e:
                st.error(f"Not saved: {e}")

with tab_log:
    log = reg.change_log()
    if log:
        st.dataframe(pd.DataFrame(log), hide_index=True, use_container_width=True)
    else:
        st.info("No changes since the database was seeded.")

with tab_io:
    st.download_button("⬇ Export database (JSON)", reg.export_json(),
                       f"oman_parameters_{dt.date.today().isoformat()}.json", "application/json")
    up = st.file_uploader("Import a database JSON (replaces the current one after checks)", type="json")
    if up is not None and st.button("Import file"):
        try:
            n = reg.import_json(up.getvalue().decode("utf-8"))
            st.success(f"Imported {n} parameters.")
        except (DataIntegrityError, ValueError, KeyError) as e:
            st.error(f"Import refused, nothing changed: {e}")
    if st.button("Reset to the shipped, sourced database"):
        reg.load_seed()
        st.success("Database reset to the shipped seed file.")
