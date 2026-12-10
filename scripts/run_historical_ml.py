"""Supplementary retrospective experiment on the historical USDA archive.

IMPORTANT: outputs from this script are supplementary only. They do not count
as the post-approval primary dataset or as the assessed model comparison.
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


def feature_columns(lookback: int, feature_set: str) -> list[str]:
    columns = ["wheat_lag_0"]
    if lookback == 2:
        columns.append("wheat_lag_1")
    if feature_set == "wheat_plus_corn":
        columns.append("corn_lag_0")
    return columns


def make_model(model_name: str, alpha: float = 1.0):
    if model_name == "Ridge Regression":
        return Pipeline(
            [
                ("scaler", StandardScaler()),
                ("model", Ridge(alpha=alpha)),
            ]
        )
    if model_name == "Random Forest":
        return RandomForestRegressor(
            n_estimators=300,
            max_depth=3,
            min_samples_leaf=3,
            max_features=1.0,
            random_state=42,
            n_jobs=-1,
        )
    raise ValueError(model_name)


def mae(y_true, y_pred) -> float:
    return float(mean_absolute_error(y_true, y_pred))


def rmse(y_true, y_pred) -> float:
    return float(np.sqrt(mean_squared_error(y_true, y_pred)))


def chronological_split(frame: pd.DataFrame):
    n = len(frame)
    if n < 30:
        raise ValueError(
            f"Only {n} complete rows. The supplementary chronological experiment "
            "requires at least 30 rows to leave a minimally useful train/validation/test split."
        )
    train_end = int(n * 0.60)
    validation_end = int(n * 0.80)
    return (
        frame.iloc[:train_end].copy(),
        frame.iloc[train_end:validation_end].copy(),
        frame.iloc[validation_end:].copy(),
    )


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
                candidates.append(
                    {
                        "config": config,
                        "validation_mae": mae(validation["actual_next_wheat"], prediction),
                    }
                )
    # Validation only chooses settings; the test set is not inspected here.
    return min(candidates, key=lambda item: item["validation_mae"])


def evaluate_fixed_config(model_name, config, train_validation, test):
    prediction = fit_predict(model_name, config, train_validation, test)
    return prediction


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    frame = prepare_dataset("historical")
    frame.to_csv(OUTPUT_DIR / "historical_supplementary_supervised.csv", index=False)
    train, validation, test = chronological_split(frame)
    train_validation = pd.concat([train, validation], ignore_index=True)

    metrics_rows = []
    prediction_frames = []
    selected = {}

    # Persistence baseline: next price equals the latest observed wheat price.
    persistence_prediction = test["wheat_lag_0"].to_numpy()
    prediction_frames.append(
        pd.DataFrame(
            {
                "model": "Persistence",
                "origin_date": test["origin_date"].to_numpy(),
                "target_date": test["target_date"].to_numpy(),
                "actual": test["actual_next_wheat"].to_numpy(),
                "prediction": persistence_prediction,
            }
        )
    )
    metrics_rows.append(
        {
            "model": "Persistence",
            "configuration_selected_on_validation": "latest wheat price",
            "test_n": len(test),
            "test_MAE": mae(test["actual_next_wheat"], persistence_prediction),
            "test_RMSE": rmse(test["actual_next_wheat"], persistence_prediction),
        }
    )

    for model_name in ("Ridge Regression", "Random Forest"):
        choice = select_on_validation(model_name, train, validation)
        config = choice["config"]
        selected[model_name] = {
            "lookback": config[0],
            "feature_set": config[1],
            "alpha": config[2] if model_name == "Ridge Regression" else None,
            "validation_MAE": choice["validation_mae"],
        }
        prediction = evaluate_fixed_config(model_name, config, train_validation, test)
        prediction_frames.append(
            pd.DataFrame(
                {
                    "model": model_name,
                    "origin_date": test["origin_date"].to_numpy(),
                    "target_date": test["target_date"].to_numpy(),
                    "actual": test["actual_next_wheat"].to_numpy(),
                    "prediction": prediction,
                }
            )
        )
        metrics_rows.append(
            {
                "model": model_name,
                "configuration_selected_on_validation": json.dumps(selected[model_name]),
                "test_n": len(test),
                "test_MAE": mae(test["actual_next_wheat"], prediction),
                "test_RMSE": rmse(test["actual_next_wheat"], prediction),
            }
        )

    predictions = pd.concat(prediction_frames, ignore_index=True)
    predictions["error"] = predictions["prediction"] - predictions["actual"]
    predictions["absolute_error"] = predictions["error"].abs()

    # Predefined robustness checks. These are reported, not used to choose
    # the preferred model or alter the test-set configuration.
    robustness_rows = []
    checks = [
        ("lookback_1_vs_2", "Ridge Regression", (1, "wheat_only", 1.0), (2, "wheat_only", 1.0)),
        ("wheat_only_vs_wheat_plus_corn", "Ridge Regression", (2, "wheat_only", 1.0), (2, "wheat_plus_corn", 1.0)),
        ("ridge_alpha_1_vs_10", "Ridge Regression", (2, "wheat_only", 1.0), (2, "wheat_only", 10.0)),
    ]
    for check_name, model_name, config_a, config_b in checks:
        pred_a = evaluate_fixed_config(model_name, config_a, train_validation, test)
        pred_b = evaluate_fixed_config(model_name, config_b, train_validation, test)
        robustness_rows.extend(
            [
                {"check": check_name, "configuration": str(config_a), "test_MAE": mae(test["actual_next_wheat"], pred_a), "test_RMSE": rmse(test["actual_next_wheat"], pred_a)},
                {"check": check_name, "configuration": str(config_b), "test_MAE": mae(test["actual_next_wheat"], pred_b), "test_RMSE": rmse(test["actual_next_wheat"], pred_b)},
            ]
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(OUTPUT_DIR / "historical_supplementary_test_predictions.csv", index=False)
    pd.DataFrame(metrics_rows).to_csv(OUTPUT_DIR / "historical_supplementary_model_metrics.csv", index=False)
    pd.DataFrame(robustness_rows).to_csv(OUTPUT_DIR / "historical_supplementary_robustness.csv", index=False)
    summary = {
        "dataset": "historical_prices only",
        "classification": "SUPPLEMENTARY / NOT ASSESSED PRIMARY DATA",
        "rows": len(frame),
        "train_rows": len(train),
        "validation_rows": len(validation),
        "test_rows": len(test),
        "train_dates": [train.origin_date.iloc[0], train.target_date.iloc[-1]],
        "validation_dates": [validation.origin_date.iloc[0], validation.target_date.iloc[-1]],
        "test_dates": [test.origin_date.iloc[0], test.target_date.iloc[-1]],
        "selected_on_validation": selected,
        "note": (
            "Historical archive was downloaded retrospectively. This experiment is supplementary; "
            "it cannot replace post-approval primary observations or prove real-time availability."
        ),
    }
    (OUTPUT_DIR / "historical_supplementary_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("HISTORICAL SUPPLEMENTARY EXPERIMENT — NOT THE ASSESSED PRIMARY RESULT")
    print(f"Complete supervised rows: {len(frame)}")
    print(f"Chronological split: train={len(train)}, validation={len(validation)}, test={len(test)}")
    print("\nTEST METRICS")
    print(pd.DataFrame(metrics_rows).to_string(index=False))
    print("\nSelected configurations (validation only):")
    print(json.dumps(selected, indent=2, ensure_ascii=False))
    print(f"\nFiles saved to: {OUTPUT_DIR}")
    print("Do not describe these historical results as the post-approval assessed model comparison.")


if __name__ == "__main__":
    main()
