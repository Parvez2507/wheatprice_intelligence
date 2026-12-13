"""Read-only final audit for WheatPrice Intelligence experiment outputs.
Run from project root: .venv\\Scripts\\python.exe scripts\\audit_final_results.py
No database rows or project files are modified; writes only an audit text report.
"""
from pathlib import Path
import math
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed"
REPORT = OUT / "final_audit_report.txt"


def require(path):
    if not path.exists():
        raise FileNotFoundError(f"Required output is missing: {path.relative_to(ROOT)}. Run the corresponding experiment first.")
    return path


def check_close(a, b, tol=1e-8):
    return math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol)


def main():
    lines = ["WHEATPRICE INTELLIGENCE — FINAL READ-ONLY AUDIT", "=" * 58]
    issues, warnings = [], []

    supervised = pd.read_csv(require(OUT / "main_combined_supervised.csv"), parse_dates=["origin_date", "target_date"])
    required_cols = ["origin_date", "target_date", "wheat_lag_0", "actual_next_wheat"]
    missing_cols = [c for c in required_cols if c not in supervised.columns]
    if missing_cols:
        raise ValueError(f"main_combined_supervised.csv missing columns: {missing_cols}")
    n = len(supervised)
    dup = int(supervised.origin_date.duplicated().sum())
    nulls = supervised[required_cols].isna().sum().to_dict()
    if dup: issues.append(f"Main supervised dataset has {dup} duplicate origin_date values.")
    if any(nulls.values()): issues.append(f"Main supervised dataset has null required values: {nulls}")
    if not supervised.origin_date.is_monotonic_increasing: issues.append("Main supervised rows are not sorted chronologically.")
    if (supervised.target_date <= supervised.origin_date).any(): issues.append("At least one target_date is not later than origin_date.")
    if (supervised.target_date.diff().dropna() < pd.Timedelta(0)).any(): issues.append("Target dates are not chronological.")

    a, b = int(n * .60), int(n * .80)
    split_sizes = {"train": a, "validation": b-a, "test": n-b}
    lines += [f"Main complete supervised rows: {n}", f"Chronological 60/20/20 expected sizes: {split_sizes}",
              f"Duplicate origin dates: {dup}", f"Nulls in required supervised fields: {nulls}",
              f"Origin window: {supervised.origin_date.min().date()} .. {supervised.origin_date.max().date()}"]

    # Confirm saved predictions and recompute their test metrics.
    pred = pd.read_csv(require(OUT / "main_combined_test_predictions.csv"), parse_dates=["origin_date", "target_date"])
    metrics = pd.read_csv(require(OUT / "main_combined_model_metrics.csv"))
    revised = pred[pred.strategy.astype(str).str.contains("60_20_20")].copy()
    if revised.empty:
        # Some versions may save only revised test predictions without a strategy field.
        revised = pred.copy()
    if "strategy" in revised.columns and revised.strategy.nunique() > 1:
        issues.append("Main final prediction file contains multiple strategies; expected revised 60/20/20 only.")
    if "model" not in revised or "actual" not in revised or "prediction" not in revised:
        raise ValueError("Main prediction file lacks model/actual/prediction columns.")
    test_n_values = revised.groupby("model").size().to_dict()
    lines.append(f"Main test prediction counts by model: {test_n_values}")
    if len(set(test_n_values.values())) > 1: issues.append("Main models do not have the same test prediction count.")
    for model, group in revised.groupby("model"):
        mae = (group.prediction - group.actual).abs().mean()
        rmse = (((group.prediction - group.actual) ** 2).mean()) ** .5
        row = metrics[metrics.model == model]
        if "strategy" in metrics.columns:
            row = row[row.strategy.astype(str).str.contains("60_20_20")]
        if len(row) != 1:
            warnings.append(f"Could not uniquely match saved main metrics row for {model}; recomputed MAE={mae:.6f}, RMSE={rmse:.6f}.")
        else:
            if not check_close(mae, row.iloc[0].test_MAE): issues.append(f"{model}: recomputed test MAE does not match metrics CSV.")
            if not check_close(rmse, row.iloc[0].test_RMSE): issues.append(f"{model}: recomputed test RMSE does not match metrics CSV.")
        lines.append(f"Main {model}: recomputed test MAE={mae:.6f}, RMSE={rmse:.6f}")

    # Paired KCBT comparison: both scenarios must use exactly the same rows/dates.
    paired_path = OUT / "kcbt_paired_supervised.csv"
    kpred_path = OUT / "kcbt_feature_comparison_predictions.csv"
    kmetrics_path = OUT / "kcbt_feature_comparison_metrics.csv"
    if not all(p.exists() for p in (paired_path, kpred_path, kmetrics_path)):
        warnings.append("KCBT outputs are incomplete; run scripts/run_kcbt_ml.py before finalising the audit.")
    else:
        paired = pd.read_csv(paired_path, parse_dates=["origin_date"])
        kp = pd.read_csv(kpred_path, parse_dates=["origin_date", "target_date"])
        km = pd.read_csv(kmetrics_path)
        kcbt_col = "kcbt_nearby_settle_usd_per_bushel"
        if kcbt_col not in paired: issues.append(f"KCBT paired dataset lacks {kcbt_col}.")
        else:
            k_nulls = int(paired[kcbt_col].isna().sum())
            lines.append(f"KCBT paired rows: {len(paired)}; missing nearby settlements inside paired file: {k_nulls}")
            if k_nulls: issues.append("KCBT paired dataset contains missing KCBT feature values despite inner-join pairing.")
        main_dates = set(supervised.origin_date.dt.strftime("%Y-%m-%d"))
        k_dates = set(paired.origin_date.dt.strftime("%Y-%m-%d"))
        lines.append(f"Main-vs-KCBT paired date sets identical: {main_dates == k_dates}")
        if main_dates != k_dates:
            warnings.append(f"KCBT join differs from main dataset: main-only={len(main_dates-k_dates)}, KCBT-only={len(k_dates-main_dates)} dates.")
        lines.append(f"KCBT test prediction counts: {kp.groupby(['feature_scenario','model']).size().to_dict()}")
        for (scenario, model), group in kp.groupby(["feature_scenario", "model"]):
            mae = (group.prediction - group.actual).abs().mean()
            rmse = (((group.prediction - group.actual) ** 2).mean()) ** .5
            row = km[(km.feature_scenario == scenario) & (km.model == model)]
            if len(row) == 1:
                if not check_close(mae, row.iloc[0].test_MAE): issues.append(f"KCBT {scenario}/{model}: recomputed MAE mismatch.")
                if not check_close(rmse, row.iloc[0].test_RMSE): issues.append(f"KCBT {scenario}/{model}: recomputed RMSE mismatch.")
            else: issues.append(f"KCBT metrics row missing/duplicated for {scenario}/{model}.")

    lines += ["", "WARNINGS:"] + ([f"- {x}" for x in warnings] or ["- None"])
    lines += ["", "ISSUES:"] + ([f"- {x}" for x in issues] or ["- None"])
    status = "PASS" if not issues else "CHECK REQUIRED"
    lines += ["", f"AUDIT STATUS: {status}",
              "Note: this audit checks processed experiment outputs. It does not prove original publication-time availability of retrospectively imported PDFs.",
              "Note: 255 discovered PDFs / 247 imported reports is a report-level import count, not a supervised-row count."]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"\nSaved: {REPORT}")

if __name__ == "__main__":
    main()
