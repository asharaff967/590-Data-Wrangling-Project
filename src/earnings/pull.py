"""Raw WRDS pull for the earnings area: Compustat report dates and I/B/E/S announce dates and times.

    python -m src.earnings.pull

Output goes to data/raw/earnings/wrds as CSV plus a .meta.json holding the query and pull time.
Raw files are immutable: rerun with --force to replace one on purpose.

Companies are chosen by their own IDs from data/processed/integration/security_links.csv (Compustat
gvkey, I/B/E/S ticker), not by today's ticker, so renamed firms keep their history (META was FB, its
I/B/E/S ticker is FBK). Both sources are filtered on the fiscal period end, so a quarter that ends in
the window is kept even when it is announced after the window closes (Q4 2024 results in 2025).
"""
from __future__ import annotations

import argparse

import pandas as pd

from ..common import config
from ..common.io_utils import iso_date, save_raw, sql_list
from ..common.wrds_conn import connect
from ..integration.security_links import FAR_FUTURE, load_links

AREA = "earnings"


def ids_in_window(links, id_type: str, start: str, end: str) -> list[str]:
    """Primary IDs of one type that were valid at some point in the window."""
    ids = links[(links["id_type"] == id_type) & (links["is_primary"] == 1)
                & (links["valid_from"] <= pd.Timestamp(end))
                & (links["valid_to"].fillna(FAR_FUTURE) >= pd.Timestamp(start))]["id_value"]
    if ids.empty:
        raise SystemExit(f"No {id_type} links in the window. Run make integration-links first.")
    return sorted(ids.unique())


def pull_earnings(db, gvkeys: list[str], ibes_tickers: list[str], start: str, end: str, force: bool) -> None:
    # Compustat quarterly. rdq is the report date of quarterly earnings. It has no time of day.
    comp_sql = f"""
        select f.gvkey, f.tic, c.conm, c.cik, f.datadate, f.fyearq, f.fqtr, f.rdq
        from comp.fundq as f
        join comp.company as c on c.gvkey = f.gvkey
        where f.gvkey in {sql_list(gvkeys)}
          and f.indfmt = 'INDL' and f.datafmt = 'STD' and f.popsrc = 'D' and f.consol = 'C'
          and f.datadate between '{iso_date(start)}' and '{iso_date(end)}'
        order by f.gvkey, f.datadate
    """
    comp = db.raw_sql(comp_sql, date_cols=["datadate", "rdq"])
    print(f"Compustat rows: {len(comp)}")
    save_raw(comp, "compustat_fundq_pilot", AREA, comp_sql, force)

    # I/B/E/S actuals, quarterly EPS. anndats and anntims are the announce date and time.
    ibes_sql = f"""
        select *
        from ibes.actu_epsus
        where ticker in {sql_list(ibes_tickers)}
          and pdicity = 'QTR' and measure = 'EPS'
          and pends between '{iso_date(start)}' and '{iso_date(end)}'
        order by ticker, pends, anndats
    """
    ibes = db.raw_sql(ibes_sql, date_cols=["pends", "anndats", "actdats"])
    print(f"I/B/E/S rows: {len(ibes)}")
    save_raw(ibes, "ibes_actu_epsus_pilot", AREA, ibes_sql, force)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--start", default=config.START_DATE)
    parser.add_argument("--end", default=config.END_DATE)
    parser.add_argument("--force", action="store_true", help="replace existing raw files")
    args = parser.parse_args()

    links = load_links()
    gvkeys = ids_in_window(links, "gvkey", args.start, args.end)
    ibes_tickers = ids_in_window(links, "ibes_ticker", args.start, args.end)
    print(f"gvkeys: {', '.join(gvkeys)}\nI/B/E/S tickers: {', '.join(ibes_tickers)}")
    db = connect()
    try:
        pull_earnings(db, gvkeys, ibes_tickers, args.start, args.end, args.force)
    finally:
        db.close()


if __name__ == "__main__":
    main()
