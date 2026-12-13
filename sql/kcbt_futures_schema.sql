PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS kcbt_futures_import_runs (
    import_run_id INTEGER PRIMARY KEY,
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
    contracts_imported INTEGER NOT NULL DEFAULT 0,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS kcbt_futures_observations (
    kcbt_observation_id INTEGER PRIMARY KEY,
    import_run_id INTEGER NOT NULL REFERENCES kcbt_futures_import_runs(import_run_id),
    report_id TEXT NOT NULL DEFAULT '3223',
    observation_date TEXT NOT NULL,
    contract_month TEXT NOT NULL,
    contract_label TEXT NOT NULL,
    contract_rank INTEGER NOT NULL CHECK (contract_rank >= 1),
    settle_cents_per_bushel REAL NOT NULL CHECK (settle_cents_per_bushel > 0),
    settle_usd_per_bushel REAL NOT NULL CHECK (settle_usd_per_bushel > 0),
    unit TEXT NOT NULL DEFAULT 'USD/bushel',
    published_at TEXT,
    report_status TEXT,
    retrieved_at TEXT NOT NULL,
    source_pdf_url TEXT NOT NULL,
    source_pdf_sha256 TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    UNIQUE(observation_date, contract_month, source_pdf_sha256)
);

CREATE INDEX IF NOT EXISTS idx_kcbt_date_rank
    ON kcbt_futures_observations(observation_date, contract_rank);

CREATE VIEW IF NOT EXISTS v_kcbt_futures_latest AS
SELECT * FROM (
    SELECT k.*,
           ROW_NUMBER() OVER (
               PARTITION BY observation_date, contract_month
               ORDER BY retrieved_at DESC, kcbt_observation_id DESC
           ) AS version_rank
    FROM kcbt_futures_observations k
) WHERE version_rank = 1;
