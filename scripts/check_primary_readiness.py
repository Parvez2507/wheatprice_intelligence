from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.modeling.dataset import DB_PATH, prepare_dataset, load_price_panel


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)

    calendar, wheat, corn = load_price_panel("primary")
    frame = prepare_dataset("primary")
    project_config = yaml.safe_load((ROOT / "config" / "project.yml").read_text(encoding="utf-8"))
    actual_start = project_config.get("project", {}).get("actual_assessed_collection_start")
    matched_dates = sorted(set(wheat).intersection(corn))

    with sqlite3.connect(DB_PATH) as conn:
        forecast_count = conn.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0]
        wheat_count = conn.execute(
            "SELECT COUNT(DISTINCT observation_date) FROM market_prices WHERE series_code=?",
            ("WHEAT_HRW_ORDINARY_FOB_R_CURRENT",),
        ).fetchone()[0]
        corn_count = conn.execute(
            "SELECT COUNT(DISTINCT observation_date) FROM market_prices WHERE series_code=?",
            ("CORN_YELLOW_NORTH_CENTRAL_DLVD_T_CURRENT",),
        ).fetchone()[0]

    print("PRIMARY / ASSESSED DATA READINESS")
    print(f"Wheat observations:              {wheat_count}")
    print(f"Corn observations:               {corn_count}")
    print(f"Matched wheat+corn dates:         {len(matched_dates)}")
    print(f"Captured report dates in calendar:{len(calendar):>4}")
    print(f"Complete 1-step rows, 2-observation lookback: {len(frame)}")
    print(f"Archived forecasts:              {forecast_count}")
    print(f"Recorded assessed start:         {actual_start}")
    print()
    print("Protocol requires 10 training + 3 validation + at least 1 test origin")
    print("before a first fixed-split test comparison (14 eligible origins minimum).")
    print("The approved target is 20 complete matched observations (up to 17 origins).")

    if len(frame) < 14:
        print("STATUS: NOT READY for the approved three-model train/validation/test comparison.")
        print("Do not move historical rows into this dataset and do not create past forecasts.")
    else:
        print("STATUS: minimum row count reached; verify fixed date boundaries and forecast archive before testing.")

    if not actual_start:
        print("ACTION: record the verified first post-approval collection timestamp in config/project.yml.")
    if forecast_count == 0:
        print("NOTE: no forecasts are archived. Past missed forecasts must remain missed.")


if __name__ == "__main__":
    main()
