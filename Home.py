"""Oman Industrial Feasibility Assistant: entry point and step-by-step navigation.

Run with:  streamlit run Home.py
"""
import streamlit as st

from ofa import APP_NAME

st.set_page_config(page_title=APP_NAME, page_icon="🏭", layout="wide")

P = lambda f, t, i: st.Page(f"pages/{f}", title=t, icon=i)  # noqa: E731
nav = st.navigation({
    "Start": [st.Page("pages/00_Welcome.py", title="Home", icon="🏠", default=True),
              P("9_Projects.py", "Open / save projects", "📂")],
    "Step 1 · Define the project": [P("0_Quick_Start.py", "Quick start (AI draft)", "🚀"),
                                    P("1_Setup_Wizard.py", "Detailed setup wizard", "🧭"),
                                    P("2_Project_Inputs.py", "Review and edit inputs", "✏️"),
                                    P("14_Equipment_and_3D.py", "Equipment costs & 3D plant", "🏗️"),
                                    P("12_Upload_Template.py", "Upload template or PDF", "📥")],
    "Step 2 · Results": [P("3_Results_Dashboard.py", "Results dashboard", "📊")],
    "Step 3 · Test the decision": [P("4_Scenarios.py", "Scenarios", "🎯"),
                                   P("5_Sensitivity.py", "Sensitivity", "🌪️"),
                                   P("6_Location_Comparison.py", "Location comparison", "🗺️"),
                                   P("13_Improve_and_Alternatives.py", "Feasibility gap & make vs trade", "🛠️"),
                                   P("7_AI_Assistant.py", "AI assistant", "🤖")],
    "Step 4 · Report": [P("8_Report.py", "Download report", "📄")],
    "Reference": [P("10_Data_Sources.py", "Oman data sources", "📚"),
                  P("11_Methodology_Validation.py", "Methodology & validation", "✅")],
}, expanded=True)
nav.run()
