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
 Streamlit dashboard + evaluation
```

Per the supervisor-approved amendment, there is no fixed 06:00 exclusion for captured inputs. Preserve `retrieved_at` provenance and ensure every forecast is archived before its target outcome becomes available.
