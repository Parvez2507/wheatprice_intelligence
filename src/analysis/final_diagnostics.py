"""Leakage-conscious supplementary diagnostics for WheatPrice Intelligence."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


def chronological_split(frame: pd.DataFrame):
    """Return fixed chronological 60/20/20 train, validation and test frames."""
    frame = frame.sort_values("origin_date", kind="stable").reset_index(drop=True)
    n = len(frame)
    a, b = int(n * 0.60), int(n * 0.80)
    if min(a, b - a, n - b) < 1:
        raise ValueError("Insufficient rows for chronological 60/20/20 split")
    return frame.iloc[:a].copy(), frame.iloc[a:b].copy(), frame.iloc[b:].copy()


def _ridge_predict(train: pd.DataFrame, evaluate: pd.DataFrame, lookback: int,
                   feature_set: str, alpha: float) -> np.ndarray:
    columns = ["wheat_lag_0"]
    if lookback == 2:
        columns.append("wheat_lag_1")
    if feature_set == "wheat_plus_corn":
        columns.append("corn_lag_0")
    model = Pipeline([
        ("scaler", StandardScaler()),
        ("ridge", Ridge(alpha=alpha)),
    ])
    model.fit(train[columns], train["actual_next_wheat"])
    return model.predict(evaluate[columns])


def ridge_sensitivity(frame: pd.DataFrame) -> pd.DataFrame:
    """One-factor-at-a-time Ridge sensitivity around validation-selected config."""
    train, validation, test = chronological_split(frame)
    train_validation = pd.concat([train, validation], ignore_index=True)
    # The main validation-selected Ridge configuration is lookback=2,
    # wheat_only, alpha=1. Alternatives change one factor at a time.
    configs = [
        ("selected_baseline", 2, "wheat_only", 1.0),
        ("lookback_1", 1, "wheat_only", 1.0),
        ("add_corn_feature", 2, "wheat_plus_corn", 1.0),
        ("ridge_alpha_10", 2, "wheat_only", 10.0),
    ]
    rows = []
    for name, lookback, feature_set, alpha in configs:
        val_pred = _ridge_predict(train, validation, lookback, feature_set, alpha)
        test_pred = _ridge_predict(train_validation, test, lookback, feature_set, alpha)
        rows.append({
            "check": name,
            "lookback": lookback,
            "feature_set": feature_set,
            "alpha": alpha,
            "validation_n": len(validation),
            "test_n": len(test),
            "validation_MAE": mean_absolute_error(validation.actual_next_wheat, val_pred),
            "validation_RMSE": mean_squared_error(validation.actual_next_wheat, val_pred) ** 0.5,
            "test_MAE": mean_absolute_error(test.actual_next_wheat, test_pred),
            "test_RMSE": mean_squared_error(test.actual_next_wheat, test_pred) ** 0.5,
        })
    return pd.DataFrame(rows)


def paired_error_summary(predictions: pd.DataFrame, bootstrap_reps: int = 20000,
                         seed: int = 42) -> pd.DataFrame:
    """Compare model absolute errors against Persistence on identical origins."""
    required = {"model", "origin_date", "target_date", "absolute_error"}
    missing = required - set(predictions.columns)
    if missing:
        raise ValueError(f"Prediction data missing columns: {sorted(missing)}")
    wide = predictions.pivot(index=["origin_date", "target_date"],
                             columns="model", values="absolute_error")
    if "Persistence" not in wide or wide.isna().any().any():
        raise ValueError("All models must have paired errors on identical test dates")
    rng = np.random.default_rng(seed)
    rows = []
    for model in [m for m in wide.columns if m != "Persistence"]:
        delta = (wide[model] - wide["Persistence"]).to_numpy(dtype=float)
        boot = np.mean(rng.choice(delta, size=(bootstrap_reps, len(delta)), replace=True), axis=1)
        lo, hi = np.quantile(boot, [0.025, 0.975])
        rows.append({
            "model": model,
            "paired_n": len(delta),
            "mean_absolute_error_difference_vs_persistence": float(delta.mean()),
            "bootstrap_95pct_CI_lower": float(lo),
            "bootstrap_95pct_CI_upper": float(hi),
            "dates_model_better": int((delta < 0).sum()),
            "dates_model_worse": int((delta > 0).sum()),
            "dates_equal": int((delta == 0).sum()),
            "interpretation": "negative favours model; positive favours Persistence",
        })
    return pd.DataFrame(rows)


def error_subgroups(predictions: pd.DataFrame, supervised: pd.DataFrame):
    """Return temporal-half, target-price-tertile and calendar-gap error tables."""
    gap = supervised[["origin_date", "target_date", "calendar_gap_days"]]
    merged = predictions.merge(gap, on=["origin_date", "target_date"], validate="many_to_one")
    period_rows, band_rows, gap_rows = [], [], []
    for model, group in merged.groupby("model"):
        group = group.sort_values("origin_date").copy()
        n = len(group)
        group["test_period"] = np.where(np.arange(n) < (n + 1) // 2, "first_half", "second_half")
        for label, part in group.groupby("test_period"):
            period_rows.append({"model": model, "period": label, "n": len(part),
                                "MAE": part.absolute_error.mean(),
                                "RMSE": np.sqrt(np.mean(part.error ** 2))})
        # Bands are defined from the held-out test actual prices, not used for fitting.
        group["price_band"] = pd.qcut(group.actual, q=3, duplicates="drop").astype(str)
        for label, part in group.groupby("price_band", observed=True):
            band_rows.append({"model": model, "actual_price_band_USD_per_bu": label,
                              "n": len(part), "MAE": part.absolute_error.mean(),
                              "RMSE": np.sqrt(np.mean(part.error ** 2))})
        group["calendar_gap_group"] = np.where(group.calendar_gap_days == 1,
                                                "1 calendar day", ">1 calendar day")
        for label, part in group.groupby("calendar_gap_group"):
            gap_rows.append({"model": model, "calendar_gap_group": label, "n": len(part),
                             "MAE": part.absolute_error.mean(),
                             "RMSE": np.sqrt(np.mean(part.error ** 2))})
    return pd.DataFrame(period_rows), pd.DataFrame(band_rows), pd.DataFrame(gap_rows)


def dataset_attrition(calendar_dates, wheat_prices, corn_prices, max_gap_days=4):
    """Sequential, mutually exclusive accounting of candidate supervised rows."""
    dates = sorted(set(calendar_dates))
    counts = {k: 0 for k in ["candidate_origins", "target_gap_over_limit", "missing_origin_wheat",
                              "missing_origin_corn", "missing_target_wheat", "no_prior_wheat",
                              "prior_wheat_gap_over_limit", "retained"]}
    for i in range(1, len(dates) - 1):
        counts["candidate_origins"] += 1
        origin, target = dates[i], dates[i + 1]
        if (pd.Timestamp(target) - pd.Timestamp(origin)).days > max_gap_days:
            counts["target_gap_over_limit"] += 1; continue
        if origin not in wheat_prices:
            counts["missing_origin_wheat"] += 1; continue
        if origin not in corn_prices:
            counts["missing_origin_corn"] += 1; continue
        if target not in wheat_prices:
            counts["missing_target_wheat"] += 1; continue
        prior = [d for d in wheat_prices if d < origin]
        if not prior:
            counts["no_prior_wheat"] += 1; continue
        if (pd.Timestamp(origin) - pd.Timestamp(max(prior))).days > max_gap_days:
            counts["prior_wheat_gap_over_limit"] += 1; continue
        counts["retained"] += 1
    return counts


def wheat_corn_association(calendar_dates, wheat_prices, corn_prices):
    """Paired percentage returns and HAC regression on the longest continuous segment."""
    dates = sorted(set(calendar_dates))
    position = {d: i for i, d in enumerate(dates)}
    common = sorted(set(wheat_prices) & set(corn_prices))
    segments, current = [], []
    all_rows = []
    for start, end in zip(common[:-1], common[1:]):
        if position[end] == position[start] + 1:
            row = {"from_date": start, "to_date": end,
                   "wheat_pct_change": (wheat_prices[end] / wheat_prices[start] - 1) * 100,
                   "corn_pct_change": (corn_prices[end] / corn_prices[start] - 1) * 100}
            if current and current[-1]["to_date"] != start:
                segments.append(current); current = []
            current.append(row); all_rows.append(row)
        else:
            if current:
                segments.append(current); current = []
    if current:
        segments.append(current)
    returns = pd.DataFrame(all_rows)
    longest = max(segments, key=len) if segments else []
    result = {
        "matched_price_dates": len(common),
        "valid_consecutive_return_pairs": len(returns),
        "continuous_segment_count": len(segments),
        "continuous_segment_sizes": sorted([len(s) for s in segments], reverse=True),
        "hac_segment_n": len(longest),
        "hac_maxlags": 2,
        "pearson_r": None,
        "pearson_p_value": None,
        "hac_slope_wheat_pct_per_1pct_corn": None,
        "hac_slope_p_value": None,
        "hac_slope_ci_95_lower": None,
        "hac_slope_ci_95_upper": None,
        "hac_r_squared": None,
        "inference_note": "Exploratory association only; not evidence of causality.",
    }
    if len(returns) >= 3:
        corr = stats.pearsonr(returns.corn_pct_change, returns.wheat_pct_change)
        result["pearson_r"] = float(corr.statistic)
        result["pearson_p_value"] = float(corr.pvalue)
    if len(longest) >= 30:
        import statsmodels.api as sm
        segment = pd.DataFrame(longest)
        fit = sm.OLS(segment.wheat_pct_change,
                     sm.add_constant(segment.corn_pct_change)).fit(
                         cov_type="HAC", cov_kwds={"maxlags": 2})
        ci = fit.conf_int().iloc[1]
        result.update({
            "hac_slope_wheat_pct_per_1pct_corn": float(fit.params.iloc[1]),
            "hac_slope_p_value": float(fit.pvalues.iloc[1]),
            "hac_slope_ci_95_lower": float(ci.iloc[0]),
            "hac_slope_ci_95_upper": float(ci.iloc[1]),
            "hac_r_squared": float(fit.rsquared),
            "hac_segment_start": str(segment.from_date.iloc[0]),
            "hac_segment_end": str(segment.to_date.iloc[-1]),
        })
    else:
        result["inference_note"] += " Longest continuous segment is too short for the planned HAC regression."
    return returns, result
