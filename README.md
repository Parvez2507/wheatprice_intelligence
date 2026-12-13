# WheatPrice Intelligence

Exploratory one-trading-observation-ahead forecasting of the defined Kansas City HRW wheat cash-bid benchmark.

## Approved scope and later protocol amendments

- **Wheat target:** USDA AMS Report 3223; US No. 1 Hard Red Winter Wheat; Mills and Processors; Bid; Ordinary protein; FOB-R; Current delivery; Average; USD/bushel.
- **Candidate explanatory series:** USDA AMS Report 3192; US No. 2 Yellow Corn (Bulk); Country Elevators - Conventional; North Central; Bid; DLVD-T; Current delivery; Average; USD/bushel.
- **Forecast horizon:** the next available report/trading observation, not necessarily the next calendar day. Rows with origin-to-target or previous-wheat-lag calendar gaps greater than four days are excluded.
- **Collection:** primary observations were captured by this system after project approval. Collection was attempted regularly, but parser failures and missed runs caused gaps.
- **Historical supplementation:** following an oral clarification with the Module Leader reported on 10 December 2026, exact-series historical USDA observations were combined with primary observations to fill dates not present in the primary collection. Primary observations take precedence on exact series/date overlap. No interpolation, forward-fill, backfill or synthetic target values are used. The original source tables remain separate.
- **Availability:** the fixed 06:00 Asia/Tashkent exclusion was removed following supervisor clarification. Retrieval timestamps are retained. Retrospective historical PDF import timestamps do not prove original publication-time availability.
- **Models:** Persistence, Ridge Regression and Random Forest.
- **Validation:** the initial chronological 10-train/3-validation/remainder-test strategy is retained as development evidence. Following the later approval reported on 10 December 2026, the main assessed comparison uses chronological 60/20/20 (136/46/46); model configurations are selected on validation only.
- **Final primary evaluation cutoff:** 12 December 2026, 06:00 Asia/Tashkent. No missed forecasts are reconstructed retrospectively.

## Setup

1. Create and activate a Python virtual environment.
2. Install dependencies: `pip install -r requirements.txt`.
3. Initialise a new database only when starting from an empty database: `python scripts/init_db.py`.
4. Run automated tests: `pytest`.

The assessed SQLite snapshot is `data/wheatprice.sqlite`. It is explicitly unignored in `.gitignore` because the final repository must include the data required to reproduce the analysis. Do not replace it with either backup database.

## Reproduce the analysis and open the dashboard

```powershell
.\.venv\Scripts\python.exe scripts\run_main_ml.py
.\.venv\Scripts\python.exe scripts\run_kcbt_ml.py
.\.venv\Scripts\python.exe scripts\run_final_diagnostics.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The Streamlit dashboard is read-only and presents retrospective evaluation and source provenance. It does not generate or archive live forecasts, place orders or replace analyst judgement.
