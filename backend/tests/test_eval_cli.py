import json
import re
import subprocess

import pytest
import yaml

from app.agent.prompt import PROMPT_VERSION
from evals.questions import load_questions
from evals.run import main
from tests.fakes import tool_reply

MERTENS = "SELECT height_in_cm FROM players WHERE name = 'Dries Mertens'"
TABLE = {"type": "table"}
REQUIRED_KEYS = {
    "date", "git_sha", "snapshot_date", "snapshot_sha256", "model", "model_id", "prompt_version",
    "temperature", "run", "split", "results", "summary", "prices",
}


class NoSleep:
    """A clock that only moves when something sleeps, so the throttle never really waits."""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class ByQuestion:
    """Answers each question from its own scripted replies, so a run can skip questions."""

    def __init__(self, scripts):
        self.scripts = {question: list(replies) for question, replies in scripts.items()}

    def generate(self, messages, tools):
        question = next(m["content"] for m in messages if m["role"] == "user")
        return self.scripts[question].pop(0)


def final(status, answer):
    return tool_reply("final_answer", status=status, answer=answer, chart_spec=TABLE)


def scripts():
    return {
        "How tall is Dries Mertens?": [
            tool_reply("run_sql", query=MERTENS),
            final("answered", "Dries Mertens is 169 centimetres tall."),
        ],
        "What was Bukayo Saka's expected goals total in 2023/24?": [final("no_answer", "Expected goals are not in the data.")],
        "How many goals did Dries Mertens score in 2023?": [
            final("no_answer", "Do you mean the 2023 season or the calendar year 2023? Please ask again with one of them.")
        ],
        "What nationality is Haris Hajradinovic?": [
            tool_reply("run_sql", query="SELECT country_of_citizenship FROM players WHERE name = 'Haris Hajradinovic'"),
            final("answered", "Haris Hajradinovic is from Bosnia-Herzegovina."),
        ],
    }


@pytest.fixture
def mini(tmp_path):
    """Three tuning questions and one holdout question."""
    wanted = ["simple-01", "unanswerable-02", "ambiguous-05", "simple-03"]
    by_id = {q["id"]: q for q in load_questions()}
    path = tmp_path / "mini.yaml"
    path.write_text(yaml.safe_dump({"questions": [by_id[i] for i in wanted]}), encoding="utf-8")
    return path


def run(mini, tmp_path, *args):
    clock = NoSleep()
    out = tmp_path / "results"
    argv = ["--model", "gemini-flash", "--questions", str(mini), "--out-dir", str(out), *args]
    main(argv, provider_factory=lambda cfg, settings: ByQuestion(scripts()), clock=clock, sleep=clock.sleep)
    return out


@pytest.mark.data
def test_a_mini_run_writes_a_json_and_a_markdown_file_with_every_key(mini, tmp_path):
    out = run(mini, tmp_path)
    [json_file] = list(out.glob("*.json"))
    [md_file] = list(out.glob("*run1.md"))
    record = json.loads(json_file.read_text(encoding="utf-8"))
    assert REQUIRED_KEYS <= record.keys()
    assert record["model"] == "gemini-flash" and record["prompt_version"] == PROMPT_VERSION
    assert record["run"] == 1 and record["split"] == "tuning"
    assert json_file.name.endswith("-gemini-flash-run1.json") and md_file.stem == json_file.stem


@pytest.mark.data
def test_the_default_split_is_tuning_only(mini, tmp_path):
    record = json.loads(next(run(mini, tmp_path).glob("*.json")).read_text(encoding="utf-8"))
    assert [r["id"] for r in record["results"]] == ["simple-01", "unanswerable-02", "ambiguous-05"]
    assert list(record["summary"]) == ["tuning"]


@pytest.mark.data
def test_per_type_strings_read_k_of_n_and_failures_add_up(mini, tmp_path):
    out = run(mini, tmp_path)
    record = json.loads(next(out.glob("*.json")).read_text(encoding="utf-8"))
    text = next(out.glob("*run1.md")).read_text(encoding="utf-8")
    assert "| simple | 1 of 1 |" in text and "| total | 3 of 3 |" in text
    total = record["summary"]["tuning"]["total"]
    assert sum(total["failures"].values()) == total["n"] - total["passed"] == 0


@pytest.mark.data
@pytest.mark.parametrize("split", ["holdout", "all"])
def test_holdout_is_refused_without_final(mini, tmp_path, split):
    with pytest.raises(SystemExit) as stopped:
        run(mini, tmp_path, "--split", split)
    assert stopped.value.code != 0
    assert not (tmp_path / "results").exists()


@pytest.mark.data
def test_holdout_runs_with_final(mini, tmp_path):
    record = json.loads(next(run(mini, tmp_path, "--split", "holdout", "--final").glob("*.json")).read_text(encoding="utf-8"))
    assert [r["id"] for r in record["results"]] == ["simple-03"]
    assert list(record["summary"]) == ["holdout"]


@pytest.mark.data
def test_all_runs_both_splits_and_reports_them_separately(mini, tmp_path):
    record = json.loads(next(run(mini, tmp_path, "--split", "all", "--final").glob("*.json")).read_text(encoding="utf-8"))
    assert len(record["results"]) == 4
    assert list(record["summary"]) == ["tuning", "holdout"]


@pytest.mark.data
def test_three_runs_write_three_result_files_and_a_spread(mini, tmp_path):
    out = run(mini, tmp_path, "--runs", "3")
    assert sorted(p.name[-10:] for p in out.glob("*-run?.json")) == ["-run1.json", "-run2.json", "-run3.json"]
    [spread] = list(out.glob("*spread*.md"))
    assert "100%" in spread.read_text(encoding="utf-8")


@pytest.mark.data
def test_a_second_invocation_continues_the_run_numbers(mini, tmp_path):
    run(mini, tmp_path)
    out = run(mini, tmp_path)
    assert sorted(p.name[-10:] for p in out.glob("*.json")) == ["-run1.json", "-run2.json"]


@pytest.mark.data
def test_a_key_in_the_environment_never_reaches_a_results_file(mini, tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-1234567890")
    out = run(mini, tmp_path, "--runs", "2")
    files = list(out.iterdir())
    assert files
    assert all("fake-key-1234567890" not in f.read_text(encoding="utf-8") for f in files)
    assert any(f.name.endswith(".trace.md") for f in files)  # the new file is among those checked


class Crash(ByQuestion):
    """Serves the first question, then fails the way an unexpected bug or an interrupt would."""

    def generate(self, messages, tools):
        if "Bukayo Saka" in next(m["content"] for m in messages if m["role"] == "user"):
            raise RuntimeError("boom")
        return super().generate(messages, tools)


@pytest.mark.data
def test_finished_questions_are_saved_when_the_run_crashes(mini, tmp_path):
    clock = NoSleep()
    out = tmp_path / "results"
    argv = ["--model", "gemini-flash", "--questions", str(mini), "--out-dir", str(out)]
    with pytest.raises(RuntimeError):
        main(argv, provider_factory=lambda cfg, settings: Crash(scripts()), clock=clock, sleep=clock.sleep)
    [partial] = list(out.glob("*partial.jsonl"))
    saved = [json.loads(line) for line in partial.read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in saved] == ["simple-01"]
    assert not list(out.glob("*.json"))


@pytest.mark.data
def test_the_partial_file_is_removed_when_the_run_finishes(mini, tmp_path):
    assert not list(run(mini, tmp_path).glob("*partial*"))


@pytest.mark.data
def test_the_run_stops_after_too_many_provider_errors_in_a_row(mini, tmp_path, monkeypatch):
    from app.agent.provider import LLMUnavailable
    from evals import run as run_module

    class Down:
        def generate(self, messages, tools):
            raise LLMUnavailable("Gemini returned HTTP 403")

    monkeypatch.setattr(run_module, "MAX_CONSECUTIVE_ERRORS", 2)
    clock = NoSleep()
    out = tmp_path / "results"
    argv = ["--model", "gemini-flash", "--questions", str(mini), "--out-dir", str(out)]
    with pytest.raises(SystemExit, match="provider errors in a row"):
        main(argv, provider_factory=lambda cfg, settings: Down(), clock=clock, sleep=clock.sleep)
    [partial] = list(out.glob("*partial.jsonl"))
    assert len(partial.read_text(encoding="utf-8").splitlines()) == 2


@pytest.mark.data
def test_the_agent_gets_the_same_system_prompt_as_the_app(mini, tmp_path):
    from app.deps import get_system_prompt

    seen = []

    class Spy(ByQuestion):
        def generate(self, messages, tools):
            seen.append(next(m["content"] for m in messages if m["role"] == "system"))
            return super().generate(messages, tools)

    clock = NoSleep()
    argv = ["--model", "gemini-flash", "--questions", str(mini), "--out-dir", str(tmp_path / "results")]
    main(argv, provider_factory=lambda cfg, settings: Spy(scripts()), clock=clock, sleep=clock.sleep)
    assert seen and set(seen) == {get_system_prompt()}


@pytest.mark.data
def test_the_record_holds_real_values_for_the_run_metadata(mini, tmp_path):
    record = json.loads(next(run(mini, tmp_path).glob("*.json")).read_text(encoding="utf-8"))
    assert re.fullmatch(r"([0-9a-f]{40}|unknown)(-dirty)?", record["git_sha"])
    assert record["snapshot_date"] == "2026-07-06"
    assert re.fullmatch(r"[0-9a-f]{64}", record["snapshot_sha256"])
    assert record["temperature"] == 0.0 and record["model_id"] == "gemini-3.8-flash"


@pytest.mark.data
def test_the_spread_shows_the_range_across_runs(mini, tmp_path):
    clock = NoSleep()
    out = tmp_path / "results"
    calls = []

    def factory(cfg, settings):
        calls.append(1)
        script = scripts()
        if len(calls) == 2:  # the second run gets the Mertens height wrong
            script["How tall is Dries Mertens?"] = [
                tool_reply("run_sql", query="SELECT height_in_cm + 1 AS h FROM players WHERE name = 'Dries Mertens'"),
                final("answered", "He is 170 centimetres tall."),
            ]
        return ByQuestion(script)

    argv = ["--model", "gemini-flash", "--questions", str(mini), "--out-dir", str(out), "--runs", "2"]
    main(argv, provider_factory=factory, clock=clock, sleep=clock.sleep)
    [spread] = list(out.glob("*spread.md"))
    assert "tuning: 67-100% (100%, 67%)" in spread.read_text(encoding="utf-8")


def test_a_dirty_tree_is_flagged_in_the_sha(tmp_path):
    from evals.run import git_sha

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / "a.txt").write_text("one", encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-m", "first")
    clean = git_sha(tmp_path)
    assert re.fullmatch(r"[0-9a-f]{40}", clean)
    (tmp_path / "a.txt").write_text("two", encoding="utf-8")
    assert git_sha(tmp_path) == clean + "-dirty"


@pytest.mark.data
def test_the_json_record_and_a_trace_file_hold_every_step(mini, tmp_path):
    out = run(mini, tmp_path)
    record = json.loads(next(out.glob("*run1.json")).read_text(encoding="utf-8"))
    assert [s["tool"] for s in record["results"][0]["trace"]] == ["run_sql", "final_answer"]
    [trace_file] = list(out.glob("*.trace.md"))
    assert trace_file.name == next(out.glob("*run1.json")).stem + ".trace.md"
    text = trace_file.read_text(encoding="utf-8")
    for r in record["results"]:
        assert f"## {r['id']}" in text and r["question"] in text
    assert "expected answered, got answered" in text and "pass" in text
    assert text.index("run_sql") < text.index("final_answer")  # steps in order
    assert MERTENS in text and "169" in text


@pytest.mark.data
def test_a_failed_question_shows_its_failure_reason_in_the_trace(mini, tmp_path):
    clock = NoSleep()
    out = tmp_path / "results"

    def factory(cfg, settings):
        script = scripts()
        script["How tall is Dries Mertens?"] = [
            tool_reply("run_sql", query="SELECT height_in_cm + 1 AS h FROM players WHERE name = 'Dries Mertens'"),
            final("answered", "He is 170 centimetres tall."),
        ]
        return ByQuestion(script)

    argv = ["--model", "gemini-flash", "--questions", str(mini), "--out-dir", str(out)]
    main(argv, provider_factory=factory, clock=clock, sleep=clock.sleep)
    text = next(out.glob("*.trace.md")).read_text(encoding="utf-8")
    assert "FAIL wrong_result" in text
