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
