-- Final tables of the Group 2 dataset. Dates are ISO text (YYYY-MM-DD). Times of day are US Eastern.
-- Every fact table links to security on permno, the CRSP permanent security id.
-- option_daily is not created yet: its OptionMetrics columns are still to be confirmed on the first pull.

-- Dimension. Grain: one row per permno.
CREATE TABLE security (
    permno        INTEGER PRIMARY KEY,
    pilot_ticker  TEXT NOT NULL UNIQUE,
    comnam        TEXT
);

-- Dimension. Grain: one row per permno, ID type, ID value and valid-from date.
-- Join facts on is_primary = 1 links only, so one date never matches two IDs.
CREATE TABLE security_links (
    permno      INTEGER NOT NULL REFERENCES security (permno),
    id_type     TEXT NOT NULL CHECK (id_type IN ('ticker', 'secid', 'gvkey', 'ibes_ticker', 'cik')),
    id_value    TEXT NOT NULL,
    valid_from  TEXT NOT NULL,
    valid_to    TEXT,                  -- NULL means still valid
    score       REAL,                  -- link score where the source gives one, 1 is best
    is_primary  INTEGER NOT NULL CHECK (is_primary IN (0, 1)),
    source      TEXT NOT NULL,
    flags       TEXT,
    PRIMARY KEY (permno, id_type, id_value, valid_from)
);

-- Fact. Grain: one row per permno and trading day. Built by the stocks area (docs/contracts/stocks.md).
CREATE TABLE stock_daily (
    permno             INTEGER NOT NULL REFERENCES security (permno),
    date               TEXT NOT NULL,
    prc                REAL,
    price_abs          REAL,
    vol                REAL,
    ret                REAL,
    retx               REAL,
    cfacpr             REAL,
    cfacshr            REAL,
    bid                REAL,
    ask                REAL,
    historical_ticker  TEXT,
    in_sp500           INTEGER,
    core_flags         TEXT,
    diagnostic_flags   TEXT,
    PRIMARY KEY (permno, date)
);

-- Fact. Grain: one row per permno and fiscal quarter.
CREATE TABLE earnings_events (
    permno                  INTEGER NOT NULL REFERENCES security (permno),
    period_end              TEXT NOT NULL,
    fyearq                  INTEGER,
    fqtr                    INTEGER,
    rdq                     TEXT,      -- Compustat report date, no time of day
    ibes_anndats            TEXT,      -- I/B/E/S announce date
    ibes_timing             TEXT,      -- BMO, DURING, AMC, UNKNOWN or NO_IBES
    edgar_accession         TEXT,
    edgar_accepted_et       TEXT,      -- when EDGAR accepted the 8K, can lag the release
    edgar_timing            TEXT,
    edgar_agrees_with_ibes  INTEGER,   -- NULL when either time is unknown
    llm_date                TEXT,
    llm_timing              TEXT,
    llm_status              TEXT NOT NULL,
    final_date              TEXT,
    date_source             TEXT NOT NULL,
    final_timing            TEXT NOT NULL,
    timing_source           TEXT NOT NULL,
    status                  TEXT NOT NULL,  -- Compustat and I/B/E/S agreement
    PRIMARY KEY (permno, period_end)
);
