"""Read-only diagnostic for primary WheatPrice supervised rows.

Run from project root:
    .\\.venv\\Scripts\\python.exe scripts\\diagnose_primary_rows.py

This script does not modify the SQLite database or create forecasts.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

# Add project root to Python import path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from src.modeling.dataset import (
    DB_PATH,
    WHEAT_CODE,
    CORN_CODE,
    MAX_CALENDAR_GAP_DAYS,
    load_price_panel,
)


def fmt(value):
    return f"{value:.4f}" if value is not None else "—"


def main() -> None:
    calendar, wheat, corn = load_price_panel("primary", DB_PATH)

    print("PRIMARY DATA DIAGNOSTIC — READ ONLY")
    print(f"Database: {DB_PATH}")
    print(f"Calendar dates: {len(calendar)} | Wheat prices: {len(wheat)} | Corn prices: {len(corn)}")
    print("No records are changed and no forecasts are created.\n")

    headers = [
        "PREVIOUS", "ORIGIN", "TARGET", "WHEAT(-1)",
        "WHEAT(0)", "CORN(0)", "WHEAT TARGET", "GAP", "RESULT / REASON"
    ]
    print(" | ".join(headers))
    print("-" * 155)

    complete = 0
    dropped = 0
    for i in range(1, len(calendar) - 1):
        previous_date = calendar[i - 1]
        origin_date = calendar[i]
        target_date = calendar[i + 1]
        gap = (pd.Timestamp(target_date) - pd.Timestamp(origin_date)).days

        flags = {
            "previous wheat missing": previous_date in wheat,
            "origin wheat missing": origin_date in wheat,
            "origin corn missing": origin_date in corn,
            "target wheat missing": target_date in wheat,
            "gap > 4 days": gap <= MAX_CALENDAR_GAP_DAYS,
        }
        reasons = [name for name, passed in flags.items() if not passed]
        if reasons:
            dropped += 1
            result = "DROP: " + ", ".join(reasons)
        else:
            complete += 1
            result = "KEEP"

        cells = [
            previous_date,
            origin_date,
            target_date,
            fmt(wheat.get(previous_date)),
            fmt(wheat.get(origin_date)),
            fmt(corn.get(origin_date)),
            fmt(wheat.get(target_date)),
            str(gap),
            result,
        ]
        print(" | ".join(cells))

    print("\nSUMMARY")
    print(f"Candidate origins: {max(len(calendar) - 2, 0)}")
    print(f"Complete rows:     {complete}")
    print(f"Dropped rows:      {dropped}")

    print("\nRAW REPORT CHECK (what was actually captured for each date)")
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            """SELECT ro.report_date, ds.report_id, ds.series_code,
                      ro.parse_status, ro.revision_label, ro.retrieved_at,
                      CASE WHEN mp.price IS NULL THEN 'NO PRICE ROW'
                           ELSE printf('%.4f', mp.price) END AS parsed_price
               FROM raw_observations ro
               JOIN data_sources ds ON ds.source_id = ro.source_id
               LEFT JOIN market_prices mp ON mp.raw_id = ro.raw_id
               WHERE ds.series_code IN (?, ?)
               ORDER BY ro.report_date, ds.report_id, ro.retrieved_at""",
            (WHEAT_CODE, CORN_CODE),
        ).fetchall()

    if not rows:
        print("No raw report records found for the two approved series.")
    else:
        for report_date, report_id, code, status, revision, retrieved, price in rows:
            series = "WHEAT" if code == WHEAT_CODE else "CORN"
            print(
                f"{report_date} | {series} report {report_id} | "
                f"parse={status} | revision={revision} | price={price} | retrieved={retrieved}"
            )

    print("\nCOLLECTION RUN HISTORY")
    with sqlite3.connect(DB_PATH) as conn:
        runs = conn.execute(
            "SELECT run_id, started_at, status, notes FROM collection_runs ORDER BY run_id"
        ).fetchall()
    for run_id, started_at, status, notes in runs:
        print(f"run {run_id} | {started_at} | {status} | {notes or ''}")


if __name__ == "__main__":
    main()
