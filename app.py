"""Read-only Streamlit dashboard for WheatPrice Intelligence evaluation outputs."""
from pathlib import Path
import sys
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from src.app.dashboard_data import load_dashboard_artifacts, load_database_overview

st.set_page_config(page_title="WheatPrice Intelligence", page_icon="🌾", layout="wide")
st.title("🌾 WheatPrice Intelligence")
st.caption("Exploratory one-trading-observation-ahead wheat cash-bid analysis")

try:
    data = load_dashboard_artifacts(ROOT)
    db = load_database_overview(ROOT / "data" / "wheatprice.sqlite")
except (FileNotFoundError, ValueError, OSError) as exc:
    st.error(str(exc))
    st.info("Run the main experiment and supplementary diagnostics first. See README.md for commands.")
    st.stop()

page = st.sidebar.radio("Dashboard section", ["Overview", "Main model evaluation", "KCBT feature experiment", "Robustness and market relationship", "Data provenance"])

if page == "Overview":
    summary = data["summary"]
    sizes = summary["split_sizes"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Complete supervised rows", summary["dataset_rows"])
    c2.metric("Training rows", sizes["train"])
    c3.metric("Validation rows", sizes["validation"])
    c4.metric("Held-out test rows", sizes["test"])
    st.subheader("Chronological evaluation window")
    st.write(pd.DataFrame([{"Partition": k.title(), "First origin": v[0], "Last origin": v[1], "Rows": sizes[k]}
                           for k, v in summary["date_windows"].items()]))
    st.subheader("Primary test results")
    st.dataframe(data["metrics"][["model", "train_n", "validation_n", "test_n", "test_MAE", "test_RMSE"]], use_container_width=True, hide_index=True)
    st.info("Business interpretation: this is an exploratory decision-support prototype. Its output can inform analyst review of short-term price exposure, but it is not a validated automated buying or selling signal.")

elif page == "Main model evaluation":
    st.subheader("Actual vs predicted wheat cash bid")
    selected = st.multiselect("Models", sorted(data["predictions"].model.unique()), default=sorted(data["predictions"].model.unique()))
    pred = data["predictions"][data["predictions"].model.isin(selected)].copy()
    pred["target_date"] = pd.to_datetime(pred["target_date"])
    chart = pred.pivot(index="target_date", columns="model", values="prediction")
    actual = pred.drop_duplicates("target_date").set_index("target_date")["actual"]
    chart["Actual"] = actual
    st.line_chart(chart.sort_index(), y=list(chart.columns))
    st.subheader("Held-out test metrics (USD/bushel)")
    st.dataframe(data["metrics"][["model", "test_n", "test_MAE", "test_RMSE"]], use_container_width=True, hide_index=True)
    st.caption("Lower MAE/RMSE is better. The Persistence model predicts the latest observed cash bid and is the required baseline.")

elif page == "KCBT feature experiment":
    st.subheader("Does adding the nearby KCBT futures settlement help?")
    frame = data["kcbt_metrics"].copy()
    st.dataframe(frame[["feature_scenario", "model", "validation_MAE", "test_MAE", "test_RMSE", "selected_features"]], use_container_width=True, hide_index=True)
    st.warning("KCBT improved Ridge validation MAE slightly but worsened its held-out test MAE. Retrospective archive retrieval does not prove futures settlement availability at the original forecast cutoff; treat this as exploratory evidence only.")

elif page == "Robustness and market relationship":
    st.subheader("Paired absolute-error comparison vs Persistence")
    st.dataframe(data["paired"], use_container_width=True, hide_index=True)
    st.caption("Positive error difference means the model had greater absolute error than Persistence. Confidence intervals are bootstrap intervals over the 46 paired test dates.")
    st.subheader("Error by test period")
    st.dataframe(data["periods"], use_container_width=True, hide_index=True)
    st.subheader("Error by target-price band")
    st.dataframe(data["price_bands"], use_container_width=True, hide_index=True)
    st.subheader("Error by calendar interval")
    st.dataframe(data["gaps"], use_container_width=True, hide_index=True)
    st.subheader("Wheat and corn percentage changes")
    st.scatter_chart(data["returns"], x="corn_pct_change", y="wheat_pct_change")
    assoc = data["summary"]["wheat_corn_association"]
    st.json(assoc)
    st.caption("Association is observational, not causal. HAC regression uses the longest continuous segment only; Pearson correlation summarises valid consecutive return pairs across segments.")

else:
    st.subheader("Source coverage in SQLite")
    st.write("Primary collected observations")
    st.dataframe(pd.DataFrame(db["primary_by_series"], columns=["USDA report", "Series code", "Rows"]), use_container_width=True, hide_index=True)
    st.write("Historical supplementary observations")
    st.dataframe(pd.DataFrame(db["historical_by_series"], columns=["USDA report", "Series code", "Rows"]), use_container_width=True, hide_index=True)
    a, b, c = st.columns(3)
    a.metric("Collection runs", db["collection_runs"])
    b.metric("KCBT contract observations", db["kcbt_contract_observations"])
    c.metric("KCBT report dates", db["kcbt_report_dates"])
    st.markdown("**Data handling limitations**")
    st.write("Historical PDFs were downloaded for extraction and then deleted; source URL, SHA-256, retrieval timestamp and parser version remain recorded in SQLite. Their original publication-time availability is not established by the retrospective retrieval timestamp.")
    st.write("The dashboard is read-only. It does not create or archive live forecasts, place orders, or replace analyst judgement.")
