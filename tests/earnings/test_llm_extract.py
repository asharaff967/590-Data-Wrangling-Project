import json

import pandas as pd
import pytest

from src.earnings.llm_extract import build_tables, call_cost, parse_message, request_params, score


def message(answer: dict | str, stop_reason: str = "end_turn", tokens=(1000, 100)) -> dict:
    text = answer if isinstance(answer, str) else json.dumps(answer)
    return {"stop_reason": stop_reason, "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": text}],
            "usage": {"input_tokens": tokens[0], "output_tokens": tokens[1]}}


GOOD = {"is_earnings_release": True, "announcement_date": "2018-10-24", "timing": "AMC",
        "timing_basis": "conference_call", "call_time_et": "17:30", "evidence": "October 24, 2018 | 2:30 p.m. PT"}


def test_parse_good_answer():
    out = parse_message(message(GOOD))
    assert out["extract_status"] == "extracted"
    assert (out["llm_date"], out["llm_timing"], out["call_time_et"]) == ("2018-10-24", "AMC", "17:30")


def test_parse_no_date_keeps_row():
    out = parse_message(message({**GOOD, "announcement_date": "", "timing": "UNKNOWN", "timing_basis": "none"}))
    assert out["extract_status"] == "no_date" and out["llm_date"] is None and out["llm_timing"] == "UNKNOWN"


@pytest.mark.parametrize("bad", [{"announcement_date": "Oct 24, 2018"}, {"timing": "after close"}, {"call_time_et": "5pm"}])
def test_parse_rejects_bad_values(bad):
    assert parse_message(message({**GOOD, **bad}))["extract_status"] == "invalid_value"


def test_parse_flags_refusal_truncation_and_bad_json():
    assert parse_message(message(GOOD, stop_reason="refusal"))["extract_status"] == "refused"
    assert parse_message(message(GOOD, stop_reason="max_tokens"))["extract_status"] == "truncated"
    assert parse_message(message("not json"))["extract_status"] == "parse_error"


def test_cost_and_batch_discount():
    assert call_cost(1_000_000, 0, batch=False) == pytest.approx(2.0)
    assert call_cost(0, 1_000_000, batch=False) == pytest.approx(10.0)
    assert call_cost(1_000_000, 1_000_000, batch=True) == pytest.approx(6.0)


def test_request_sends_only_the_text():
    params = request_params("ACME reports results")
    assert "ACME reports results" in params["messages"][0]["content"]
    assert params["output_config"]["format"]["type"] == "json_schema"


def test_build_tables_keeps_every_release_and_prefers_batch():
    rel = pd.DataFrame({"accession": ["a-1", "a-2", "a-3"], "ticker": ["X"] * 3,
                        "filing_date": ["2020-01-01"] * 3, "has_text": [True, True, False]})
    pilot = [{"accession": "a-1", "mode": "pilot", "model": "m", "prompt_version": "v1",
              "message": message({**GOOD, "timing": "BMO"})}]
    batch = [{"accession": "a-1", "mode": "batch", "model": "m", "prompt_version": "v1", "message": message(GOOD)},
             {"accession": "a-2", "mode": "batch", "model": "m", "prompt_version": "v1", "result_type": "errored"}]
    timing, calls = build_tables(rel, batch, pilot)
    assert list(timing["accession"]) == ["a-1", "a-2", "a-3"]
    assert list(timing["extract_status"]) == ["extracted", "api_errored", "no_text"]
    assert timing.loc[0, "llm_timing"] == "AMC"  # batch answer wins
    assert list(calls["mode"]) == ["pilot", "batch"]  # both paid calls are counted
    assert calls["cost_usd"].sum() == pytest.approx(call_cost(1000, 100, False) + call_cost(1000, 100, True))


def test_score_counts_agreement():
    sheet = pd.DataFrame({"accession": ["a", "b", "c"], "llm_date": ["2020-01-02", "2020-02-03", None],
                          "llm_timing": ["AMC", "BMO", "UNKNOWN"], "hand_date": ["2020-01-02", "2020-02-03", ""],
                          "hand_timing": ["AMC", "AMC", ""]})
    out = score(sheet)
    assert (out["n"], out["date_agree"], out["timing_agree"], out["disagree"]) == (2, 2, 1, ["b"])
