-- Final tables of the Group 2 dataset. Dates are ISO text (YYYY-MM-DD). Times of day are US Eastern.
-- Every fact table links to security on permno, the CRSP permanent security id.
-- Option data is kept around each earnings event (option_event_window), not for every day.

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

-- Fact. Grain: one row per permno, fiscal quarter and trading day from 10 before to 10 after day 0.
-- Day 0 is the first session that can react: the announcement day for BMO, the next day for AMC.
-- Built by the options area (docs/contracts/options.md) from OptionMetrics.
CREATE TABLE option_event_window (
    permno          INTEGER NOT NULL REFERENCES security (permno),
    period_end      TEXT NOT NULL,
    rel_day         INTEGER,          -- NULL only when status = no_timing
    date            TEXT,
    day0_date       TEXT,
    final_date      TEXT,
    final_timing    TEXT NOT NULL,
    secid           INTEGER,          -- OptionMetrics secid valid on final_date
    close           REAL,
    ret             REAL,
    iv30_call       REAL,             -- 30 day standardized at-the-money implied vol
    iv30_put        REAL,
    iv30            REAL,
    n_quotes        INTEGER NOT NULL, -- near-the-money quotes behind med_rel_spread
    med_rel_spread  REAL,             -- median (offer - bid) / mid
    opt_volume      REAL,
    status          TEXT NOT NULL,    -- ok, no_iv, no_quotes, no_iv_no_quotes, no_timing
    PRIMARY KEY (permno, period_end, rel_day),
    FOREIGN KEY (permno, period_end) REFERENCES earnings_events (permno, period_end)
);

-- Fact. Grain: one row per option quote (optionid) on a trading day of an event window.
-- These are the quotes behind option_event_window.med_rel_spread: used_in_spread = 1 marks the ones that enter it
-- (|delta| 0.40 to 0.60, 7 to 60 days to expiry, bid > 0, offer > bid), the others are kept so the filter can be changed.
-- From OptionMetrics opprcd, pulled for |delta| 0.35 to 0.65 and 1 to 60 days to expiry.
-- strike_price is in 1000ths of a dollar, as OptionMetrics stores it. best_bid and best_offer are the closing quote.
CREATE TABLE option_quotes (
    permno           INTEGER NOT NULL,
    period_end       TEXT NOT NULL,
    rel_day          INTEGER NOT NULL,
    date             TEXT NOT NULL,
    optionid         INTEGER NOT NULL,
    exdate           TEXT NOT NULL,
    cp_flag          TEXT NOT NULL CHECK (cp_flag IN ('C', 'P')),
    strike_price     REAL NOT NULL,
    best_bid         REAL NOT NULL,
    best_offer       REAL NOT NULL,
    volume           REAL,
    open_interest    REAL,
    impl_volatility  REAL,
    delta            REAL,
    dte              INTEGER NOT NULL,   -- calendar days from date to exdate
    rel_spread       REAL,               -- (offer - bid) / mid, empty when mid is 0
    used_in_spread   INTEGER NOT NULL CHECK (used_in_spread IN (0, 1)),
    PRIMARY KEY (permno, period_end, rel_day, optionid),
    FOREIGN KEY (permno, period_end, rel_day) REFERENCES option_event_window (permno, period_end, rel_day)
);

-- Fact. Grain: one row per permno, fiscal quarter and trading day, -10 to +10.
-- The at-the-money straddle chosen on day -1 (first expiry after day 0, strike nearest the close),
-- followed by OptionMetrics optionid so the same two contracts are priced on every day.
CREATE TABLE option_event_straddle (
    permno          INTEGER NOT NULL REFERENCES security (permno),
    period_end      TEXT NOT NULL,
    rel_day         INTEGER NOT NULL,
    date            TEXT NOT NULL,
    close           REAL,
    ret             REAL,
    final_timing    TEXT NOT NULL,
    exdate          TEXT NOT NULL,
    strike          REAL NOT NULL,
    call_optionid   INTEGER NOT NULL,
    put_optionid    INTEGER NOT NULL,
    call_bid        REAL,
    call_offer      REAL,
    call_iv         REAL,
    call_volume     REAL,
    call_cfadj      REAL,
    put_bid         REAL,
    put_offer       REAL,
    put_iv          REAL,
    put_volume      REAL,
    put_cfadj       REAL,
    straddle_bid    REAL,
    straddle_offer  REAL,
    straddle_mid    REAL,
    status          TEXT NOT NULL,    -- ok, not_quoted, zero_bid, split_adjusted, expired
    PRIMARY KEY (permno, period_end, rel_day),
    FOREIGN KEY (permno, period_end) REFERENCES earnings_events (permno, period_end)
);
