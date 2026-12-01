# Integration area targets. Included by the root Makefile.
.PHONY: integration-pull integration-links integration-build integration-db integration-demo

# Date that resolves each pilot ticker to one CRSP permno. Override with: make integration-links ANCHOR=2024-06-28
ANCHOR ?= 2024-06-28

# Raw pull of the ID link tables from WRDS into data/raw/integration. Needs login and Duo.
integration-pull:
	$(PY) -m src.integration.pull_links --anchor $(ANCHOR)

# Offline: security and security_links, every ID with the dates it was valid. Other areas join through these.
integration-links:
	$(PY) -m src.integration.security_links --anchor $(ANCHOR)

# Offline: ID crosswalk as of one date, for a quick look. Override with: make integration-build AS_OF=2020-01-02
AS_OF ?= 2024-06-28
integration-build:
	$(PY) -m src.integration.crosswalk --as-of $(AS_OF)

# Offline: the SQLite database from the processed tables, with row count and key checks.
integration-db: integration-links earnings-events options-window options-straddle
	$(PY) -m src.integration.build_db

# Offline: the live demo for the presentation, five queries on one META event. Not part of make all.
integration-demo:
	sqlite3 data/processed/integration/group2_options_dataset.sqlite < src/integration/demo.sql

AREA_ALL += integration-links integration-build integration-db
