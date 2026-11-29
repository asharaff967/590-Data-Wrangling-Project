import pandas as pd
import pytest

from src.earnings.events import build


def compare():
    return pd.DataFrame({
        "permno": [1, 1, 1, 2, None],
        "period_end": ["2020-03-31", "2020-06-30", "2020-09-30", "2020-03-31", "2020-03-31"],
        "fyearq": [2020] * 5, "fqtr": [1, 2, 3, 1, 1],
        # agree, Compustat a day earlier, I/B/E/S only, I/B/E/S time unknown, and a row with no permno
        "rdq": ["2020-04-30", "2020-07-29", None, "2020-04-22", "2020-04-15"],
        "ibes_anndats": ["2020-04-30", "2020-07-30", "2020-10-28", "2020-04-22", None],
        "ibes_timing": ["AMC", "AMC", "BMO", "UNKNOWN", "NO_IBES"],
        "status": ["same_day", "off_by_one_day", "ibes_only", "same_day", "compustat_only"],
    })


def filings():
    return pd.DataFrame({
        "cik": ["0000000011", "0000000011", "0000000011", "0000000011", "0000000022"],
        "accession": ["a1", "a2", "extra", "a3", "b1"],
        "filing_date": ["2020-04-30", "2020-07-29", "2020-08-15", "2020-10-28", "2020-04-22"],
        "accepted_et": ["2020-04-30 16:35:00-04:00", "2020-07-29 16:10:00-04:00", "2020-08-15 09:00:00-04:00",
                        "2020-10-28 11:00:00-04:00", "2020-04-22 07:30:00-04:00"],
        "edgar_timing": ["AMC", "AMC", "BMO", "DURING", "BMO"],
    })


def links():
    out = pd.DataFrame({"permno": [1, 2], "id_type": ["cik", "cik"], "id_value": ["0000000011", "0000000022"]})
    out["valid_from"], out["valid_to"], out["is_primary"] = pd.Timestamp("2000-01-01"), pd.NaT, 1
    return out


def run(llm=None):
    return build(compare(), filings(), links(), llm).set_index(["permno", "period_end"])


def test_one_row_per_company_quarter_and_unlinked_rows_left_out():
    out = run()
    assert len(out) == 4 and not out.index.duplicated().any()


def test_final_date_is_the_earlier_date():
    out = run()
    assert out.loc[(1, "2020-06-30"), "final_date"] == "2020-07-29"
    assert out.loc[(1, "2020-06-30"), "date_source"] == "compustat_earlier"


def test_timing_falls_back_to_edgar_when_ibes_is_not_on_the_final_date():
    out = run()
    q2 = out.loc[(1, "2020-06-30")]
    assert (q2["final_timing"], q2["timing_source"]) == ("AMC", "edgar_acceptance")
    q1_b = out.loc[(2, "2020-03-31")]
    assert (q1_b["final_timing"], q1_b["timing_source"]) == ("BMO", "edgar_acceptance")  # I/B/E/S time unknown


def test_extra_item_202_filing_is_not_attached():
    assert "extra" not in set(run()["edgar_accession"])


def test_edgar_and_ibes_agreement_flag():
    out = run()
    assert out.loc[(1, "2020-03-31"), "edgar_agrees_with_ibes"] == True  # noqa: E712
    assert out.loc[(1, "2020-09-30"), "edgar_agrees_with_ibes"] == False  # noqa: E712
    assert pd.isna(out.loc[(2, "2020-03-31"), "edgar_agrees_with_ibes"])


def test_llm_pending_until_file_exists_then_merged_by_accession():
    assert set(run()["llm_status"]) == {"pending"}
    llm = pd.DataFrame({"accession": ["a1"], "llm_date": ["2020-04-30"], "llm_timing": ["AMC"]})
    out = run(llm)
    assert out.loc[(1, "2020-03-31"), "llm_status"] == "extracted"
    assert out.loc[(1, "2020-06-30"), "llm_status"] == "not_extracted"


def test_llm_file_with_wrong_columns_fails_loudly():
    with pytest.raises(SystemExit, match="llm_timing.csv"):
        run(pd.DataFrame({"accession": ["a1"], "date": ["2020-04-30"]}))
