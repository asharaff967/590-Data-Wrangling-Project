# AI workflow log

## Oct 23: second pre-submission review

* Supported: reviewed all 19 proposed files, including Notebook metadata and
  source cells, fictional test fixtures, exclusion rules, and documentation.
  Checked for data/evidence files, embedded outputs, credentials and private
  account paths; only aggregate results and public repository attribution are
  intended for submission.
* Failed: the fresh-Notebook bootstrap changed the working directory but did not
  explicitly add the project root to `sys.path`. An isolated startup reproduced
  `ModuleNotFoundError: No module named 'src'`. The README also retained a blanket
  claim that live WRDS access had not been verified, contradicting the stocks
  validation summary.
* Extended: fixed the bootstrap and reproduction example, corrected the README's
  scope, and added three local regression cases for launch paths and refusing to
  rebuild over existing output. The audit algorithm is unchanged. The final local
  suite passed 55 tests; the historical WRDS run still records 35 tests, since
  these new Notebook tests have not been run there. No cloud files, commits,
  pushes or PRs were changed during this review.

## Oct 23: verified WRDS execution and source-only handoff

* Supported: restored the WRDS session paths, verified and installed the source
  bundle, ran 35 fictional stocks tests, and executed the complete history audit
  on WRDS. Compared it with saved Notebook evidence: 12 checks passed, including
  exact parsed values in seven corresponding tables. Wrote an aggregate result
  summary for team review; the data and audit files stay on WRDS.
* Failed/limits: earlier documentation still described the new run as pending
  and was updated after direct verification. Browser/Kernel reconnection delayed
  execution; the task was submitted only after the session recovered. The old
  Notebook build cell could overwrite processed outputs on rerun, so the source
  template now stops when that output directory exists. The standalone build
  remains an explicit rebuilding command. The pandas warning remains a runtime
  compatibility limitation, and a successful audit does not resolve quote causes,
  survivorship bias, or final dataset integration.
* Extended: recorded fresh source counts and first observations, retained all
  56 pre-existing data/audit file hashes, and stored the comparison separately
  from the completed run manifest. Prepared source/doc changes and a file-level
  review inventory without uploading licensed records. The previous entries
  below describe what was known at those earlier stages; this entry supersedes
  their pending cloud-verification status. No commit, push, PR or paid enrichment
  API call was made in this stage. Team review and commit attribution remain
  with the students.

## Oct 23: repeatable stocks history audit scripts (merged in PR #4)

* Supported: translated the user's successful WRDS notebook sequence into input
  validation, quote policy/sensitivity, missing-return source evidence, calendar
  reconciliation, and a per-run manifest. Cloud results remain user-reported;
  local validation uses fictional records, not licensed samples.
* Failed/limits: notebook variables and hardcoded expected counts were not a
  repeatable pipeline; the previous build replaces processed files. The new
  stage reads existing outputs instead. pandas 2.2.3 on Python 3.14 can emit a
  known assignment warning; optional narrow suppression is not a compatibility fix.
* Extended: isolated output directories, frozen evidence replay without WRDS,
  source-count drift detection, preservation hashes and failure records. Added
  ignore rules for nested stocks data roots before any future GitHub handoff.
  No push, commit, live local WRDS connection or paid enrichment API call.

Graded on candor and specificity. Add an entry at each stage. For every entry answer the three questions: how AI supported us, how it failed us (half truths, buggy code, wrong claims about the data), and how it extended us (something we could not have done alone).

| Date | Stage | Supported | Failed | Extended |
| --- | --- | --- | --- | --- |
| Oct 6 | Setup | Drafted the repo scaffold, WRDS and EDGAR scripts, and offline tests | WRDS table and column names were written from memory and not yet run against WRDS. Verify with `make access`. | Not yet |
| Oct 22 | Stocks pilot (merged in PR #4) | Adapted Loki's input-preserving checker to daily CRSP, added bounded WRDS pulls, dated names/membership, row provenance and offline tests | Initial test fixture reused a daily key while expecting no duplicate flag; corrected the fixture. Initial pytest temp directory was inaccessible; used the task workspace. Live WRDS schemas and this user's permissions remain unverified. | Added raw checksums and incomplete-run rejection; kept source missing codes, negative CRSP prices and historical rename/membership boundaries distinct from corrupt observations. No paid enrichment API was used. |
| Nov 3 | EDGAR press releases (Xueyun) | Wrote `src/earnings/releases.py` and its tests: finds Exhibit 99.1 on each filing index page and converts it to text. Checked the page layout on 12 real filings before writing the parser. | Its first regex probe of the index pages silently missed most EX-99.1 rows; it switched to a real HTML parser after the output looked implausible. A test it wrote encoded the sample bytes wrongly. Assuming every release is EX-99.1 was false: JNJ (2004 to 2008) files it as EX-99.15 and PG (2004 to 2009) as EX-99, so 102 of 773 rows rely on the fallback and carry status other_ex99. | Ran all 773 filings and surfaced cases to check by hand: 3 AAPL 8Ks with no exhibit, and JNJ filings whose exhibit is only a sales table (2007-04-18, 2019-10-23). |
| Nov 29 | ID links, earnings events, database (Abhi) | Wrote `security_links.py`, `events.py`, `build_db.py`, `schema.sql` and their tests. Moved the earnings comparison and EDGAR to permno and dated CIKs. `make all` now rebuilds the database. | Its first CIK override for XOM produced an empty date range on an old 1950s Compustat link. The overlap check it had written caught it. A backup of the old EDGAR filing list silently failed, so the 2004 to 2025 version was overwritten (rebuildable). The professor's Capital IQ suggestion: key developments are not in our subscription (permission denied for schema ciq_keydev), only transcript details and the gvkey link open. | Found that the ticker META belonged to an ETF in 2021, that JPM has a second weak OptionMetrics secid until 2019, and that XOM's CIK changed in 2026, all from the raw link tables. After re-pulling by permno and I/B/E/S ticker, all 280 quarters (10 companies x 28) have both dates and they agree on the day in every one, including META's FB years. EDGAR acceptance time agrees with the I/B/E/S time bucket on 80.0% of the 280, mostly because PG and JPM file their 8K around 11 am after releasing before the open. Superseded on Dec 1: the clean rebuild from raw gives 280 of 280 (JPM's 8Ks are accepted around 6:47 am ET, before the open), so the 80% is no longer reproduced; see the Dec 1 row by Nils. |
| Nov 29 | Options around earnings, so what result (Abhi) | Wrote `src/options` (pull, event window, figure) and its tests, added `option_event_window` to the database and a query. Before writing the pull it had us run a probe that printed the real OptionMetrics column names, so nothing was written from memory. | The first figure title said spreads widen on day 0, which the data does not show for AMC events (they peak on day -1). Its axis labels rounded to whole percents and printed 4% twice. Both caught by looking at the rendered figure, not by tests. Its test fixture calendar was too short for day -10, which the test caught. | Turned the timing work into a result: for after-the-close events the announcement date is day -1, and on it the stock moves 1.8% on average against 6.1% on the real reaction day, with 30 day IV still at 43.5% before falling to 35.0%. A backtest dating AMC events on the announcement date misses the move and the vol drop. Midpoint fills miss about 2.5% (AMC) to 5% (BMO) of the option premium on a round trip around the event. |
| Nov 30 | Stocks membership coverage and integration (Loki) | AI helped query dated CRSP membership by PERMNO and prepare the annual coverage figure. | The initial full-window difference also counted nine securities first observed after the June 30, 2024 anchor. Separating the lookback at the anchor corrected the denominator. | The historical roster showed that a June-only selection misses 464 of 967 securities observed through the anchor. The detailed stock-day audit remains scoped to ten securities. |
| Dec 1 | Stocks default window (Loki) | AI traced the missing June manifest to the Make defaults and checked the historical run record. | Changing the end date alone would also change the date used to resolve the ten ticker labels. | Kept the June 30, 2024 anchor for the audited history and documented the pull and SQLite row-count check. All 51 stock tests passed with fictional inputs. |
| Nov 29 | LLM press release extraction (Xueyun) | Wrote `src/earnings/llm_extract.py` and its tests: a 5 release live pilot to measure the real cost, then one Message Batch of all 335 releases at half price, raw answers kept in data/raw/earnings/llm and an offline build to `llm_timing.csv`. Rebuilt the 2018 to 2024 EDGAR list without WRDS (SEC ticker file for 9 CIKs, `config/cik_history.csv` for XOM) and got the same 335 filings as the WRDS path. Read all 30 sampled releases against the model's answers. | The model misses a same day call when the release gives it with a date instead of "today" ("conference call beginning at 2:00 p.m. PT on April 28, 2021"): 38 results releases with such a call (28 AAPL, 10 TSLA) came back UNKNOWN, some even with call_time_et 17:00 filled in. One AAPL release was called DURING because 2:00 p.m. PT was read as Eastern. Two AAPL calls spent the whole 4,000 token limit thinking and returned truncated. Its first cost guess (about $3 for the batch) was too low because financial tables are token heavy; the pilot measured $4.29 and the batch came to $4.17, so the whole step used $4.29 of our $5 budget. Claude itself misread one TSLA call time (3:30 p.m. PT) as an error during the check before rereading the text. | Every one of the 200 releases where the model gave a time agrees with the EDGAR acceptance time bucket except that DURING one (199 of 200), from the text alone. It flagged the 32 TSLA delivery updates and 1 AAPL guidance letter as not results, and found that WMT and PG releases state no time of day at all, so for those the time can only come from I/B/E/S or EDGAR. |
| Nov 30 | Straddle use cases priced with real quotes (Abhi) | Wrote `src/options/straddle.py` (choose the at-the-money call and put on day -1, pull them by optionid, price them every day) and `trades.py` (naive vs correct dating, cost waterfall, implied vs actual move), with tests and a SQL query that reproduces the numbers. | Two things it got wrong before the checks: its first trade comparison gave BMO events a naive trade, but for BMO the announcement date is day 0, so naive and correct are the same trade. And the first waterfall cut its labels off at the top. A WMT 3 for 1 split changed two contracts' strikes inside the pull range; it added a split_adjusted status instead of assuming none fell in a window (none did). | Real quotes reversed the conclusion of the 30 day IV proxy used in the draft deck (+7.2 vol points, 93% profitable). Priced as a real short straddle, the AMC trade loses 3.2% of the premium on average after costs, and the spread takes the whole edge for BMO names. Naive dating shows +1.4% because that trade never holds through the news. |
| Dec 1 | Documentation, clean rebuild and Box package (Nils) | Used Claude Code to resolve the `.gitignore` conflict and merge PR #8 (109 tests passed); add the `option_quotes` table (PR #12: 423,084 quotes, and a test shows the flagged quotes reproduce the window spread on all 5,880 rows); rebuild the whole dataset from raw in a clean clone with my WRDS login (five Duo pushes; all seven table counts matched, 116 tests passed, 68.7 MB); write the datasheet and decision brief and check each number against Abhi's figures; stage the Box files and check that the repo zip holds no credentials. | A first use case measured the change in 30 day implied vol and showed the correctly dated trade earning +7.2 vol points (93% profitable). Abhi's straddle backtest with real quotes reversed it (-3.2% of the premium), because the proxy ignored the stock move. The datasheet first repeated the handoff's 80% EDGAR agreement, but the clean rebuild gives 280 of 280, so the datasheet now reports the rebuilt figure. It also mixed MB and MiB for the database size (66 vs 69 MB). The first deck draft had overlapping labels and a legend with the wrong colour, found only by rendering it in PowerPoint. | The rebuild on a second machine confirmed every count and the straddle numbers in Abhi's handoff. It showed that the quote table drops contracts that move out of the delta range, the bias Abhi's straddle table avoids by following fixed contracts. It also exposed the EDGAR mismatch and let us settle two of the three open assumptions with data. |
| Dec 1 | EDGAR time check, demo and final deck (Abhi) | Claude Code compared the 8-K acceptance time in Abhi's build with the Accepted time on every filing's EDGAR index page, built the presentation demo notebook and updated the final deck. | The 224 of 280 EDGAR agreement that Abhi's handoff reported came from raw SEC submissions files on Abhi's laptop that give AAPL, JPM, META and PG times 4 to 5 hours late (exactly the UTC offset); Claude had explained the 56 misses as JPM and PG filing around 11 am without checking the index pages. | Against the index pages all 280 agree, the same as Nils's clean rebuild, so the cause of the 224 vs 280 difference is now known. The final timing (I/B/E/S) and every result are unaffected. The four raw files should be downloaded again before the next rebuild on that laptop. |

## Assumptions to verify

* I/B/E/S announce times (anntims) are US Eastern. Check the WRDS I/B/E/S documentation. Supported by the data on Dec 1, not yet checked against the documentation: the I/B/E/S before-open and after-close buckets match the EDGAR acceptance buckets (converted to US Eastern) on all 280 events.
* A time of 00:00:00 means the time was not captured. Check against the raw data. Checked on Dec 1: none of the rows of earnings_dates_compare.csv has a time of 0, and none of the 280 events has an UNKNOWN or missing I/B/E/S time, so the assumption never mattered for our events.
* EDGAR acceptance time is when the SEC received the filing, which can be later than the press release.

## Required LLM enrichment step

Press release extraction of announcement date and before open or after close.

* Model and prompt: `claude-sonnet-5-5`, effort low, JSON schema output, prompt v1 in `src/earnings/llm_extract.py` (SYSTEM). The model sees only the release text, not the EDGAR filing time. Timing is BMO, DURING or AMC against 9:30 to 16:00 Eastern: from a stated release time if there is one, else from a same day call (before 12:00 ET means BMO, 16:00 ET or later means AMC), else UNKNOWN. A call at 9:30 ET or earlier therefore gives BMO: the release comes out before its call, so it is before the open. This differs on purpose from `src/common/timing.py`, where a release time of exactly 9:30 is DURING. That function takes a release time, never a call time, so call_time_et must not be passed to it (XOM 2020-01-31 and 2021-10-29 have an 8:30 CT = 9:30 ET webcast and are BMO by this rule).
* Releases with no time at all: PG 2023-04-21 and WMT 2018-11-15, 2021-02-18, 2021-05-18 in the sample were searched for a.m., p.m., ET, CT, webcast and conference call, in both our text and the raw SEC HTML. None appears and each file ends with the closing tables, so UNKNOWN is correct, not text the model missed. WMT and PG publish call times outside this exhibit.
* Coverage: 335 releases (10 tickers, 2018 to 2024 window plus 120 days for Q4 filings). 298 extracted, 35 with no date in the text (29 TSLA, mostly delivery updates without a dateline), 2 truncated. Timing: 119 BMO, 80 AMC, 1 DURING, 135 UNKNOWN.
* Sample size validated by hand: 30, drawn at random with seed 590 (`python -m src.earnings.llm_extract sample`). Sheet with quotes and links: `docs/llm_hand_check.csv`. Each row was first read against the release text by Claude, then opened and confirmed by Xueyun.
* Agreement rate: date 30 of 30 (100%), timing 29 of 30 (96.7%), both 29 of 30 (`python -m src.earnings.llm_extract score`). Against EDGAR acceptance on all 335: 199 of the 200 releases with a BMO, DURING or AMC answer fall in the same bucket.
* Errors caught: in the sample, AAPL 2021-04-28 answered UNKNOWN for a 2:00 p.m. PT call on the release date (should be AMC). The same pattern outside the sample: 38 results releases with a dated same day call left UNKNOWN (28 AAPL, 10 TSLA), 1 AAPL release called DURING (2019-07-30, should be AMC), 2 AAPL answers truncated at the token limit. The random sample of 30 holds only 2 AAPL releases, so it understates this one systematic error; the full count comes from checking every UNKNOWN results release for a call time in its text. Not fixed: a rerun of the 39 would need a changed prompt, and we report the v1 output as is.
* API cost: $4.2922 in total for 340 paid calls (3,970,937 input and 52,069 output tokens): pilot of 5 live calls $0.1218, batch of 335 calls $4.1704 at half price. Per call costs are in `data/processed/earnings/llm_calls.csv`.

## Accountability statement

We reviewed, understand and can defend everything in this repository.

## Oct 23: live seed-resolution failure and correction

* Supported: read actual candidate name intervals returned by the user; distinguished expired candidates from active ones.
* Failed: the first resolver required uniqueness over all historical ticker uses, blocking valid JPM and META selections. Local fixtures had not covered a reused label with non-overlapping dates.
* Extended: added explicit universe_asof selection and manifest provenance, retained rejection of concurrent ambiguity, and tested date boundaries, bad dates and rename history. The old incomplete raw run is preserved; retry uses a separate data root. No push or paid enrichment API call.


## Oct 28: stocks code organization cleanup

* Supported: located the unchanged local/GitHub `loki/stocks-pilot-audit` version,
  consolidated duplicated raw-run checks in the stocks area, and moved pure
  historical dataframe checks out of run/evidence management. Preserved public
  imports, CLI commands, SQL and data-quality rules.
* Failed: initially interpreted the request as the independent Audible project.
  Its unmerged draft PR was closed after Loki clarified the group project and
  explicitly selected stocks only. No Audible changes were merged. The stocks
  cleanup itself made no change to other members' area code.
* Extended: all 38 existing stocks tests remain passing; six focused cases cover
  both raw-input consumers and multi-year CSV line provenance. The full offline
  suite passes 61 tests. Twelve fictional build/audit CSVs and the quality summary
  match the pre-refactor version byte for byte; only source-code hash metadata
  changes. These software checks are not a new WRDS or independent human audit.
* Scope and ownership: no actual market records, saved WRDS audit evidence,
  credentials or Trading data were read or modified. No paid API calls were made.
  The code, student review and commit ownership remain with the stocks area;
  this cleanup is local, uncommitted and not pushed.


## Oct 28: rebuild policy and read-only WRDS check preparation

* Supported: separated regeneration of processed tables from retention of the
  existing source/audit snapshot. Documented that offline commands may still
  write, and that the current build CLI retains its overwrite behavior.
* Failed: earlier local tests alone did not exercise a strictly read-only
  comparison against complete saved audits. Added a check-only evidence path
  rather than treating a writing replay as safe for the current instruction.
* Extended: reused one in-memory calculation for both audit modes; verified all
  saved output hashes and compared eight CSVs/quality summary without writes.
  The 67-test suite blocks write/build/query calls in read-only checks; twelve
  fictional CSVs remain byte-identical to the original branch. A changed table
  with a rewritten manifest hash is still detected by recomputation.
* Boundaries: no actual WRDS input/evidence, real data or PBIX was accessed or
  changed. No live query, paid API call, commit or push. The source-only review
  package is for extraction into a new code directory. WRDS runtime validation
  and student confirmation remain pending; the first teaching step checks only
  directory and interpreter metadata.


## Oct 28: user-run WRDS read-only verification completed

* Supported: guided Loki through path verification, source ZIP checksums,
  isolated code/dependency extraction, a fresh test subprocess, input-only
  validation and the saved-audit comparison while retaining --check-only.
* Failed/limits: pytest was absent in the WRDS kernel; used the hash-verified
  prior universal-wheel bundle in a separate directory, with no system install
  or network. The suite produced 578 dateutil/pandas warnings; those were kept
  as evidence rather than declared fixed or globally suppressed.
* Extended: Loki's reported WRDS output shows 50 fictional tests passed and two
  read-only checks exited 0. The real saved window has 49,107 rows and 10 stocks;
  eight audit CSVs/quality summary match and saved files remain unchanged.
  quality_status is still documented_with_usage_restrictions.
* Ownership and scope: Loki executed prepared cells and provided the outputs.
  No independent human arithmetic or new vendor-source verification is claimed.
  The agent recorded aggregate results locally; original market/audit records
  remain on WRDS. No real-data rebuild, new audit output, PBIX/Trading changes,
  commit, push or merge. Earlier preparation entries remain historical records.


## Oct 28: warning triage after WRDS validation

* Supported: counted 577 pandas FutureWarnings at twelve single-assignment
  locations and one dateutil import deprecation. Inspected pandas 2.2.3 warning
  detection and consulted upstream pandas/dateutil issues and release notes.
* Failed/limits: repeated independent-project terminology in a group-project
  response. Corrected the scope. Test success alone did not establish the warning
  root cause; the exact WRDS minimal reproduction and loaded dateutil version are
  still needed. A local older-Python control does not settle the WRDS case.
* Extended: distinguished repeated warning events from distinct defects and
  prepared a fresh-process, fictional-DataFrame probe with warnings recorded and
  displayed. No ignore filter, pandas monkeypatch, blind .loc rewrite or dependency
  upgrade was applied. No real data were used; no commit or push.

## Nov 4: stocks branch release review

* Supported: reviewed the ten pending stocks code, test and documentation files
  at Loki's explicit request to publish them to his stocks branch for teammates.
  Shared code and other members' modules are outside this change.
* Failed: found that the saved-audit comparison verified the daily CSV and
  recalculated outputs without explicitly comparing the audit's raw-manifest
  hash to the processed report. Added that provenance check and a fictional
  regression test. Updated current-scope wording that still described the
  earlier local-only review.
* Extended: all 68 repository tests pass locally, including 51 stocks tests.
  Twelve fictional build/audit CSVs and the quality summary match the original
  branch. All six extracted check function bodies have identical syntax trees.
  Validation used Python 3.11.9 and pandas 2.2.3, without warning suppression.
* Limits: the added provenance guard has not been rerun on the real WRDS snapshot.
  The previously recorded 578 WRDS warnings remain unresolved and visible.
  The October 28 WRDS verification belongs to its original source package.
* Publication scope: ten reviewed text files on loki/stocks-pilot-audit, authorized
  by Loki on November 4. AI assisted review and preparation. Student review of
  the implementation remains necessary before integration into the group main.


## Completed isolated stocks warning validation and teammate review

* Supported: prepared hash-verified offline dependencies and source copies;
  guided Loki through exact-runtime reproduction, old-source regression,
  fictional equivalence, saved-data read-only comparison and latest-source tests.
  Recorded dependency pins and source/hash scope without editing old evidence.
* Failed/limits: the online download failed because WRDS could not reach PyPI,
  not because the verified wheel tags were incompatible. Old 50-test results
  initially did not cover the latest raw-manifest guard. A separate 51-test run
  now covers it. Full remote receipts were not downloaded; WRDS outcomes are
  explicitly user-reported. Live-client and other-team-module compatibility are
  not established by offline stocks tests.
* Extended: latest commit 0e6648d passes all 51 stocks tests locally and in the
  user-run WRDS candidate environment, with zero pytest warnings, empty stderr,
  a passing provenance-rejection test and unchanged source package. Earlier
  twelve-CSV equivalence and 49,107-row/eight-table saved-data results remain
  attributed to the older source snapshot.
* Preparation scope: these dependency/documentation records were first prepared
  as uncommitted working-tree changes for Loki's review. No business logic/test
  changes, warning suppression, shared dependency replacement, real-data rewrite
  or audit rewrite was performed.
* Publication authorization: Loki subsequently requested a final review and
  commit/push of exactly these five files to loki/stocks-pilot-audit for teammate
  review. This publication excludes main, any merge, real data and old audits.
  AI assisted the review and commit preparation under Loki's explicit instruction.
  Existing test evidence remains attributed to tested commit 0e6648d; this
  documentation/dependency-record update does not change the tested Python code.
