"""Collect KCBT Wheat settlements from the official USDA AMS report 3223 archive.

PDFs are processed in memory and are not retained. All contract months are
stored; contract_rank=1 is the nearest contract listed in the USDA report.
"""
from __future__ import annotations

import argparse
import hashlib
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pymupdf
import requests

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "wheatprice.sqlite"
PARSER_VERSION = "kcbt-report-3223-parser-1.0"
TZ = ZoneInfo("Asia/Tashkent")

# Reuse the archive crawler already used by this project; it handles archive
# pagination, report IDs, dates, and PDF URLs in the same way as the wheat/corn importer.
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from import_historical_reports import archive_rows  # noqa: E402
from src.ingestion.kcbt_futures_parser import parse_kcbt_contracts  # noqa: E402


def now() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Import all KCBT Wheat contract settlements from USDA AMS report 3223 PDFs."
    )
    parser.add_argument("--start-date", type=date.fromisoformat, default=date(2025, 11, 10))
    parser.add_argument("--end-date", type=date.fromisoformat, default=date(2026, 11, 25))
    parser.add_argument("--limit", type=int, default=0, help="Optional maximum PDFs for a test run; 0 = all")
    parser.add_argument("--list-only", action="store_true", help="List matching archive PDFs without importing")
    return parser.parse_args()


def extract_report_text(pdf_bytes: bytes) -> str:
    if not pdf_bytes.startswith(b"%PDF"):
        raise ValueError("Archive URL did not return a PDF")
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
        return "\n".join(page.get_text() for page in pdf)


def main() -> None:
    args = parse_args()
    if args.end_date < args.start_date:
        raise ValueError("--end-date must be on or after --start-date")
    if not DB.exists():
        raise FileNotFoundError(f"Database not found: {DB}")

    with sqlite3.connect(DB) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript((ROOT / "sql" / "kcbt_futures_schema.sql").read_text(encoding="utf-8"))
        if args.list_only:
            session = requests.Session()
            session.headers.update({"User-Agent": "WheatPriceIntelligence/1.0", "Accept": "text/html,application/pdf,*/*"})
            rows = archive_rows(session, "3223", args.start_date, args.end_date)
            if args.limit:
                rows = rows[:args.limit]
            for row in rows:
                print(row["report_date"], row["status"], row["url"])
            print(f"Matching report 3223 PDFs: {len(rows)}")
            return

        cur = conn.execute(
            """INSERT INTO kcbt_futures_import_runs
               (started_at,status,date_from,date_to,source_name)
               VALUES (?,'running',?,?,?)""",
            (now(), args.start_date.isoformat(), args.end_date.isoformat(),
             "USDA AMS public PDF archive, report 3223"),
        )
        run_id = cur.lastrowid
        conn.commit()

        session = requests.Session()
        session.headers.update({"User-Agent": "WheatPriceIntelligence/1.0", "Accept": "text/html,application/pdf,*/*"})
        seen = imported = skipped = failed = contracts_imported = 0
        errors: list[str] = []
        try:
            rows = archive_rows(session, "3223", args.start_date, args.end_date)
            if args.limit:
                rows = rows[:args.limit]
            print(f"Report 3223 PDFs found: {len(rows)}")

            for row in rows:
                seen += 1
                report_date = row["report_date"].isoformat()
                try:
                    response = session.get(row["url"], timeout=(20, 90))
                    response.raise_for_status()
                    content = response.content
                    digest = hashlib.sha256(content).hexdigest()
                    existing = conn.execute(
                        "SELECT COUNT(*) FROM kcbt_futures_observations WHERE observation_date=? AND source_pdf_sha256=?",
                        (report_date, digest),
                    ).fetchone()[0]
                    if existing:
                        skipped += 1
                        print(f"SKIP {report_date}: this PDF version is already imported")
                        continue

                    text = extract_report_text(content)
                    contracts = parse_kcbt_contracts(text)
                    # Verify the date printed inside the PDF against the archive row.
                    from usda_parser import extract_report_date
                    pdf_date = extract_report_date(text)
                    if pdf_date != report_date:
                        raise ValueError(f"PDF/archive date mismatch: {pdf_date} != {report_date}")

                    for contract in contracts:
                        conn.execute(
                            """INSERT INTO kcbt_futures_observations
                               (import_run_id,report_id,observation_date,contract_month,contract_label,
                                contract_rank,settle_cents_per_bushel,settle_usd_per_bushel,unit,
                                published_at,report_status,retrieved_at,source_pdf_url,
                                source_pdf_sha256,parser_version)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                               ON CONFLICT(observation_date,contract_month,source_pdf_sha256) DO NOTHING""",
                            (run_id, "3223", report_date, contract.contract_month,
                             contract.contract_label, contract.contract_rank,
                             contract.settle_cents_per_bushel, contract.settle_usd_per_bushel,
                             "USD/bushel", row.get("published_at"), row.get("status"), now(),
                             row["url"], digest, PARSER_VERSION),
                        )
                    conn.commit()
                    imported += 1
                    contracts_imported += len(contracts)
                    nearby = contracts[0]
                    print(
                        f"IMPORTED {report_date}: nearby {nearby.contract_label} "
                        f"${nearby.settle_usd_per_bushel:.4f}/bu; {len(contracts)} contracts"
                    )
                    del content, response
                except Exception as exc:
                    conn.rollback()
                    failed += 1
                    message = f"3223 {report_date}: {type(exc).__name__}: {exc}"
                    errors.append(message)
                    print("FAILED:", message)

            status = "failed" if failed and not imported else "partial" if failed else "success"
            conn.execute(
                """UPDATE kcbt_futures_import_runs
                   SET finished_at=?,status=?,reports_seen=?,reports_imported=?,reports_skipped=?,
                       reports_failed=?,contracts_imported=?,notes=? WHERE import_run_id=?""",
                (now(), status, seen, imported, skipped, failed, contracts_imported,
                 "\n".join(errors)[:8000], run_id),
            )
            conn.commit()
            print("\nKCBT IMPORT SUMMARY")
            print({
                "date_window": f"{args.start_date}..{args.end_date}",
                "reports_seen": seen,
                "reports_imported": imported,
                "reports_skipped": skipped,
                "reports_failed": failed,
                "contracts_imported": contracts_imported,
                "run_id": run_id,
                "status": status,
            })
            if errors:
                print("Errors (also stored in kcbt_futures_import_runs.notes):")
                for error in errors[:30]:
                    print(" -", error)
        except Exception as exc:
            conn.execute(
                "UPDATE kcbt_futures_import_runs SET finished_at=?,status='failed',notes=? WHERE import_run_id=?",
                (now(), str(exc)[:8000], run_id),
            )
            conn.commit()
            raise


if __name__ == "__main__":
    main()
