# Handoff for the datasheet and decision brief

Everything below is what is built and measured as of Nov 29. Numbers come from `make all` on the pilot data. Rebuild and they should not change unless a raw file does.

Column-level detail is in `docs/contracts/` (integration.md, earnings.md, options.md). Do not restate it all in the datasheet; point to it.

## What the dataset is

A SQLite database, `data/processed/integration/group2_options_dataset.sqlite` (about 1 MB), rebuilt from raw WRDS and EDGAR pulls with `make all`. Schema: `src/integration/schema.sql`. Example queries: `src/integration/queries.sql`.

| Table | Kind | Grain | Rows |
| --- | --- | --- | --- |
| security | dimension | one row per company (CRSP permno) | 10 |
| security_links | dimension | one row per ID and the dates it was valid | 69 |
| earnings_events | fact | one row per company and fiscal quarter | 280 |
| option_event_window | fact | one row per event and trading day, -10 to +10 | 5,880 |
| stock_daily | fact | one row per company and trading day | 0 until Loki's stocks branch is merged |

Scope: 10 S&P 500 stocks (AAPL, MSFT, JPM, XOM, JNJ, PG, KO, WMT, TSLA, META), fiscal quarters 2018 to 2024. Announcements run from Feb 2018 to Feb 2025, and the option windows from 2018-02-05 to 2025-02-26.

## Sources (datasheet: collection process)

| Source | Tables | Used for |
| --- | --- | --- |
| CRSP (WRDS) | crsp.stocknames, crsp.ccmxpf_lnkhist | company identity, ticker history, link to Compustat |
| WRDS link tables | wrdsapps.opcrsphist, wrdsapps.ibcrsphist | link to OptionMetrics and I/B/E/S |
| Compustat (WRDS) | comp.fundq, comp.company | report date (rdq), CIK |
| I/B/E/S (WRDS) | ibes.actu_epsus | announce date and time of day |
| SEC EDGAR (free) | 8-K Item 2.02 filings, Exhibit 99.1 | acceptance time, press release text (335 releases) |
| OptionMetrics (WRDS) | optionm.secprd, stdopd, opprcd, 2018 to 2025 | stock price, 30 day implied vol, option bid and ask |

## Cleaning and integration (datasheet: preprocessing)

* **Hub key is CRSP permno.** Every other ID joins through `security_links` with the dates it was valid, never by ticker alone.
* **Why ticker alone fails here:** the ticker META belonged to an ETF in 2021 and to Metatec until 2002, and META traded as FB until 2022-06-08. JPM had a second, weak OptionMetrics ID until 2019. XOM's SEC CIK changes in 2026.
* **Earnings date:** Compustat and I/B/E/S agree on the same day for all 280 quarters. The final date is the earlier of the two, so it can't come after the real announcement.
* **Time of day:** I/B/E/S time is known for all 280. 168 come before the open (BMO) and 112 after the close (AMC). Each company always reports on the same side.
* **EDGAR cross-check:** the 8-K acceptance time puts the release in the same part of the day as I/B/E/S for 224 of 280 (80%). All 56 disagreements are JPM and PG, which release before the open but file the 8-K around 11 am. So EDGAR time is a lower-quality fallback, not a replacement.
* **Day 0 for options:** the first session that can react. That's the announcement day for BMO and the next trading day for AMC.
* **Option filters:** near-the-money is |delta| 0.40 to 0.60, with 7 to 60 days to expiry, bid > 0 and offer > bid. A median of 36 quotes per stock-day; 262,932 quotes used in total.
* **Missing values are kept with a status column**, not dropped. In the current build every option row is `ok`.
* **Checks that stop the build:** a duplicated key, a row count that differs between CSV and database, or a fact row pointing to an unknown company. 48 automated tests.

## The "so what" result (for both documents)

Figure: `docs/figures/so_what_earnings_options.png`. Full numbers: `data/processed/options/so_what_summary.md` (rebuilt by `make options-so-what`).

1. **Implied vol drops once the news is out.** For AMC events, 30 day at-the-money IV goes from 43.5% to 35.0%, a median drop of 7.9 vol points. For BMO events it goes from 23.6% to 20.1%, a median drop of 3.1. IV drops in 96% of events in both groups.
2. **Getting the time of day wrong puts the event on the wrong day.** For AMC events the announcement date is day -1. On that date the stock moves 1.82% on average, barely more than an ordinary day (1.56%). On the real reaction day it moves 6.08%. The reaction day has the bigger move in 77% of the 112 AMC events. A backtest that dates the event by the announcement date alone misses the move and the vol drop.
3. **Midpoint fills understate the cost.** The median bid-ask spread of near-the-money options is 1.8% of the price on an ordinary day for the AMC names, and 2.7% on day -1. For the BMO names it is 4.6% on an ordinary day and 5.2% on day 0. Buying on day -1 and selling on day 0 costs about 2.5% (AMC) to 5.1% (BMO) of the premium more than a backtest that fills at the midpoint.

## Limitations (datasheet and brief must say these)

* **Pilot only:** 10 large, very liquid stocks. Spreads for smaller S&P 500 names will be wider, so our cost numbers are a lower bound.
* **BMO vs AMC is also tech vs non-tech here.** All four AMC names are tech (AAPL, MSFT, META, TSLA). The *which day* point does not depend on this; comparing the *size* of the two groups does.
* **Option data covers ±10 trading days around each event only**, not every day.
* **30 day standardized IV spreads the event over a month,** so it understates the jump in the nearest expiry.
* **Survivorship:** all 10 are current S&P 500 members. Point-in-time membership is in Loki's stocks work (`in_sp500` in `stock_daily`), not yet merged.
* **LLM extraction of timing from press releases is not done yet.** `llm_status` is `pending` on all 280.
* **Licensing:** derived WRDS data may not be shareable outside the course. This is still an open question in the README.

## Maintenance (datasheet)

* **To rebuild:** run `make all`, which reruns everything offline from `data/raw`.
* **To refresh from source:** run the `make *-pull` targets (WRDS login with Duo) and `make earnings-edgar` (free).
* **To add stocks or years:** edit `config/universe.csv` and the window in `.env`, then pull again.
* **Dependencies** are pinned in `requirements.lock`.

## Who the decision brief is for

Suggested reader: a portfolio manager or quant researcher deciding whether to backtest an earnings options strategy on this dataset instead of a ticker-joined, midpoint-filled one.

Suggested decision: use it for single-stock earnings strategies. Don't use the BMO/AMC size comparison until the universe is wider than these 10 names.
