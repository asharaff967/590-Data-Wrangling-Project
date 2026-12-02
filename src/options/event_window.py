"""Offline: option implied vol and bid-ask spreads on the trading days around each earnings event.

    python -m src.options.event_window

Output: data/processed/options/option_event_window.csv. Grain: one row per permno, fiscal quarter
(period_end) and trading day relative to the event (rel_day, -10 to +10).
Also data/processed/options/option_quotes.csv: the option quotes behind those rows, one row per quote.

Day 0 is the first trading session in which the market can react to the news:
    BMO or DURING  the announcement date itself (or the next trading day if it fell on a holiday)
    AMC            the next trading day after the announcement date
    UNKNOWN        no day 0, the event keeps one row with status no_timing
This is why the earnings timing matters: for an AMC event the announcement date is day -1.

Per row:
    iv30_call, iv30_put, iv30  30 day at-the-money implied vol from the standardized options (stdopd)
    n_quotes                   near-the-money quotes used: |delta| 0.40 to 0.60, 7 to 60 days to expiry,
                               bid > 0 and offer > bid
    med_rel_spread             median (offer - bid) / mid across those quotes. Half of it is the cost of
                               one trade versus a midpoint fill, as a share of the option price.
    opt_volume                 total contracts traded in those quotes
    close, ret                 the stock from OptionMetrics secprd
    status                     ok, no_iv, no_quotes, no_iv_no_quotes or no_timing
"""
from __future__ import annotations

import pandas as pd

from ..common import config
from ..common.io_utils import write_processed
from ..integration.security_links import FAR_FUTURE, load_links

AREA = "options"
WINDOW = 10
DELTA_LOW, DELTA_HIGH = 0.40, 0.60
MIN_DTE, MAX_DTE = 7, 60
YEARS_GLOB = "optionm_{}_*.csv"


def attach_secid(events: pd.DataFrame, links: pd.DataFrame) -> pd.DataFrame:
    """Add the primary OptionMetrics secid valid on each event's final date. Stops if any is missing."""
    sec = links[(links["id_type"] == "secid") & (links["is_primary"] == 1)].copy()
    sec["valid_from"] = pd.to_datetime(sec["valid_from"])
    sec["valid_to"] = pd.to_datetime(sec["valid_to"]).fillna(FAR_FUTURE)
    ev = events.copy()
    ev["_d"] = pd.to_datetime(ev["final_date"])
    m = ev.reset_index().merge(sec[["permno", "id_value", "valid_from", "valid_to"]], on="permno", how="left")
    m = m[(m["_d"] >= m["valid_from"]) & (m["_d"] <= m["valid_to"])]
    if m["index"].duplicated().any():
        raise SystemExit("An event matches two primary secids on its date. Check security_links.")
    ev["secid"] = m.set_index("index")["id_value"].reindex(ev.index)
    missing = ev[ev["secid"].isna() & ev["final_date"].notna()]
    if not missing.empty:
        raise SystemExit(f"No secid for {len(missing)} events, first: {missing.iloc[0][['permno', 'final_date']].tolist()}")
    ev["secid"] = pd.to_numeric(ev["secid"]).astype("Int64")
    return ev.drop(columns="_d")


def find_day0(final_date: pd.Timestamp, timing: str, calendar: pd.DatetimeIndex):
    """Position of day 0 in the trading calendar, or None if timing is unknown or out of range."""
    if pd.isna(final_date) or timing not in ("BMO", "DURING", "AMC"):
        return None
    side = "right" if timing == "AMC" else "left"
    pos = int(calendar.searchsorted(final_date, side=side))
    return pos if pos < len(calendar) else None


def usable_for_spread(q: pd.DataFrame) -> pd.Series:
    """True for the quotes that enter the daily spread: near the money, 7 to 60 days to expiry, bid > 0, offer > bid."""
    dte = (q["exdate"] - q["date"]).dt.days
    return (q["delta"].abs().between(DELTA_LOW, DELTA_HIGH) & dte.between(MIN_DTE, MAX_DTE)
            & (q["best_bid"] > 0) & (q["best_offer"] > q["best_bid"]))


def daily_spreads(quotes: pd.DataFrame) -> pd.DataFrame:
    """Median relative spread and volume of near-the-money quotes, per secid and date."""
    q = quotes[usable_for_spread(quotes)].copy()
    q["rel_spread"] = (q["best_offer"] - q["best_bid"]) / ((q["best_offer"] + q["best_bid"]) / 2)
    return (q.groupby(["secid", "date"])
             .agg(n_quotes=("rel_spread", "size"), med_rel_spread=("rel_spread", "median"),
                  opt_volume=("volume", "sum"))
             .reset_index())


def daily_iv(std: pd.DataFrame) -> pd.DataFrame:
    s = std[std["days"] == 30].pivot_table(index=["secid", "date"], columns="cp_flag",
                                           values="impl_volatility", aggfunc="first")
    s = s.rename(columns={"C": "iv30_call", "P": "iv30_put"}).reset_index()
    for c in ["iv30_call", "iv30_put"]:
        if c not in s:
            s[c] = pd.NA
    s["iv30"] = s[["iv30_call", "iv30_put"]].mean(axis=1)
    return s[["secid", "date", "iv30_call", "iv30_put", "iv30"]]


def build(events: pd.DataFrame, links: pd.DataFrame, secprd: pd.DataFrame, std: pd.DataFrame,
          quotes: pd.DataFrame, window: int = WINDOW) -> pd.DataFrame:
    ev = attach_secid(events[events["final_date"].notna()], links)
    for df in (secprd, std, quotes):
        df["date"] = pd.to_datetime(df["date"])
        df["secid"] = df["secid"].astype(int)
    quotes["exdate"] = pd.to_datetime(quotes["exdate"])

    rows = []
    for e in ev.itertuples():
        cal = pd.DatetimeIndex(sorted(secprd.loc[secprd["secid"] == e.secid, "date"].unique()))
        pos = find_day0(pd.Timestamp(e.final_date), e.final_timing, cal)
        base = {"permno": e.permno, "period_end": e.period_end, "secid": e.secid,
                "final_date": e.final_date, "final_timing": e.final_timing}
        if pos is None:
            rows.append({**base, "rel_day": None, "date": None, "day0_date": None, "status": "no_timing"})
            continue
        for k in range(-window, window + 1):
            if 0 <= pos + k < len(cal):
                rows.append({**base, "rel_day": k, "date": cal[pos + k], "day0_date": cal[pos]})
    out = pd.DataFrame(rows)

    timed = out["date"].notna()
    out.loc[timed, "date"] = pd.to_datetime(out.loc[timed, "date"])
    stock = secprd[["secid", "date", "close", "return"]].rename(columns={"return": "ret"})
    t = out[timed].astype({"date": "datetime64[ns]"})
    t = (t.merge(stock, on=["secid", "date"], how="left")
          .merge(daily_iv(std), on=["secid", "date"], how="left")
          .merge(daily_spreads(quotes), on=["secid", "date"], how="left"))
    t["n_quotes"] = t["n_quotes"].fillna(0).astype(int)
    no_iv, no_q = t["iv30"].isna(), t["n_quotes"] == 0
    t["status"] = "ok"
    t.loc[no_iv & ~no_q, "status"] = "no_iv"
    t.loc[~no_iv & no_q, "status"] = "no_quotes"
    t.loc[no_iv & no_q, "status"] = "no_iv_no_quotes"
    untimed = out[~timed]
    out = pd.concat([t, untimed], ignore_index=True) if len(untimed) else t

    for c in ["date", "day0_date"]:
        out[c] = pd.to_datetime(out[c]).dt.strftime("%Y-%m-%d")
    out["rel_day"] = out["rel_day"].astype("Int64")
    if out.duplicated(["permno", "period_end", "rel_day"]).any():
        raise SystemExit("option_event_window has duplicate (permno, period_end, rel_day) rows")
    cols = ["permno", "period_end", "rel_day", "date", "day0_date", "final_date", "final_timing", "secid",
            "close", "ret", "iv30_call", "iv30_put", "iv30", "n_quotes", "med_rel_spread", "opt_volume", "status"]
    return out[cols].sort_values(["permno", "period_end", "rel_day"]).reset_index(drop=True)


QUOTE_COLS = ["permno", "period_end", "rel_day", "date", "optionid", "exdate", "cp_flag", "strike_price",
              "best_bid", "best_offer", "volume", "open_interest", "impl_volatility", "delta", "dte",
              "rel_spread", "used_in_spread"]


def event_quotes(window: pd.DataFrame, quotes: pd.DataFrame) -> pd.DataFrame:
    """The raw quotes on each trading day of an event window, one row per quote.

    used_in_spread is 1 for the quotes behind option_event_window.med_rel_spread, so the spread can be
    recomputed or filtered differently. Quotes on days outside every window are not kept.
    """
    w = window[window["date"].notna()][["permno", "period_end", "rel_day", "date", "secid"]].copy()
    w["date"] = pd.to_datetime(w["date"])
    w["secid"] = w["secid"].astype(int)
    q = quotes.copy()
    q["date"], q["exdate"] = pd.to_datetime(q["date"]), pd.to_datetime(q["exdate"])
    q["secid"], q["optionid"] = q["secid"].astype(int), q["optionid"].astype("int64")
    out = w.merge(q, on=["secid", "date"], how="inner")
    out["dte"] = (out["exdate"] - out["date"]).dt.days
    mid = (out["best_offer"] + out["best_bid"]) / 2
    out["rel_spread"] = ((out["best_offer"] - out["best_bid"]) / mid).where(mid > 0)
    out["used_in_spread"] = usable_for_spread(out).astype(int)
    if out.duplicated(["permno", "period_end", "rel_day", "optionid"]).any():
        raise SystemExit("option_quotes has duplicate (permno, period_end, rel_day, optionid) rows")
    for c in ["date", "exdate"]:
        out[c] = out[c].dt.strftime("%Y-%m-%d")
    out["rel_day"] = out["rel_day"].astype("Int64")
    return out[QUOTE_COLS].sort_values(["permno", "period_end", "rel_day", "optionid"]).reset_index(drop=True)


def read_years(kind: str) -> pd.DataFrame:
    folder = config.raw_dir(AREA) / "wrds"
    files = sorted(folder.glob(YEARS_GLOB.format(kind)))
    if not files:
        raise SystemExit(f"No {kind} files in {folder}. Run make options-pull first.")
    return pd.concat([pd.read_csv(f) for f in files], ignore_index=True)


def main() -> None:
    events = pd.read_csv(config.processed_dir("earnings") / "earnings_events.csv")
    quotes = read_years("opprcd_window")
    out = build(events, load_links(), read_years("secprd"), read_years("stdopd30"), quotes)
    path = write_processed(out, "option_event_window", AREA)
    n_events = out.groupby(["permno", "period_end"]).ngroups
    print(f"Wrote {path}: {len(out)} rows, {n_events} events")
    print(out["status"].value_counts().to_string())
    eq = event_quotes(out, quotes)
    print(f"Wrote {write_processed(eq, 'option_quotes', AREA)}: {len(eq)} quotes, {int(eq['used_in_spread'].sum())} used in the spread")


if __name__ == "__main__":
    main()
