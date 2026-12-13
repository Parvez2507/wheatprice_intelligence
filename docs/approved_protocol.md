# Approved protocol and subsequent amendments

The project scope received written approval from Module Leader Sanjar Bekov. The exact approval date/reference must be copied from the student's original approval record for the final report cover page.

## Exact series

### Wheat target
USDA AMS Report 3223: US No. 1 Hard Red Winter Wheat; Mills and Processors; Bid; Ordinary protein; FOB-R; Current delivery; Average; USD/bushel. Series code: `WHEAT_HRW_ORDINARY_FOB_R_CURRENT`.

### Corn candidate feature
USDA AMS Report 3192: US No. 2 Yellow Corn (Bulk); Country Elevators - Conventional; North Central; Bid; DLVD-T; Current delivery; Average; USD/bushel. Series code: `CORN_YELLOW_NORTH_CENTRAL_DLVD_T_CURRENT`.

Missing or changed specifications are flagged. No alternative row is silently substituted.

## Collection and data availability

- Primary observations are collected by the student-built system after approval. Pre-approval feasibility records are not represented as assessed primary collection.
- The original fixed 06:00 Asia/Tashkent exclusion was removed following supervisor clarification. Valid observations are not excluded solely because `retrieved_at` is later than 06:00; the original retrieval timestamp is retained.
- Missed collection runs occurred when parsing or retrieval failed. They are not reconstructed as primary observations.
- **Historical-data amendment:** following an oral clarification with the Module Leader reported on 10 December 2026, exact-series historical USDA observations were allowed to supplement dates missing from the primary collection. The merge key is exact report/series/date. A primary observation wins an exact-key overlap; historical data fill only absent exact keys. No statistical imputation is used. Historical and primary source records remain in separate SQLite tables.
- Historical PDFs were downloaded for parsing and then deleted after extraction. Their URL, SHA-256, retrieval timestamp, extracted publication-time string, report status and parser version remain in the historical table; the PDF bytes are not retained in that table. The publication-time string is preserved as printed in the report, but its timezone and operational availability are not independently validated. The hash is a provenance record, but the deleted file cannot be re-verified from the final database alone.
- Use only information captured before a target outcome for a genuine prospective forecast. The retrospective historical archive's import timestamp does not establish original publication-time availability.
- Missed forecasts are never reconstructed. The current database contains a forecast schema but no archived forecast records; the current dashboard is retrospective/read-only.
- Final primary evaluation cutoff: 12 December 2026, 06:00 Asia/Tashkent.

## Supervised target and data gaps

The target is the next available report observation. It is not necessarily the next calendar day. The dataset builder excludes candidate rows when the origin-to-target gap or previous-wheat-feature gap exceeds four calendar days, or when a required exact-date value is absent. It does not forward-fill, backward-fill, interpolate or create synthetic targets.

## Models and validation amendments

- Models: Persistence, Ridge Regression and Random Forest.
- Initial development split: first 10 eligible origins for training, next 3 for validation and remaining observations for test. This strategy is preserved as a development comparison.
- **Later amendment:** following oral approval reported on 10 December 2026, the final main experiment uses a chronological 60/20/20 split. For 228 complete observations this yields 136 train, 46 validation and 46 test rows.
- No shuffling is used. Ridge/RF configurations are selected on validation only, then refitted on train+validation and evaluated on the held-out test set. Test results are not used to select the primary configuration.
- Report every test forecast, MAE, RMSE and paired error differences on identical origins. Four forecasts were the original planning threshold; actual usable sample and final split sizes are reported.

## Association analysis

- Use percentage price changes over identical consecutive observed report-date intervals.
- Regression: wheat percentage change on corn percentage change, with intercept; null slope = 0; two-sided alternative; 5% level.
- Use HAC/Newey-West standard errors with two lags on a continuous consecutive segment. Do not join disconnected segments as if they were continuous.
- Report Pearson correlation separately, plus the HAC slope, confidence interval, sample size and exploratory limitations.
- Association is not causation. The full-period association analysis is run after model settings are frozen.

## Robustness checks

1. Lookback of one vs two previous trading observations.
2. Wheat-only vs wheat-plus-corn feature set.
3. Ridge alpha=1 vs alpha=10.
4. Supplementary descriptive checks: paired absolute errors on identical test dates, errors by test subperiod and target-price band, and sensitivity to calendar-gap length.

## Required evidence

- SQLite snapshot and provenance.
- Five useful SQL queries.
- Five visualisations.
- At least eight meaningful automated tests.
- Four runnable GitHub checkpoint commits.
- AI usage record.
- LO1, LO2 and LO5 mapping.
- Final repository URL and full 40-character final commit hash in report.
