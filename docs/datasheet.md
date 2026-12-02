# Datasheet: earnings-aware options dataset for S&P 500 stocks (pilot)

Group 2, FINTECH 590 Data Wrangling, Fall 2026. Column-level detail is in `docs/contracts/`. This datasheet does not repeat it.

## 1. Motivation

**Purpose.** Backtests of option strategies on single stocks tend to make three errors: they use today's index members (survivorship), they ignore when earnings come out, and they assume option trades fill at the midpoint. This dataset joins option quotes with point-in-time identifiers, verified earnings dates and times, and the bid-ask spreads needed to cost a trade realistically.

**Who it is for.** A portfolio manager or quant researcher deciding whether an earnings options strategy can be backtested on realistic inputs.

**Who made it and who paid.** Four students of Group 2, as a course project. No external funding. The only paid input is the Anthropic API call for press release extraction, USD 4.29 in total.

## 2. Composition

A SQLite database, `group2_options_dataset.sqlite` (about 69 MB, 66 MiB), with the schema in `src/integration/schema.sql`.

| Table | Grain | Rows |
| --- | --- | --- |
| `security` | one company (CRSP permno) | 10 |
| `security_links` | one ID and the dates it was valid | 69 |
| `earnings_events` | company and fiscal quarter | 280 |
| `option_event_window` | event and trading day, -10 to +10 | 5,880 |
| `option_quotes` | option quote on a window day | 423,084 (262,932 used for the spread) |
| `option_event_straddle` | the day -1 at-the-money straddle of each event, priced on every day -10 to +10 | 5,880 |
| `stock_daily` | company and trading day | 49,107 (CRSP daily records, 2004-01-02 to 2024-12-31, with row flags and an S&P 500 membership flag) |

**Scope.** 10 S&P 500 stocks: AAPL, MSFT, JPM, XOM, JNJ, PG, KO, WMT, TSLA and META. Fiscal quarters 2018 to 2024, announcements from February 2018 to February 2025.

**Not included.** Raw vendor data, option quotes outside the event windows, and any stock outside the ten. Quotes are kept only for near-the-money options (|delta| 0.35 to 0.65) with 1 to 60 days to expiry.

**Timing of announcements.** 168 events are before the open (BMO) and 112 after the close (AMC). All four AMC companies are tech (AAPL, MSFT, META, TSLA).

**Missing values** are kept with a `status` column and not dropped. Every `option_event_window` row is `ok`; in `option_event_straddle`, days -2 to 0 are `ok` for all 280 events and days after expiry are flagged `expired`.

**Personal data.** None. The data are prices and company filings.

## 3. Collection process

| Source | Used for |
| --- | --- |
| CRSP (WRDS) | company identity, ticker history, S&P 500 membership, daily stock records |
| CRSP/Compustat and WRDS link tables | links between CRSP, Compustat, OptionMetrics and I/B/E/S IDs |
| Compustat (WRDS) | report date of quarterly earnings, CIK |
| I/B/E/S (WRDS) | announcement date and time of day |
| SEC EDGAR (free) | 8-K Item 2.02 filings and Exhibit 99.1 press releases (335) |
| OptionMetrics (WRDS) | stock price, 30 day implied volatility, option bid and ask, 2018 to 2025; the two straddle contracts of each event, followed by contract id |
| Anthropic API (`claude-sonnet-5-5`) | reading each press release for its date and time of day |

Raw pulls are bounded, saved unchanged in `data/raw/` and never edited. Pull commands need a WRDS login with Duo; EDGAR needs no login. The raw files are not in git. The raw LLM answers are, because the paid step is costly to redo.

## 4. Cleaning and integration

- **Hub key is the CRSP permno.** Every other ID joins through `security_links` with the dates it was valid, never by ticker alone. Ticker alone fails here: the ticker META belonged to an ETF in 2021 and to Metatec until 2002, and META traded as FB until 2022. JPM had a second, weak OptionMetrics ID until 2019. XOM's SEC CIK changes in 2026.
- **Earnings date.** Compustat and I/B/E/S agree on the day for all 280 quarters. The final date is the earlier of the two, so it cannot come after the real announcement.
- **Time of day.** I/B/E/S gives the time for all 280 quarters, and it is the source of the final time. The EDGAR 8-K acceptance time falls in the same part of the day for 280 of 280 in the clean rebuild of November 30. The first build had reported 224 of 280 (80%), with every disagreement at JPM and PG. The cause was raw SEC submissions files on one laptop that gave AAPL, JPM, META and PG acceptance times 4 to 5 hours late (the UTC offset). Against each filing's EDGAR index page all 280 agree. EDGAR time is still used only as a cross-check.
- **Day 0 for options** is the first session that can react: the announcement day for BMO, the next trading day for AMC.
- **Option filters.** Near the money (absolute delta 0.40 to 0.60), 7 to 60 days to expiry, bid above zero and offer above bid. A median of 36 quotes per stock-day, 262,932 quotes in total. All 423,084 quotes on window days are kept in `option_quotes`, with a flag for the 262,932 used, so a user can apply a different filter or compute fills.
- **Straddle.** On day -1, the last close before the news, we pick the first expiry after day 0 and the strike nearest the stock close that has both a call and a put quoted. Those two contracts are then pulled by OptionMetrics contract id, so the same straddle is priced on every day and does not drop out of the data after a big move. All 280 events have one, expiring 1 to 7 days after day 0, with the strike within 0.8% of the close. Days -2 to 0 have usable quotes for all 280 events. Days with no quote, a zero bid, or a split that changes prices are flagged in `status`, not dropped.
- **LLM enrichment.** The model reads each release text, without the EDGAR filing time, so it is an independent check. 335 releases. A random sample of 30 was checked by hand: date 30 of 30, time of day 29 of 30. Of the 200 releases with a clear answer, 199 fall in the same bucket as EDGAR. 135 releases have timing UNKNOWN, because many releases state no time, and 37 have no date in the text (29 of them TSLA). The step has one known systematic error: 38 AAPL and TSLA releases with a dated same-day call were left UNKNOWN, and one AAPL release was called DURING when it was AMC. It is not corrected. The LLM result is a cross-check, and the final timing comes from I/B/E/S.
- **Checks that stop the build:** a duplicated key, a row count that differs between a CSV and the database, or a fact row that points to an unknown company. The repository has an automated test suite (116 tests passing on the merged main on December 1).

## 5. Recommended uses

- Backtesting single-stock option strategies around earnings, with correct event dates, implied volatility around the event and realistic costs.
- Pricing an earnings straddle with real bid and offer quotes, which the straddle table supports directly (`make options-trades`).
- Studying how implied volatility and bid-ask spreads behave before and after an announcement.

**Not recommended**
- Comparing the size of the effect between before-open and after-close announcers. In this sample the groups are also different sectors.
- Treating the cost numbers as typical for the whole index (see limitations).
- Any use outside the course. See Distribution.

## 6. Limitations

- **Pilot only.** Ten large, very liquid stocks. Spreads for smaller S&P 500 names will be wider, so the cost numbers are a lower bound.
- **Event windows only.** Option data, including the quote-level table, covers trading days -10 to +10 around each event, not every day, and only near-the-money options.
- **Quotes can drop out after a big move.** The quote table keeps options with delta 0.35 to 0.65 on each day, so a contract that a big earnings move pushes outside that range disappears from later days. Only the straddle table follows fixed contracts and avoids this.
- **The straddle is one contract pair per event, at closing quotes.** There is no hedging, margin or intraday fill. The implied move covers 1 to 7 days to expiry while the actual move covers day 0 only, so the two are not exactly comparable.
- **Standardized 30 day implied volatility** spreads the event over a month, so it understates the jump in the nearest expiry.
- **Survivorship.** All ten are current index members. Point-in-time membership is recorded in `stock_daily.in_sp500`, but the pilot has no company that left the index, so exits are not represented.
- **Timing sources disagree sometimes.** The final time comes from I/B/E/S. Releases that state no time cannot be checked by the LLM.
- **LLM errors.** See above. The hand-checked sample is small (30) and understates the AAPL pattern.
- **Scope against the original plan.** The plan was about 50 stocks and later the full index from 2004. This delivery is the ten-stock pilot.

## 7. Distribution

The database and its derived tables are deposited in the course Box folder, private and for the course only. They are derived from licensed WRDS data and must not be shared outside the course. The code, contracts and documentation are in the project repository on GitHub. No raw WRDS data or credentials are in the repository.

## 8. Maintenance

- **Owners.** Abhi: earnings, integration, options. Xueyun: EDGAR and LLM extraction. Loki: stocks and membership. Nils: documentation.
- **Rebuild.** `make all` rebuilds every processed table offline from `data/raw` and runs the tests. The raw WRDS files are needed for that, so a fresh checkout first runs the `make *-pull` targets.
- **Refresh from the sources.** The `make *-pull` targets (WRDS login with Duo) and `make earnings-edgar` (free). The straddle contracts come from `make options-straddle-pull`, and the trade results from `make options-trades`. The paid LLM step is `make earnings-llm-pull`.
- **Add stocks or years.** Edit `config/universe.csv` and the window in `.env`, then pull again. Pull and extraction costs grow with the number of companies.
- **Environment.** Dependencies are pinned in `requirements.lock`.
