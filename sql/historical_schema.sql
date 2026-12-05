PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS historical_import_runs (
    historical_run_id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('running','success','partial','failed')),
    date_from TEXT NOT NULL,
    date_to TEXT NOT NULL,
    source_name TEXT NOT NULL,
    reports_seen INTEGER NOT NULL DEFAULT 0,
    reports_imported INTEGER NOT NULL DEFAULT 0,
    reports_skipped INTEGER NOT NULL DEFAULT 0,
    reports_failed INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS historical_prices (
    historical_price_id INTEGER PRIMARY KEY,
    historical_run_id INTEGER NOT NULL REFERENCES historical_import_runs(historical_run_id),
    report_id TEXT NOT NULL,
    series_code TEXT NOT NULL,
    observation_date TEXT NOT NULL,
    price REAL NOT NULL CHECK (price > 0),
    unit TEXT NOT NULL,
    published_at TEXT,
    report_status TEXT,
    retrieved_at TEXT NOT NULL,
    source_pdf_url TEXT NOT NULL,
    source_pdf_sha256 TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    UNIQUE(report_id, observation_date, source_pdf_sha256)
);

CREATE INDEX IF NOT EXISTS idx_historical_series_date
    ON historical_prices(series_code, observation_date);

CREATE VIEW IF NOT EXISTS v_historical_prices_latest AS
SELECT * FROM (
    SELECT hp.*,
           ROW_NUMBER() OVER (
               PARTITION BY report_id, series_code, observation_date
               ORDER BY retrieved_at DESC, historical_price_id DESC
           ) AS version_rank
    FROM historical_prices hp
) WHERE version_rank = 1;
