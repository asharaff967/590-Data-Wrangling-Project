"""Raw WRDS pull of OptionMetrics data around each earnings event, for the 10 pilot secids.

    python -m src.options.pull

Per year, into data/raw/options/wrds:
    optionm_secprd_<year>        daily close and return, every trading day (the trading calendar)
    optionm_stdopd30_<year>      30 day standardized at-the-money option, every trading day
    optionm_opprcd_window_<year> near-the-money option quotes, only on dates near an earnings event

Column names were checked on WRDS with src/options/probe.py (Nov 29). A year that is already on
disk is skipped, so a run that loses its connection can be restarted. Use --force to replace.
"""
from __future__ import annotations

import argparse

import pandas as pd

from ..common import config
from ..common.io_utils import iso_date, save_raw, sql_list
from ..common.wrds_conn import connect
from ..integration.security_links import load_links
from .event_window import attach_secid

AREA = "options"
PAD_DAYS = 21  # calendar days either side of the announcement, enough for 10 trading days
DELTA_LOW, DELTA_HIGH = 0.35, 0.65  # near the money, a little wider than the 0.40 to 0.60 used later
MAX_DTE = 60


def event_windows(events: pd.DataFrame) -> pd.DataFrame:
    """One calendar window per event: secid, start, end."""
    d = pd.to_datetime(events["final_date"])
    return pd.DataFrame({"secid": events["secid"].astype(int),
                         "start": d - pd.Timedelta(days=PAD_DAYS), "end": d + pd.Timedelta(days=PAD_DAYS)})


def window_clause(windows: pd.DataFrame, year: int) -> str | None:
    """SQL condition that keeps only (secid, date) pairs inside an event window in this year."""
    lo, hi = pd.Timestamp(f"{year}-01-01"), pd.Timestamp(f"{year}-12-31")
    w = windows[(windows["end"] >= lo) & (windows["start"] <= hi)]
    if w.empty:
        return None
    parts = [f"(secid = {int(r.secid)} and date between '{iso_date(str(max(r.start, lo).date()))}' "
             f"and '{iso_date(str(min(r.end, hi).date()))}')" for r in w.itertuples()]
    return "(" + " or ".join(parts) + ")"


def pull_year(db, year: int, secids: list[int], windows: pd.DataFrame, tables: set[str], force: bool) -> None:
    for base in ["secprd", "stdopd", "opprcd"]:
        if f"{base}{year}" not in tables:
            raise SystemExit(f"optionm.{base}{year} is not on WRDS. Check the window or the table list.")
    ids = sql_list(secids)
    queries = {
        f"optionm_secprd_{year}": f"""
            select secid, date, close, "return", volume, cfadj
            from optionm.secprd{year} where secid in {ids} order by secid, date""",
        f"optionm_stdopd30_{year}": f"""
            select secid, date, days, cp_flag, forward_price, strike_price, premium, impl_volatility, delta
            from optionm.stdopd{year} where secid in {ids} and days = 30 order by secid, date, cp_flag""",
    }
    clause = window_clause(windows, year)
    if clause:
        queries[f"optionm_opprcd_window_{year}"] = f"""
            select secid, date, exdate, cp_flag, strike_price, best_bid, best_offer, volume, open_interest,
                   impl_volatility, delta, optionid
            from optionm.opprcd{year}
            where secid in {ids} and {clause}
              and exdate - date between 1 and {MAX_DTE}
              and abs(delta) between {DELTA_LOW} and {DELTA_HIGH}
            order by secid, date, exdate, cp_flag, strike_price"""

    for name, sql in queries.items():
        path = config.raw_dir(AREA) / "wrds" / f"{name}.csv"
        if path.exists() and not force:
            print(f"{name}: already on disk, skipped")
            continue
        df = db.raw_sql(sql, date_cols=["date", "exdate"] if "opprcd" in name else ["date"])
        if df.empty:
            raise SystemExit(f"{name}: query returned no rows. Check the filters before going on.")
        save_raw(df, name, AREA, sql, force)
        print(f"{name}: {len(df)} rows")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="replace existing raw files")
    args = parser.parse_args()

    events = pd.read_csv(config.processed_dir("earnings") / "earnings_events.csv")
    events = attach_secid(events, load_links())
    windows = event_windows(events)
    secids = sorted(windows["secid"].unique())
    years = range(windows["start"].min().year, windows["end"].max().year + 1)
    print(f"{len(events)} events, secids {secids}, years {years.start} to {years.stop - 1}")

    db = connect()
    try:
        tables = set(db.list_tables("optionm"))
        for year in years:
            pull_year(db, year, secids, windows, tables, args.force)
    finally:
        db.close()


if __name__ == "__main__":
    main()
