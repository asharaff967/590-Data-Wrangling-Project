# AI workflow log

Graded on candor and specificity. Add an entry at each stage. For every entry answer the three questions: how AI supported us, how it failed us (half truths, buggy code, wrong claims about the data), and how it extended us (something we could not have done alone).

| Date | Stage | Supported | Failed | Extended |
| --- | --- | --- | --- | --- |
| Oct 6 | Setup | Drafted the repo scaffold, WRDS and EDGAR scripts, and offline tests | WRDS table and column names were written from memory and not yet run against WRDS. Verify with `make access`. | Not yet |
| Nov 3 | EDGAR press releases (Xueyun) | Wrote `src/earnings/releases.py` and its tests: finds Exhibit 99.1 on each filing index page and converts it to text. Checked the page layout on 12 real filings before writing the parser. | Its first regex probe of the index pages silently missed most EX-99.1 rows; it switched to a real HTML parser after the output looked implausible. A test it wrote encoded the sample bytes wrongly. Assuming every release is EX-99.1 was false: JNJ (2004 to 2008) files it as EX-99.15 and PG (2004 to 2009) as EX-99, so 102 of 773 rows rely on the fallback and carry status other_ex99. | Ran all 773 filings and surfaced cases to check by hand: 3 AAPL 8Ks with no exhibit, and JNJ filings whose exhibit is only a sales table (2007-04-18, 2019-10-23). |
| Nov 29 | ID links, earnings events, database (Abhi) | Wrote `security_links.py`, `events.py`, `build_db.py`, `schema.sql` and their tests. Moved the earnings comparison and EDGAR to permno and dated CIKs. `make all` now rebuilds the database. | Its first CIK override for XOM produced an empty date range on an old 1950s Compustat link. The overlap check it had written caught it. A backup of the old EDGAR filing list silently failed, so the 2004 to 2025 version was overwritten (rebuildable). The professor's Capital IQ suggestion: key developments are not in our subscription (permission denied for schema ciq_keydev), only transcript details and the gvkey link open. | Found that the ticker META belonged to an ETF in 2021, that JPM has a second weak OptionMetrics secid until 2019, and that XOM's CIK changed in 2026, all from the raw link tables. After re-pulling by permno and I/B/E/S ticker, all 280 quarters (10 companies x 28) have both dates and they agree on the day in every one, including META's FB years. EDGAR acceptance time agrees with the I/B/E/S time bucket on 80.0% of the 280, mostly because PG and JPM file their 8K around 11 am after releasing before the open. |
| Nov 29 | Options around earnings, so what result (Abhi) | Wrote `src/options` (pull, event window, figure) and its tests, added `option_event_window` to the database and a query. Before writing the pull it had us run a probe that printed the real OptionMetrics column names, so nothing was written from memory. | The first figure title said spreads widen on day 0, which the data does not show for AMC events (they peak on day -1). Its axis labels rounded to whole percents and printed 4% twice. Both caught by looking at the rendered figure, not by tests. Its test fixture calendar was too short for day -10, which the test caught. | Turned the timing work into a result: for after-the-close events the announcement date is day -1, and on it the stock moves 1.8% on average against 6.1% on the real reaction day, with 30 day IV still at 43.5% before falling to 35.0%. A backtest dating AMC events on the announcement date misses the move and the vol drop. Midpoint fills miss about 2.5% (AMC) to 5% (BMO) of the option premium on a round trip around the event. |

## Assumptions to verify

* I/B/E/S announce times (anntims) are US Eastern. Check the WRDS I/B/E/S documentation.
* A time of 00:00:00 means the time was not captured. Check against the raw data.
* EDGAR acceptance time is when the SEC received the filing, which can be later than the press release.

## Required LLM enrichment step

Press release extraction of announcement date and before open or after close.

* Model and prompt:
* Sample size validated by hand:
* Agreement rate:
* Errors caught:
* API cost so far:

## Accountability statement

We reviewed, understand and can defend everything in this repository.
