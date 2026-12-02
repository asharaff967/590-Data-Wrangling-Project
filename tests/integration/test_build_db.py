import sqlite3

import pandas as pd
import pytest

from src.integration.build_db import build, read_queries


def inputs():
    security = pd.DataFrame({"permno": [1, 2], "pilot_ticker": ["AAA", "BBB"], "comnam": ["A CO", "B CO"]})
    links = pd.DataFrame({
        "permno": [1, 2], "id_type": ["secid", "secid"], "id_value": ["11", "22"],
        "valid_from": ["2000-01-01", "2000-01-01"], "valid_to": [None, None], "score": [1.0, 1.0],
        "is_primary": [1, 1], "source": ["test", "test"], "flags": [None, None],
    })
    events = pd.DataFrame({
        "permno": [1], "period_end": ["2020-03-31"], "fyearq": [2020], "fqtr": [1], "rdq": ["2020-04-30"],
        "ibes_anndats": ["2020-04-30"], "ibes_timing": ["AMC"], "edgar_accession": ["a1"],
        "edgar_accepted_et": ["2020-04-30 16:35:00-04:00"], "edgar_timing": ["AMC"], "edgar_agrees_with_ibes": [True],
        "llm_date": [None], "llm_timing": [None], "llm_status": ["pending"], "final_date": ["2020-04-30"],
        "date_source": ["both_agree"], "final_timing": ["AMC"], "timing_source": ["ibes"], "status": ["same_day"],
    })
    return {"security": security, "security_links": links, "earnings_events": events}


def test_builds_and_counts_rows(tmp_path):
    counts = build(tmp_path / "t.sqlite", inputs())
    assert counts == {"security": 2, "security_links": 2, "earnings_events": 1}


def test_every_example_query_runs(tmp_path):
    db = tmp_path / "t.sqlite"
    build(db, inputs())
    con = sqlite3.connect(db)
    queries = read_queries()
    assert "events_by_company_and_timing" in queries
    for sql in queries.values():
        pd.read_sql_query(sql, con)
    con.close()


def test_fact_row_for_unknown_permno_fails_and_leaves_no_file(tmp_path):
    bad = inputs()
    bad["earnings_events"] = bad["earnings_events"].assign(permno=[99])
    with pytest.raises(SystemExit, match="earnings_events"):
        build(tmp_path / "t.sqlite", bad)
    assert not (tmp_path / "t.sqlite").exists()


def test_duplicate_key_fails(tmp_path):
    bad = inputs()
    bad["earnings_events"] = pd.concat([bad["earnings_events"]] * 2, ignore_index=True)
    with pytest.raises(SystemExit, match="duplicated"):
        build(tmp_path / "t.sqlite", bad)


def test_missing_column_fails(tmp_path):
    bad = inputs()
    bad["security"] = bad["security"].drop(columns=["comnam"])
    with pytest.raises(SystemExit, match="comnam"):
        build(tmp_path / "t.sqlite", bad)


def window_and_quotes():
    window = pd.DataFrame({
        "permno": [1], "period_end": ["2020-03-31"], "rel_day": [0], "date": ["2020-05-01"], "day0_date": ["2020-05-01"],
        "final_date": ["2020-04-30"], "final_timing": ["AMC"], "secid": [11], "close": [10.0], "ret": [0.01],
        "iv30_call": [0.3], "iv30_put": [0.3], "iv30": [0.3], "n_quotes": [1], "med_rel_spread": [0.05],
        "opt_volume": [10.0], "status": ["ok"]})
    quotes = pd.DataFrame({
        "permno": [1], "period_end": ["2020-03-31"], "rel_day": [0], "date": ["2020-05-01"], "optionid": [7],
        "exdate": ["2020-05-29"], "cp_flag": ["C"], "strike_price": [10000.0], "best_bid": [1.0], "best_offer": [1.1],
        "volume": [5.0], "open_interest": [9.0], "impl_volatility": [0.3], "delta": [0.5], "dte": [28],
        "rel_spread": [0.0952], "used_in_spread": [1]})
    return window, quotes


def test_option_quotes_load_and_link_to_the_event_window(tmp_path):
    ok = inputs()
    ok["option_event_window"], ok["option_quotes"] = window_and_quotes()
    counts = build(tmp_path / "t.sqlite", ok)
    assert counts["option_quotes"] == 1


def test_quote_for_a_day_outside_the_event_window_fails(tmp_path):
    bad = inputs()
    bad["option_event_window"], quotes = window_and_quotes()
    bad["option_quotes"] = quotes.assign(rel_day=[5])
    with pytest.raises(SystemExit, match="option_quotes"):
        build(tmp_path / "t.sqlite", bad)
