# from __future__ import annotations
#
# import argparse
# import hashlib
# import re
# import sqlite3
# import sys
# from datetime import date, datetime, timedelta
# from pathlib import Path
# from urllib.parse import urljoin
# from zoneinfo import ZoneInfo
#
# import pymupdf
# import requests
# from bs4 import BeautifulSoup
#
# ROOT = Path(__file__).resolve().parents[1]
# DB = ROOT / "data" / "wheatprice.sqlite"
# ARCHIVE = "https://mymarketnews.ams.usda.gov/filerepo/reports"
# TZ = ZoneInfo("Asia/Tashkent")
# PARSER_VERSION = "historical-pdf-parser-1.0"
#
# sys.path.insert(0, str(ROOT / "src" / "ingestion"))
# from usda_parser import extract_report_date, extract_wheat, extract_corn
#
# SERIES = {
#     "3223": ("WHEAT_HRW_ORDINARY_FOB_R_CURRENT", "USD/bushel", extract_wheat),
#     "3192": ("CORN_YELLOW_NORTH_CENTRAL_DLVD_T_CURRENT", "USD/bushel", extract_corn),
# }
#
#
# def now():
#     return datetime.now(TZ).isoformat(timespec="seconds")
#
#
# def args_parser():
#     p = argparse.ArgumentParser(description="Import historical USDA PDF reports without retaining PDF files.")
#     p.add_argument("--start-date", type=date.fromisoformat)
#     p.add_argument("--end-date", type=date.fromisoformat)
#     p.add_argument("--reports", nargs="+", choices=SERIES, default=["3223", "3192"])
#     p.add_argument("--limit", type=int, default=0, help="Max PDFs per report; 0 = all matching PDFs")
#     p.add_argument("--list-only", action="store_true", help="List matching PDF URLs without downloading")
#     return p.parse_args()
#
#
# def default_window(conn):
#     row = conn.execute("SELECT MIN(observation_date) FROM market_prices").fetchone()
#     if not row or not row[0]:
#         raise RuntimeError("market_prices is empty; provide --start-date and --end-date")
#     end = date.fromisoformat(row[0]) - timedelta(days=1)
#     return end - timedelta(days=364), end
#
#
# def archive_page(session, report_id):
#     r = session.get(ARCHIVE, timeout=(20, 60))
#     r.raise_for_status()
#     soup = BeautifulSoup(r.text, "html.parser")
#     form = None
#     slug = None
#     for f in soup.find_all("form"):
#         for field in f.find_all(["input", "select"]):
#             ident = " ".join([field.get("name", ""), field.get("id", ""), field.get("placeholder", "")]).lower()
#             if "slug" in ident and "id" in ident:
#                 form, slug = f, field
#                 break
#         if form:
#             break
#     if not form or not slug or not slug.get("name"):
#         # Fallback for the archive's exposed Slug ID filter.
#         r = session.get(ARCHIVE, params={"slug_id": report_id}, timeout=(20, 60))
#         r.raise_for_status()
#         return r
#
#     data = {}
#     for field in form.find_all("input"):
#         name = field.get("name")
#         typ = (field.get("type") or "text").lower()
#         if name and typ not in {"submit", "button", "reset", "file", "image"}:
#             data[name] = field.get("value", "")
#     for field in form.find_all("select"):
#         name = field.get("name")
#         option = field.find("option", selected=True) or field.find("option")
#         if name and option:
#             data[name] = option.get("value", "")
#     data[slug["name"]] = report_id
#     action = urljoin(ARCHIVE, form.get("action") or ARCHIVE)
#     if (form.get("method") or "get").lower() == "post":
#         r = session.post(action, data=data, timeout=(20, 60))
#     else:
#         r = session.get(action, params=data, timeout=(20, 60))
#     r.raise_for_status()
#     return r
#
#
# def rows_from_page(html, report_id):
#     soup = BeautifulSoup(html, "html.parser")
#     rows = []
#     for tr in soup.find_all("tr"):
#         cells = tr.find_all(["td", "th"], recursive=False)
#         if len(cells) < 6:
#             continue
#         slug = re.sub(r"\D", "", cells[0].get_text(" ", strip=True))
#         if slug != report_id:
#             continue
#         try:
#             report_date = date.fromisoformat(cells[4].get_text(" ", strip=True)[:10])
#         except ValueError:
#             continue
#         pdf_url = next((urljoin(ARCHIVE, a["href"]) for a in tr.find_all("a", href=True)
#                         if ".pdf" in a["href"].lower()), None)
#         if pdf_url:
#             rows.append({
#                 "report_id": report_id,
#                 "report_date": report_date,
#                 "published_at": cells[3].get_text(" ", strip=True),
#                 "status": cells[5].get_text(" ", strip=True),
#                 "url": pdf_url,
#             })
#     return rows, soup
#
#
# def next_page(soup, current_url):
#     for a in soup.find_all("a", href=True):
#         label = (a.get_text(" ", strip=True) + " " + str(a.get("aria-label", ""))).lower()
#         if "next" in label:
#             nxt = urljoin(current_url, a["href"])
#             if nxt != current_url:
#                 return nxt
#     return None
#
#
# def archive_rows(session, report_id, start, end):
#     page = archive_page(session, report_id)
#     visited, found = set(), {}
#     while page.url not in visited:
#         visited.add(page.url)
#         rows, soup = rows_from_page(page.text, report_id)
#         for row in rows:
#             if start <= row["report_date"] <= end:
#                 found[row["url"]] = row
#         nxt = next_page(soup, page.url)
#         if not nxt:
#             break
#         page = session.get(nxt, timeout=(20, 60))
#         page.raise_for_status()
#     return sorted(found.values(), key=lambda x: (x["report_date"], x["published_at"]))
#
#
# def extract_pdf(content, report_id):
#     with pymupdf.open(stream=content, filetype="pdf") as pdf:
#         text = "\n".join(page.get_text() for page in pdf)
#     pdf_date = extract_report_date(text)
#     price = SERIES[report_id][2](text)
#     return pdf_date, price
#
#
# def main():
#     args = args_parser()
#     if not DB.exists():
#         raise FileNotFoundError(f"Database not found: {DB}")
#
#     with sqlite3.connect(DB) as conn:
#         conn.execute("PRAGMA foreign_keys = ON")
#         conn.executescript((ROOT / "sql" / "historical_schema.sql").read_text(encoding="utf-8"))
#         if args.start_date and args.end_date:
#             start, end = args.start_date, args.end_date
#         elif args.start_date or args.end_date:
#             raise ValueError("Provide both --start-date and --end-date")
#         else:
#             start, end = default_window(conn)
#         if end < start:
#             raise ValueError("end-date must be >= start-date")
#
#         cur = conn.execute("""INSERT INTO historical_import_runs
#             (started_at,status,date_from,date_to,source_name)
#             VALUES (?,'running',?,?,?)""",
#             (now(), start.isoformat(), end.isoformat(), "USDA My Market News public PDF archive"))
#         run_id = cur.lastrowid
#         conn.commit()
#
#         session = requests.Session()
#         session.headers.update({"User-Agent": "WheatPriceIntelligence/1.0", "Accept": "text/html,application/pdf,*/*"})
#         seen = imported = skipped = failed = 0
#         errors = []
#         try:
#             for report_id in args.reports:
#                 print(f"\nSearching Slug ID {report_id}...")
#                 rows = archive_rows(session, report_id, start, end)
#                 if args.limit:
#                     rows = rows[:args.limit]
#                 print(f"Matching PDFs: {len(rows)}")
#                 for row in rows:
#                     seen += 1
#                     report_date = row["report_date"].isoformat()
#                     if args.list_only:
#                         print(report_date, row["status"], row["url"])
#                         continue
#                     series_code, unit, extractor = SERIES[report_id]
#                     exists = conn.execute("SELECT 1 FROM market_prices WHERE series_code=? AND observation_date=? LIMIT 1",
#                                           (series_code, report_date)).fetchone()
#                     if exists:
#                         skipped += 1
#                         print("SKIP already in daily collection:", report_id, report_date)
#                         continue
#                     try:
#                         response = session.get(row["url"], timeout=(20, 90))
#                         response.raise_for_status()
#                         content = response.content
#                         if not content.startswith(b"%PDF"):
#                             raise ValueError("URL did not return a PDF")
#                         digest = hashlib.sha256(content).hexdigest()
#                         parsed_date, price = extract_pdf(content, report_id)
#                         if parsed_date != report_date:
#                             raise ValueError(f"PDF/archive date mismatch: {parsed_date} != {report_date}")
#                         conn.execute("""INSERT INTO historical_prices
#                             (historical_run_id,report_id,series_code,observation_date,price,unit,
#                              published_at,report_status,retrieved_at,source_pdf_url,source_pdf_sha256,parser_version)
#                             VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
#                             ON CONFLICT(report_id,observation_date,source_pdf_sha256) DO NOTHING""",
#                             (run_id, report_id, series_code, report_date, float(price), unit,
#                              row["published_at"], row["status"], now(), row["url"], digest, PARSER_VERSION))
#                         conn.commit()
#                         imported += 1
#                         print(f"IMPORTED {report_id} {report_date}: {price}; sha256={digest[:12]}")
#                         del content, response
#                     except Exception as exc:
#                         conn.rollback()
#                         failed += 1
#                         msg = f"{report_id} {report_date}: {exc}"
#                         errors.append(msg)
#                         print("FAILED:", msg)
#
#             status = "failed" if failed and not imported else "partial" if failed else "success"
#             conn.execute("""UPDATE historical_import_runs SET finished_at=?,status=?,reports_seen=?,
#                 reports_imported=?,reports_skipped=?,reports_failed=?,notes=? WHERE historical_run_id=?""",
#                 (now(), status, seen, imported, skipped, failed, "\n".join(errors)[:8000], run_id))
#             conn.commit()
#             print("\nSUMMARY", {"window": f"{start}..{end}", "seen": seen,
#                   "imported": imported, "skipped": skipped, "failed": failed, "run_id": run_id})
#         except Exception as exc:
#             conn.execute("UPDATE historical_import_runs SET finished_at=?,status='failed',notes=? WHERE historical_run_id=?",
#                          (now(), str(exc)[:8000], run_id))
#             conn.commit()
#             raise
#
#
# if __name__ == "__main__":
#     main()


from __future__ import annotations

import argparse
import hashlib
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import pymupdf
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "wheatprice.sqlite"
ARCHIVE = "https://mymarketnews.ams.usda.gov/filerepo/reports"
TZ = ZoneInfo("Asia/Tashkent")
PARSER_VERSION = "historical-pdf-parser-1.0"

PARSER_DIR = ROOT / "src" / "ingestion"
if not (PARSER_DIR / "usda_parser.py").is_file():
    raise FileNotFoundError(f"Parser module not found: {PARSER_DIR / 'usda_parser.py'}")

sys.path.insert(0, str(PARSER_DIR))
from usda_parser import extract_report_date, extract_wheat, extract_corn

SERIES = {
    "3223": ("WHEAT_HRW_ORDINARY_FOB_R_CURRENT", "USD/bushel", extract_wheat),
    "3192": ("CORN_YELLOW_NORTH_CENTRAL_DLVD_T_CURRENT", "USD/bushel", extract_corn),
}


def now():
    return datetime.now(TZ).isoformat(timespec="seconds")


def args_parser():
    p = argparse.ArgumentParser(description="Import historical USDA PDF reports without retaining PDF files.")
    p.add_argument("--start-date", type=date.fromisoformat)
    p.add_argument("--end-date", type=date.fromisoformat)
    p.add_argument("--reports", nargs="+", choices=SERIES, default=["3223", "3192"])
    p.add_argument("--limit", type=int, default=0, help="Max PDFs per report; 0 = all matching PDFs")
    p.add_argument("--list-only", action="store_true", help="List matching PDF URLs without downloading")
    p.add_argument(
        "--diagnose",
        action="store_true",
        help="Download selected archive PDFs in memory, print extracted text and parser result; do not write to SQLite",
    )
    p.add_argument(
        "--diagnose-dates",
        nargs="+",
        type=date.fromisoformat,
        help="Exact archive dates to diagnose (requires --diagnose)",
    )
    return p.parse_args()


def default_window(conn):
    row = conn.execute("SELECT MIN(observation_date) FROM market_prices").fetchone()
    if not row or not row[0]:
        raise RuntimeError("market_prices is empty; provide --start-date and --end-date")
    end = date.fromisoformat(row[0]) - timedelta(days=1)
    return end - timedelta(days=364), end


def archive_page(session, report_id):
    r = session.get(ARCHIVE, timeout=(20, 60))
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    form = None
    slug = None
    for f in soup.find_all("form"):
        for field in f.find_all(["input", "select"]):
            ident = " ".join([field.get("name", ""), field.get("id", ""), field.get("placeholder", "")]).lower()
            if "slug" in ident and "id" in ident:
                form, slug = f, field
                break
        if form:
            break
    if not form or not slug or not slug.get("name"):
        # Fallback for the archive's exposed Slug ID filter.
        r = session.get(ARCHIVE, params={"slug_id": report_id}, timeout=(20, 60))
        r.raise_for_status()
        return r

    data = {}
    for field in form.find_all("input"):
        name = field.get("name")
        typ = (field.get("type") or "text").lower()
        if name and typ not in {"submit", "button", "reset", "file", "image"}:
            data[name] = field.get("value", "")
    for field in form.find_all("select"):
        name = field.get("name")
        option = field.find("option", selected=True) or field.find("option")
        if name and option:
            data[name] = option.get("value", "")
    data[slug["name"]] = report_id
    action = urljoin(ARCHIVE, form.get("action") or ARCHIVE)
    if (form.get("method") or "get").lower() == "post":
        r = session.post(action, data=data, timeout=(20, 60))
    else:
        r = session.get(action, params=data, timeout=(20, 60))
    r.raise_for_status()
    return r


def rows_from_page(html, report_id):
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for tr in soup.find_all("tr"):
        cells = tr.find_all(["td", "th"], recursive=False)
        if len(cells) < 6:
            continue
        slug = re.sub(r"\D", "", cells[0].get_text(" ", strip=True))
        if slug != report_id:
            continue
        try:
            report_date = date.fromisoformat(cells[4].get_text(" ", strip=True)[:10])
        except ValueError:
            continue
        pdf_url = next((urljoin(ARCHIVE, a["href"]) for a in tr.find_all("a", href=True)
                        if ".pdf" in a["href"].lower()), None)
        if pdf_url:
            rows.append({
                "report_id": report_id,
                "report_date": report_date,
                "published_at": cells[3].get_text(" ", strip=True),
                "status": cells[5].get_text(" ", strip=True),
                "url": pdf_url,
            })
    return rows, soup


def next_page(soup, current_url):
    for a in soup.find_all("a", href=True):
        label = (a.get_text(" ", strip=True) + " " + str(a.get("aria-label", ""))).lower()
        if "next" in label:
            nxt = urljoin(current_url, a["href"])
            if nxt != current_url:
                return nxt
    return None


def archive_rows(session, report_id, start, end):
    page = archive_page(session, report_id)
    visited, found = set(), {}
    while page.url not in visited:
        visited.add(page.url)
        rows, soup = rows_from_page(page.text, report_id)
        for row in rows:
            if start <= row["report_date"] <= end:
                found[row["url"]] = row
        nxt = next_page(soup, page.url)
        if not nxt:
            break
        page = session.get(nxt, timeout=(20, 60))
        page.raise_for_status()
    return sorted(found.values(), key=lambda x: (x["report_date"], x["published_at"]))



def extract_pdf_text(content):
    """Extract searchable text from a PDF held only in memory."""
    with pymupdf.open(stream=content, filetype="pdf") as pdf:
        return "\n".join(page.get_text() for page in pdf)


def diagnostic_excerpt(text, radius=900):
    """Return text around series-identifying terms without guessing a price."""
    terms = (
        "Ordinary", "FOB-R", "North Central", "DLVD-T",
        "Average", "Current", "Bid", "Basis",
    )
    spans = []
    lowered = text.lower()
    for term in terms:
        start = 0
        while True:
            pos = lowered.find(term.lower(), start)
            if pos < 0:
                break
            left = max(0, pos - radius)
            right = min(len(text), pos + len(term) + radius)
            spans.append((left, right, term))
            start = pos + len(term)
    if not spans:
        return text[:12000]

    spans.sort()
    merged = []
    for left, right, term in spans:
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    return "\n\n--- TEXT EXCERPT ---\n\n".join(
        text[left:right] for left, right in merged
    )[:20000]


def diagnose_reports(session, reports, dates):
    """Diagnose exact archive entries. This path never opens or writes SQLite."""
    wanted_dates = set(dates)
    for report_id in reports:
        print(f"\n{'=' * 78}\nDIAGNOSTIC: report {report_id}\n{'=' * 78}")
        rows = archive_rows(session, report_id, min(wanted_dates), max(wanted_dates))
        selected = [row for row in rows if row["report_date"] in wanted_dates]
        found_dates = {row["report_date"] for row in selected}
        missing_dates = sorted(wanted_dates - found_dates)
        for missing in missing_dates:
            print(f"ARCHIVE ENTRY NOT FOUND: {report_id} {missing.isoformat()}")

        for row in selected:
            report_date = row["report_date"].isoformat()
            print(f"\n--- {report_id} | archive date {report_date} | status {row['status']} ---")
            print("PDF URL:", row["url"])
            try:
                response = session.get(row["url"], timeout=(20, 90))
                response.raise_for_status()
                content = response.content
                if not content.startswith(b"%PDF"):
                    raise ValueError("URL did not return a PDF")
                print("PDF bytes:", len(content))
                text = extract_pdf_text(content)
                print("Extracted text characters:", len(text))
                try:
                    pdf_date = extract_report_date(text)
                    print("PDF publication date:", pdf_date)
                except Exception as exc:
                    pdf_date = None
                    print("DATE EXTRACTION ERROR:", repr(exc))
                try:
                    price = SERIES[report_id][2](text)
                    print("CURRENT PARSER RESULT:", price)
                except Exception as exc:
                    print("CURRENT PARSER ERROR:", repr(exc))
                if pdf_date and pdf_date != report_date:
                    print(f"DATE MISMATCH: PDF={pdf_date}; archive={report_date}")
                print("\nEXTRACTED TEXT / RELEVANT EXCERPTS:")
                print(diagnostic_excerpt(text))
                del content, response, text
            except Exception as exc:
                print("DOWNLOAD / PDF ERROR:", repr(exc))


def extract_pdf(content, report_id):
    text = extract_pdf_text(content)
    pdf_date = extract_report_date(text)
    price = SERIES[report_id][2](text)
    return pdf_date, price


def main():
    args = args_parser()

    if args.diagnose:
        if not args.diagnose_dates:
            raise ValueError("--diagnose requires --diagnose-dates YYYY-MM-DD [YYYY-MM-DD ...]")
        if args.list_only:
            raise ValueError("--diagnose and --list-only cannot be used together")
        session = requests.Session()
        session.headers.update({"User-Agent": "WheatPriceIntelligence/1.0", "Accept": "text/html,application/pdf,*/*"})
        diagnose_reports(session, args.reports, args.diagnose_dates)
        print("\nDIAGNOSTIC COMPLETE — SQLite was not opened or modified; PDFs were not saved to disk.")
        return

    if args.diagnose_dates:
        raise ValueError("--diagnose-dates can only be used together with --diagnose")
    if not DB.exists():
        raise FileNotFoundError(f"Database not found: {DB}")

    with sqlite3.connect(DB) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript((ROOT / "sql" / "historical_schema.sql").read_text(encoding="utf-8"))
        if args.start_date and args.end_date:
            start, end = args.start_date, args.end_date
        elif args.start_date or args.end_date:
            raise ValueError("Provide both --start-date and --end-date")
        else:
            start, end = default_window(conn)
        if end < start:
            raise ValueError("end-date must be >= start-date")

        cur = conn.execute("""INSERT INTO historical_import_runs
            (started_at,status,date_from,date_to,source_name)
            VALUES (?,'running',?,?,?)""",
            (now(), start.isoformat(), end.isoformat(), "USDA My Market News public PDF archive"))
        run_id = cur.lastrowid
        conn.commit()

        session = requests.Session()
        session.headers.update({"User-Agent": "WheatPriceIntelligence/1.0", "Accept": "text/html,application/pdf,*/*"})
        seen = imported = skipped = failed = 0
        errors = []
        try:
            for report_id in args.reports:
                print(f"\nSearching Slug ID {report_id}...")
                rows = archive_rows(session, report_id, start, end)
                if args.limit:
                    rows = rows[:args.limit]
                print(f"Matching PDFs: {len(rows)}")
                for row in rows:
                    seen += 1
                    report_date = row["report_date"].isoformat()
                    if args.list_only:
                        print(report_date, row["status"], row["url"])
                        continue
                    series_code, unit, extractor = SERIES[report_id]
                    exists = conn.execute("SELECT 1 FROM market_prices WHERE series_code=? AND observation_date=? LIMIT 1",
                                          (series_code, report_date)).fetchone()
                    if exists:
                        skipped += 1
                        print("SKIP already in daily collection:", report_id, report_date)
                        continue
                    try:
                        response = session.get(row["url"], timeout=(20, 90))
                        response.raise_for_status()
                        content = response.content
                        if not content.startswith(b"%PDF"):
                            raise ValueError("URL did not return a PDF")
                        digest = hashlib.sha256(content).hexdigest()
                        parsed_date, price = extract_pdf(content, report_id)
                        if parsed_date != report_date:
                            raise ValueError(f"PDF/archive date mismatch: {parsed_date} != {report_date}")
                        conn.execute("""INSERT INTO historical_prices
                            (historical_run_id,report_id,series_code,observation_date,price,unit,
                             published_at,report_status,retrieved_at,source_pdf_url,source_pdf_sha256,parser_version)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                            ON CONFLICT(report_id,observation_date,source_pdf_sha256) DO NOTHING""",
                            (run_id, report_id, series_code, report_date, float(price), unit,
                             row["published_at"], row["status"], now(), row["url"], digest, PARSER_VERSION))
                        conn.commit()
                        imported += 1
                        print(f"IMPORTED {report_id} {report_date}: {price}; sha256={digest[:12]}")
                        del content, response
                    except Exception as exc:
                        conn.rollback()
                        failed += 1
                        msg = f"{report_id} {report_date}: {exc}"
                        errors.append(msg)
                        print("FAILED:", msg)

            status = "failed" if failed and not imported else "partial" if failed else "success"
            conn.execute("""UPDATE historical_import_runs SET finished_at=?,status=?,reports_seen=?,
                reports_imported=?,reports_skipped=?,reports_failed=?,notes=? WHERE historical_run_id=?""",
                (now(), status, seen, imported, skipped, failed, "\n".join(errors)[:8000], run_id))
            conn.commit()
            print("\nSUMMARY", {"window": f"{start}..{end}", "seen": seen,
                  "imported": imported, "skipped": skipped, "failed": failed, "run_id": run_id})
        except Exception as exc:
            conn.execute("UPDATE historical_import_runs SET finished_at=?,status='failed',notes=? WHERE historical_run_id=?",
                         (now(), str(exc)[:8000], run_id))
            conn.commit()
            raise


if __name__ == "__main__":
    main()
