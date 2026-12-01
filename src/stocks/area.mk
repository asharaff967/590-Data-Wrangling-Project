# Audited ten-stock history. From the project root, run: make stocks-pull
STOCKS_START ?= 2004-01-01
STOCKS_END ?= 2024-12-31
# Historical pilot labels were resolved on June 30, 2024. Other windows
# retain the pull CLI's end-date convention unless an anchor is supplied.
ifeq ($(STOCKS_START)_$(STOCKS_END),2004-01-01_2024-12-31)
STOCKS_UNIVERSE_ASOF ?= 2024-06-30
else
STOCKS_UNIVERSE_ASOF ?= $(STOCKS_END)
endif

.PHONY: stocks-pull stocks-build stocks-test
stocks-pull:
	$(PY) -m src.stocks.pull --start $(STOCKS_START) --end $(STOCKS_END) --universe-asof $(STOCKS_UNIVERSE_ASOF)

stocks-build:
	$(PY) -m src.stocks.build --start $(STOCKS_START) --end $(STOCKS_END)

stocks-test:
	$(PY) -m pytest -q tests/stocks

# Load the rebuilt stock table when assembling the shared SQLite database.
integration-db: stocks-build

AREA_ALL += stocks-build

# Explicit audit stage: reads an existing pull/build; never invokes either stage.
# Pass --data-root through STOCKS_DATA_ROOT (environment) or STOCKS_AUDIT_ROOT.
STOCKS_AUDIT_ROOT ?= $(STOCKS_DATA_ROOT)
STOCKS_AUDIT_ARGS ?=
.PHONY: stocks-history-check stocks-history-audit
stocks-history-check:
	$(PY) -m src.stocks.history_audit --data-root "$(STOCKS_AUDIT_ROOT)" --start $(STOCKS_START) --end $(STOCKS_END) --check-only

stocks-history-audit:
	$(PY) -m src.stocks.history_audit --data-root "$(STOCKS_AUDIT_ROOT)" --start $(STOCKS_START) --end $(STOCKS_END) $(STOCKS_AUDIT_ARGS)
