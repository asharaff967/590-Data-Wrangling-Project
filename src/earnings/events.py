"""Build earnings_events: one row per permno and fiscal quarter, with one final date and timing.

    python -m src.earnings.events

Inputs (all processed tables):
    data/processed/earnings/earnings_dates_compare.csv    Compustat and I/B/E/S, matched by permno
    data/processed/earnings/edgar_earnings_8k.csv         EDGAR earnings 8Ks with acceptance time
    data/processed/earnings/llm_timing.csv                LLM extraction, optional until it exists
    data/processed/integration/security_links.csv         CIK to permno, by date

Rules, so every value can be traced:
    final_date    the earlier of the Compustat and I/B/E/S dates. A date recorded too late is the
                  more common vendor error, and the earlier date never uses news before it was out.
    edgar filing  the first earnings 8K of the same permno filed from 1 day before to 3 days after
                  final_date. Each filing is used once. Item 2.02 filings that match no quarter
                  (for example TSLA delivery updates) stay in edgar_earnings_8k.csv only.
    final_timing  I/B/E/S time when it is known and on final_date, else the EDGAR acceptance time
                  when the filing is on final_date, else UNKNOWN. timing_source says which.
    llm columns   filled from llm_timing.csv by accession once it exists, otherwise llm_status pending.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..common import config
from ..common.io_utils import write_processed
from ..integration.security_links import load_links, lookup_permno

AREA = "earnings"
KNOWN_TIMES = ["BMO", "DURING", "AMC"]
LLM_COLUMNS = ["accession", "llm_date", "llm_timing"]
COLUMNS = ["permno", "period_end", "fyearq", "fqtr", "rdq", "ibes_anndats", "ibes_timing",
           "edgar_accession", "edgar_accepted_et", "edgar_timing", "edgar_agrees_with_ibes",
           "llm_date", "llm_timing", "llm_status", "final_date", "date_source", "final_timing",
           "timing_source", "status"]


def pick_final_date(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    rdq, ibes = out["rdq"], out["ibes_anndats"]
    out["final_date"] = pd.concat([rdq, ibes], axis=1).min(axis=1)
    out["date_source"] = np.select(
        [rdq.notna() & ibes.notna() & (rdq == ibes), rdq.notna() & ibes.notna() & (rdq < ibes),
         rdq.notna() & ibes.notna(), rdq.notna(), ibes.notna()],
        ["both_agree", "compustat_earlier", "ibes_earlier", "compustat_only", "ibes_only"], default="none")
    return out


def match_filings(events: pd.DataFrame, filings: pd.DataFrame, before_days: int = 1, after_days: int = 3) -> pd.DataFrame:
    """Attach the first 8K filed near final_date for the same permno. A filing is used at most once."""
    ev = events.reset_index(drop=True).assign(event_row=lambda d: d.index)
    pairs = ev[["event_row", "permno", "final_date"]].merge(
        filings[["permno", "accession", "filing_date", "accepted_et", "edgar_timing"]], on="permno")
    gap = (pairs["filing_date"] - pairs["final_date"]).dt.days
    pairs = pairs[(gap >= -before_days) & (gap <= after_days)].assign(gap=gap.abs())
    pairs = pairs.sort_values(["gap", "filing_date"])
    pairs = pairs.drop_duplicates("accession").drop_duplicates("event_row")
    pairs = pairs.rename(columns={"accession": "edgar_accession", "filing_date": "edgar_filing_date",
                                  "accepted_et": "edgar_accepted_et"})
    keep = ["event_row", "edgar_accession", "edgar_filing_date", "edgar_accepted_et", "edgar_timing"]
    return ev.merge(pairs[keep], on="event_row", how="left").drop(columns=["event_row"])


def pick_final_timing(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    ibes_ok = out["ibes_timing"].isin(KNOWN_TIMES) & (out["ibes_anndats"] == out["final_date"])
    edgar_ok = out["edgar_timing"].isin(KNOWN_TIMES) & (out["edgar_filing_date"] == out["final_date"])
    out["final_timing"] = np.where(ibes_ok, out["ibes_timing"], np.where(edgar_ok, out["edgar_timing"], "UNKNOWN"))
    out["timing_source"] = np.where(ibes_ok, "ibes", np.where(edgar_ok, "edgar_acceptance", "none"))
    both = out["ibes_timing"].isin(KNOWN_TIMES) & out["edgar_timing"].isin(KNOWN_TIMES)
    out["edgar_agrees_with_ibes"] = pd.Series(out["ibes_timing"] == out["edgar_timing"]).astype("boolean").where(both)
    return out


def attach_llm(df: pd.DataFrame, llm: pd.DataFrame | None) -> pd.DataFrame:
    out = df.copy()
    if llm is None:
        out["llm_date"], out["llm_timing"], out["llm_status"] = pd.NaT, None, "pending"
        return out
    missing = [c for c in LLM_COLUMNS if c not in llm.columns]
    if missing:
        raise SystemExit(f"llm_timing.csv is missing columns {missing}. Expected {LLM_COLUMNS}.")
    out = out.merge(llm[LLM_COLUMNS].rename(columns={"accession": "edgar_accession"}), on="edgar_accession", how="left")
    out["llm_status"] = np.where(out["edgar_accession"].isna(), "no_filing",
                                 np.where(out["llm_timing"].notna(), "extracted", "not_extracted"))
    return out


def build(compare: pd.DataFrame, filings: pd.DataFrame, links: pd.DataFrame, llm: pd.DataFrame | None = None) -> pd.DataFrame:
    events = compare[compare["permno"].notna()].copy()
    for col in ["period_end", "rdq", "ibes_anndats"]:
        events[col] = pd.to_datetime(events[col])
    events["permno"] = events["permno"].astype(int)

    filings = filings.copy()
    filings["filing_date"] = pd.to_datetime(filings["filing_date"])
    filings["permno"] = lookup_permno(links, "cik", filings["cik"].astype(str).str.zfill(10), filings["filing_date"])
    filings = filings[filings["permno"].notna()].assign(permno=lambda d: d["permno"].astype(int))

    out = attach_llm(pick_final_timing(match_filings(pick_final_date(events), filings)), llm)
    if out.duplicated(["permno", "period_end"]).any():
        raise SystemExit("earnings_events has two rows for one permno and fiscal quarter. Check the inputs.")
    if len(out) != len(events):
        raise SystemExit(f"Row count changed from {len(events)} to {len(out)} while building earnings_events.")
    for col in ["period_end", "rdq", "ibes_anndats", "final_date", "llm_date"]:
        out[col] = pd.to_datetime(out[col]).dt.strftime("%Y-%m-%d")
    return out[COLUMNS].sort_values(["permno", "period_end"]).reset_index(drop=True)


def main() -> None:
    folder = config.processed_dir(AREA)
    compare = pd.read_csv(folder / "earnings_dates_compare.csv")
    filings = pd.read_csv(folder / "edgar_earnings_8k.csv", dtype={"cik": str})
    llm_path = folder / "llm_timing.csv"
    llm = pd.read_csv(llm_path) if llm_path.exists() else None
    result = build(compare, filings, load_links(), llm)
    path = write_processed(result, "earnings_events", AREA)

    unmatched = len(filings) - result["edgar_accession"].notna().sum()
    print(f"{len(result)} events for {result['permno'].nunique()} companies. Wrote {path}")
    print(f"EDGAR filings matched to an event: {result['edgar_accession'].notna().sum()} of {len(filings)} "
          f"({unmatched} left over, such as extra Item 2.02 filings)")
    print(result["timing_source"].value_counts().to_string())
    agree = result["edgar_agrees_with_ibes"].dropna()
    if len(agree):
        print(f"EDGAR acceptance time agrees with I/B/E/S timing on {agree.mean():.1%} of {len(agree)} events")
    print(f"LLM status: {result['llm_status'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
