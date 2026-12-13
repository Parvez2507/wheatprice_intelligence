"""Run supplementary diagnostics on the frozen 60/20/20 WheatPrice experiment.

Reads SQLite and existing model outputs. Writes only data/processed diagnostics.
No database rows, source observations, model-selection settings or test predictions
are modified.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.analysis.final_diagnostics import (  # noqa: E402
    chronological_split, dataset_attrition, error_subgroups,
    paired_error_summary, ridge_sensitivity, wheat_corn_association,
)
from src.modeling.dataset import load_price_panel, prepare_dataset  # noqa: E402

OUT = ROOT / "data" / "processed"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    supervised = prepare_dataset("combined")
    train, validation, test = chronological_split(supervised)
    metrics_path = OUT / "main_combined_test_predictions.csv"
    predictions = pd.read_csv(metrics_path)
    if set(predictions.model) != {"Persistence", "Ridge Regression", "Random Forest"}:
        raise ValueError("Unexpected model set in main test predictions")
    expected = set(zip(test.origin_date.astype(str), test.target_date.astype(str)))
    for model, group in predictions.groupby("model"):
        observed = set(zip(group.origin_date.astype(str), group.target_date.astype(str)))
        if observed != expected:
            raise ValueError(f"{model} test dates do not match the frozen 60/20/20 test set")

    sensitivity = ridge_sensitivity(supervised)
    paired = paired_error_summary(predictions)
    periods, bands, gaps = error_subgroups(predictions, supervised)
    calendar, wheat, corn = load_price_panel("combined")
    attrition = dataset_attrition(calendar, wheat, corn)
    returns, association = wheat_corn_association(calendar, wheat, corn)

    outputs = {
        "final_ridge_sensitivity_60_20_20.csv": sensitivity,
        "final_paired_error_comparison.csv": paired,
        "final_error_by_period.csv": periods,
        "final_error_by_price_band.csv": bands,
        "final_error_by_calendar_gap.csv": gaps,
        "final_wheat_corn_returns.csv": returns,
    }
    for name, frame in outputs.items():
        frame.to_csv(OUT / name, index=False)

    summary = {
        "dataset_rows": len(supervised),
        "split_sizes": {"train": len(train), "validation": len(validation), "test": len(test)},
        "date_windows": {
            "train": [str(train.origin_date.min()), str(train.origin_date.max())],
            "validation": [str(validation.origin_date.min()), str(validation.origin_date.max())],
            "test": [str(test.origin_date.min()), str(test.origin_date.max())],
        },
        "calendar_gap_days_test_distribution": test.calendar_gap_days.value_counts().sort_index().to_dict(),
        "dataset_attrition": attrition,
        "wheat_corn_association": association,
        "limitations": [
            "Subgroup results are descriptive and based on only 46 held-out observations.",
            "Calendar gaps of more than one day can reflect weekends or holidays, not necessarily missing reports.",
            "The wheat-corn relationship is observational and does not establish causality.",
            "Retrospective historical PDF retrieval timestamps do not prove original publication-time availability.",
            "Ridge sensitivity alternatives are evaluated on the held-out test set only as pre-specified diagnostics; the validation-selected baseline remains the primary Ridge configuration.",
        ],
    }
    (OUT / "final_diagnostics_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    print("FINAL SUPPLEMENTARY DIAGNOSTICS — CHRONOLOGICAL 60/20/20")
    print("Split sizes:", len(train), len(validation), len(test))
    print("Date windows:", summary["date_windows"])
    print("\nRIDGE SENSITIVITY")
    print(sensitivity.to_string(index=False))
    print("\nPAIRED ABSOLUTE ERROR DIFFERENCES VS PERSISTENCE")
    print(paired.to_string(index=False))
    print("\nERROR BY TEST PERIOD")
    print(periods.to_string(index=False))
    print("\nERROR BY TARGET PRICE BAND")
    print(bands.to_string(index=False))
    print("\nERROR BY CALENDAR GAP")
    print(gaps.to_string(index=False))
    print("\nDATASET ATTRITION")
    print(json.dumps(attrition, indent=2))
    print("\nWHEAT-CORN ASSOCIATION")
    print(json.dumps(association, indent=2))
    print("\nSaved diagnostics to:", OUT)

if __name__ == "__main__":
    main()
