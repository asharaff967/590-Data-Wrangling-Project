# Contract: options

Owner: Abhi. Code: `src/options`. Output folder: `data/processed/options/`.

Status: built from OptionMetrics on WRDS for the 10 pilot stocks, every earnings event in `earnings_events` (280, announced Feb 2018 to Feb 2025). Column names were checked on WRDS with `src/options/probe.py` on Nov 29 before the pull was written.

Raw pull (`make options-pull`, needs WRDS login and Duo), per year 2018 to 2025 in `data/raw/options/wrds/`:

| File | Source table | What is kept |
| --- | --- | --- |
| optionm_secprd_<year> | optionm.secprd<year> | Every trading day: close, return, volume. Also the trading calendar. |
| optionm_stdopd30_<year> | optionm.stdopd<year> | Every trading day, the 30 day standardized option (call and put) |
| optionm_opprcd_window_<year> | optionm.opprcd<year> | Only dates within 21 calendar days of an announcement, 1 to 60 days to expiry, abs(delta) 0.35 to 0.65 |

Securities are chosen by the primary OptionMetrics secid in `security_links` valid on the announcement date, never by ticker.

## option_event_window.csv

Fact. One row per permno, fiscal quarter (`period_end`) and trading day relative to the event (`rel_day`, -10 to +10). 280 events x 21 days = 5,880 rows.

Join keys: `permno` and `period_end` to `earnings_events`; `permno` and `date` to `stock_daily`.

Day 0 is the first trading session that can react to the news: the announcement date for BMO (or DURING), the next trading day for AMC. An event with UNKNOWN timing keeps one row with `status = no_timing` and no `rel_day`. None in the current build.

| Column | Meaning |
| --- | --- |
| permno, period_end | The earnings event, as in earnings_events |
| rel_day | Trading days from day 0, -10 to +10 |
| date | The trading day |
| day0_date | Day 0 of this event |
| final_date, final_timing | Announcement date and BMO/AMC from earnings_events |
| secid | OptionMetrics secid used |
| close, ret | Stock close and daily return from optionm.secprd |
| iv30_call, iv30_put, iv30 | 30 day standardized at-the-money implied vol, call, put and their mean |
| n_quotes | Near-the-money quotes used for the spread: abs(delta) 0.40 to 0.60, 7 to 60 days to expiry, bid > 0, offer > bid |
| med_rel_spread | Median of (offer - bid) / mid across those quotes. Half of it is the cost of one trade compared with a midpoint fill. |
| opt_volume | Contracts traded in those quotes that day |
| status | ok, no_iv, no_quotes, no_iv_no_quotes, no_timing. All 5,880 rows are ok in the current build. |

Point in time: everything on a row was known at that day's close. `final_timing` is the reported time of the announcement, which is public once the release is out.

## so_what_summary.md and docs/figures/so_what_earnings_options.png

Built by `make options-so-what`: implied vol drop, stock move and spreads by day around the event, split by BMO and AMC, with a table per company and the caveats.

Known limits: only 10 large, liquid stocks. Every AMC company in the pilot is a tech name, so the BMO vs AMC split is also a sector split. Option data is kept around events only, not for every day.
