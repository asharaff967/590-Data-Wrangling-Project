"""The at-the-money straddle of each earnings event, followed contract by contract from day -10 to +10.

    python -m src.options.straddle select   offline: choose the call and put on day -1
    python -m src.options.straddle pull     WRDS (Duo): every quote of those contracts in the window
    python -m src.options.straddle build    offline: data/processed/options/option_event_straddle.csv

Why: the near-the-money quotes in the event window are chosen by delta each day, so a contract can drop
out after a big move. Here the contracts are fixed on day -1 (the last close before the news) and then
pulled by OptionMetrics optionid, so the same straddle is priced on every day.

Choice on day -1: the first expiry after day 0 (so the options are still alive at the day 0 close),
then the strike closest to the stock close that has both a call and a put quoted. OptionMetrics stores
strike_price times 1000 (checked: AAPL 385 strike is 385000 when the stock closed at 384.76).
"""
from __future__ import annotations

import argparse

import pandas as pd

from ..common import config
from ..common.io_utils import save_raw, write_processed
from .event_window import read_years

AREA = "options"
STRIKE_SCALE = 1000


def select_contracts(window: pd.DataFrame, quotes: pd.DataFrame) -> pd.DataFrame:
    """One row per event: the call and put optionids chosen on day -1, or a status saying why not."""
    day_m1 = window[window["rel_day"] == -1][["permno", "period_end", "secid", "date", "day0_date", "close"]]
    q = quotes.copy()
    q["date"] = pd.to_datetime(q["date"]).dt.strftime("%Y-%m-%d")
    q["exdate"] = pd.to_datetime(q["exdate"]).dt.strftime("%Y-%m-%d")
    q = q[(q["best_bid"] > 0) & (q["best_offer"] > q["best_bid"])]
    rows = []
    for e in day_m1.itertuples():
        base = {"permno": e.permno, "period_end": e.period_end, "secid": e.secid, "select_date": e.date,
                "day0_date": e.day0_date, "close_at_select": e.close}
        c = q[(q["secid"] == e.secid) & (q["date"] == e.date) & (q["exdate"] > e.day0_date)]
        if c.empty:
            rows.append({**base, "status": "no_quotes_after_day0"})
            continue
        c = c[c["exdate"] == c["exdate"].min()]
        both = c.groupby("strike_price")["cp_flag"].nunique()
        strikes = both[both == 2].index
        if len(strikes) == 0:
            rows.append({**base, "status": "no_call_put_pair"})
            continue
        k = min(strikes, key=lambda s: abs(s / STRIKE_SCALE - e.close))
        pair = c[c["strike_price"] == k].sort_values("volume", ascending=False).drop_duplicates("cp_flag")
        ids = pair.set_index("cp_flag")["optionid"]
        rows.append({**base, "exdate": c["exdate"].iloc[0], "strike": k / STRIKE_SCALE,
                     "call_optionid": int(ids["C"]), "put_optionid": int(ids["P"]), "status": "ok"})
    out = pd.DataFrame(rows)
    if out.duplicated(["permno", "period_end"]).any():
        raise SystemExit("straddle_contracts has duplicate events")
    return out


def pull(contracts: pd.DataFrame, window: pd.DataFrame, force: bool) -> None:
    from ..common.io_utils import sql_list
    from ..common.wrds_conn import connect

    ok = contracts[contracts["status"] == "ok"].merge(
        window.groupby(["permno", "period_end"])["date"].agg(["min", "max"]).reset_index(), on=["permno", "period_end"])
    ok["year"] = pd.to_datetime(ok["select_date"]).dt.year
    db = connect()
    try:
        for year, g in ok.groupby("year"):
            name = f"optionm_straddle_{year}"
            if (config.raw_dir(AREA) / "wrds" / f"{name}.csv").exists() and not force:
                print(f"{name}: already on disk, skipped")
                continue
            ids = sorted(set(g["call_optionid"]) | set(g["put_optionid"]))
            years = sorted({int(year), *pd.to_datetime(g["max"]).dt.year.tolist()})
            parts, queries = [], []
            for y in years:  # a window that starts in December runs into next year's table
                sql = f"""
                    select secid, date, exdate, cp_flag, strike_price, best_bid, best_offer, volume,
                           open_interest, impl_volatility, delta, optionid, cfadj
                    from optionm.opprcd{y}
                    where optionid in {sql_list(ids)} and date between '{g['min'].min()}' and '{g['max'].max()}'"""
                queries.append(sql)
                parts.append(db.raw_sql(sql, date_cols=["date", "exdate"]))
            df = pd.concat(parts, ignore_index=True)
            if df.empty:
                raise SystemExit(f"{name}: no rows for {len(ids)} optionids. Check the query.")
            save_raw(df, name, AREA, "\n;\n".join(queries), force)
            print(f"{name}: {len(df)} rows for {len(ids)} contracts")
    finally:
        db.close()


def build(contracts: pd.DataFrame, window: pd.DataFrame, quotes: pd.DataFrame) -> pd.DataFrame:
    """One row per event and trading day: bid, offer and mid of the call, the put and the straddle."""
    q = quotes.copy()
    q["date"] = pd.to_datetime(q["date"]).dt.strftime("%Y-%m-%d")
    q = q.drop_duplicates(["optionid", "date"])
    cols = {"best_bid": "bid", "best_offer": "offer", "impl_volatility": "iv", "volume": "volume", "cfadj": "cfadj"}
    legs = {}
    for side, col in [("call", "call_optionid"), ("put", "put_optionid")]:
        leg = q[["optionid", "date", *cols]].rename(columns={"optionid": col, **{k: f"{side}_{v}" for k, v in cols.items()}})
        legs[side] = leg
    ok = contracts[contracts["status"] == "ok"]
    w = window[["permno", "period_end", "rel_day", "date", "close", "ret", "final_timing"]]
    out = w.merge(ok[["permno", "period_end", "exdate", "strike", "call_optionid", "put_optionid"]],
                  on=["permno", "period_end"], how="inner")
    out = out.merge(legs["call"], on=["call_optionid", "date"], how="left").merge(legs["put"], on=["put_optionid", "date"], how="left")
    out["straddle_bid"] = out["call_bid"] + out["put_bid"]
    out["straddle_offer"] = out["call_offer"] + out["put_offer"]
    out["straddle_mid"] = (out["straddle_bid"] + out["straddle_offer"]) / 2
    quoted = out[["call_bid", "call_offer", "put_bid", "put_offer"]].notna().all(axis=1)
    out["status"] = "ok"
    out.loc[~quoted, "status"] = "not_quoted"
    out.loc[quoted & (out["straddle_bid"] <= 0), "status"] = "zero_bid"
    # A split inside the window changes the contract terms (WMT 3 for 1 on 2024-02-26: strike 180 became 60).
    # Prices after it are not comparable with day -1, so those rows are flagged, not dropped.
    sel = out[out["rel_day"] == -1].set_index(["permno", "period_end"])["call_cfadj"]
    out["_sel_cfadj"] = sel.reindex(pd.MultiIndex.from_frame(out[["permno", "period_end"]])).values
    out.loc[quoted & (out["call_cfadj"] != out["_sel_cfadj"]), "status"] = "split_adjusted"
    out = out.drop(columns="_sel_cfadj")
    out.loc[pd.to_datetime(out["date"]) > pd.to_datetime(out["exdate"]), "status"] = "expired"
    if out.duplicated(["permno", "period_end", "rel_day"]).any():
        raise SystemExit("option_event_straddle has duplicate rows")
    return out.sort_values(["permno", "period_end", "rel_day"]).reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=["select", "pull", "build"])
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    window = pd.read_csv(config.processed_dir(AREA) / "option_event_window.csv")
    window = window[window["status"] != "no_timing"]
    path = config.processed_dir(AREA) / "straddle_contracts.csv"
    if args.step == "select":
        out = select_contracts(window, read_years("opprcd_window"))
        write_processed(out, "straddle_contracts", AREA)
        print(f"Wrote {path}\n{out['status'].value_counts().to_string()}")
    elif args.step == "pull":
        pull(pd.read_csv(path), window, args.force)
    else:
        out = build(pd.read_csv(path), window, read_years("straddle"))
        p = write_processed(out, "option_event_straddle", AREA)
        print(f"Wrote {p}: {len(out)} rows\n{out['status'].value_counts().to_string()}")


if __name__ == "__main__":
    main()
