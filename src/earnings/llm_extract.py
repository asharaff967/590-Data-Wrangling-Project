"""LLM step: read each earnings press release and extract the announcement date and BMO/AMC timing.

    python -m src.earnings.llm_extract pilot --n 5     # PAID. A few live calls to measure the cost per release
    python -m src.earnings.llm_extract submit          # PAID. Every release as one Message Batch (half price)
    python -m src.earnings.llm_extract collect         # waits for the batch and saves the raw results
    python -m src.earnings.llm_extract build           # offline: raw results -> llm_timing.csv, llm_calls.csv
    python -m src.earnings.llm_extract sample --n 30   # offline: random sample sheet for the hand check
    python -m src.earnings.llm_extract score           # offline: agreement rate from the filled sheet

Input is data/processed/earnings/edgar_releases.csv and its releases_text/<accession>.txt files.
The model only sees the release text. It is not given the EDGAR filing time, so its answer is an
independent source we can compare against EDGAR and I/B/E/S.

Paid calls are kept apart from the offline build, like a WRDS pull: raw API responses go to
data/raw/earnings/llm/ and are never overwritten, and make all only runs build. That folder is
committed to git (an exception to the raw data rule), so teammates do not pay for the calls again. Every call's tokens
and cost are written to llm_calls.csv, as the course asks for the cost of every paid call.
Needs ANTHROPIC_API_KEY in .env for the paid commands.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..common import config
from ..common.io_utils import write_processed
from .edgar import AREA

MODEL = "claude-sonnet-5-5"
EFFORT = "low"  # a short extraction, so little thinking is needed
MAX_TOKENS = 4000
PROMPT_VERSION = "v1"
# US dollars per million tokens for MODEL, Anthropic API price list checked 2026-11-29.
# The Batch API charges half of these.
PRICE_IN, PRICE_OUT = 2.00, 10.00
BATCH_DISCOUNT = 0.5
TIMINGS = ["BMO", "DURING", "AMC", "UNKNOWN"]
BASES = ["explicit_time", "conference_call", "none"]

SYSTEM = """You read one press release that a US company filed with the SEC as an exhibit to a Form 8-K. \
Fill in the JSON fields from the text only. Do not use outside knowledge and do not guess.

is_earnings_release: true if the release reports the company's quarterly or annual financial results, \
false otherwise (for example vehicle production and delivery figures, a dividend notice, an investor day).

announcement_date: the date the release itself was issued, as YYYY-MM-DD. Take it from the dateline \
(for example "REDMOND, Wash. -- October 24, 2018 --") or from wording such as "today, January 5, 2021". \
Never use the end of the fiscal period. Use an empty string if the text does not state the date.

timing: when the release was issued relative to the regular US stock market session on announcement_date, \
9:30 a.m. to 4:00 p.m. US Eastern time (ET). Convert Pacific (PT) and Central (CT) times to ET.
  BMO = before 9:30 a.m. ET, DURING = from 9:30 a.m. to 4:00 p.m. ET, AMC = at or after 4:00 p.m. ET,
  UNKNOWN = the text does not support a choice.
Decide in this order:
  1. If the text states the time the release was issued, use it (timing_basis explicit_time).
  2. Otherwise, if the text schedules a conference call or webcast about these results on announcement_date \
(often "today"), use the call start time in ET (timing_basis conference_call). A release comes out before its call:
     call before 12:00 p.m. ET -> BMO (morning calls follow a release issued before the open),
     call at or after 4:00 p.m. ET -> AMC (evening calls follow a release issued at the close),
     call from 12:00 to 4:00 p.m. ET -> UNKNOWN.
  3. Otherwise UNKNOWN (timing_basis none). A call on a later date does not count.

call_time_et: start time of that same-day conference call in ET as HH:MM (24 hour clock), empty string if none.

evidence: one or two short quotes copied exactly from the text that support the date and the timing, \
separated by " | ". Empty string if there is nothing to quote."""

SCHEMA = {
    "type": "object",
    "properties": {
        "is_earnings_release": {"type": "boolean"},
        "announcement_date": {"type": "string"},
        "timing": {"type": "string", "enum": TIMINGS},
        "timing_basis": {"type": "string", "enum": BASES},
        "call_time_et": {"type": "string"},
        "evidence": {"type": "string"},
    },
    "required": ["is_earnings_release", "announcement_date", "timing", "timing_basis", "call_time_et", "evidence"],
    "additionalProperties": False,
}

OUT_COLUMNS = ["accession", "ticker", "filing_date", "llm_date", "llm_timing", "timing_basis", "call_time_et",
               "is_earnings_release", "evidence", "extract_status", "model", "prompt_version"]
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def raw_folder() -> Path:
    return config.raw_dir(AREA) / "llm"


def request_params(text: str) -> dict:
    """The Messages API parameters for one release. The same for live and batch calls."""
    return {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "system": SYSTEM,
        "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        "messages": [{"role": "user", "content": f"<press_release>\n{text}\n</press_release>"}],
    }


def call_cost(input_tokens: int, output_tokens: int, batch: bool) -> float:
    """US dollars for one call. Output tokens include the model's thinking, which is billed as output."""
    usd = (input_tokens * PRICE_IN + output_tokens * PRICE_OUT) / 1e6
    return usd * BATCH_DISCOUNT if batch else usd


def parse_message(msg: dict) -> dict:
    """Turn one raw API message (as a dict) into our columns, with an extract_status instead of failing."""
    out = {"llm_date": None, "llm_timing": "UNKNOWN", "timing_basis": None, "call_time_et": None,
           "is_earnings_release": None, "evidence": None}
    if msg.get("stop_reason") == "refusal":
        return {**out, "extract_status": "refused"}
    if msg.get("stop_reason") == "max_tokens":
        return {**out, "extract_status": "truncated"}
    text = "".join(b.get("text", "") for b in msg.get("content", []) if b.get("type") == "text")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {**out, "extract_status": "parse_error"}
    date, timing = data.get("announcement_date", ""), data.get("timing")
    call = data.get("call_time_et", "")
    if timing not in TIMINGS or data.get("timing_basis") not in BASES or (date and not _DATE.match(date)) \
            or (call and not _HHMM.match(call)):
        return {**out, "extract_status": "invalid_value"}
    return {
        "llm_date": date or None, "llm_timing": timing, "timing_basis": data["timing_basis"],
        "call_time_et": call or None, "is_earnings_release": bool(data["is_earnings_release"]),
        "evidence": data.get("evidence") or None,
        "extract_status": "extracted" if date else "no_date",
    }


def load_releases() -> pd.DataFrame:
    path = config.processed_dir(AREA) / "edgar_releases.csv"
    if not path.exists():
        raise SystemExit(f"Missing {path}. Run make earnings-releases first.")
    df = pd.read_csv(path, dtype={"cik": str})
    has_text = df["text_path"].notna() & df["text_path"].map(lambda p: isinstance(p, str) and (config.ROOT / p).exists())
    return df.assign(has_text=has_text)


def read_text(rel_path: str) -> str:
    return (config.ROOT / rel_path).read_text()


def client():
    import anthropic  # only the paid commands need the package and the key

    if not os.getenv("ANTHROPIC_API_KEY"):
        raise SystemExit("ANTHROPIC_API_KEY is not set. Add it to .env.")
    return anthropic.Anthropic()


def append_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---- paid commands -------------------------------------------------------------------------------

def cmd_pilot(args) -> None:
    """Live calls on a few random releases. Results are kept and count toward the total cost."""
    rel = load_releases()
    rel = rel[rel["has_text"]].sample(n=args.n, random_state=args.seed)
    api = client()
    rows = []
    for r in rel.itertuples():
        msg = api.messages.create(**request_params(read_text(r.text_path))).to_dict()
        cost = call_cost(msg["usage"]["input_tokens"], msg["usage"]["output_tokens"], batch=False)
        print(f"{r.ticker} {r.accession}: {msg['usage']['input_tokens']} in, {msg['usage']['output_tokens']} out, "
              f"${cost:.4f} -> {parse_message(msg)}")
        rows.append({"accession": r.accession, "mode": "pilot", "n_chars": int(r.n_chars), "called_at_utc": now_utc(),
                     "model": MODEL, "prompt_version": PROMPT_VERSION, "message": msg})
    append_jsonl(raw_folder() / "pilot_results.jsonl", rows)
    usd_per_char = sum(call_cost(x["message"]["usage"]["input_tokens"], x["message"]["usage"]["output_tokens"], True)
                       for x in rows) / sum(x["n_chars"] for x in rows)
    all_rel = load_releases()
    estimate = usd_per_char * all_rel.loc[all_rel["has_text"], "n_chars"].sum()
    print(f"Pilot cost ${sum(call_cost(x['message']['usage']['input_tokens'], x['message']['usage']['output_tokens'], False) for x in rows):.4f}. "
          f"Estimated batch cost for all {int(all_rel['has_text'].sum())} releases: ${estimate:.2f}")


def estimate_batch_usd(rel: pd.DataFrame) -> float:
    pilots = read_jsonl(raw_folder() / "pilot_results.jsonl")
    if not pilots:
        raise SystemExit("Run the pilot first so the batch cost can be estimated from real token counts.")
    usd = sum(call_cost(p["message"]["usage"]["input_tokens"], p["message"]["usage"]["output_tokens"], True) for p in pilots)
    return usd / sum(p["n_chars"] for p in pilots) * rel["n_chars"].sum()


def cmd_submit(args) -> None:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    folder = raw_folder()
    if list(folder.glob("batch_*.json")) and not args.force:
        raise SystemExit(f"A batch was already submitted (see {folder}). Rerun with --force to pay for another one.")
    rel = load_releases()
    rel = rel[rel["has_text"]]
    estimate = estimate_batch_usd(rel)
    print(f"{len(rel)} releases, estimated cost ${estimate:.2f} (cap ${args.max_usd:.2f})")
    if estimate > args.max_usd:
        raise SystemExit("Estimated cost is above the cap. Nothing was sent.")
    requests = [Request(custom_id=r.accession, params=MessageCreateParamsNonStreaming(**request_params(read_text(r.text_path))))
                for r in rel.itertuples()]
    batch = client().messages.batches.create(requests=requests)
    meta = {"batch_id": batch.id, "submitted_at_utc": now_utc(), "n_requests": len(requests), "model": MODEL,
            "effort": EFFORT, "prompt_version": PROMPT_VERSION, "estimated_usd": round(estimate, 4)}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"batch_{batch.id}.json").write_text(json.dumps(meta, indent=2))
    print(f"Submitted batch {batch.id}. Run: python -m src.earnings.llm_extract collect")


def latest_batch_meta() -> dict:
    metas = sorted(raw_folder().glob("batch_*.json"), key=lambda p: p.stat().st_mtime)
    if not metas:
        raise SystemExit("No batch submitted yet. Run submit first.")
    return json.loads(metas[-1].read_text())


def cmd_collect(args) -> None:
    meta = latest_batch_meta()
    out = raw_folder() / f"results_{meta['batch_id']}.jsonl"
    if out.exists():
        raise SystemExit(f"{out} already exists. Raw results are immutable.")
    api = client()
    while True:
        batch = api.messages.batches.retrieve(meta["batch_id"])
        counts = batch.request_counts
        print(f"{now_utc()} {batch.processing_status}: processing {counts.processing}, succeeded {counts.succeeded}, "
              f"errored {counts.errored}", flush=True)
        if batch.processing_status == "ended":
            break
        time.sleep(args.poll)
    rows = []
    for res in api.messages.batches.results(meta["batch_id"]):
        row = {"accession": res.custom_id, "mode": "batch", "result_type": res.result.type,
               "model": meta["model"], "prompt_version": meta["prompt_version"]}
        if res.result.type == "succeeded":
            row["message"] = res.result.message.to_dict()
        elif res.result.type == "errored":
            row["error"] = res.result.error.to_dict()
        rows.append(row)
    append_jsonl(out, rows)
    print(f"Saved {len(rows)} results to {out}")


# ---- offline commands ----------------------------------------------------------------------------

def build_tables(rel: pd.DataFrame, batch_rows: list[dict], pilot_rows: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """llm_timing (one row per release) and llm_calls (one row per paid call). The batch answer wins over a pilot one."""
    calls, answers = [], {}
    for row in pilot_rows + batch_rows:  # batch rows come last, so they overwrite pilot answers
        batch = row["mode"] == "batch"
        msg = row.get("message")
        if msg is None:
            answers[row["accession"]] = {"extract_status": f"api_{row.get('result_type', 'error')}", "llm_timing": "UNKNOWN"}
            continue
        usage = msg["usage"]
        calls.append({"accession": row["accession"], "mode": row["mode"], "model": row["model"],
                      "input_tokens": usage["input_tokens"], "output_tokens": usage["output_tokens"],
                      "cost_usd": round(call_cost(usage["input_tokens"], usage["output_tokens"], batch), 6)})
        answers[row["accession"]] = {**parse_message(msg), "model": row["model"], "prompt_version": row["prompt_version"]}
    out = []
    for r in rel.itertuples():
        base = {"accession": r.accession, "ticker": r.ticker, "filing_date": r.filing_date}
        if not r.has_text:
            out.append({**base, "llm_timing": "UNKNOWN", "extract_status": "no_text"})
        else:
            out.append({**base, **answers.get(r.accession, {"llm_timing": "UNKNOWN", "extract_status": "not_sent"})})
    timing = pd.DataFrame(out).reindex(columns=OUT_COLUMNS)
    return timing, pd.DataFrame(calls, columns=["accession", "mode", "model", "input_tokens", "output_tokens", "cost_usd"])


def cmd_build(args) -> None:
    folder = raw_folder()
    results = sorted(folder.glob("results_*.jsonl"))
    if not results:
        print(f"No LLM results in {folder}, so llm_timing.csv is not built. "
              "It is committed to git, so pull main, or run the paid pilot, submit and collect steps.")
        return
    batch_rows = [row for p in results for row in read_jsonl(p)]
    timing, calls = build_tables(load_releases(), batch_rows, read_jsonl(folder / "pilot_results.jsonl"))
    write_processed(calls, "llm_calls", AREA)
    path = write_processed(timing, "llm_timing", AREA)
    print(timing["extract_status"].value_counts().to_string())
    print(timing["llm_timing"].value_counts().to_string())
    print(pd.crosstab(timing["llm_timing"], load_releases().set_index("accession").loc[timing["accession"], "edgar_timing"].values,
                      rownames=["llm"], colnames=["edgar acceptance"]).to_string())
    print(f"{len(calls)} paid calls, {calls['input_tokens'].sum()} input and {calls['output_tokens'].sum()} output tokens, "
          f"total ${calls['cost_usd'].sum():.4f}")
    print(f"Wrote {path}")


HAND_SHEET = config.DOCS / "llm_hand_check.csv"
HAND_COLUMNS = ["hand_date", "hand_timing", "hand_note"]


def cmd_sample(args) -> None:
    if HAND_SHEET.exists() and not args.force:
        raise SystemExit(f"{HAND_SHEET} exists and may already hold hand checks. Rerun with --force to replace it.")
    timing = pd.read_csv(config.processed_dir(AREA) / "llm_timing.csv")
    rel = load_releases().set_index("accession")
    pool = timing[timing["extract_status"].isin(["extracted", "no_date"])]
    sample = pool.sample(n=args.n, random_state=args.seed).sort_values(["ticker", "filing_date"])
    sample = sample.assign(text_path=rel.loc[sample["accession"], "text_path"].values,
                           exhibit_url=rel.loc[sample["accession"], "exhibit_url"].values)
    for col in HAND_COLUMNS:
        sample[col] = ""
    cols = ["accession", "ticker", "filing_date", "llm_date", "llm_timing", "timing_basis", "call_time_et",
            "is_earnings_release", "evidence", "text_path", "exhibit_url"] + HAND_COLUMNS
    sample[cols].to_csv(HAND_SHEET, index=False)
    print(f"Wrote {len(sample)} rows (seed {args.seed}) to {HAND_SHEET}. Fill hand_date and hand_timing from the release text.")


def score(sheet: pd.DataFrame) -> dict:
    done = sheet[sheet["hand_timing"].fillna("").astype(str).str.strip() != ""]
    if done.empty:
        raise SystemExit("No hand checks filled in yet.")
    hand_date = done["hand_date"].fillna("").astype(str).str.strip()
    llm_date = done["llm_date"].fillna("").astype(str).str.strip()
    date_ok = hand_date == llm_date
    timing_ok = done["hand_timing"].astype(str).str.strip().str.upper() == done["llm_timing"].astype(str).str.upper()
    both = date_ok & timing_ok
    return {"n": int(len(done)), "date_agree": int(date_ok.sum()), "timing_agree": int(timing_ok.sum()),
            "both_agree": int(both.sum()), "disagree": done.loc[~both, "accession"].tolist()}


def cmd_score(args) -> None:
    result = score(pd.read_csv(HAND_SHEET, dtype=str))
    n = result["n"]
    for key in ["date_agree", "timing_agree", "both_agree"]:
        print(f"{key}: {result[key]}/{n} = {result[key] / n:.1%}")
    print("Disagreements:", ", ".join(result["disagree"]) or "none")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pilot")
    p.add_argument("--n", type=int, default=5)
    p.add_argument("--seed", type=int, default=590)
    p = sub.add_parser("submit")
    p.add_argument("--max-usd", type=float, default=4.0, help="refuse to submit if the estimate is above this")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("collect")
    p.add_argument("--poll", type=int, default=60, help="seconds between status checks")
    sub.add_parser("build")
    p = sub.add_parser("sample")
    p.add_argument("--n", type=int, default=30)
    p.add_argument("--seed", type=int, default=590)
    p.add_argument("--force", action="store_true")
    sub.add_parser("score")
    args = parser.parse_args()
    {"pilot": cmd_pilot, "submit": cmd_submit, "collect": cmd_collect, "build": cmd_build,
     "sample": cmd_sample, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    main()
