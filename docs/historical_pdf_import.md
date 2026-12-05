# Historical PDF import patch (merge into existing project)

This patch is intended to be merged into the existing `wheatprice_intelligence` folder. It is not a replacement project and contains no `.git` directory.

The importer searches the public USDA My Market News archive by report Slug ID (3223 and 3192), downloads one PDF at a time into memory, extracts the approved value with the project's existing `usda_parser.py` functions, validates the PDF date against the archive date, and writes price/provenance to separate historical tables. It does not write PDFs to disk.

## Merge
Copy `scripts`, `sql`, and `docs` into the existing project, merging folders. Do not replace `.git`, the database, or existing source files.

Add this dependency to `requirements.txt`:

```text
beautifulsoup4>=4.12
```

Install:

```powershell
python -m pip install "beautifulsoup4>=4.12"
```

The standalone `fitz` line in `requirements.txt` can be removed; `PyMuPDF` is the dependency used by the project.

## Apply migration

From the project root:

```powershell
python -c "import sqlite3,pathlib; c=sqlite3.connect('data/wheatprice.sqlite'); c.executescript(pathlib.Path('sql/historical_schema.sql').read_text(encoding='utf-8')); c.close()"
```

## Pilot: list archive URLs only

```powershell
python scripts/import_historical_reports.py --start-date 2026-10-01 --end-date 2026-10-31 --list-only
```

Confirm the returned rows are only report IDs 3223 and 3192 and dates in October 2026. This step does not download PDFs or modify price tables (it creates the schema and a run record).

## Pilot: download, parse, delete from memory

```powershell
python scripts/import_historical_reports.py --start-date 2026-10-01 --end-date 2026-10-31
```

PDF bytes are processed in memory. No historical PDF files are retained. The SQLite tables retain report date, price, PDF URL, PDF SHA-256, publication metadata, retrieval time, and parser version.

## Full window

Without date arguments, the script finds the earliest date in the existing `market_prices` table and uses the preceding 365-day period, ending the day before that date. Thus it does not intentionally overlap the existing daily collection. Review the dates shown by `--list-only` before running the full import.

The first pilot is mandatory: the archive's public search form may change. If the script does not return the expected Slug ID-filtered rows, do not run the full import; share the output so the filter can be adjusted.

USDA archive documentation: https://mymarketnews.ams.usda.gov/faqs/what-my-market-news-account-and-what-are-benefits/how-do-i-search-previous-reports
Public archive: https://mymarketnews.ams.usda.gov/filerepo/reports
