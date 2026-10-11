"""The eval runner (FR-EV-20..25, FR-EV-30): runs the agent on each question in-process and scores the reply.

It calls the same run_agent, system prompt, tools and sandbox as the app, but not through HTTP, so the rate
limits do not apply (FR-EV-20).

    uv run --env-file ../.env python -m evals.run --model gemini-flash [--split tuning|holdout|all] [--runs N] [--final]
"""

import argparse
import json
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import date
from pathlib import Path

import duckdb
import yaml

from app.agent.loop import run_agent
from app.agent.prompt import PROMPT_VERSION, build_system_prompt
from app.agent.provider import LLMProvider, LLMUnavailable
from app.agent.providers.gemini import GeminiProvider
from app.catalog import get_catalog
from app.db import new_cursor, open_database
from app.sandbox import run_query
from app.settings import get_settings
from evals.questions import QUESTIONS_PATH, load_questions
from evals.report import render_markdown, render_trace, summarise
from evals.scorer import (
    Record,
    answer_text_check,
    compare_results,
    failure_reason,
    score_ambiguous,
)
from evals.throttle import Throttle, ThrottledProvider

SNAPSHOT_DATE = "2026-07-06"
EVAL_TIMEOUT_S = 30  # the app's 8 s is too short for a model that thinks; a timeout is retried like a 429
MAX_CONSECUTIVE_ERRORS = 5
HERE = Path(__file__).parent
REPO_ROOT = HERE.resolve().parents[1]
DEFAULT_OUT_DIR = REPO_ROOT / "docs" / "evals" / "results"


def reference_readings(cursor: duckdb.DuckDBPyConnection, entry: dict) -> list[dict]:
    """Each reading's keywords and the rows its reference SQL returns on the snapshot."""
    return [
        {"keywords": reading.get("keywords", []), "rows": run_query(cursor, reading["sql"]).rows}
        for reading in entry.get("readings", [])
    ]


def run_question(entry: dict, provider: ThrottledProvider, cursor: duckdb.DuckDBPyConnection, system_prompt: str) -> dict:
    """Run one question and return a JSON-ready record. `provider` reports its waiting time in `waited_s`."""
    readings = reference_readings(cursor, entry)
    waited_before, calls_before = provider.waited_s, len(provider.call_waits)
    error = None
    try:
        agent = run_agent(entry["question"], provider, cursor, system_prompt, max_seconds=None)  # throttle waits are not latency
        trace = agent.trace
    except LLMUnavailable as failure:
        agent, error = None, str(failure)  # the adapters report the HTTP status or exception type, never the key
        trace = getattr(failure, "trace", [])  # set by the loop; absent if the error came from elsewhere
    waited_ms = (provider.waited_s - waited_before) * 1000
    steps = [asdict(step) for step in trace]
    for step, waited_s in zip(steps, provider.call_waits[calls_before:]):  # the wait is not the model's time
        step["llm_ms"] = max(step["llm_ms"] - waited_s * 1000, 0.0)
    for step in steps:
        step["llm_ms"] = round(step["llm_ms"], 1)
        step["tool_ms"] = None if step["tool_ms"] is None else round(step["tool_ms"], 1)

    record = Record(expected_status=entry["expected_status"], status="error", provider_error=agent is None)
    out = {
        "id": entry["id"],
        "type": entry["type"],
        "split": entry["split"],
        "question": entry["question"],
        "expected_status": entry["expected_status"],
        "status": "error",
        "answer": None,
        "sql": None,
        "steps": 0,
        "failed_sql": 0,
        "llm_ms": 0.0,
        "sql_ms": 0.0,
        "agent_ms": 0.0,
        "waited_ms": round(waited_ms),
        "input_tokens": 0,
        "output_tokens": 0,
        "validation_blocked": 0,
        "validation_rescued": 0,
        "false_alarm": False,
        "tools_used": [step["tool"] for step in steps if step["tool"]],
        "trace": steps,
        "truncated": False,
        "result_match": None,
        "exact_shape": None,
        "answer_text_ok": None,
        "ambiguous_outcome": None,
        "error": error,
    }
    if agent is not None:
        # The wait happened inside the LLM calls, so it comes out of their time (FR-EV-23, NFR-EV-5).
        llm_ms = max(agent.llm_ms - waited_ms, 0.0)
        record.status, record.steps, record.failed_sql = agent.status, agent.steps, agent.failed_sql
        record.validation_blocked = agent.validation_blocked
        out.update(
            status=agent.status,
            answer=agent.answer,
            sql=agent.sql,
            steps=agent.steps,
            failed_sql=agent.failed_sql,
            llm_ms=round(llm_ms, 1),
            sql_ms=round(agent.sql_ms, 1),
            agent_ms=round(llm_ms + agent.sql_ms, 1),
            input_tokens=agent.usage.input_tokens,
            output_tokens=agent.usage.output_tokens,
            validation_blocked=agent.validation_blocked,
            validation_rescued=agent.validation_rescued,
            truncated=agent.truncated,
        )
        score_answer(entry, agent, readings, record, out)
    out["failure_reason"] = failure_reason(record)
    out["passed"] = out["failure_reason"] is None
    return out


def score_answer(entry: dict, agent, readings: list[dict], record: Record, out: dict) -> None:
    """Fills the result-match fields for the question types that have a reference result."""
    if entry["type"] == "ambiguous":
        record.ambiguous_outcome = out["ambiguous_outcome"] = score_ambiguous(
            agent.status, agent.answer, agent.rows, agent.truncated, entry["question"], readings
        )
        return
    if not readings:  # off_topic and unanswerable: status alone
        return
    reference = readings[0]["rows"]
    if agent.status == "answered":
        match, exact = compare_results(
            agent.rows,
            reference,
            order_matters=entry["order_matters"],
            truncated=agent.truncated,
            expected_empty=entry.get("expected_empty", False),
        )
        record.result_match, out["result_match"], out["exact_shape"] = match, match, exact
        record.answer_text_ok = out["answer_text_ok"] = answer_text_check(agent.answer, reference)
    # A refused answer that already said the reference values means the number check fired for nothing.
    # An upper bound: an answer refused only for being too long is counted too.
    out["false_alarm"] = any(answer_text_check(text, reference) for text in agent.refused_answers)


def run_set(
    entries: list[dict],
    provider: ThrottledProvider,
    cursor: duckdb.DuckDBPyConnection,
    system_prompt: str,
    on_result: Callable[[dict], None] = lambda result: None,
    progress: Callable[[str], None] = print,
) -> list[dict]:
    """Runs the questions in order. `on_result` sees each record as soon as it exists, so a crash loses no finished
    question. Stops when the provider fails MAX_CONSECUTIVE_ERRORS times in a row: the key or the quota is gone."""
    results = []
    errors_in_a_row = 0
    for number, entry in enumerate(entries, 1):
        result = run_question(entry, provider, cursor, system_prompt)
        results.append(result)
        on_result(result)
        verdict = "pass" if result["passed"] else f"FAIL {result['failure_reason']}"
        progress(f"[{number}/{len(entries)}] {entry['id']}: {verdict}")
        errors_in_a_row = errors_in_a_row + 1 if result["failure_reason"] == "provider_error" else 0
        if errors_in_a_row >= MAX_CONSECUTIVE_ERRORS:
            raise SystemExit(f"stopping: {errors_in_a_row} provider errors in a row (bad key or quota used up?)")
    return results


def git_sha(repo: Path = REPO_ROOT) -> str:
    """HEAD, plus -dirty when the working tree differs from it, so a result never points at code it was not run on."""
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=repo, check=True)
        changes = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=repo, check=True)
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return head.stdout.strip() + ("-dirty" if changes.stdout.strip() else "")


def snapshot_checksum(data_path: str) -> str:
    try:
        return (Path(data_path).parent / "transfermarkt.sha256").read_text(encoding="utf-8").split()[0]
    except (OSError, IndexError):
        return "unknown"


def next_run_number(out_dir: Path, day: str, model: str) -> int:
    """One more than the highest run already written today for this model, so no file is overwritten."""
    taken = [int(p.stem.rsplit("run", 1)[1]) for p in out_dir.glob(f"{day}-{model}-run*.json")]
    return max(taken, default=0) + 1


def summaries_by_split(results: list[dict], price: dict) -> dict:
    return {
        split: summarise([r for r in results if r["split"] == split], price)
        for split in ("tuning", "holdout")
        if any(r["split"] == split for r in results)
    }


def write_run(record: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{record['date']}-{record['model']}-run{record['run']}"
    (out_dir / f"{stem}.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    keys = ("model", "model_id", "run", "date", "git_sha", "snapshot_date", "snapshot_sha256", "prompt_version", "temperature")
    (out_dir / f"{stem}.md").write_text(render_markdown({k: record[k] for k in keys}, record["summary"]), encoding="utf-8")
    (out_dir / f"{stem}.trace.md").write_text(render_trace(record), encoding="utf-8")


def pass_rate_text(rates: list[float]) -> str:
    low, high = round(min(rates)), round(max(rates))
    return f"{low}%" if low == high else f"{low}-{high}%"


def write_spread(records: list[dict], out_dir: Path) -> str:
    """The pass rate of each run per split and the range across runs (FR-EV-22). Returns the text."""
    first, last = records[0], records[-1]
    lines = [f"# Spread over runs {first['run']} to {last['run']}: {first['model']} ({first['model_id']})", ""]
    for split in first["summary"]:
        totals = [r["summary"][split]["total"] for r in records]
        rates = [100 * total["passed"] / total["n"] for total in totals]
        lines.append(f"- {split}: {pass_rate_text(rates)} ({', '.join(f'{rate:.0f}%' for rate in rates)})")
    text = "\n".join(lines) + "\n"
    name = f"{first['date']}-{first['model']}-runs{first['run']}-{last['run']}-spread.md"
    (out_dir / name).write_text(text, encoding="utf-8")
    return text


def default_provider(model_config: dict, settings) -> LLMProvider:
    if model_config["provider"] != "gemini":
        raise SystemExit(f"provider {model_config['provider']} has no adapter yet")
    if not settings.GEMINI_API_KEY:
        raise SystemExit("GEMINI_API_KEY is not set (run with: uv run --env-file ../.env python -m evals.run ...)")
    # No fallback model: a different model answering would blend two models into one result.
    return GeminiProvider(
        settings.GEMINI_API_KEY, model_config["model_id"], "", settings.LLM_TEMPERATURE, EVAL_TIMEOUT_S, None, 0
    )


def parse_args(argv: list[str], models: dict) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m evals.run", description="Run the eval set against one model.")
    parser.add_argument("--model", required=True, choices=sorted(models))
    parser.add_argument("--split", choices=["tuning", "holdout", "all"], default="tuning")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--final", action="store_true", help="allow the holdout set (FR-EV-3): the published number only")
    parser.add_argument("--questions", type=Path, default=QUESTIONS_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)
    if args.split != "tuning" and not args.final:
        parser.error("the holdout set is run only for the published number: add --final to run it")
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    return args


def main(
    argv: list[str] | None = None,
    provider_factory: Callable = default_provider,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    models = yaml.safe_load((HERE / "models.yaml").read_text(encoding="utf-8"))
    args = parse_args(sys.argv[1:] if argv is None else argv, models)
    config = models[args.model]
    price = yaml.safe_load((HERE / "prices.yaml").read_text(encoding="utf-8"))["models"][config["model_id"]]
    settings = get_settings()

    entries = [q for q in load_questions(args.questions) if args.split == "all" or q["split"] == args.split]
    system_prompt = build_system_prompt(get_catalog())
    db = open_database(settings.DATA_PATH)
    sha = git_sha()  # before any file is written: the results folder itself must not make the tree look dirty
    day = date.today().isoformat()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    partial = args.out_dir / f"{day}-{args.model}-partial.jsonl"  # one line per finished question; removed on success
    records = []
    try:
        for _ in range(args.runs):
            cursor = new_cursor(db)
            throttle = Throttle(config["requests_per_minute"], clock=clock, sleep=sleep)
            provider = ThrottledProvider(provider_factory(config, settings), throttle, clock=clock, sleep=sleep)
            with partial.open("w", encoding="utf-8") as saved:
                def save(result: dict) -> None:
                    saved.write(json.dumps(result, ensure_ascii=False) + "\n")
                    saved.flush()

                results = run_set(entries, provider, cursor, system_prompt, on_result=save)
            cursor.close()
            record = {
                "date": day,
                "git_sha": sha,
                "snapshot_date": SNAPSHOT_DATE,
                "snapshot_sha256": snapshot_checksum(settings.DATA_PATH),
                "model": args.model,
                "model_id": config["model_id"],
                "prompt_version": PROMPT_VERSION,
                "temperature": settings.LLM_TEMPERATURE,
                "run": next_run_number(args.out_dir, day, args.model),
                "split": args.split,
                "prices": {"model_id": config["model_id"], **price},
                "results": results,
                "summary": summaries_by_split(results, price),
            }
            write_run(record, args.out_dir)
            partial.unlink()
            records.append(record)
    finally:
        db.close()
    if len(records) > 1:
        print(write_spread(records, args.out_dir))


if __name__ == "__main__":
    main()
