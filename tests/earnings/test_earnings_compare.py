import pandas as pd

from src.earnings.compare import build, summarize


def comp_frame():
    return pd.DataFrame({
        "tic": ["AAA", "AAA", "AAA", "AAA", "BBB", "NEW", "NEW"],
        "gvkey": ["000001"] * 4 + ["000002", "000003", "000003"],
        "datadate": ["2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31", "2020-03-28", "2020-03-31", "2023-03-31"],
        "rdq": ["2020-04-30", "2020-07-30", "2020-10-28", None, "2020-04-22", "2020-04-29", "2023-04-26"],
        "fyearq": [2020] * 6 + [2023],
        "fqtr": [1, 2, 3, 4, 1, 1, 1],
    })


def ibes_frame():
    return pd.DataFrame({
        # ticker is the I/B/E/S ticker, oftic the exchange ticker at the time. NEW was called OLD
        # before 2022, and I/B/E/S kept one ticker (OLDI) through the rename.
        "ticker": ["AAA", "AAA", "AAA", "AAA", "BBBI", "BBBI", "CCC", "OLDI", "OLDI"],
        "oftic": ["AAA", "AAA", "AAA", "AAA", "BBB", "BBB", "CCC", "OLD", "NEW"],
        "pends": ["2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31", "2020-03-31", "2020-03-31",
                  "2020-03-31", "2020-03-31", "2023-03-31"],
        # same day, off by one (AMC), differs by days, ibes only, matched within tolerance,
        # a later revision that must be dropped, a company with no link, and the renamed company
        "anndats": ["2020-04-30", "2020-07-29", "2020-10-20", "2021-02-02", "2020-04-22", "2020-05-30",
                    "2020-04-15", "2020-04-29", "2023-04-26"],
        "anntims": ["07:00:00", "16:30:00", "00:00:00", "16:10:00", "08:00:00", "10:00:00", "12:00:00",
                    "16:05:00", "16:05:00"],
    })


def links_frame():
    rows = [
        (1, "gvkey", "000001"), (1, "ibes_ticker", "AAA"),
        (2, "gvkey", "000002"), (2, "ibes_ticker", "BBBI"),
        (3, "gvkey", "000003"), (3, "ibes_ticker", "OLDI"),
    ]
    links = pd.DataFrame(rows, columns=["permno", "id_type", "id_value"])
    links["valid_from"] = pd.Timestamp("2000-01-01")
    links["valid_to"] = pd.NaT
    links["is_primary"] = 1
    return links


def security_frame():
    return pd.DataFrame({"permno": [1, 2, 3], "pilot_ticker": ["AAA", "BBB", "NEW"]})


def run():
    return build(comp_frame(), ibes_frame(), links_frame(), security_frame())


def test_status_labels():
    out = run()
    aaa = out[out["ticker"] == "AAA"].set_index("period_end")["status"]
    assert aaa[pd.Timestamp("2020-03-31")] == "same_day"
    assert aaa[pd.Timestamp("2020-06-30")] == "off_by_one_day"
    assert aaa[pd.Timestamp("2020-09-30")] == "differs_by_more"
    assert aaa[pd.Timestamp("2020-12-31")] == "ibes_only"


def test_fuzzy_period_end_and_revision_dedupe():
    out = run()
    bbb = out[out["ticker"] == "BBB"]
    assert len(bbb) == 1  # revision row dropped, 3 day period end gap matched
    assert bbb.iloc[0]["status"] == "same_day"
    assert bbb.iloc[0]["ibes_timing"] == "BMO"


def test_renamed_company_matches_across_the_rename():
    out = run()
    new = out[out["ticker"] == "NEW"]
    assert list(new["status"]) == ["same_day", "same_day"]  # matched before and after OLD became NEW
    assert set(new["permno"]) == {3}


def test_company_without_link_is_kept_and_flagged():
    out = run()
    ccc = out[out["ticker"] == "CCC"]
    assert len(ccc) == 1 and ccc.iloc[0]["status"] == "ibes_only"
    assert pd.isna(ccc.iloc[0]["permno"])


def test_timing_buckets():
    out = run().set_index(["ticker", "period_end"])
    assert out.loc[("AAA", pd.Timestamp("2020-06-30")), "ibes_timing"] == "AMC"
    assert out.loc[("AAA", pd.Timestamp("2020-09-30")), "ibes_timing"] == "UNKNOWN"


def test_summary_runs_and_counts_rows():
    out = run()
    text = summarize(out)
    assert f"Rows (company and fiscal period): {len(out)}" in text
    assert "Rows with no permno link: 1" in text
    assert "same_day" in text and "Coverage by fiscal year" in text
