"""Build the security and security_links tables, offline from data/raw.

    python -m src.integration.security_links --anchor 2024-06-28

CRSP permno is the hub. Each pilot ticker is resolved to exactly one common stock permno on the
anchor date. After that, every other ID is attached by permno with the dates it was valid, so a
join on any date picks the right company:

    ticker       CRSP stocknames, one row per name interval
    secid        OptionMetrics, wrdsapps.opcrsphist
    gvkey        Compustat, crsp.ccmxpf_lnkhist
    ibes_ticker  I/B/E/S, wrdsapps.ibcrsphist
    cik          SEC, comp.company, or config/cik_history.csv where the CIK changed over time

When two links of the same type overlap in time, only the best one is primary (lowest score,
then primary Compustat links). Fact tables join on primary links only, so one date never
matches two IDs. The build stops if two primary links still overlap.

Outputs in data/processed/integration:
    security.csv          one row per permno
    security_links.csv    one row per permno, ID type, ID value and valid-from date
"""
from __future__ import annotations

import argparse

import pandas as pd

from ..common import config
from ..common.io_utils import read_raw, write_processed

AREA = "integration"
CIK_HISTORY = config.ROOT / "config" / "cik_history.csv"
COMMON_STOCK = [10, 11]
FAR_FUTURE = pd.Timestamp("2200-01-01")
LINK_COLUMNS = ["permno", "id_type", "id_value", "valid_from", "valid_to", "score", "is_primary", "source", "flags"]


def require_columns(df: pd.DataFrame, cols: list[str], name: str) -> None:
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise SystemExit(f"{name} is missing columns {missing}. Found: {list(df.columns)}")


def _dates(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, errors="coerce")


def resolve_universe(names: pd.DataFrame, tickers: list[str], anchor: pd.Timestamp) -> pd.DataFrame:
    """One common stock permno per pilot ticker on the anchor date. Stops if any ticker has 0 or 2+."""
    require_columns(names, ["permno", "ticker", "comnam", "namedt", "nameenddt", "shrcd"], "crsp.stocknames")
    nm = names.copy()
    nm["ticker"] = nm["ticker"].astype(str).str.upper().str.strip()
    start, end = _dates(nm["namedt"]), _dates(nm["nameenddt"]).fillna(FAR_FUTURE)
    active = nm[(start <= anchor) & (anchor <= end) & nm["shrcd"].isin(COMMON_STOCK) & nm["ticker"].isin(tickers)]
    counts = active.groupby("ticker")["permno"].nunique()
    problems = [f"{t} ({int(counts.get(t, 0))} permnos)" for t in tickers if counts.get(t, 0) != 1]
    if problems:
        raise SystemExit(f"Each pilot ticker needs exactly one common stock permno on {anchor.date()}. "
                         f"Review: {', '.join(problems)}")
    out = active.drop_duplicates("ticker")[["permno", "ticker", "comnam"]].rename(columns={"ticker": "pilot_ticker"})
    out["permno"] = out["permno"].astype(int)
    return out.sort_values("pilot_ticker").reset_index(drop=True)


def merge_intervals(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Join back to back intervals of the same ID (CRSP splits a name into several rows)."""
    df = df.sort_values(keys + ["valid_from"]).reset_index(drop=True)
    rows = []
    for _, group in df.groupby(keys, sort=False):
        current = None
        for row in group.to_dict("records"):
            if current is not None:
                current_end = FAR_FUTURE if pd.isna(current["valid_to"]) else pd.Timestamp(current["valid_to"])
                if pd.Timestamp(row["valid_from"]) <= current_end + pd.DateOffset(days=1):
                    later = FAR_FUTURE if pd.isna(row["valid_to"]) else pd.Timestamp(row["valid_to"])
                    current["valid_to"] = pd.NaT if max(current_end, later) == FAR_FUTURE else max(current_end, later)
                    continue
                rows.append(current)
            current = dict(row)
        rows.append(current)
    return pd.DataFrame(rows, columns=df.columns)


def ticker_links(names: pd.DataFrame, permnos: set[int]) -> pd.DataFrame:
    nm = names[names["permno"].astype(int).isin(permnos)]
    out = pd.DataFrame({
        "permno": nm["permno"].astype(int), "id_type": "ticker",
        "id_value": nm["ticker"].astype(str).str.upper().str.strip(),
        "valid_from": _dates(nm["namedt"]), "valid_to": _dates(nm["nameenddt"]),
        "score": float("nan"), "rank": 0, "source": "crsp.stocknames",
    })
    return merge_intervals(out, ["permno", "id_type", "id_value"])


def secid_links(opcrsp: pd.DataFrame, permnos: set[int]) -> pd.DataFrame:
    require_columns(opcrsp, ["secid", "permno", "sdate", "edate", "score"], "wrdsapps.opcrsphist")
    op = opcrsp[opcrsp["permno"].astype(int).isin(permnos)]
    return pd.DataFrame({
        "permno": op["permno"].astype(int), "id_type": "secid",
        "id_value": op["secid"].astype(float).astype(int).astype(str),
        "valid_from": _dates(op["sdate"]), "valid_to": _dates(op["edate"]),
        "score": op["score"].astype(float), "rank": 0, "source": "wrdsapps.opcrsphist",
    })


def gvkey_links(ccm: pd.DataFrame, permnos: set[int]) -> pd.DataFrame:
    require_columns(ccm, ["gvkey", "lpermno", "linktype", "linkprim", "linkdt", "linkenddt"], "ccmxpf_lnkhist")
    cc = ccm[ccm["lpermno"].astype(float).astype(int).isin(permnos)]
    # Primary links (P) beat secondary ones (C), and LC links beat LU, when they overlap.
    rank = cc["linkprim"].map({"P": 0, "C": 2}).fillna(4) + cc["linktype"].map({"LC": 0, "LU": 1}).fillna(1)
    return pd.DataFrame({
        "permno": cc["lpermno"].astype(float).astype(int), "id_type": "gvkey",
        "id_value": cc["gvkey"].astype(str).str.zfill(6),
        "valid_from": _dates(cc["linkdt"]), "valid_to": _dates(cc["linkenddt"]),
        "score": float("nan"), "rank": rank, "source": "crsp.ccmxpf_lnkhist",
    })


def ibes_links(ibcrsp: pd.DataFrame, permnos: set[int]) -> pd.DataFrame:
    require_columns(ibcrsp, ["ticker", "permno", "sdate", "edate", "score"], "wrdsapps.ibcrsphist")
    ib = ibcrsp[ibcrsp["permno"].astype(int).isin(permnos)]
    return pd.DataFrame({
        "permno": ib["permno"].astype(int), "id_type": "ibes_ticker",
        "id_value": ib["ticker"].astype(str).str.upper().str.strip(),
        "valid_from": _dates(ib["sdate"]), "valid_to": _dates(ib["edate"]),
        "score": ib["score"].astype(float), "rank": 0, "source": "wrdsapps.ibcrsphist",
    })


def cik_links(gvkeys: pd.DataFrame, company: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """CIK follows the gvkey link dates. A gvkey listed in config/cik_history.csv uses that file instead,
    because comp.company only holds the current CIK."""
    require_columns(company, ["gvkey", "cik"], "comp.company")
    require_columns(history, ["gvkey", "cik", "valid_from", "valid_to", "source"], "config/cik_history.csv")
    co = company.assign(gvkey=company["gvkey"].astype(str).str.zfill(6)).drop_duplicates("gvkey")
    hist = history.assign(gvkey=history["gvkey"].astype(str).str.zfill(6), cik=history["cik"].astype(str).str.zfill(10))
    rows = []
    for link in gvkeys.to_dict("records"):
        overrides = hist[hist["gvkey"] == link["id_value"]]
        if len(overrides):
            for o in overrides.to_dict("records"):
                start = max(link["valid_from"], _dates(pd.Series([o["valid_from"]])).iloc[0]) \
                    if pd.notna(o["valid_from"]) else link["valid_from"]
                ends = [d for d in [link["valid_to"], _dates(pd.Series([o["valid_to"]])).iloc[0]] if pd.notna(d)]
                rows.append({**link, "id_type": "cik", "id_value": o["cik"], "valid_from": start,
                             "valid_to": min(ends) if ends else pd.NaT, "source": o["source"]})
            continue
        match = co.loc[co["gvkey"] == link["id_value"], "cik"].dropna()
        if len(match):
            rows.append({**link, "id_type": "cik", "id_value": str(match.iloc[0]).split(".")[0].zfill(10),
                         "source": "comp.company via gvkey"})
    out = pd.DataFrame(rows, columns=list(gvkeys.columns))
    # An override can fall entirely outside a gvkey link (a 2026 CIK on a 1950s link). Drop those.
    out = out[out["valid_to"].isna() | (out["valid_from"] <= out["valid_to"])]
    return merge_intervals(out, ["permno", "id_type", "id_value"])


def mark_primary(links: pd.DataFrame) -> pd.DataFrame:
    """Walk links best first. A link is primary unless it overlaps a better primary link of the same type."""
    out = links.copy()
    out["sort_score"] = out["score"].fillna(1)
    out = out.sort_values(["permno", "id_type", "sort_score", "rank", "valid_from"]).reset_index(drop=True)
    out["is_primary"] = 0
    out["flags"] = ""
    for _, group in out.groupby(["permno", "id_type"], sort=False):
        taken: list[tuple[pd.Timestamp, pd.Timestamp]] = []
        for i, row in group.iterrows():
            end = FAR_FUTURE if pd.isna(row["valid_to"]) else row["valid_to"]
            if any(row["valid_from"] <= t_end and t_start <= end for t_start, t_end in taken):
                out.at[i, "flags"] = "overlaps_better_link"
                continue
            out.at[i, "is_primary"] = 1
            taken.append((row["valid_from"], end))
    weak = out["score"] > 1
    out.loc[weak, "flags"] = out.loc[weak, "flags"].map(lambda f: ";".join(x for x in [f, "weak_score"] if x))
    return out.drop(columns=["sort_score", "rank"])


def check_no_primary_overlap(links: pd.DataFrame) -> None:
    """Fails loudly if one permno has two primary IDs of one type on the same date."""
    primary = links[links["is_primary"] == 1].copy()
    primary["end"] = primary["valid_to"].fillna(FAR_FUTURE)
    for (permno, id_type), group in primary.groupby(["permno", "id_type"]):
        g = group.sort_values("valid_from")
        if (g["valid_from"].iloc[1:].values <= g["end"].iloc[:-1].values).any():
            raise SystemExit(f"permno {permno} has overlapping primary {id_type} links. Review security_links.")


def build_links(names, opcrsp, ccm, ibcrsp, company, history, tickers, anchor) -> tuple[pd.DataFrame, pd.DataFrame]:
    security = resolve_universe(names, tickers, anchor)
    permnos = set(security["permno"])
    gv = gvkey_links(ccm, permnos)
    parts = [ticker_links(names, permnos), secid_links(opcrsp, permnos), gv,
             ibes_links(ibcrsp, permnos), cik_links(gv, company, history)]
    links = mark_primary(pd.concat([p for p in parts if len(p)], ignore_index=True))
    check_no_primary_overlap(links)
    missing = [(p, t) for p in sorted(permnos) for t in ["ticker", "secid", "gvkey", "ibes_ticker", "cik"]
               if not ((links["permno"] == p) & (links["id_type"] == t) & (links["is_primary"] == 1)).any()]
    if missing:
        print("No primary link for: " + ", ".join(f"{p} {t}" for p, t in missing))
    for col in ["valid_from", "valid_to"]:
        links[col] = links[col].dt.strftime("%Y-%m-%d")
    links = links[LINK_COLUMNS].sort_values(["permno", "id_type", "valid_from"]).reset_index(drop=True)
    return security, links


def load_links() -> pd.DataFrame:
    """security_links.csv for other areas, with dates parsed. Stops if it has not been built."""
    path = config.processed_dir(AREA) / "security_links.csv"
    if not path.exists():
        raise SystemExit(f"Missing {path}. Run make integration-links first.")
    links = pd.read_csv(path, dtype={"id_value": str})
    links["valid_from"] = _dates(links["valid_from"])
    links["valid_to"] = _dates(links["valid_to"])
    return links


def lookup_permno(links: pd.DataFrame, id_type: str, ids: pd.Series, dates: pd.Series) -> pd.Series:
    """The permno whose primary id_type link matches each (id, date) pair. Missing if none."""
    primary = links[(links["id_type"] == id_type) & (links["is_primary"] == 1)]
    frame = pd.DataFrame({"id_value": ids.astype(str).values, "date": pd.to_datetime(dates).values,
                          "row": range(len(ids))})
    hits = frame.merge(primary, on="id_value", how="inner")
    end = hits["valid_to"].fillna(FAR_FUTURE)
    hits = hits[(hits["valid_from"] <= hits["date"]) & (hits["date"] <= end)]
    if hits["row"].duplicated().any():
        raise SystemExit(f"Some {id_type} values match two permnos on the same date. Review security_links.")
    found = hits.set_index("row")["permno"]
    return pd.Series(range(len(ids)), index=ids.index).map(found).astype("Int64")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--anchor", default="2024-06-28", help="date that resolves each pilot ticker to a permno")
    args = parser.parse_args()

    security, links = build_links(
        names=read_raw("crsp_stocknames_pilot", AREA),
        opcrsp=read_raw("opcrsphist_pilot", AREA),
        ccm=read_raw("ccm_lnkhist_pilot", AREA, dtype={"gvkey": str}),
        ibcrsp=read_raw("ibcrsphist_pilot", AREA),
        company=read_raw("comp_company_pilot", AREA, dtype={"gvkey": str, "cik": str}),
        history=pd.read_csv(CIK_HISTORY, dtype=str),
        tickers=config.load_universe(),
        anchor=pd.Timestamp(args.anchor),
    )
    write_processed(security, "security", AREA)
    path = write_processed(links, "security_links", AREA)
    print(security.to_string(index=False))
    print(f"\n{len(links)} links, {int(links['is_primary'].sum())} primary. Wrote {path}")
    flagged = links[links["flags"].fillna("") != ""]
    if len(flagged):
        print("\nLinks with flags:")
        print(flagged.to_string(index=False))


if __name__ == "__main__":
    main()
