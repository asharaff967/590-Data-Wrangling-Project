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

## llm_timing.csv

Owner: Xueyun. Code: `src/earnings/llm_extract.py`. Paid step `make earnings-llm-pull` (Anthropic Message Batch, raw answers in data/raw/earnings/llm, committed to git), offline step `make earnings-llm` (part of make all, skips with a message when there are no raw answers).

One row per row of `edgar_releases.csv`, none dropped. earnings_events.csv joins it on `accession` and uses only accession, llm_date and llm_timing. The model sees only the release text, not the EDGAR filing time, so it is an independent source.

Join key: `accession`.

| Column | Meaning |
| --- | --- |
| accession, ticker, filing_date | Copied from edgar_releases.csv |
| llm_date | Date the release was issued, as stated in its text, YYYY-MM-DD. Empty when the text gives no date. |
| llm_timing | BMO, DURING, AMC or UNKNOWN, relative to 9:30 to 16:00 US Eastern on llm_date |
| timing_basis | explicit_time (the text states the release time), conference_call (inferred from a same day call: before 12:00 ET means BMO, so a 9:30 ET call is BMO; 16:00 ET or later means AMC), none |
| call_time_et | Start of that same day call in US Eastern, HH:MM. Empty when none. A call time, not a release time: do not pass it to `classify_timing`, which treats 9:30 as DURING. |
| is_earnings_release | False for releases that are not results, for example TSLA delivery figures |
| evidence | Short quotes from the release that support the answer, for the hand check |
| extract_status | extracted, no_date (answered but the text gives no date), refused, truncated, parse_error, invalid_value, api_errored, api_expired, api_canceled, no_text, not_sent |
| model, prompt_version | Which model and prompt produced the answer |

## llm_calls.csv

One row per paid API call (pilot and batch), for the cost record in docs/ai_log.md.

| Column | Meaning |
| --- | --- |
| accession, mode, model | Release, pilot (live call) or batch, model id |
| input_tokens, output_tokens | From the API usage field. Output includes the model's thinking. |
| cost_usd | At the prices in llm_extract.py, half price for batch calls |
