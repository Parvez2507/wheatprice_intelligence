# Representative AI Prompt and Output Log

**Project:** WheatPrice Intelligence (UDE5014CM, Assessment 2)
**Student ID:** 50000177
**AI tool:** ChatGPT
**Time zone:** Asia/Tashkent (UTC+05:00)

## Status of this log (read first)

This appendix is a **representative reconstruction**, not a verbatim export of chat history. It was prepared with the module leader's permission to illustrate how AI assistance was used across the project checkpoints. Prompts and outputs are condensed and paraphrased. Dates and times are aligned with the repository checkpoints in Appendix A; the times of individual AI sessions are approximate. The log is linked to the AI Use Declaration in Report Section 6.

In every entry, the "Student action and verification" field records what was done with the output. AI output was never accepted as correct without local execution or checking. The AI did not collect or verify the underlying market data.

---

## Checkpoint summary

| Period | Checkpoint (Appendix A) | Main AI-assisted activity |
|---|---|---|
| P1 | Before 19 Nov 2026 | Scoping, series definition, collector design |
| P2 | 19-26 Nov 2026 (daily USDA observation commits) | PDF parsing, failure handling, provenance fields |
| P3 | 27 Nov - 5 Dec 2026 (to "Checkpoint before ML implementation") | SQLite schema, historical import, KCBT import, supervised dataset, attrition audit |
| P4 | 6-10 Dec 2026 ("first model", "second model") | Chronological split, baseline, Ridge, Random Forest, metrics |
| P5 | 11-13 Dec 2026 ("Visualization, streamlit commit") | Diagnostics, tests, figures, Streamlit app, report review |

---

## P1: Scoping and design (before 19 Nov 2026)

### Entry 1: Defining the forecasting problem
**Date/time:** 16 Nov 2026, approx. 21:10

**Prompt (condensed):**
> I am building a small data science project on US wheat prices for a flour mill purchasing analyst. I want a next-day forecast using USDA AMS Market News. What should I define before collecting data so that the series is valid?

**Output (summary):**
- A price series is only meaningful if commodity, grade, protein level, location, delivery basis (e.g. FOB-R), price type and unit are fixed.
- Suggested documenting a series identifier and not substituting a different grade or basis for missing values.
- Warned that "next day" in market reports usually means the next available report, not the next calendar day.
- Suggested including a simple baseline (the last observed price) because short-term commodity prices are hard to beat.

**Student action and verification:** I checked the USDA AMS report pages myself and chose Report 3223 (HRW, ordinary protein, FOB-R) as the target and Report 3192 as an optional corn feature. I defined the identifiers `WHEAT_HRW_ORDINARY_FOB_R_CURRENT` and `CORN_YELLOW_NORTH_CENTRAL_DLVD_T_CURRENT`. The scope (no futures, no delivered cost) was my decision.

### Entry 2: Collection architecture
**Date/time:** 17 Nov 2026, approx. 20:35

**Prompt (condensed):**
> Suggest a simple Python structure for a daily collector that downloads a PDF report, parses selected rows and stores the result with provenance. I want it to run around 06:00 Tashkent time.

**Output (summary):**
- Proposed separate modules for download, parsing, validation and storage.
- Suggested storing source URL, retrieval timestamp, SHA-256 hash and parser version with each observation.
- Recommended failing loudly (log and flag) rather than inserting guessed values.
- Mentioned scheduling options (Windows Task Scheduler or cron).

**Student action and verification:** I implemented the modules myself and ran the downloader on one report. I confirmed the hash and timestamp were saved correctly. I kept the "no guessed values" rule.

---

## P2: Primary collection and parsing (19-26 Nov 2026)

### Entry 3: PDF row extraction failure
**Date/time:** 19 Nov 2026, approx. 07:15

**Prompt (condensed):**
> My parser returns nothing for the HRW row in today's report. The table layout looks different from yesterday. Here is the extracted text of the relevant page. How can I make the row matching more robust?

**Output (summary):**
- Suggested matching on several row labels (commodity, grade, protein, basis) instead of a fixed line number.
- Suggested normalising whitespace and handling line breaks inside table cells.
- Recommended raising an explicit parse error when zero or more than one row matches.
- Suggested adding a regression test with a saved sample text.

**Student action and verification:** I rewrote the matching logic, tested it on the previous days' reports and added the failing layout as a test case. Collection for that day was delayed, and I recorded the gap rather than filling it.

### Entry 4: Publication date versus retrieval time
**Date/time:** 24 Nov 2026, approx. 06:20

**Prompt (condensed):**
> Should I store the report date from inside the PDF and the time I downloaded it as separate fields? Is one enough?

**Output (summary):**
- Explained that they are different facts: the publication/report date describes the report, while the retrieval time records when the system obtained the file.
- Noted that neither alone proves the value was available at a historical forecast origin.
- Recommended keeping both fields.

**Student action and verification:** I kept both fields. This reasoning was used in the limitations discussion on historical availability (Report Section 2).

### Entry 5: Deciding how to handle missing days
**Date/time:** 26 Nov 2026, approx. 07:00

**Prompt (condensed):**
> I missed some days because of parser failures. Can I forward-fill the price to keep a continuous series?

**Output (summary):**
- Advised against forward-filling or interpolating target values because it creates synthetic data and can hide the true gaps.
- Suggested backfilling from historical reports and keeping the historical table separate, with primary data taking priority on the same series and date.
- Suggested counting excluded rows by reason.

**Student action and verification:** I accepted the advice not to create synthetic values. I designed the priority rule (primary over historical for the same exact key) and the exclusion counts myself.

---

## P3: Database, historical import and dataset (27 Nov - 5 Dec 2026)

### Entry 6: SQLite schema
**Date/time:** 28 Nov 2026, approx. 19:40

**Prompt (condensed):**
> Review my SQLite schema idea: tables for source definitions, collection runs, raw observations, market prices, historical import runs, historical prices and KCBT data. What constraints should I add to prevent duplicates?

**Output (summary):**
- Suggested a unique constraint on series identifier plus observation date.
- Suggested foreign keys from observations to the collection/import run.
- Suggested CHECK constraints for non-negative prices and valid units.
- Explained why SQLite is suitable for a local single-user prototype and mentioned PostgreSQL for concurrent use.

**Student action and verification:** I applied the constraints and tested them by inserting duplicate rows deliberately, confirming that they were rejected. I wrote the SQL scripts used for initialisation.

### Entry 7: KCBT import date mismatches
**Date/time:** 1 Dec 2026, approx. 20:20

**Prompt (condensed):**
> Three KCBT PDFs fail because the date in the archive listing does not match the date printed inside the PDF. Should I just use the listing date?

**Output (summary):**
- Recommended not silently reassigning dates; treat the mismatch as a data-quality failure and log it.
- Suggested reporting the counts (imported, skipped as already imported, failed).
- Noted that import counts are separate from feature availability in the modelling dataset.

**Student action and verification:** I left the three files as failures and reported the import outcome (255 found, 247 imported, 5 skipped, 3 failed) in the report. I checked the counts against the import log.

### Entry 8: Leakage-aware supervised dataset
**Date/time:** 3 Dec 2026, approx. 21:05

**Prompt (condensed):**
> I need to build origin/target pairs where the target is the next available wheat observation. How do I avoid leakage and handle large gaps between dates?

**Output (summary):**
- Suggested sorting by date, building lags only from observations on or before the origin date, and putting the target strictly after the origin.
- Suggested a maximum target gap and a maximum lag gap, with rows rejected and counted by reason.
- Suggested an attrition audit table.

**Student action and verification:** I implemented the pipeline and the audit. The final audit started with 262 candidate origins and retained 228, with reasons counted (target gap, missing origin wheat/corn, missing target, lag gap). I checked these numbers by hand against the SQL output.

### Entry 9: Pre-modelling checkpoint review
**Date/time:** 5 Dec 2026, approx. 17:30

**Prompt (condensed):**
> Before I start modelling, what should I check so I can commit a stable checkpoint?

**Output (summary):**
- Suggested checking that the schema initialises from scratch, tests pass, the dataset can be regenerated and no credentials or local paths are committed.

**Student action and verification:** I ran the checks and committed "Checkpoint before ML implementation" at 17:54.

---

## P4: Modelling (6-10 Dec 2026)

### Entry 10: Chronological split and baseline
**Date/time:** 10 Dec 2026, approx. 19:50

**Prompt (condensed):**
> Help me design a chronological 60/20/20 split for 228 rows and a persistence baseline. I want to compare it with Ridge Regression and Random Forest using MAE and RMSE. Models should be selected on validation, not test.

**Output (summary):**
- Described the chronological split (no shuffling), giving 136/46/46 rows.
- Described Persistence as "forecast = latest observed wheat price".
- Suggested a small validation grid (lookbacks, feature sets, alpha) and fixing the choice before touching the test set.
- Explained MAE (average absolute error) and RMSE (penalises larger errors), and that neither is an accuracy percentage.

**Student action and verification:** I wrote and ran the code. I committed "first model" at 20:48.

### Entry 11: Interpreting the first results
**Date/time:** 10 Dec 2026, approx. 20:55

**Prompt (condensed):**
> Persistence has a lower test MAE than Ridge and Random Forest. Is something wrong with my code?

**Output (summary):**
- Explained that this is plausible for short-horizon commodity series and that a complex model should beat the baseline before being preferred.
- Suggested checking for leakage and for a bug in the alignment, and reporting the result honestly if the checks pass.
- Advised against changing the model after seeing test results.

**Student action and verification:** I re-checked alignment and the split dates, confirmed there was no leakage, and kept the result. The Ridge configuration (two wheat lags, alpha = 1) stayed as selected on validation. I committed "second model" at 20:53.

---

## P5: Diagnostics, application and report (11-13 Dec 2026)

### Entry 12: Diagnostic analyses
**Date/time:** 11 Dec 2026, approx. 20:10

**Prompt (condensed):**
> What supplementary analyses would help interpret the Persistence versus Ridge result on 46 test dates? I want to avoid overclaiming.

**Output (summary):**
- Suggested paired absolute-error differences with a bootstrap interval, first-half versus second-half error, error by price band and error by calendar gap.
- Suggested a HAC/Newey-West regression for the wheat-corn relationship because the data are time-ordered.
- Warned that small groups are descriptive only and that correlation is not causation.

**Student action and verification:** I ran the scripts and checked the outputs. I rejected any wording that implied a statistically clear difference when the Ridge interval included zero. I also ran the KCBT experiment, and since the test error worsened, I did not describe KCBT as an improvement.

### Entry 13: Automated tests
**Date/time:** 12 Dec 2026, approx. 19:30

**Prompt (condensed):**
> Suggest pytest tests for my parser, the duplicate/priority rule and the dataset builder (no future leakage).

**Output (summary):**
- Suggested tests for the parser on saved text samples, for rejection of duplicate keys, for primary-over-historical priority and for the target date always being later than the origin date.

**Student action and verification:** I implemented the tests and ran `.\.venv\Scripts\python.exe -m pytest -q`: 24 passed in 1.75 seconds.

### Entry 14: Streamlit dashboard
**Date/time:** 13 Dec 2026, approx. 15:40

**Prompt (condensed):**
> Help me build a read-only Streamlit page that shows the model comparison, the chronological split and the diagnostics from the processed-data folder.

**Output (summary):**
- Suggested a structure with a sidebar, tables and figures loaded from the processed files, and caching.
- Reminded me that the app displays stored results and is not a live forecast service.

**Student action and verification:** I ran `streamlit run app.py` and confirmed it started at `http://localhost:8501`. The startup log showed a deprecation warning for `use_container_width`, which I noted as a known issue. The final commit, "Visualization, streamlit commit", was made at 17:40.

### Entry 15: Report review
**Date/time:** 13-14 Dec 2026

**Prompt (condensed):**
> Review my report for claims not supported by the evidence, and list what is still missing before submission.

**Output (summary):**
- Flagged that the forecasts and model_runs tables are empty, so the report must not claim live forecast archiving.
- Flagged that a clean-clone reproduction had not been confirmed.
- Flagged that the final commit hash and approval reference were still placeholders.

**Student action and verification:** I kept these limitations in the report and will complete the placeholders and the clean-clone test before submission. I will review and edit the final wording myself so that it reflects my own understanding.

---

## Summary of student responsibility

- Project scope, series choice and objectives were chosen by the student.
- All code was run locally, and outputs were checked against the database and logs.
- Suggestions that were not supported by the experiments were rejected (e.g. forward-filling missing values, describing KCBT as an improvement).
- The AI did not collect or verify the underlying market data.
