import pandas as pd
import pytest

from src.integration.security_links import build_links, lookup_permno


def frames():
    # Ticker XYZ was reused: an ETF (permno 900) held it first, then permno 100, which was called
    # OLD before 2015. Permno 100 has two OptionMetrics secids for a while, one with a weak score.
    names = pd.DataFrame({
        "permno": [900, 100, 100, 100, 200],
        "ticker": ["XYZ", "OLD", "XYZ", "XYZ", "ABC"],
        "comnam": ["SOME ETF", "OLD CO", "XYZ CO", "XYZ CO", "ABC CO"],
        "namedt": ["2010-01-01", "2005-01-01", "2015-01-01", "2018-01-01", "2000-01-01"],
        "nameenddt": ["2012-12-31", "2014-12-31", "2017-12-31", None, None],
        "shrcd": [73, 11, 11, 11, 11],
    })
    opcrsp = pd.DataFrame({
        "secid": [1.0, 7.0, 2.0], "permno": [100, 100, 200],
        "sdate": ["2005-01-01", "2005-01-01", "2000-01-01"], "edate": [None, "2019-06-12", None],
        "score": [1.0, 5.0, 1.0],
    })
    ccm = pd.DataFrame({
        "gvkey": ["10", "10", "20"], "lpermno": [100.0, 100.0, 200.0],
        "linktype": ["LC", "LC", "LU"], "linkprim": ["C", "P", "P"],
        "linkdt": ["1990-01-01", "2005-01-01", "2000-01-01"], "linkenddt": ["2004-12-31", None, None],
    })
    ibcrsp = pd.DataFrame({
        "ticker": ["OLDI", "ABCI"], "permno": [100, 200],
        "sdate": ["2005-01-01", "2000-01-01"], "edate": [None, None], "score": [1.0, 1.0],
    })
    company = pd.DataFrame({"gvkey": ["000010", "000020"], "cik": ["999", "222"]})
    history = pd.DataFrame({
        "gvkey": ["000010", "000010"], "cik": ["111", "999"],
        "valid_from": [None, "2021-01-01"], "valid_to": ["2020-12-31", None], "source": ["test", "test"],
    })
    return names, opcrsp, ccm, ibcrsp, company, history


def build(anchor="2024-06-28", tickers=("XYZ", "ABC")):
    return build_links(*frames(), tickers=list(tickers), anchor=pd.Timestamp(anchor))


def test_each_ticker_resolves_to_one_common_stock_permno():
    security, _ = build()
    assert dict(zip(security["pilot_ticker"], security["permno"])) == {"XYZ": 100, "ABC": 200}  # not the ETF


def test_earlier_ticker_stays_with_the_same_permno():
    _, links = build()
    tickers = links[(links["permno"] == 100) & (links["id_type"] == "ticker")]
    assert list(tickers["id_value"]) == ["OLD", "XYZ"]
    assert list(tickers["valid_from"]) == ["2005-01-01", "2015-01-01"]  # two XYZ rows merged into one


def test_weak_overlapping_link_is_not_primary():
    _, links = build()
    secids = links[(links["permno"] == 100) & (links["id_type"] == "secid")].set_index("id_value")
    assert secids.loc["1", "is_primary"] == 1
    assert secids.loc["7", "is_primary"] == 0
    assert "overlaps_better_link" in secids.loc["7", "flags"] and "weak_score" in secids.loc["7", "flags"]


def test_cik_history_overrides_company_table():
    _, links = build()
    ciks = links[(links["permno"] == 100) & (links["id_type"] == "cik")]
    assert list(ciks["id_value"]) == ["0000000111", "0000000999"]
    assert list(ciks["valid_to"].fillna("")) == ["2020-12-31", ""]


def test_one_primary_link_per_type_and_date():
    _, links = build()
    primary = links[links["is_primary"] == 1]
    for _, group in primary.groupby(["permno", "id_type"]):
        g = group.sort_values("valid_from")
        ends = pd.to_datetime(g["valid_to"]).fillna(pd.Timestamp("2200-01-01"))
        assert (pd.to_datetime(g["valid_from"]).iloc[1:].values > ends.iloc[:-1].values).all()


def test_ticker_with_no_permno_on_anchor_stops_the_build():
    with pytest.raises(SystemExit, match="XYZ"):
        build(anchor="2013-06-30")  # only the ETF held XYZ then, and it is not common stock


def test_lookup_uses_the_date():
    _, links = build()
    links["valid_from"] = pd.to_datetime(links["valid_from"])
    links["valid_to"] = pd.to_datetime(links["valid_to"])
    ids = pd.Series(["0000000111", "0000000111", "0000000999"])
    dates = pd.Series(["2019-05-01", "2022-05-01", "2022-05-01"])
    assert list(lookup_permno(links, "cik", ids, dates)) == [100, pd.NA, 100]
