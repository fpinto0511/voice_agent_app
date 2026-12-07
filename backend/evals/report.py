"""Turns the per-question records into the figures of FR-EV-31 and FR-EV-25, and into a Markdown report."""

import json
from collections import Counter

from evals.questions import TYPES
from evals.stats import cost_usd, percentile

# A text mismatch still has the right result, so it counts for "result match" but not for "passed".
RESULT_OK_REASONS = (None, "answer_text_mismatch")


def k_of_n(flags: list[bool]) -> dict:
    return {"k": sum(flags), "n": len(flags)}


def summarise_group(results: list[dict], price: dict) -> dict:
    ran = [r for r in results if r["status"] != "error"]  # a provider error has no timings or tokens
    matched = [r for r in results if r["result_match"]]
    return {
        "n": len(results),
        "passed": sum(r["passed"] for r in results),
        "result_ok": sum(r["failure_reason"] in RESULT_OK_REASONS for r in results),
        "answer_text": k_of_n([r["answer_text_ok"] for r in matched]),
        "exact_shape": k_of_n([r["exact_shape"] for r in matched]),
        "number_check": {
            "blocked": sum(r["validation_blocked"] for r in results),
            "rescued": sum(r["validation_rescued"] for r in results),
            "false_alarms": sum(r["false_alarm"] for r in results),
        },
        "tool_calls": dict(Counter(tool for r in results for tool in r.get("tools_used", []))),
        "questions_using_find_entity": sum("find_entity" in r.get("tools_used", []) for r in results),
        "p50_ms": percentile([r["agent_ms"] for r in ran], 50),
        "p95_ms": percentile([r["agent_ms"] for r in ran], 95),
        "cost_per_question": (
            sum(cost_usd(r["input_tokens"], r["output_tokens"], price) for r in ran) / len(ran) if ran else None
        ),
        "failures": dict(Counter(r["failure_reason"] for r in results if r["failure_reason"])),
        "steps": dict(sorted(Counter(r["steps"] for r in ran).items())),
        "failed_sql_counts": dict(sorted(Counter(r["failed_sql"] for r in ran).items())),
    }


def summarise(results: list[dict], price: dict) -> dict:
    by_type = {t: summarise_group([r for r in results if r["type"] == t], price) for t in TYPES}
    return {"total": summarise_group(results, price), "by_type": {t: g for t, g in by_type.items() if g["n"]}}


def fraction(count: dict) -> str:
    return f"{count['k']} of {count['n']}" if count["n"] else "n/a"


def money(value: float | None) -> str:
    return "n/a" if value is None else f"${value:.5f}"


def seconds(ms: float | None) -> str:
    return "n/a" if ms is None else f"{ms / 1000:.1f} s"


def render_markdown(meta: dict, summaries: dict[str, dict]) -> str:
    """`summaries` maps a split name ("tuning", "holdout") to the output of summarise()."""
    lines = [
        f"# Eval run {meta['run']}: {meta['model']} ({meta['model_id']})",
        "",
        "\n".join(f"- {key.replace('_', ' ')}: {value}" for key, value in meta.items() if key not in ("model", "model_id", "run")),
        f"- run: {meta['run']}",
    ]
    for split, summary in summaries.items():
        total = summary["total"]
        lines += [
            "",
            f"## {split.capitalize()} set",
            "",
            "| Type | Passed | Result match | Answer text | Exact shape |",
            "|---|---|---|---|---|",
        ]
        rows = [(t, g) for t, g in summary["by_type"].items()] + [("total", total)]
        for name, group in rows:
            lines.append(
                f"| {name} | {group['passed']} of {group['n']} | {group['result_ok']} of {group['n']} "
                f"| {fraction(group['answer_text'])} | {fraction(group['exact_shape'])} |"
            )
        checks = total["number_check"]
        lines += [
            "",
            "- result match for off-topic, unanswerable and ambiguous questions is the status or outcome check",
            f"- number check: {checks['blocked']} blocked, {checks['rescued']} rescued, {checks['false_alarms']} false alarms",
            "- tool calls: " + (", ".join(f"{tool} {n}" for tool, n in sorted(total["tool_calls"].items())) or "not recorded")
            + f"; find_entity used in {total['questions_using_find_entity']} of {total['n']} questions",
            f"- agent time: p50 {seconds(total['p50_ms'])}, p95 {seconds(total['p95_ms'])} (waiting excluded)",
            f"- cost per question (equivalent paid price): {money(total['cost_per_question'])}",
            "- failures by reason: " + (", ".join(f"{r} {n}" for r, n in sorted(total["failures"].items())) or "none"),
            "- steps used: " + ", ".join(f"{s} steps x{n}" for s, n in total["steps"].items()),
            "- failed SQL: " + ", ".join(f"{s} failed x{n}" for s, n in total["failed_sql_counts"].items()),
        ]
    return "\n".join(lines) + "\n"


def render_trace(record: dict) -> str:
    """Every question of a run with the steps the agent took, for reading a failure without a second paid run."""
    lines = [f"# Trace of run {record['run']}: {record['model']} ({record['model_id']})"]
    for r in record["results"]:
        verdict = "pass" if r["passed"] else f"FAIL {r['failure_reason']}"
        lines += [
            "",
            f"## {r['id']} ({r['type']}, {r['split']})",
            "",
            f"- question: {r['question']}",
            f"- status: expected {r['expected_status']}, got {r['status']}",
            f"- verdict: {verdict}",
        ]
        if r.get("error"):
            lines.append(f"- error: {r['error']}")
        if "trace" not in r:
            lines.append("- no trace recorded (result written before traces existed)")
        for s in r.get("trace", []):
            tool_time = "" if s["tool_ms"] is None else f", tool {s['tool_ms']:.0f} ms"
            clipped = f" (clipped, {s['result_chars']} characters)" if s["result_chars"] > len(s["result"]) else ""
            outcome = "ok" if s["ok"] else "not ok"
            header = (
                f"### Step {s['step']}: {s['tool'] or 'no tool call'} ({outcome}, "
                f"{s['input_tokens']} in / {s['output_tokens']} out tokens, model {s['llm_ms']:.0f} ms{tool_time})"
            )
            lines += ["", header]
            if s["text"]:
                lines += ["", f"text: {s['text']}"]
            if s["args"]:
                lines += ["", "arguments:", "```json", json.dumps(s["args"], ensure_ascii=False, indent=2), "```"]
            lines += ["", f"result{clipped}:", "```", s["result"], "```"]
    return "\n".join(lines) + "\n"
