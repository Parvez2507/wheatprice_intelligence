"""Create report-ready visualisations from the final saved experiment CSVs.
Run from project root: .venv\\Scripts\\python.exe scripts\\visualize_final_results.py
Figures are saved to data/processed/figures/.
"""
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed"
FIG = OUT / "figures"
FIG.mkdir(parents=True, exist_ok=True)


def load_csv(name, dates=()):
    path = OUT / name
    if not path.exists():
        raise FileNotFoundError(f"Missing {path}. Run the model experiment first.")
    return pd.read_csv(path, parse_dates=list(dates))


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / name, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(FIG / name)


def main():
    # 1. Actual vs predicted on the untouched main test set.
    p = load_csv("main_combined_test_predictions.csv", ("target_date",))
    if "strategy" in p:
        p = p[p.strategy.astype(str).str.contains("60_20_20")]
    fig, ax = plt.subplots(figsize=(11, 5.5))
    actual = p[p.model == "Persistence"].sort_values("target_date")
    ax.plot(actual.target_date, actual.actual, label="Actual wheat cash bid", linewidth=2.5, marker="o", markersize=3)
    for model in ("Persistence", "Ridge Regression", "Random Forest"):
        g = p[p.model == model].sort_values("target_date")
        if not g.empty:
            ax.plot(g.target_date, g.prediction, label=f"{model} prediction", linewidth=1.6, alpha=.9)
    ax.set(title="Actual vs predicted wheat cash bid — test set", xlabel="Target date", ylabel="USD per bushel")
    ax.grid(True, alpha=.25); ax.legend()
    save(fig, "01_main_test_actual_vs_predicted.png")

    # 2. Main test MAE: lower is better.
    m = load_csv("main_combined_model_metrics.csv")
    if "strategy" in m: m = m[m.strategy.astype(str).str.contains("60_20_20")]
    fig, ax = plt.subplots(figsize=(8, 5))
    m = m.sort_values("test_MAE")
    bars = ax.bar(m.model, m.test_MAE)
    ax.bar_label(bars, fmt="%.4f", padding=3)
    ax.set(title="Main experiment — test MAE (lower is better)", ylabel="MAE, USD per bushel")
    ax.grid(axis="y", alpha=.25)
    save(fig, "02_main_test_mae.png")

    # 3. Paired KCBT feature comparison on identical test dates.
    km = load_csv("kcbt_feature_comparison_metrics.csv")
    fig, ax = plt.subplots(figsize=(10, 5.5))
    order = ["shared_persistence_baseline", "baseline_without_kcbt", "baseline_plus_kcbt"]
    labels = {"shared_persistence_baseline":"Persistence", "baseline_without_kcbt":"Without KCBT", "baseline_plus_kcbt":"With KCBT"}
    models = ["Persistence", "Ridge Regression", "Random Forest"]
    width = .24
    x = range(len(models))
    for i, scenario in enumerate(order):
        vals=[]
        for model in models:
            row=km[(km.feature_scenario==scenario)&(km.model==model)]
            vals.append(float(row.iloc[0].test_MAE) if len(row) else float("nan"))
        pos=[v+(i-1)*width for v in x]
        bars=ax.bar(pos, vals, width, label=labels[scenario])
        ax.bar_label(bars, fmt="%.3f", padding=2, fontsize=8)
    ax.set_xticks(list(x), models)
    ax.set(title="KCBT feature experiment — paired test MAE", ylabel="MAE, USD per bushel")
    ax.grid(axis="y", alpha=.25); ax.legend()
    save(fig, "03_kcbt_paired_test_mae.png")

    # 4. Distribution of absolute errors, using identical test dates within each comparison.
    kp = load_csv("kcbt_feature_comparison_predictions.csv")
    kp["absolute_error"] = (kp.prediction-kp.actual).abs()
    fig, ax = plt.subplots(figsize=(10, 5.5))
    series=[]; labels=[]
    for scenario, model, label in [
        ("shared_persistence_baseline","Persistence","Persistence"),
        ("baseline_without_kcbt","Ridge Regression","Ridge — no KCBT"),
        ("baseline_plus_kcbt","Ridge Regression","Ridge — with KCBT"),
        ("baseline_without_kcbt","Random Forest","RF — no KCBT"),
        ("baseline_plus_kcbt","Random Forest","RF — with KCBT")]:
        g=kp[(kp.feature_scenario==scenario)&(kp.model==model)]
        if not g.empty: series.append(g.absolute_error); labels.append(label)
    ax.boxplot(series, tick_labels=labels, showmeans=True)
    ax.set(title="Absolute forecast error distribution — paired test set", ylabel="Absolute error, USD per bushel")
    ax.grid(axis="y", alpha=.25)
    save(fig, "04_test_absolute_error_distribution.png")

    # 5. Chronological split boundaries for the combined supervised dataset.
    d=load_csv("main_combined_supervised.csv", ("origin_date",))
    d=d.sort_values("origin_date").reset_index(drop=True)
    n=len(d); i=int(n*.60); j=int(n*.80)
    fig, ax=plt.subplots(figsize=(11, 2.8))
    segments=[(0,i,"Train"),(i,j,"Validation"),(j,n,"Test")]
    for start,end,label in segments:
        if end>start:
            ax.barh([0], [end-start], left=[start], height=.45, label=f"{label}: {end-start} rows")
    ax.set_xlim(0,n); ax.set_yticks([]); ax.set_xlabel("Chronologically ordered supervised observations")
    ax.set_title("Chronological 60/20/20 split")
    ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(.5,-.25))
    save(fig, "05_chronological_split.png")

    print(f"\nCreated 5 figures in: {FIG}")

if __name__ == "__main__":
    main()
