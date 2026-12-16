"""Core-page panel placement; inherit colors and controls from the host app."""
import streamlit as st


def render_panel_styles():
    st.markdown('''<style>
    .st-key-core-workspace-grid,
    .st-key-tier1-forward-workbench,
    .st-key-tier1-inverse-workbench,
    .st-key-tier1-forward-result-panel { container-type: inline-size; }
    .st-key-core-workspace-grid [data-testid="stHorizontalBlock"]:has(.st-key-core-workspace-content):has(.st-key-core-workspace-assistant)
        > [data-testid="stColumn"]:has(.st-key-core-workspace-content) {
        flex: 1 1 0 !important; min-width: 0 !important;
    }
    .st-key-core-workspace-grid [data-testid="stHorizontalBlock"]:has(.st-key-core-workspace-content):has(.st-key-core-workspace-assistant)
        > [data-testid="stColumn"]:has(.st-key-core-workspace-assistant) {
        flex: 0 0 340px !important; width: 340px !important; min-width: 0 !important;
    }
    .st-key-core-workspace-assistant { position: sticky; top: 1rem; }
    .st-key-tier1-forward-input-panel,
    .st-key-tier1-forward-result-panel,
    .st-key-tier1-inverse-goals,
    .st-key-tier1-inverse-results { min-width: 0; }
    @container (max-width: 360px) {
        .st-key-tier1-forward-result-panel [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) {
            flex-wrap: wrap !important;
        }
        .st-key-tier1-forward-result-panel [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="stColumn"] {
            flex: 1 1 100% !important; width: 100% !important; min-width: 0 !important;
        }
    }
    @container (max-width: 820px) {
        .st-key-tier1-forward-workbench [data-testid="stHorizontalBlock"]:has(.st-key-tier1-forward-input-panel),
        .st-key-tier1-inverse-workbench [data-testid="stHorizontalBlock"]:has(.st-key-tier1-inverse-goals) {
            flex-wrap: wrap !important;
        }
        .st-key-tier1-forward-workbench [data-testid="stHorizontalBlock"]:has(.st-key-tier1-forward-input-panel) > [data-testid="stColumn"],
        .st-key-tier1-inverse-workbench [data-testid="stHorizontalBlock"]:has(.st-key-tier1-inverse-goals) > [data-testid="stColumn"] {
            flex: 1 1 100% !important; width: 100% !important; min-width: 0 !important;
        }
        .st-key-tier1-inverse-workbench [data-testid="stColumn"]:has(.st-key-tier1-inverse-goals) {
            order: -1;
        }
    }
    @container (max-width: 900px) {
        .st-key-core-workspace-grid [data-testid="stHorizontalBlock"]:has(.st-key-core-workspace-content):has(.st-key-core-workspace-assistant) {
            flex-wrap: wrap !important;
        }
        .st-key-core-workspace-grid [data-testid="stHorizontalBlock"]:has(.st-key-core-workspace-content):has(.st-key-core-workspace-assistant)
            > [data-testid="stColumn"]:has(.st-key-core-workspace-content),
        .st-key-core-workspace-grid [data-testid="stHorizontalBlock"]:has(.st-key-core-workspace-content):has(.st-key-core-workspace-assistant)
            > [data-testid="stColumn"]:has(.st-key-core-workspace-assistant) {
            flex: 1 1 100% !important; width: 100% !important;
        }
        .st-key-core-workspace-assistant { position: static; }
    }
    @media (max-width: 700px) {
        .st-key-main-function-nav [data-testid="stHorizontalBlock"] {
            flex-wrap: nowrap !important; overflow-x: auto; gap: 8px !important; padding-bottom: 5px;
        }
        .st-key-main-function-nav [data-testid="stColumn"] {
            flex: 0 0 auto !important; min-width: 112px !important; width: auto !important;
        }
        .st-key-workspace-account-nav [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: 8px !important; }
        .st-key-workspace-account-nav [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 calc(33% - 8px) !important; }
        .st-key-workspace-account-nav [data-testid="stColumn"]:first-child { flex: 0 0 100% !important; }
    }
    </style>''', unsafe_allow_html=True)
