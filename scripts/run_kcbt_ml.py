"""Paired experiment: baseline features versus baseline + KCBT nearby futures.

Both experiments use the exact same rows and chronological 60/20/20 dates.
KCBT is an exploratory feature extension; this script does not overwrite the
main approved experiment's output files.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.modeling.dataset import DB_PATH, prepare_dataset  # noqa: E402

OUTPUT_DIR = ROOT / "data" / "processed"


def load_nearby_kcbt(db_path: Path = DB_PATH) -> pd.DataFrame:
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            """SELECT observation_date, contract_month, contract_label,
                      settle_usd_per_bushel
               FROM (
                   SELECT observation_date, contract_month, contract_label,
                          settle_usd_per_bushel, contract_rank,
                          ROW_NUMBER() OVER (
                              PARTITION BY observation_date
                              ORDER BY retrieved_at DESC, kcbt_observation_id DESC
                          ) AS version_rank
                   FROM v_kcbt_futures_latest
                   WHERE contract_rank = 1
               )
               WHERE version_rank = 1
               ORDER BY observation_date"""
        ).fetchall()
    return pd.DataFrame(rows, columns=[
        "origin_date", "kcbt_contract_month", "kcbt_contract_label",
        "kcbt_nearby_settle_usd_per_bushel",
    ])


def make_model(name: str, alpha: float = 1.0):
    if name == "Ridge Regression":
        return Pipeline([("scaler", StandardScaler()), ("model", Ridge(alpha=alpha))])
    if name == "Random Forest":
        return RandomForestRegressor(
            n_estimators=300, max_depth=3, min_samples_leaf=3,
            max_features=1.0, random_state=42, n_jobs=-1,
        )
    raise ValueError(name)


def mae(y, pred) -> float:
    return float(mean_absolute_error(y, pred))


def rmse(y, pred) -> float:
    return float(np.sqrt(mean_squared_error(y, pred)))


def split_60_20_20(frame: pd.DataFrame):
    n = len(frame)
    train_end, val_end = int(n * 0.60), int(n * 0.80)
    parts = (frame.iloc[:train_end].copy(), frame.iloc[train_end:val_end].copy(), frame.iloc[val_end:].copy())
    if min(map(len, parts)) == 0:
        raise ValueError("Not enough complete rows for chronological 60/20/20 split")
    return parts


def candidate_features(include_kcbt: bool):
    base = ["wheat_lag_0"]
    variants = [base, base + ["wheat_lag_1"], base + ["corn_lag_0"], base + ["wheat_lag_1", "corn_lag_0"]]
    if include_kcbt:
        variants = [cols + ["kcbt_nearby_settle_usd_per_bushel"] for cols in variants]
    return variants


def tune_and_predict(name: str, train: pd.DataFrame, validation: pd.DataFrame, test: pd.DataFrame, include_kcbt: bool):
    candidates = []
    alphas = (1.0, 10.0) if name == "Ridge Regression" else (1.0,)
    for columns in candidate_features(include_kcbt):
        for alpha in alphas:
            model = make_model(name, alpha)
            model.fit(train[columns], train["actual_next_wheat"])
            val_pred = model.predict(validation[columns])
            candidates.append({
                "columns": columns,
                "alpha": alpha,
                "validation_MAE": mae(validation.actual_next_wheat, val_pred),
                "validation_RMSE": rmse(validation.actual_next_wheat, val_pred),
            })
    best = min(candidates, key=lambda item: item["validation_MAE"])
    fit_frame = pd.concat([train, validation], ignore_index=True)
    model = make_model(name, best["alpha"])
    model.fit(fit_frame[best["columns"]], fit_frame["actual_next_wheat"])
    pred = model.predict(test[best["columns"]])
    return best, pred


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    base = prepare_dataset("combined", DB_PATH)
    kcbt = load_nearby_kcbt(DB_PATH)
    if kcbt.empty:
        raise RuntimeError("No KCBT records found. Run scripts/import_kcbt_futures.py first.")

    # A paired comparison: remove rows without KCBT from BOTH feature scenarios.
    # This keeps the train/validation/test dates identical and prevents a sample-size
    # change from being mistaken for an improvement caused by the new feature.
    frame = base.merge(kcbt, on="origin_date", how="inner", validate="one_to_one")
    frame = frame.sort_values("origin_date", ignore_index=True)
    if len(frame) < 30:
        raise ValueError(f"Only {len(frame)} paired complete rows; at least 30 are required for this exploratory split.")
    frame.to_csv(OUTPUT_DIR / "kcbt_paired_supervised.csv", index=False)
    train, validation, test = split_60_20_20(frame)

    results = []
    prediction_frames = []
    for include_kcbt in (False, True):
        feature_label = "baseline_plus_kcbt" if include_kcbt else "baseline_without_kcbt"
        # Persistence is identical across feature scenarios; include it once.
        if not include_kcbt:
            persistence = test.wheat_lag_0.to_numpy()
            results.append({
                "feature_scenario": "shared_persistence_baseline",
                "model": "Persistence",
                "train_n": len(train), "validation_n": len(validation), "test_n": len(test),
                "validation_MAE": mae(validation.actual_next_wheat, validation.wheat_lag_0),
                "validation_RMSE": rmse(validation.actual_next_wheat, validation.wheat_lag_0),
                "test_MAE": mae(test.actual_next_wheat, persistence),
                "test_RMSE": rmse(test.actual_next_wheat, persistence),
                "selected_features": "latest observed wheat cash bid",
            })
            prediction_frames.append(pd.DataFrame({
                "feature_scenario": "shared_persistence_baseline", "model": "Persistence",
                "origin_date": test.origin_date, "target_date": test.target_date,
                "actual": test.actual_next_wheat, "prediction": persistence,
            }))

        for name in ("Ridge Regression", "Random Forest"):
            best, pred = tune_and_predict(name, train, validation, test, include_kcbt)
            results.append({
                "feature_scenario": feature_label,
                "model": name,
                "train_n": len(train), "validation_n": len(validation), "test_n": len(test),
                "validation_MAE": best["validation_MAE"],
                "validation_RMSE": best["validation_RMSE"],
                "test_MAE": mae(test.actual_next_wheat, pred),
                "test_RMSE": rmse(test.actual_next_wheat, pred),
                "selected_features": ", ".join(best["columns"]),
                "alpha": best["alpha"] if name == "Ridge Regression" else None,
            })
            prediction_frames.append(pd.DataFrame({
                "feature_scenario": feature_label, "model": name,
                "origin_date": test.origin_date.to_numpy(), "target_date": test.target_date.to_numpy(),
                "actual": test.actual_next_wheat.to_numpy(), "prediction": pred,
            }))

    metrics = pd.DataFrame(results)
    predictions = pd.concat(prediction_frames, ignore_index=True)
    predictions["error"] = predictions.prediction - predictions.actual
    predictions["absolute_error"] = predictions.error.abs()
    metrics.to_csv(OUTPUT_DIR / "kcbt_feature_comparison_metrics.csv", index=False)
    predictions.to_csv(OUTPUT_DIR / "kcbt_feature_comparison_predictions.csv", index=False)

    summary = {
        "experiment": "Exploratory paired comparison: existing features vs existing features plus KCBT nearby settlement",
        "dataset_rows_before_kcbt_join": len(base),
        "paired_complete_rows": len(frame),
        "split_sizes": {"train": len(train), "validation": len(validation), "test": len(test)},
        "date_windows": {
            "train": [str(train.origin_date.iloc[0]), str(train.origin_date.iloc[-1])],
            "validation": [str(validation.origin_date.iloc[0]), str(validation.origin_date.iloc[-1])],
            "test": [str(test.origin_date.iloc[0]), str(test.origin_date.iloc[-1])],
        },
        "same_rows_for_both_feature_scenarios": True,
        "nearby_contract_definition": "contract_rank=1, first KCBT Wheat contract listed in the USDA report; contract month retained for audit",
        "unit_conversion": "USDA cents/bushel divided by 100 to USD/bushel",
        "availability_warning": (
            "The archived report includes both cash bids and KCBT settlements, but retrospective archive retrieval "
            "does not prove the futures settlement was available before a live forecast cutoff on that date. "
            "Treat results as exploratory until publication-time availability is justified."
        ),
        "rollover_warning": "Nearby contract changes over time; contract month is retained and no back-adjustment is applied.",
        "metrics": results,
    }
    (OUTPUT_DIR / "kcbt_feature_comparison_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("KCBT FEATURE EXPERIMENT — PAIRED CHRONOLOGICAL 60/20/20")
    print(f"Rows before KCBT join: {len(base)} | paired rows: {len(frame)}")
    print("Split sizes:", len(train), len(validation), len(test))
    print("Origin windows:", summary["date_windows"])
    print("\nMETRICS (USD/bu)")
    print(metrics.to_string(index=False))
    print(f"\nOutputs: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
