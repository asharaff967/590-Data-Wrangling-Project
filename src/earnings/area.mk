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

# Offline: one row per company and fiscal quarter with the final date and timing.
earnings-events: earnings-build earnings-edgar
	$(PY) -m src.earnings.events

AREA_ALL += earnings-build earnings-edgar earnings-releases earnings-events
