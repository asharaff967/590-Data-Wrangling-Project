# Earnings area targets. Included by the root Makefile.
.PHONY: earnings-pull earnings-build earnings-edgar earnings-releases earnings-events

# Raw pull from WRDS (Compustat and I/B/E/S) into data/raw/earnings. Needs login and Duo.
# Companies are chosen by their linked IDs, so the links are built first.
earnings-pull: integration-links
	$(PY) -m src.earnings.pull

# Offline: compare Compustat and I/B/E/S dates by permno, write data/processed/earnings.
earnings-build: integration-links
	$(PY) -m src.earnings.compare

# EDGAR earnings 8K filings with acceptance times, using the dated CIKs. Free, cached in data/raw/earnings/edgar.
earnings-edgar: integration-links
	$(PY) -m src.earnings.edgar

# Press release text (Exhibit 99.1) for each earnings 8K. Free, cached in data/raw/earnings/edgar.
earnings-releases: earnings-edgar
	$(PY) -m src.earnings.releases

# PAID (Anthropic API, needs ANTHROPIC_API_KEY): pilot to measure cost, then one Message Batch of every
# release. Raw answers go to data/raw/earnings/llm. Not part of make all.
earnings-llm-pull: earnings-releases
	$(PY) -m src.earnings.llm_extract pilot --n 5
	$(PY) -m src.earnings.llm_extract submit
	$(PY) -m src.earnings.llm_extract collect

# Offline: raw LLM answers to llm_timing.csv and llm_calls.csv. Skips with a message if there are none.
earnings-llm: earnings-releases
	$(PY) -m src.earnings.llm_extract build

# Offline: one row per company and fiscal quarter with the final date and timing.
earnings-events: earnings-build earnings-edgar earnings-llm
	$(PY) -m src.earnings.events

AREA_ALL += earnings-build earnings-edgar earnings-releases earnings-llm earnings-events
