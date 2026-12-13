# KCBT feature extension patch

This patch adds an exploratory, separate KCBT futures ingestion and modelling path.

## Files
- `src/ingestion/kcbt_futures_parser.py` — parser for KCBT Wheat contract settlements embedded in USDA AMS report 3223 PDFs.
- `sql/kcbt_futures_schema.sql` — separate run and observation tables; does not alter existing wheat/corn tables.
- `scripts/import_kcbt_futures.py` — reuses the project's existing USDA archive crawler and parses PDFs in memory.
- `scripts/run_kcbt_ml.py` — paired 60/20/20 comparison of existing features versus existing features plus KCBT.
- `tests/test_kcbt_parser.py` — parser tests.
- `docs/kcbt_feature_extension_ru.md` — Russian methodology and execution notes.

## Safety / data handling
- Does not overwrite the existing database or main experiment outputs.
- Stores all contract months and provenance fields.
- Converts cents/bushel to USD/bushel by dividing by 100.
- Keeps PDFs in memory; no local PDF archive is created.
- Missing or malformed KCBT sections fail explicitly and are logged; no values are invented.
- Both feature scenarios use the same complete-case rows and same chronological split.

## Before running
Extract into the project root, preserving folder structure. Do not replace `data/wheatprice.sqlite`. The collector creates its own schema objects in that existing DB.
