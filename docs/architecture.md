# Architecture

```text
USDA public PDFs (3223, 3192)
          |
          v
       collectors
          |
          v
 raw document archive + provenance
          |
          v
 exact-series extraction + validation
          |
          v
        SQLite
          |
          v
 availability-aware feature engineering
          |
          v
 Persistence / Ridge / Random Forest
          |
          v
 archived forecasts -> later actual outcomes
          |
          v
 Read-only Streamlit evaluation dashboard
```

Per the supervisor-approved amendment, there is no fixed 06:00 exclusion for captured inputs. Preserve `retrieved_at` provenance and ensure every forecast is archived before its target outcome becomes available.


The implemented Streamlit dashboard is read-only and presents retrospective model metrics, paired test errors, KCBT feature comparison, supplementary diagnostics and database provenance. The SQLite schema contains forecast/model-run tables, but they currently contain no archived forecast records. Live forecast creation and forecast archiving are not implemented in the current prototype.
