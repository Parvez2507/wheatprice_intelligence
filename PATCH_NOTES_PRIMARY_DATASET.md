# Primary dataset patch

Apply these files to the project, preserving the folder structure:

- `src/modeling/dataset.py`
- `tests/test_modeling_pipeline.py`
- `config/project.yml`
- `docs/approved_protocol.md`
- `docs/architecture.md`
- `README.md`

What changed:
1. `wheat_lag_1` now uses the most recent actually observed wheat price before the origin date, rather than requiring wheat on the immediately previous captured calendar date.
2. The lag source date and its calendar distance are stored as audit columns.
3. No values are imputed. Missing origin wheat, origin corn, or target wheat still excludes a row.
4. The maximum origin-to-target and previous-wheat-to-origin calendar gaps remain four days. Long gaps are not silently bridged.
5. The fixed 06:00 input-retrieval exclusion is removed from the project configuration/documentation, based on the student's report of supervisor approval. `retrieved_at` provenance is retained in SQLite. Forecasts must still be archived before their target outcome becomes available.
6. No SQLite data or forecast records are changed or created.

Validation performed against the database included in the uploaded project archive:
- 9 eligible primary supervised rows (up from 8).
- 9 automated modeling tests passed.
- The main fixed split remains NOT READY: 10 train + 3 validation + at least 1 test requires at least 14 eligible origins.
