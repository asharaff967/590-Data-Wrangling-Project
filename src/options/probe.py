"""One-off check of the OptionMetrics tables before we write the pull. Prints names and counts only.

    python -m src.options.probe

We do not trust remembered column names, so the pull is written from what this prints.
"""
from __future__ import annotations

import re

import pandas as pd

from ..common.io_utils import sql_list
from ..common.wrds_conn import connect
from ..integration.security_links import load_links

YEAR = 2020
DAY = "2020-07-31"  # the day after AAPL reported (AMC on 2020-07-30)


def main() -> None:
    db = connect()
    tables = db.list_tables("optionm")
    print(f"optionm has {len(tables)} tables. Name patterns:")
    print(sorted({re.sub(r"\d{4}$", "YYYY", t) for t in tables}))

    links = load_links()
    secids = sorted(links.loc[(links["id_type"] == "secid") & (links["is_primary"] == 1), "id_value"].astype(int))
    print(f"\nPilot secids: {secids}")

    for base in ["opprcd", "stdopd", "secprd", "vsurfd"]:
        name = f"{base}{YEAR}"
        if name not in tables:
            print(f"\n{name}: NOT FOUND")
            continue
        cols = db.describe_table("optionm", name)
        print(f"\n{name} columns:")
        print(cols[["name", "type"]].to_string(index=False))
        try:
            n = db.raw_sql(f"select secid, count(*) as n from optionm.{name} "
                           f"where secid in {sql_list(secids)} and date = '{DAY}' group by secid")
            print(f"rows on {DAY} by secid:\n{n.to_string(index=False)}")
        except Exception as e:  # report the real error
            print(f"count query failed: {type(e).__name__}: {e}")
    db.close()


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    main()
