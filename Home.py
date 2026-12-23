"""Oman Industrial Feasibility Assistant: entry point and step-by-step navigation.

Run with:  streamlit run Home.py
"""
import streamlit as st

from ofa import freshness

freshness.refresh_if_changed()   # after an in-place update, never mix new pages with old modules

from ofa import APP_NAME  # noqa: E402
from ofa.ui import theme  # noqa: E402

st.set_page_config(page_title=APP_NAME, page_icon="🏭", layout="wide")
theme.apply()

P = lambda f, t, i: st.Page(f"pages/{f}", title=t, icon=f":material/{i}:")  # noqa: E731
nav = st.navigation({
    "Start": [st.Page("pages/00_Welcome.py", title="Home", icon=":material/home:", default=True),
              P("9_Projects.py", "Saved projects", "folder_open")],
    "Step 1 · Define the project": [P("0_Quick_Start.py", "New assessment (quick start)", "add_circle"),
                                    P("1_Setup_Wizard.py", "Detailed setup wizard", "explore"),
                                    P("2_Project_Inputs.py", "Review and edit inputs", "edit_note"),
                                    P("14_Equipment_and_3D.py", "Equipment costs & 3D plant",
                                      "precision_manufacturing"),
                                    P("18_Fuel_Gas_or_LPG.py", "Fuel: gas or LPG", "local_fire_department"),
                                    P("17_Upload_Quotation.py", "Upload quotation", "request_quote"),
                                    P("12_Upload_Template.py", "Upload template or PDF", "upload_file")],
    "Step 2 · Results": [P("3_Results_Dashboard.py", "Results dashboard", "dashboard"),
                         P("19_Evidence_and_Prices.py", "Evidence & price search", "travel_explore")],
    "Step 3 · Test the decision": [P("4_Scenarios.py", "Scenario analysis", "trending_up"),
                                   P("5_Sensitivity.py", "Sensitivity analysis", "show_chart"),
                                   P("6_Location_Comparison.py", "Location comparison", "location_on"),
                                   P("13_Improve_and_Alternatives.py", "Feasibility gap & make vs trade", "build"),
                                   P("16_Environmental_Assessment.py", "Environmental assessment", "eco"),
                                   P("7_AI_Assistant.py", "AI assistant", "auto_awesome")],
    "Step 4 · Report": [P("8_Report.py", "Download report", "description")],
    "Reference": [P("10_Data_Sources.py", "Oman database", "database"),
                  P("11_Methodology_Validation.py", "Methodology & validation", "verified"),
                  P("15_Guides_and_Help.py", "Guides & help", "menu_book")],
}, expanded=True)
nav.run()
