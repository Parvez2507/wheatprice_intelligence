import pandas as pd
import pytest
from src.analysis.final_diagnostics import (
    chronological_split, paired_error_summary, dataset_attrition,
    wheat_corn_association,
)


def test_chronological_split_preserves_order_and_sizes():
    frame = pd.DataFrame({"origin_date": [f"2026-01-{i:02d}" for i in range(1, 11)]})
    train, validation, test = chronological_split(frame)
    assert (len(train), len(validation), len(test)) == (6, 2, 2)
    assert train.origin_date.max() < validation.origin_date.min()
    assert validation.origin_date.max() < test.origin_date.min()


def test_paired_error_summary_requires_same_dates():
    frame = pd.DataFrame([
        ["Persistence", "d1", "d2", 1.0],
        ["Ridge Regression", "d1", "d2", 0.5],
    ], columns=["model", "origin_date", "target_date", "absolute_error"])
    result = paired_error_summary(frame, bootstrap_reps=100)
    assert result.iloc[0].dates_model_better == 1
    assert result.iloc[0].mean_absolute_error_difference_vs_persistence == -0.5


def test_paired_error_summary_rejects_unpaired_dates():
    frame = pd.DataFrame([
        ["Persistence", "d1", "d2", 1.0],
        ["Ridge Regression", "d2", "d3", 0.5],
    ], columns=["model", "origin_date", "target_date", "absolute_error"])
    with pytest.raises(ValueError):
        paired_error_summary(frame, bootstrap_reps=100)


def test_dataset_attrition_counts_retained_rows():
    dates = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]
    wheat = {d: 5.0 for d in dates}
    corn = {d: 4.0 for d in dates}
    result = dataset_attrition(dates, wheat, corn)
    assert result["candidate_origins"] == 2
    assert result["retained"] == 2


def test_wheat_corn_association_uses_consecutive_observation_intervals():
    dates = [f"2026-01-{i:02d}" for i in range(1, 8)]
    wheat = {d: 5.0 + i * 0.1 for i, d in enumerate(dates)}
    corn = {d: 4.0 + i * 0.1 for i, d in enumerate(dates)}
    returns, summary = wheat_corn_association(dates, wheat, corn)
    assert len(returns) == 6
    assert summary["continuous_segment_count"] == 1
    assert summary["hac_segment_n"] == 6


def test_dashboard_loader_rejects_missing_artifact(tmp_path):
    from src.app.dashboard_data import load_dashboard_artifacts
    with pytest.raises(FileNotFoundError):
        load_dashboard_artifacts(tmp_path)
