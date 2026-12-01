# Contract: integration

Owners: Abhi and Loki. Code: `src/integration`. Output folder: `data/processed/integration/`.

Status: built from the WRDS pilot pulls (10 tickers). `make all` rebuilds every table below from data/raw.

## security.csv

Dimension. One row per permno: the CRSP permno that held each pilot ticker on the anchor date (default 2024-06-28, `ANCHOR=` in make).

| Column | Meaning |
| --- | --- |
| permno | CRSP permanent security id, the hub key |
| pilot_ticker | Label from config/universe.csv |
| comnam | CRSP company name on the anchor date |

## security_links.csv

Dimension. One row per permno, ID type, ID value and valid-from date. Every other provider's ID with the dates it was valid.

Join rule: use `is_primary = 1` rows whose `valid_from <= date <= valid_to` (an empty `valid_to` is still valid). The build stops if one permno has two primary IDs of one type on the same date, so this join never doubles a row.

| Column | Meaning |
| --- | --- |
| permno | CRSP permno |
| id_type | ticker (CRSP), secid (OptionMetrics), gvkey (Compustat), ibes_ticker (I/B/E/S), cik (SEC) |
| id_value | The ID, as text. gvkey is 6 digits, cik is 10 digits, both zero padded. |
| valid_from, valid_to | Dates the link was valid. Back to back rows of the same ID are merged. |
| score | Link score from wrdsapps.opcrsphist or ibcrsphist, 1 is best. Empty for other types. |
| is_primary | 1 for the link to use. A link that overlaps a better one (lower score, or a primary Compustat link) is 0. |
| source | Table the link came from |
| flags | overlaps_better_link, weak_score |

CIK: comp.company only holds today's CIK, so `config/cik_history.csv` overrides it where the CIK changed. XOM filed as Exxon Mobil Corp (0000034088) and only became ExxonMobil Holdings Corp (0002115436) in mid 2026.

Known cases: META held its ticker only from 2022 (FB before) and the ticker META belonged to an ETF in 2021 and to Metatec until 2002. JPM has a second, weak OptionMetrics secid (107693, score 5) until 2019-06-12, which is not primary.

## group2_options_dataset.sqlite

The delivered database, built by `make integration-db` from `src/integration/schema.sql`. Tables: security, security_links, earnings_events, option_event_window and option_quotes (from the options area, see options.md), and stock_daily once the stocks area has written `data/processed/stocks/<start>_<end>/stock_daily.csv`. Option data is kept for trading days -10 to +10 around each earnings event, not for every day. The build stops if a row count differs from its CSV, a key is duplicated, or a fact row points to a permno not in security. Example queries are in `src/integration/queries.sql` and run on every build.

## crosswalk_asof.csv

A quick look at the links on one date. Other areas should use security_links.csv instead.

One row per pilot ticker that had a common stock permno on the as of date. CRSP permno is the hub, every other ID is attached through a dated link table.

Join key: `permno`.

| Column | Meaning |
| --- | --- |
| ticker, permno, comnam | CRSP ticker, permno and company name on the as of date |
| secid | OptionMetrics security id, from the OptionMetrics CRSP link |
| secid_score | Link match score, 1 is best. Anything above 1 is flagged. |
| gvkey | Compustat id, from the CRSP Compustat link, primary links first |
| ibes_ticker, ibes_score | I/B/E/S ticker and link score |
| cik | SEC CIK, from the Compustat company table |
| as_of | The date the join was made |
| flags | Semicolon list: no_secid, no_gvkey, no_ibes, no_cik, weak_secid_match, weak_ibes_match, multiple_secid, multiple_gvkey, multiple_ibes |

Rows with flags need a human look before the crosswalk is trusted.

