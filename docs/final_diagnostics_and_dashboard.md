# Final diagnostics and evaluation dashboard

## Purpose

The supplementary diagnostics use the frozen, chronological 60/20/20 split. They do not change the SQLite database, source observations, main model metrics, or selected primary model configurations. They write additional CSV/JSON evidence under `data/processed/`.

## Run order

```powershell
.\.venv\Scripts\python.exe scripts\run_main_ml.py
.\.venv\Scripts\python.exe scripts\run_kcbt_ml.py
.\.venv\Scripts\python.exe scripts\run_final_diagnostics.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Supplementary checks

- Ridge one-factor-at-a-time sensitivity: lookback 1 vs 2, wheat-only vs wheat-plus-corn, and alpha 1 vs 10. The main validation-selected configuration remains lookback 2, wheat-only, alpha 1; test results are reported as sensitivity evidence and are not used to reselect the model.
- Paired absolute-error differences compare Ridge and Random Forest with Persistence on the same 46 test dates. Bootstrap confidence intervals are descriptive and use a fixed random seed.
- Error is grouped by the first/second chronological halves of the test period and by target-price tertiles.
- Calendar-gap sensitivity compares one-calendar-day intervals with intervals longer than one calendar day. Longer intervals can represent weekends or holidays and must not automatically be described as missing trading observations.
- Dataset attrition provides a sequential, mutually exclusive count of why candidate origins were excluded.
- Wheat-corn association uses percentage changes over identical consecutive observed report-date intervals. Pearson correlation is reported separately. HAC/Newey-West regression with two lags is run only on the longest continuous segment; association is not causation.

## Dashboard boundary

`app.py` is a read-only Streamlit dashboard for retrospective model evaluation and source provenance. It does not create, archive, or validate live forecasts; it does not place trades or procurement orders. It is a prototype for analyst review, not a production forecasting service.

## Reproducibility and data

The project SQLite database is required by the pipeline and dashboard. `.gitignore` therefore excludes other SQLite files but explicitly allows `data/wheatprice.sqlite` to be committed as the assessed data snapshot. Do not commit backup databases unless they are required and documented.
