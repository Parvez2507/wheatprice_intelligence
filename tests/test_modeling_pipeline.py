from src.modeling.dataset import build_supervised_frame


def test_builds_next_captured_report_date_target():
    dates = ["2026-01-05", "2026-01-06", "2026-01-07"]
    wheat = {d: p for d, p in zip(dates, [6.0, 6.1, 6.2])}
    corn = {d: p for d, p in zip(dates, [4.0, 4.1, 4.2])}
    frame = build_supervised_frame(dates, wheat, corn)
    assert len(frame) == 1
    assert frame.iloc[0]["origin_date"] == "2026-01-06"
    assert frame.iloc[0]["target_date"] == "2026-01-07"
    assert frame.iloc[0]["actual_next_wheat"] == 6.2
    assert frame.iloc[0]["wheat_lag_1_date"] == "2026-01-05"


def test_does_not_impute_missing_wheat_target():
    dates = ["2026-01-05", "2026-01-06", "2026-01-07"]
    wheat = {"2026-01-05": 6.0, "2026-01-06": 6.1}
    corn = {d: 4.0 for d in dates}
    frame = build_supervised_frame(dates, wheat, corn)
    assert frame.empty


def test_uses_latest_available_wheat_lag_across_missing_calendar_date():
    dates = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08"]
    wheat = {
        "2026-01-05": 6.0,
        "2026-01-07": 6.2,
        "2026-01-08": 6.3,
    }
    corn = {d: 4.0 for d in dates}
    frame = build_supervised_frame(dates, wheat, corn)
    # Origin 7 Jan can use the actual 5 Jan wheat observation as lag-1.
    assert len(frame) == 1
    assert frame.iloc[0]["origin_date"] == "2026-01-07"
    assert frame.iloc[0]["wheat_lag_1"] == 6.0
    assert frame.iloc[0]["wheat_lag_1_date"] == "2026-01-05"
    assert frame.iloc[0]["wheat_lag_1_gap_days"] == 2


def test_does_not_use_stale_previous_wheat_lag():
    dates = ["2026-01-05", "2026-01-10", "2026-01-11"]
    wheat = {d: 6.0 for d in dates}
    corn = {d: 4.0 for d in dates}
    frame = build_supervised_frame(dates, wheat, corn, max_gap_days=4)
    assert frame.empty


def test_does_not_bridge_long_target_calendar_gap():
    dates = ["2026-01-05", "2026-01-06", "2026-01-15"]
    wheat = {d: 6.0 for d in dates}
    corn = {d: 4.0 for d in dates}
    frame = build_supervised_frame(dates, wheat, corn)
    assert frame.empty


def test_drops_row_when_corn_is_missing_for_matched_feature_experiment():
    dates = ["2026-01-05", "2026-01-06", "2026-01-07"]
    wheat = {d: 6.0 for d in dates}
    corn = {"2026-01-05": 4.0, "2026-01-07": 4.2}
    frame = build_supervised_frame(dates, wheat, corn)
    assert frame.empty


def test_output_has_no_duplicate_forecast_origins():
    dates = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08"]
    wheat = {d: 6.0 for d in dates}
    corn = {d: 4.0 for d in dates}
    frame = build_supervised_frame(dates, wheat, corn)
    assert frame["origin_date"].is_unique


def test_combined_panel_uses_historical_for_missing_primary_series(tmp_path):
    import sqlite3
    from src.modeling.dataset import load_price_panel, WHEAT_CODE, CORN_CODE

    db = tmp_path / "combined.sqlite"
    with sqlite3.connect(db) as conn:
        conn.executescript("""
        CREATE TABLE data_sources(source_id INTEGER PRIMARY KEY, report_id TEXT, series_code TEXT, series_description TEXT, source_url TEXT, unit TEXT);
        CREATE TABLE raw_observations(raw_id INTEGER PRIMARY KEY, source_id INTEGER, report_date TEXT, retrieved_at TEXT);
        CREATE TABLE market_prices(price_id INTEGER PRIMARY KEY, raw_id INTEGER, source_id INTEGER, series_code TEXT, observation_date TEXT, price REAL);
        CREATE TABLE historical_prices(historical_price_id INTEGER PRIMARY KEY, report_id TEXT, series_code TEXT, observation_date TEXT, price REAL, retrieved_at TEXT);
        CREATE VIEW v_historical_prices_latest AS SELECT * FROM historical_prices;
        """)
        conn.execute("INSERT INTO data_sources VALUES (1,'3223',?, '', '', '')", (WHEAT_CODE,))
        conn.execute("INSERT INTO data_sources VALUES (2,'3192',?, '', '', '')", (CORN_CODE,))
        conn.execute("INSERT INTO raw_observations VALUES (1,1,'2026-01-02','2026-01-02T15:00:00+05:00')")
        conn.execute("INSERT INTO raw_observations VALUES (2,2,'2026-01-02','2026-01-02T15:00:00+05:00')")
        conn.execute("INSERT INTO market_prices VALUES (1,1,1,?,'2026-01-02',7.2)", (WHEAT_CODE,))
        conn.execute("INSERT INTO market_prices VALUES (2,2,2,?,'2026-01-02',4.1)", (CORN_CODE,))
        conn.execute("INSERT INTO historical_prices VALUES (1,'3223',?,'2026-01-01',7.0,'2026-01-01')", (WHEAT_CODE,))
        conn.execute("INSERT INTO historical_prices VALUES (2,'3192',?,'2026-01-02',4.0,'2026-01-02')", (CORN_CODE,))

    dates, wheat, corn = load_price_panel("combined", db)
    assert dates == ["2026-01-01", "2026-01-02"]
    assert wheat["2026-01-01"] == 7.0  # historical fallback
    assert wheat["2026-01-02"] == 7.2  # primary preferred
    assert corn["2026-01-02"] == 4.1  # primary preferred over historical


def test_combined_loader_rejects_unknown_source(tmp_path):
    from src.modeling.dataset import load_price_panel
    import pytest
    with pytest.raises(ValueError):
        load_price_panel("all_data", tmp_path / "does_not_exist.sqlite")


def test_initial_validation_split_reproduces_original_10_3_structure():
    from scripts.run_main_ml import split_initial_10_3
    import pandas as pd

    frame = pd.DataFrame({"origin_date": range(228)})
    train, validation, test = split_initial_10_3(frame)
    assert (len(train), len(validation), len(test)) == (10, 3, 215)
    assert train.iloc[-1, 0] < validation.iloc[0, 0]
    assert validation.iloc[-1, 0] < test.iloc[0, 0]


def test_revised_validation_split_is_chronological_60_20_20():
    from scripts.run_main_ml import split_chronological_60_20_20
    import pandas as pd

    frame = pd.DataFrame({"origin_date": range(228)})
    train, validation, test = split_chronological_60_20_20(frame)
    assert (len(train), len(validation), len(test)) == (136, 46, 46)
    assert train.iloc[-1, 0] < validation.iloc[0, 0]
    assert validation.iloc[-1, 0] < test.iloc[0, 0]


def test_revised_split_rejects_too_small_dataset():
    from scripts.run_main_ml import split_chronological_60_20_20
    import pandas as pd
    import pytest

    with pytest.raises(ValueError):
        split_chronological_60_20_20(pd.DataFrame({"origin_date": range(2)}))
