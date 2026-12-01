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

## option_quotes.csv

Fact. One row per option quote on a trading day of an event window: the quotes behind `option_event_window`. 423,084 quotes in the current build, 262,932 of them used for the spread.

Join keys: `permno`, `period_end` and `rel_day` to `option_event_window`; `permno` and `date` to `stock_daily`. A quote is identified by `(permno, period_end, rel_day, optionid)`.

Only quotes on the trading days of a window are kept, so quotes from the wider 21 calendar day pull that fall outside the 21 trading days are dropped. The pull keeps |delta| 0.35 to 0.65 and 1 to 60 days to expiry. `used_in_spread` marks the quotes that enter `med_rel_spread`, so the spread can be recomputed or the filter changed. The build checks that the median of the used quotes equals `med_rel_spread` (in a test).

| Column | Meaning |
| --- | --- |
| permno, period_end, rel_day, date | The event and the trading day, as in option_event_window |
| optionid | OptionMetrics contract id |
| exdate, dte | Expiry date and calendar days from date to exdate |
| cp_flag | C call, P put |
| strike_price | Strike in 1000ths of a dollar, as OptionMetrics stores it (172500 is 172.50 dollars) |
| best_bid, best_offer | Closing bid and offer, dollars |
| volume, open_interest | Contracts traded that day, open interest |
| impl_volatility, delta | OptionMetrics implied volatility and delta of the quote |
| rel_spread | (best_offer - best_bid) / mid, empty when mid is 0 |
| used_in_spread | 1 when |delta| 0.40 to 0.60, dte 7 to 60, best_bid > 0 and best_offer > best_bid. These make up `n_quotes` and `med_rel_spread`. |

Point in time: everything on a row was known at that day's close. `final_timing` is the reported time of the announcement, which is public once the release is out.

## so_what_summary.md and docs/figures/so_what_earnings_options.png

Built by `make options-so-what`: implied vol drop, stock move and spreads by day around the event, split by BMO and AMC, with a table per company and the caveats.

Known limits: only 10 large, liquid stocks. Every AMC company in the pilot is a tech name, so the BMO vs AMC split is also a sector split. Option data is kept around events only, not for every day.

## option_event_straddle.csv

Fact. One row per permno, fiscal quarter and trading day (-10 to +10), same grain and keys as option_event_window.

The at-the-money straddle of each event, chosen on day -1 (the last close before the news): the first expiry after day 0, then the strike nearest the stock close that has both a call and a put quoted. The two contracts are then pulled by OptionMetrics `optionid` (`make options-straddle-pull`, raw `optionm_straddle_<year>`), so the same straddle is priced on every day and never drops out after a big move. All 280 events have a straddle, expiring 1 to 7 days after day 0, strike within 0.8% of the close.

| Column | Meaning |
| --- | --- |
| exdate, strike | Expiry and strike of the pair (strike in dollars, OptionMetrics stores it times 1000) |
| call_optionid, put_optionid | OptionMetrics contract ids |
| call_bid, call_offer, call_iv, call_volume, call_cfadj | The call that day (put_* the same for the put) |
| straddle_bid, straddle_offer, straddle_mid | Call plus put |
| close, ret, final_timing | As in option_event_window |
| status | ok, not_quoted, zero_bid, expired (date after exdate), split_adjusted (cfadj differs from day -1, so prices are not comparable). Days -2 to 0 are ok for all 280 events. |

## trades_summary.md and docs/figures/trade_*.png

Built by `make options-trades`: a short straddle sold at the day -1 close and bought back at the day 0 close, at midpoint and at real fills (sell at the bid, buy at the offer), compared with the naive dating of AMC events (day -2 to -1); the cost waterfall; and the implied move (straddle / stock price on day -1) against the actual day 0 move.
