import pandas as pd
import pytest

from src.options.straddle import build, select_contracts
from src.options.trades import per_event


def window(timing="AMC"):
    days = ["2020-07-28", "2020-07-29", "2020-07-30", "2020-07-31"]
    return pd.DataFrame({"permno": 1, "period_end": "2020-06-30", "rel_day": [-2, -1, 0, 1], "date": days,
                         "day0_date": "2020-07-30", "secid": 500, "close": [100.0, 100.2, 106.0, 105.0],
                         "ret": [0.0, 0.002, 0.058, -0.01], "final_timing": timing})


def quotes_on_day_m1():
    # Expiry on day 0 must be skipped (it dies at the day 0 close). Strike 100 is nearest the 100.2 close,
    # strike 102.5 has only a call, so it cannot make a straddle.
    return pd.DataFrame({
        "secid": 500, "date": "2020-07-29",
        "exdate": ["2020-07-30", "2020-07-30", "2020-08-07", "2020-08-07", "2020-08-07", "2020-08-07", "2020-08-07"],
        "cp_flag": ["C", "P", "C", "P", "C", "P", "C"],
        "strike_price": [100000, 100000, 100000, 100000, 97500, 97500, 102500],
        "best_bid": [1, 1, 2.0, 2.0, 3, 1, 1], "best_offer": [1.1, 1.1, 2.2, 2.2, 3.2, 1.1, 1.1],
        "volume": 10, "optionid": [11, 12, 21, 22, 31, 32, 41]})


def test_select_takes_first_expiry_after_day0_and_nearest_strike_with_both_sides():
    c = select_contracts(window(), quotes_on_day_m1()).iloc[0]
    assert (c["exdate"], c["strike"], c["call_optionid"], c["put_optionid"]) == ("2020-08-07", 100.0, 21, 22)


def straddle_quotes():
    rows = []
    for day, cb, pb in [("2020-07-28", 2.0, 2.0), ("2020-07-29", 2.0, 2.0), ("2020-07-30", 6.0, 0.1), ("2020-07-31", 5.0, 0.05)]:
        rows += [{"optionid": 21, "date": day, "best_bid": cb, "best_offer": cb + 0.2, "impl_volatility": 0.3, "volume": 5, "cfadj": 1},
                 {"optionid": 22, "date": day, "best_bid": pb, "best_offer": pb + 0.2, "impl_volatility": 0.3, "volume": 5, "cfadj": 1}]
    return pd.DataFrame(rows)


def test_build_and_trade_pnl():
    w = window()
    s = build(select_contracts(w, quotes_on_day_m1()), w, straddle_quotes())
    assert set(s["status"]) == {"ok"} and len(s) == 4
    e = per_event(s).iloc[0]
    # day -1: bid 4.0, offer 4.4, mid 4.2. day 0: bid 6.1, offer 6.5, mid 6.3. The stock jumped, the short loses.
    assert e["correct_gross"] == pytest.approx((4.2 - 6.3) / 4.2)
    assert e["correct_net"] == pytest.approx((4.0 - 6.5) / 4.2)
    assert e["correct_net"] == pytest.approx(e["correct_gross"] - e["correct_entry_cost"] - e["correct_exit_cost"])
    assert e["naive_gross"] == pytest.approx(0.0)  # AMC naive trade is day -2 to -1, before the news
    assert e["implied_move"] == pytest.approx(4.2 / 100.2)


def test_bmo_naive_is_the_correct_trade():
    w = window("BMO")
    e = per_event(build(select_contracts(w, quotes_on_day_m1()), w, straddle_quotes())).iloc[0]
    assert e["naive_net"] == pytest.approx(e["correct_net"])


def test_unquoted_trade_day_stops():
    w = window()
    q = straddle_quotes()
    s = build(select_contracts(w, quotes_on_day_m1()), w, q[q["date"] != "2020-07-30"])
    with pytest.raises(SystemExit, match="not ok"):
        per_event(s)
