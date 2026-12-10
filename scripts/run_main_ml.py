"""Main assessed one-report-step-ahead experiment on combined USDA data.

Historical archive observations and post-approval primary observations are
combined by exact series/date. Primary records take precedence on overlaps.
No target or feature values are imputed.
"""
from __future__ import annotations

import json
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
from src.modeling.dataset import DB_PATH, prepare_dataset

OUTPUT_DIR = ROOT / "data" / "processed"
TRAIN_ORIGINS = 10
VALIDATION_ORIGINS = 3


def feature_columns(lookback: int, feature_set: str) -> list[str]:
    columns = ["wheat_lag_0"]
    if lookback == 2:
        columns.append("wheat_lag_1")
    if feature_set == "wheat_plus_corn":
        columns.append("corn_lag_0")
    return columns


def make_model(model_name: str, alpha: float = 1.0):
    if model_name == "Ridge Regression":
        return Pipeline([
            ("scaler", StandardScaler()),
            ("model", Ridge(alpha=alpha)),
        ])
    if model_name == "Random Forest":
        return RandomForestRegressor(
            n_estimators=300, max_depth=3, min_samples_leaf=3,
            max_features=1.0, random_state=42, n_jobs=-1,
        )
    raise ValueError(model_name)


def mae(y_true, y_pred) -> float:
    return float(mean_absolute_error(y_true, y_pred))


def rmse(y_true, y_pred) -> float:
    return float(np.sqrt(mean_squared_error(y_true, y_pred)))


def split_approved(frame: pd.DataFrame):
    minimum = TRAIN_ORIGINS + VALIDATION_ORIGINS + 1
    if len(frame) < minimum:
        raise ValueError(
            f"Only {len(frame)} complete rows; at least {minimum} are required "
            "for the approved 10-train / 3-validation / 1-test structure."
        )
    train = frame.iloc[:TRAIN_ORIGINS].copy()
    validation = frame.iloc[TRAIN_ORIGINS:TRAIN_ORIGINS + VALIDATION_ORIGINS].copy()
    test = frame.iloc[TRAIN_ORIGINS + VALIDATION_ORIGINS:].copy()
    return train, validation, test


def fit_predict(model_name, config, train, evaluation):
    lookback, feature_set, alpha = config
    columns = feature_columns(lookback, feature_set)
    model = make_model(model_name, alpha)
    model.fit(train[columns], train["actual_next_wheat"])
    return model.predict(evaluation[columns])


def select_on_validation(model_name, train, validation):
    candidates = []
    alphas = [1.0, 10.0] if model_name == "Ridge Regression" else [1.0]
    for lookback in (1, 2):
        for feature_set in ("wheat_only", "wheat_plus_corn"):
            for alpha in alphas:
                config = (lookback, feature_set, alpha)
                prediction = fit_predict(model_name, config, train, validation)
                candidates.append({
                    "config": config,
                    "validation_MAE": mae(validation["actual_next_wheat"], prediction),
                })
    return min(candidates, key=lambda item: item["validation_MAE"])


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    frame = prepare_dataset("combined")
    frame.to_csv(OUTPUT_DIR / "main_combined_supervised.csv", index=False)
    train, validation, test = split_approved(frame)
    train_validation = pd.concat([train, validation], ignore_index=True)

    metrics = []
    prediction_frames = []
    selected = {}

    # Persistence is the required baseline: tomorrow equals the latest
    # observed origin-date cash bid.
    pred = test["wheat_lag_0"].to_numpy()
    prediction_frames.append(pd.DataFrame({
        "model": "Persistence", "origin_date": test.origin_date,
        "target_date": test.target_date,
        "actual": test.actual_next_wheat, "prediction": pred,
    }))
    metrics.append({
        "model": "Persistence", "test_n": len(test),
        "test_MAE": mae(test.actual_next_wheat, pred),
        "test_RMSE": rmse(test.actual_next_wheat, pred),
        "selected_config": "latest observed wheat cash bid",
    })

    for name in ("Ridge Regression", "Random Forest"):
        choice = select_on_validation(name, train, validation)
        config = choice["config"]
        selected[name] = {
            "lookback": config[0], "feature_set": config[1],
            "alpha": config[2] if name == "Ridge Regression" else None,
            "validation_MAE": choice["validation_MAE"],
        }
        prediction = fit_predict(name, config, train_validation, test)
        prediction_frames.append(pd.DataFrame({
            "model": name, "origin_date": test.origin_date,
            "target_date": test.target_date,
            "actual": test.actual_next_wheat, "prediction": prediction,
        }))
        metrics.append({
            "model": name, "test_n": len(test),
            "test_MAE": mae(test.actual_next_wheat, prediction),
            "test_RMSE": rmse(test.actual_next_wheat, prediction),
            "selected_config": json.dumps(selected[name], ensure_ascii=False),
        })

    predictions = pd.concat(prediction_frames, ignore_index=True)
    predictions["error"] = predictions.prediction - predictions.actual
    predictions["absolute_error"] = predictions.error.abs()
    metrics_frame = pd.DataFrame(metrics)
    metrics_frame.to_csv(OUTPUT_DIR / "main_combined_model_metrics.csv", index=False)
    predictions.to_csv(OUTPUT_DIR / "main_combined_test_predictions.csv", index=False)

    # Predefined sensitivity analyses. These are reported, not used to select
    # the preferred model after seeing the test set.
    checks = [
        ("lookback_1_vs_2", (1, "wheat_only", 1.0), (2, "wheat_only", 1.0)),
        ("wheat_only_vs_wheat_plus_corn", (2, "wheat_only", 1.0), (2, "wheat_plus_corn", 1.0)),
        ("ridge_alpha_1_vs_10", (2, "wheat_only", 1.0), (2, "wheat_only", 10.0)),
    ]
    robustness = []
    for check, cfg_a, cfg_b in checks:
        for cfg in (cfg_a, cfg_b):
            p = fit_predict("Ridge Regression", cfg, train_validation, test)
            robustness.append({
                "check": check, "configuration": str(cfg),
                "test_n": len(test),
                "test_MAE": mae(test.actual_next_wheat, p),
                "test_RMSE": rmse(test.actual_next_wheat, p),
            })
    pd.DataFrame(robustness).to_csv(
        OUTPUT_DIR / "main_combined_robustness.csv", index=False
    )

    summary = {
        "dataset": "combined historical archive + post-approval primary collection",
        "merge_rule": "primary observation wins on exact series/date overlap; historical fills only absent exact keys",
        "imputation": "none; missing features/targets are not synthesized",
        "rows": len(frame),
        "train_rows": len(train), "validation_rows": len(validation),
        "test_rows": len(test),
        "train_origin_dates": [train.origin_date.iloc[0], train.origin_date.iloc[-1]],
        "validation_origin_dates": [validation.origin_date.iloc[0], validation.origin_date.iloc[-1]],
        "test_origin_dates": [test.origin_date.iloc[0], test.origin_date.iloc[-1]],
        "selected_on_validation": selected,
        "test_metrics": metrics,
        "warning": "Retrospective metrics do not prove that every historical predictor was available at a live forecast timestamp. Preserve publication/retrieval timestamps and discuss this limitation.",
    }
    (OUTPUT_DIR / "main_combined_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("MAIN ASSESSED EXPERIMENT — COMBINED DATA")
    print(f"Complete supervised rows: {len(frame)}")
    print(f"Chronological split: train={len(train)}, validation={len(validation)}, test={len(test)}")
    print("\nTEST METRICS")
    print(metrics_frame.to_string(index=False))
    print("\nSelected on validation only:")
    print(json.dumps(selected, indent=2, ensure_ascii=False))
    print(f"\nOutputs: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
