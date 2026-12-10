# Combined historical + primary experiment patch

## What changes
- Adds `source="combined"` to `src/modeling/dataset.py`.
- Uses the existing `historical_prices` view plus the existing primary `market_prices`/`raw_observations` tables.
- Merges by exact series code and observation date. If both sources contain the same exact key, the primary collection value wins. Historical values fill only keys absent from primary collection.
- Does not edit or delete source records and does not interpolate, forward-fill, backward-fill, or synthesize a missing target.
- Adds `scripts/run_main_ml.py`, which runs the combined main experiment with the approved chronological split: first 10 origins train, next 3 validation, all subsequent eligible origins test.
- Keeps the model scope unchanged: Persistence, Ridge Regression, Random Forest.
- Saves the combined supervised frame, metrics, test predictions, robustness checks, and summary JSON in `data/processed/`.

## Important methodological boundary
Historical values can legitimately supply a missing observation only when the exact report, series definition, observation date, and price field match. This is source-based recovery, not statistical imputation. A missing target remains missing and the corresponding supervised row is excluded.

The model script uses same-origin wheat/corn values and prior wheat lags. Before claiming real-time forecasting validity, the report must explain the publication-time assumption and preserve source timestamps. The retrospective archive's retrieval timestamp is the import time, not the original live collection time.

## Apply
Extract this ZIP into the project root `C:\Users\HP\Desktop\wheatprice_pycharm`, preserving folders and overwriting only the included files.

Then run:
```powershell
.\\.venv\\Scripts\\python.exe -m pytest -q
.\\.venv\\Scripts\\python.exe scripts\\run_main_ml.py
```

Do not delete or replace `data/wheatprice.sqlite`. The patch is code-only.
