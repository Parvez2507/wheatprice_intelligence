# Validation strategy comparison patch

## Included
- `src/modeling/dataset.py`: combined historical + primary exact-key merge. Primary values win on the same series/date; historical observations fill only absent exact keys. No statistical imputation is performed.
- `scripts/run_main_ml.py`: reruns both the initial 10-train / 3-validation / remainder-test split and the teacher-approved chronological 60/20/20 split. The latter is the assessed main experiment. Model configurations are selected on validation only; test data is held out.
- `tests/test_modeling_pipeline.py`: includes split-size and chronology tests.
- `docs/validation_strategy_comparison_ru.md`: Russian report-ready methodology/results draft.

## Apply
Extract the archive into:
`C:\Users\HP\Desktop\wheatprice_pycharm`

Preserve folder structure and overwrite only the included files. Do not replace or delete `data/wheatprice.sqlite`.

## Run
```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_main_ml.py
```

## Outputs
Written to `data/processed/`:
- `main_combined_supervised.csv`
- `validation_strategy_comparison.csv`
- `validation_strategy_predictions.csv`
- `main_combined_model_metrics.csv` (revised 60/20/20 primary result)
- `main_combined_test_predictions.csv`
- `main_combined_summary.json`

The script prints both split sizes, date ranges and metrics. Re-run on the user's current local database before using the numeric values in the final report. The supplied report draft's metrics reflect the database snapshot in the uploaded 8 December project archive.
