"""Run and document both the initial and revised chronological split strategies.

The assessed main result uses the teacher-approved chronological 60/20/20 split.
The initial 10-train / 3-validation / remaining-test strategy is rerun and
retained as a transparent methodological comparison, not silently discarded.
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
from src.modeling.dataset import DB_PATH, prepare_dataset  # noqa: E402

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
        return Pipeline([
            ("scaler", StandardScaler()),
            ("model", Ridge(alpha=alpha)),
        ])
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


def split_initial_10_3(frame: pd.DataFrame):
    """Reproduce the original chronological split exactly: 10 / 3 / remainder."""
    if len(frame) < 14:
        raise ValueError(f"Initial split requires at least 14 rows; received {len(frame)}")
    return (
        frame.iloc[:10].copy(),
        frame.iloc[10:13].copy(),
        frame.iloc[13:].copy(),
    )


def split_chronological_60_20_20(frame: pd.DataFrame):
    """Teacher-approved chronological 60/20/20 split; no shuffling."""
    n = len(frame)
    train_end = int(n * 0.60)
    validation_end = int(n * 0.80)
    train = frame.iloc[:train_end].copy()
    validation = frame.iloc[train_end:validation_end].copy()
    test = frame.iloc[validation_end:].copy()
    if min(len(train), len(validation), len(test)) == 0:
        raise ValueError("Not enough complete rows for a 60/20/20 split")
    return train, validation, test


def fit_predict(model_name: str, config: tuple, train: pd.DataFrame, evaluation: pd.DataFrame):
    lookback, feature_set, alpha = config
    columns = feature_columns(lookback, feature_set)
    model = make_model(model_name, alpha)
    model.fit(train[columns], train["actual_next_wheat"])
    return model.predict(evaluation[columns])


def select_on_validation(model_name: str, train: pd.DataFrame, validation: pd.DataFrame):
    """Choose feature/model settings using validation MAE only."""
    candidates = []
    alphas = [1.0, 10.0] if model_name == "Ridge Regression" else [1.0]
    for lookback in (1, 2):
        for feature_set in ("wheat_only", "wheat_plus_corn"):
            for alpha in alphas:
                config = (lookback, feature_set, alpha)
                pred = fit_predict(model_name, config, train, validation)
                candidates.append({
                    "config": config,
                    "validation_MAE": mae(validation["actual_next_wheat"], pred),
                    "validation_RMSE": rmse(validation["actual_next_wheat"], pred),
                })
    return min(candidates, key=lambda row: row["validation_MAE"])


def date_range(part: pd.DataFrame) -> dict:
    return {
        "first_origin": str(part["origin_date"].iloc[0]),
        "last_origin": str(part["origin_date"].iloc[-1]),
        "first_target": str(part["target_date"].iloc[0]),
        "last_target": str(part["target_date"].iloc[-1]),
    }


def evaluate_strategy(frame: pd.DataFrame, strategy_name: str, split_fn):
    train, validation, test = split_fn(frame)
    train_validation = pd.concat([train, validation], ignore_index=True)

    rows = []
    prediction_frames = []
    selected = {}

    # Persistence baseline: next cash bid equals the latest observed cash bid.
    persistence_validation = validation["wheat_lag_0"].to_numpy()
    persistence = test["wheat_lag_0"].to_numpy()
    rows.append({
        "strategy": strategy_name,
        "model": "Persistence",
        "train_n": len(train), "validation_n": len(validation), "test_n": len(test),
        "validation_MAE": mae(validation["actual_next_wheat"], persistence_validation),
        "validation_RMSE": rmse(validation["actual_next_wheat"], persistence_validation),
        "test_MAE": mae(test["actual_next_wheat"], persistence),
        "test_RMSE": rmse(test["actual_next_wheat"], persistence),
        "selected_config": "latest observed wheat cash bid",
    })
    prediction_frames.append(pd.DataFrame({
        "strategy": strategy_name,
        "model": "Persistence",
        "origin_date": test.origin_date.to_numpy(),
        "target_date": test.target_date.to_numpy(),
        "actual": test.actual_next_wheat.to_numpy(),
        "prediction": persistence,
    }))

    for model_name in ("Ridge Regression", "Random Forest"):
        choice = select_on_validation(model_name, train, validation)
        config = choice["config"]
        selected[model_name] = {
            "lookback": config[0],
            "feature_set": config[1],
            "alpha": config[2] if model_name == "Ridge Regression" else None,
            "validation_MAE": choice["validation_MAE"],
            "validation_RMSE": choice["validation_RMSE"],
        }
        # Refit using train + validation after settings have been selected.
        prediction = fit_predict(model_name, config, train_validation, test)
        rows.append({
            "strategy": strategy_name,
            "model": model_name,
            "train_n": len(train), "validation_n": len(validation), "test_n": len(test),
            "validation_MAE": choice["validation_MAE"],
            "validation_RMSE": choice["validation_RMSE"],
            "test_MAE": mae(test["actual_next_wheat"], prediction),
            "test_RMSE": rmse(test["actual_next_wheat"], prediction),
            "selected_config": json.dumps(selected[model_name], ensure_ascii=False),
        })
        prediction_frames.append(pd.DataFrame({
            "strategy": strategy_name,
            "model": model_name,
            "origin_date": test.origin_date.to_numpy(),
            "target_date": test.target_date.to_numpy(),
            "actual": test.actual_next_wheat.to_numpy(),
            "prediction": prediction,
        }))

    metrics = pd.DataFrame(rows)
    predictions = pd.concat(prediction_frames, ignore_index=True)
    predictions["error"] = predictions["prediction"] - predictions["actual"]
    predictions["absolute_error"] = predictions["error"].abs()
    summary = {
        "strategy": strategy_name,
        "split_sizes": {"train": len(train), "validation": len(validation), "test": len(test)},
        "train_dates": date_range(train),
        "validation_dates": date_range(validation),
        "test_dates": date_range(test),
        "selected_on_validation": selected,
        "metrics": rows,
    }
    return metrics, predictions, summary


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    frame = prepare_dataset("combined")
    if len(frame) < 30:
        raise ValueError(
            f"Only {len(frame)} complete rows. The revised 60/20/20 experiment "
            "requires at least 30 rows for a minimally useful split."
        )
    frame.to_csv(OUTPUT_DIR / "main_combined_supervised.csv", index=False)

    old = evaluate_strategy(frame, "initial_10_train_3_validation", split_initial_10_3)
    revised = evaluate_strategy(frame, "revised_chronological_60_20_20", split_chronological_60_20_20)

    comparison = pd.concat([old[0], revised[0]], ignore_index=True)
    comparison.to_csv(OUTPUT_DIR / "validation_strategy_comparison.csv", index=False)
    predictions = pd.concat([old[1], revised[1]], ignore_index=True)
    predictions.to_csv(OUTPUT_DIR / "validation_strategy_predictions.csv", index=False)

    # The assessed primary model comparison is the revised, teacher-approved split.
    final_metrics = revised[0].copy()
    final_metrics.to_csv(OUTPUT_DIR / "main_combined_model_metrics.csv", index=False)
    final_predictions = revised[1].copy()
    final_predictions.to_csv(OUTPUT_DIR / "main_combined_test_predictions.csv", index=False)

    summary = {
        "dataset": "combined historical archive + post-approval primary collection",
        "merge_rule": "primary observation wins on exact series/date overlap; historical fills only absent exact keys",
        "missing_data_policy": "No statistical imputation. A missing exact-date feature or target is not fabricated; incomplete supervised rows are excluded.",
        "total_complete_rows": len(frame),
        "initial_strategy": old[2],
        "revised_strategy": revised[2],
        "primary_assessed_strategy": "revised_chronological_60_20_20",
        "methodological_note": (
            "The initial 10/3 split was retained and rerun for transparent comparison. "
            "The teacher subsequently approved chronological 60/20/20. Metrics across "
            "the two strategies are not a controlled like-for-like comparison because "
            "their training, validation, and test sizes and date windows differ. The "
            "revised split is used as the assessed main result because it provides a "
            "larger chronological training and validation sample, not because its "
            "test result was selected after inspection."
        ),
        "test_leakage_control": (
            "Feature/configuration selection uses validation only. Test data is used "
            "once for final evaluation and is not used to select settings."
        ),
        "retrospective_availability_warning": (
            "Historical archive values were retrieved retrospectively. Their original "
            "publication-time availability at a live forecast cutoff is not proven by "
            "the archive import timestamp; this limitation must be disclosed."
        ),
    }
    (OUTPUT_DIR / "main_combined_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("MAIN EXPERIMENT — VALIDATION STRATEGY COMPARISON")
    print(f"Complete supervised rows: {len(frame)}")
    print("\nCOMPARISON METRICS")
    print(comparison.to_string(index=False))
    print("\nINITIAL split date windows:")
    print(json.dumps(old[2], indent=2, ensure_ascii=False))
    print("\nREVISED 60/20/20 split date windows:")
    print(json.dumps(revised[2], indent=2, ensure_ascii=False))
    print(f"\nOutputs: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
