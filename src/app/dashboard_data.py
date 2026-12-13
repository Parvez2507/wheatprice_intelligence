"""Validated artifact loading for the read-only Streamlit evaluation dashboard."""
from __future__ import annotations
import json
import sqlite3
from pathlib import Path
import pandas as pd

REQUIRED = {
    "metrics": ("main_combined_model_metrics.csv", {"model", "test_MAE", "test_RMSE", "test_n"}),
    "predictions": ("main_combined_test_predictions.csv", {"model", "origin_date", "target_date", "actual", "prediction", "absolute_error"}),
    "kcbt_metrics": ("kcbt_feature_comparison_metrics.csv", {"feature_scenario", "model", "test_MAE", "test_RMSE"}),
    "paired": ("final_paired_error_comparison.csv", {"model", "paired_n", "mean_absolute_error_difference_vs_persistence"}),
    "periods": ("final_error_by_period.csv", {"model", "period", "n", "MAE"}),
    "price_bands": ("final_error_by_price_band.csv", {"model", "actual_price_band_USD_per_bu", "n", "MAE"}),
    "gaps": ("final_error_by_calendar_gap.csv", {"model", "calendar_gap_group", "n", "MAE"}),
    "returns": ("final_wheat_corn_returns.csv", {"from_date", "to_date", "wheat_pct_change", "corn_pct_change"}),
}


def load_dashboard_artifacts(project_root: str | Path) -> dict:
    root = Path(project_root)
    processed = root / "data" / "processed"
    artifacts = {}
    for key, (filename, required_columns) in REQUIRED.items():
        path = processed / filename
        if not path.exists():
            raise FileNotFoundError(f"Required dashboard artifact is missing: {path}")
        frame = pd.read_csv(path)
        missing = required_columns - set(frame.columns)
        if missing:
            raise ValueError(f"{filename} is missing columns: {sorted(missing)}")
        artifacts[key] = frame
    summary_path = processed / "final_diagnostics_summary.json"
    if not summary_path.exists():
        raise FileNotFoundError(f"Required dashboard summary is missing: {summary_path}")
    artifacts["summary"] = json.loads(summary_path.read_text(encoding="utf-8"))
    return artifacts


def load_database_overview(db_path: str | Path) -> dict:
    path = Path(db_path)
    if not path.exists():
        raise FileNotFoundError(f"SQLite database is missing: {path}")
    with sqlite3.connect(path) as conn:
        primary = conn.execute("""SELECT ds.report_id, ds.series_code, COUNT(*)
            FROM market_prices mp JOIN data_sources ds ON ds.source_id=mp.source_id
            GROUP BY ds.report_id, ds.series_code ORDER BY ds.report_id""").fetchall()
        historical = conn.execute("""SELECT report_id, series_code, COUNT(*)
            FROM historical_prices GROUP BY report_id, series_code ORDER BY report_id""").fetchall()
        kcbt = conn.execute("SELECT COUNT(*), COUNT(DISTINCT observation_date) FROM kcbt_futures_observations").fetchone()
        runs = conn.execute("SELECT COUNT(*) FROM collection_runs").fetchone()[0]
    return {"primary_by_series": primary, "historical_by_series": historical,
            "kcbt_contract_observations": kcbt[0], "kcbt_report_dates": kcbt[1],
            "collection_runs": runs}
