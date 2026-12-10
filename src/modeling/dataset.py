"""Leakage-conscious dataset utilities for WheatPrice Intelligence.

The assessed experiment can combine the genuine historical USDA archive and
post-approval collected observations. Primary observations take precedence on
an overlapping series/date; historical observations fill only dates absent
from the primary collection. No value is statistically imputed.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "wheatprice.sqlite"

WHEAT_CODE = "WHEAT_HRW_ORDINARY_FOB_R_CURRENT"
CORN_CODE = "CORN_YELLOW_NORTH_CENTRAL_DLVD_T_CURRENT"
MAX_CALENDAR_GAP_DAYS = 4


def _read_primary(conn: sqlite3.Connection):
    calendar_rows = conn.execute(
        """SELECT DISTINCT ro.report_date
           FROM raw_observations ro
           JOIN data_sources ds ON ds.source_id = ro.source_id
           WHERE ds.series_code IN (?, ?)
           ORDER BY ro.report_date""",
        (WHEAT_CODE, CORN_CODE),
    ).fetchall()
    price_rows = conn.execute(
        """WITH ranked AS (
               SELECT ds.series_code, mp.observation_date, mp.price,
                      ro.retrieved_at, ro.raw_id,
                      ROW_NUMBER() OVER (
                          PARTITION BY ds.series_code, mp.observation_date
                          ORDER BY ro.retrieved_at ASC, ro.raw_id ASC
                      ) AS rn
               FROM market_prices mp
               JOIN data_sources ds ON ds.source_id = mp.source_id
               JOIN raw_observations ro ON ro.raw_id = mp.raw_id
               WHERE ds.series_code IN (?, ?)
           )
           SELECT series_code, observation_date, price
           FROM ranked WHERE rn = 1""",
        (WHEAT_CODE, CORN_CODE),
    ).fetchall()
    return [r[0] for r in calendar_rows], price_rows


def _read_historical(conn: sqlite3.Connection):
    # The view selects the latest archived PDF version for each exact series/date.
    calendar_rows = conn.execute(
        """SELECT DISTINCT observation_date
           FROM v_historical_prices_latest
           WHERE series_code IN (?, ?)
           ORDER BY observation_date""",
        (WHEAT_CODE, CORN_CODE),
    ).fetchall()
    price_rows = conn.execute(
        """SELECT series_code, observation_date, price
           FROM v_historical_prices_latest
           WHERE series_code IN (?, ?)""",
        (WHEAT_CODE, CORN_CODE),
    ).fetchall()
    return [r[0] for r in calendar_rows], price_rows


def load_price_panel(source: str, db_path: Path | str = DB_PATH):
    """Return (calendar_dates, wheat_prices, corn_prices).

    source='combined': historical archive plus assessed primary observations.
    If the same series/date exists in both sources, primary wins. The original
    source tables are never modified. 'primary' and 'historical' remain
    available for audit/sensitivity analysis.
    """
    if source not in {"primary", "historical", "combined"}:
        raise ValueError("source must be 'primary', 'historical', or 'combined'")

    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    with sqlite3.connect(db_path) as conn:
        if source == "primary":
            calendar, rows = _read_primary(conn)
            historical_rows = []
        elif source == "historical":
            calendar, rows = _read_historical(conn)
            historical_rows = []
        else:
            primary_calendar, primary_rows = _read_primary(conn)
            historical_calendar, historical_rows = _read_historical(conn)
            calendar = sorted(set(primary_calendar) | set(historical_calendar))
            rows = historical_rows + primary_rows

    # Load historical first and primary second: primary values overwrite only
    # exact same-series/same-date observations, never adjacent dates.
    wheat: dict[str, float] = {}
    corn: dict[str, float] = {}
    for code, date, price in rows:
        target = wheat if code == WHEAT_CODE else corn
        target[date] = float(price)

    return sorted(set(calendar)), wheat, corn


def build_supervised_frame(
    calendar_dates: Iterable[str],
    wheat_prices: dict[str, float],
    corn_prices: dict[str, float],
    *,
    max_gap_days: int = MAX_CALENDAR_GAP_DAYS,
) -> pd.DataFrame:
    """Build one-captured-report-step-ahead rows using observed values only.

    The origin and target are adjacent dates in the union of captured report
    dates. The lag-1 feature is the latest genuinely observed wheat price
    before the origin, provided it is no more than max_gap_days old.
    Missing targets/features are not forward-filled, backfilled, or
    interpolated. A row is retained only when its target is an actual observed
    wheat price on the next captured report date.
    """
    dates = sorted(set(calendar_dates))
    rows: list[dict] = []

    for index in range(1, len(dates) - 1):
        origin_date = dates[index]
        target_date = dates[index + 1]
        target_gap = (pd.Timestamp(target_date) - pd.Timestamp(origin_date)).days
        if target_gap < 1 or target_gap > max_gap_days:
            continue
        if origin_date not in wheat_prices or origin_date not in corn_prices:
            continue
        if target_date not in wheat_prices:
            continue

        prior_dates = [d for d in wheat_prices if d < origin_date]
        if not prior_dates:
            continue
        lag_date = max(prior_dates)
        lag_gap = (pd.Timestamp(origin_date) - pd.Timestamp(lag_date)).days
        if lag_gap < 1 or lag_gap > max_gap_days:
            continue

        rows.append({
            "origin_date": origin_date,
            "target_date": target_date,
            "wheat_lag_0": wheat_prices[origin_date],
            "wheat_lag_1": wheat_prices[lag_date],
            "wheat_lag_1_date": lag_date,
            "wheat_lag_1_gap_days": lag_gap,
            "corn_lag_0": corn_prices[origin_date],
            "actual_next_wheat": wheat_prices[target_date],
            "calendar_gap_days": target_gap,
        })

    columns = [
        "origin_date", "target_date", "wheat_lag_0", "wheat_lag_1",
        "wheat_lag_1_date", "wheat_lag_1_gap_days", "corn_lag_0",
        "actual_next_wheat", "calendar_gap_days",
    ]
    return pd.DataFrame(rows, columns=columns).sort_values(
        "origin_date", ignore_index=True
    )


def prepare_dataset(source: str = "combined", db_path: Path | str = DB_PATH) -> pd.DataFrame:
    calendar, wheat, corn = load_price_panel(source, db_path)
    return build_supervised_frame(calendar, wheat, corn)
