# Options area targets. Included by the root Makefile.
.PHONY: options-pull options-window options-so-what

# Raw pull from WRDS (OptionMetrics) around each earnings event into data/raw/options. Needs login and Duo.
options-pull: earnings-events
	$(PY) -m src.options.pull

# Offline: implied vol and bid-ask spreads on trading days -10 to +10 around each event.
options-window: earnings-events
	$(PY) -m src.options.event_window

AREA_ALL += options-window

# Offline: the "so what" numbers and figure (docs/figures/so_what_earnings_options.png).
options-so-what: options-window
	$(PY) -m src.options.so_what

AREA_ALL += options-so-what

# The at-the-money straddle of each event, chosen on day -1 and followed by optionid.
# Pull needs WRDS login and Duo. Build is offline.
.PHONY: options-straddle-pull options-straddle
options-straddle-pull: options-window
	$(PY) -m src.options.straddle select
	$(PY) -m src.options.straddle pull

options-straddle: options-window
	$(PY) -m src.options.straddle select
	$(PY) -m src.options.straddle build

AREA_ALL += options-straddle

# Offline: the use cases priced with real quotes (docs/figures/trade_*.png).
.PHONY: options-trades
options-trades: options-straddle
	$(PY) -m src.options.trades

AREA_ALL += options-trades
