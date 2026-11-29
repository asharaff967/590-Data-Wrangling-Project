# Contract: earnings

Owner: Abhi. Code: `src/earnings`. Output folder: `data/processed/earnings/`.

Status: built from the WRDS pilot pulls and SEC EDGAR for 10 tickers, fiscal periods 2018 to 2024. Companies are mapped to CRSP permno through `data/processed/integration/security_links.csv`, never through ticker alone.

## earnings_dates_compare.csv

One row per permno and fiscal period. Compares the Compustat report date with the I/B/E/S announce date. Compustat rows map to permno by gvkey, I/B/E/S rows by the I/B/E/S ticker (FBK for META, CHL for JPM), both on the date.

Join keys: `permno` and `period_end`.

| Column | Meaning |
| --- | --- |
| permno | CRSP permno. Empty when no link was found, and the row is kept. |
| ticker | Pilot ticker, or the source's own ticker when there is no permno |
| gvkey | Compustat company id |
| fyearq, fqtr | Compustat fiscal year and quarter |
| period_end | Fiscal period end date |
| rdq | Compustat report date of quarterly earnings. No time of day. |
| ibes_ticker | I/B/E/S ticker |
| ibes_period_end | I/B/E/S period end, can differ from period_end by a few days |
| ibes_anndats | I/B/E/S announce date |
| ibes_time_s | I/B/E/S announce time as seconds since midnight, US Eastern (assumed, to verify) |
| ibes_timing | BMO, DURING, AMC, UNKNOWN, or NO_IBES when there is no I/B/E/S row |
| diff_days | rdq minus ibes_anndats in days |
| status | same_day, off_by_one_day, differs_by_more, compustat_only, ibes_only, neither |

## edgar_earnings_8k.csv

One row per Form 8K filing with Item 2.02 (earnings results), from SEC EDGAR. CIKs come from security_links with their dates. Filings are searched until 120 days after the window ends, because a quarter is announced after it closes. Item 2.02 is not one filing per quarter: TSLA files several a quarter.

Join keys: `ticker`, `cik`, `filing_date`.

| Column | Meaning |
| --- | --- |
| ticker, cik | Ticker and SEC CIK |
| accession | EDGAR accession number |
| filing_date | Filing date |
| accepted_et | When EDGAR accepted the filing, US Eastern |
| edgar_timing | BMO, DURING, AMC from accepted_et. A noisy clue, the filing can lag the press release. |
| items | 8K item numbers |
| url | Link to the primary document |

## edgar_releases.csv

Owner: Xueyun. Code: `src/earnings/releases.py` (`make earnings-releases`). One row per row of `edgar_earnings_8k.csv`, none dropped. The press release text for the LLM step.

Join key: `accession`.

| Column | Meaning |
| --- | --- |
| ticker, cik, accession, filing_date, accepted_et, edgar_timing | Copied from edgar_earnings_8k.csv |
| exhibit_type | EDGAR type of the exhibit we used, normally EX-99.1. Empty when none was found. |
| exhibit_url | Link to that exhibit |
| status | ex99_1 (found EX-99.1), other_ex99 (no EX-99.1, used the first other EX-99, check by hand), no_ex99 (filing has no EX-99 exhibit), fetch_error (SEC request failed) |
| n_chars | Length of the plain text |
| text_path | Plain text of the release, relative to the repo root: `data/processed/earnings/releases_text/<accession>.txt` |
| error | The SEC error message for fetch_error rows |

## earnings_events.csv

Fact. One row per permno and fiscal quarter, the final earnings table. Built by `make earnings-events` from earnings_dates_compare.csv, edgar_earnings_8k.csv and, once it exists, llm_timing.csv.

Join keys: `permno` and `period_end`. Rows of earnings_dates_compare.csv with no permno are left out.

| Column | Meaning |
| --- | --- |
| permno, period_end, fyearq, fqtr | Company and fiscal quarter |
| rdq, ibes_anndats, ibes_timing | Copied from earnings_dates_compare.csv |
| edgar_accession, edgar_accepted_et, edgar_timing | The first earnings 8K of the same permno filed from 1 day before to 3 days after final_date. Each filing is used once. |
| edgar_agrees_with_ibes | True when the EDGAR and I/B/E/S time buckets match. Empty when either is unknown. |
| llm_date, llm_timing | From llm_timing.csv, joined on accession |
| llm_status | pending (no llm_timing.csv yet), extracted, not_extracted, no_filing |
| final_date | The earlier of rdq and ibes_anndats |
| date_source | both_agree, compustat_earlier, ibes_earlier, compustat_only, ibes_only |
| final_timing | BMO, DURING, AMC or UNKNOWN |
| timing_source | ibes when its time is known and on final_date, else edgar_acceptance when the filing is on final_date, else none |
| status | Compustat and I/B/E/S agreement, from earnings_dates_compare.csv |

## llm_timing.csv (input expected from the LLM step)

One row per EDGAR filing the LLM read. earnings_events.csv joins it on `accession` and stops if a column is missing.

| Column | Meaning |
| --- | --- |
| accession | EDGAR accession number, as in edgar_releases.csv |
| llm_date | Announcement date the LLM read from the release, YYYY-MM-DD |
| llm_timing | BMO, DURING, AMC or UNKNOWN |
