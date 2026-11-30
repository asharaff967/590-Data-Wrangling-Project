import pandas as pd

from src.options.event_window import build, find_day0


def cal(*days):
    return pd.DatetimeIndex(pd.to_datetime(list(days)))


def test_day0_is_same_day_for_bmo_and_next_day_for_amc():
    c = cal("2020-07-29", "2020-07-30", "2020-07-31", "2020-08-03")
    assert c[find_day0(pd.Timestamp("2020-07-30"), "BMO", c)] == pd.Timestamp("2020-07-30")
    assert c[find_day0(pd.Timestamp("2020-07-30"), "AMC", c)] == pd.Timestamp("2020-07-31")
    assert c[find_day0(pd.Timestamp("2020-07-31"), "AMC", c)] == pd.Timestamp("2020-08-03")  # over the weekend
    assert find_day0(pd.Timestamp("2020-07-30"), "UNKNOWN", c) is None


def frames():
    days = pd.bdate_range("2020-07-10", "2020-08-21")
    events = pd.DataFrame({"permno": [1, 1], "period_end": ["2020-06-30", "2020-09-30"],
                           "final_date": ["2020-07-30", "2020-07-30"], "final_timing": ["AMC", "UNKNOWN"]})
    links = pd.DataFrame({"permno": [1], "id_type": ["secid"], "id_value": ["500"], "valid_from": ["2000-01-01"],
                          "valid_to": [None], "is_primary": [1]})
    secprd = pd.DataFrame({"secid": 500, "date": days, "close": 100.0, "return": 0.0})
    std = pd.concat([pd.DataFrame({"secid": 500, "date": days, "days": 30, "cp_flag": f,
                                   "impl_volatility": 0.3}) for f in "CP"])
    std.loc[std["date"] == "2020-07-31", "impl_volatility"] = 0.2  # crush on day 0
    quotes = pd.DataFrame({
        "secid": 500, "date": pd.to_datetime(["2020-07-30"] * 4), "exdate": pd.to_datetime(
            ["2020-08-21", "2020-08-21", "2020-08-21", "2020-07-31"]),
        "cp_flag": ["C", "P", "C", "C"], "best_bid": [1.0, 2.0, 0.0, 1.0], "best_offer": [1.2, 2.2, 0.1, 1.2],
        "delta": [0.5, -0.45, 0.5, 0.5], "volume": [10, 20, 5, 7]})  # zero bid and 1 day expiry are dropped
    return events, links, secprd, std, quotes


def test_window_rows_iv_and_spreads():
    out = build(*frames()).set_index(["period_end", "rel_day"])
    q = out.loc[("2020-06-30", -1)]  # announcement date of an AMC event is day -1
    assert q["date"] == "2020-07-30" and q["day0_date"] == "2020-07-31"
    assert q["n_quotes"] == 2 and q["opt_volume"] == 30
    assert abs(q["med_rel_spread"] - (0.2 / 1.1 + 0.2 / 2.1) / 2) < 1e-12
    assert out.loc[("2020-06-30", 0), "iv30"] == 0.2 and out.loc[("2020-06-30", 0), "status"] == "no_quotes"
    assert len(out.loc["2020-06-30"]) == 21


def test_unknown_timing_kept_with_status():
    out = build(*frames())
    unk = out[out["period_end"] == "2020-09-30"]
    assert len(unk) == 1 and unk.iloc[0]["status"] == "no_timing"
