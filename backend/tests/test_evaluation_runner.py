import importlib.util
import json
from pathlib import Path

import pytest


def test_evaluation_checkpoints_and_resumes_without_repeating_intents(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[2] / "scripts" / "run_evaluation.py"
    spec = importlib.util.spec_from_file_location("evaluation_runner_test", script)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    dataset = tmp_path / "dataset"
    dataset.mkdir()
    (dataset / "intents.json").write_text(json.dumps([
        {"id": 1, "text": "first"}, {"id": 2, "text": "second"},
    ]), encoding="utf-8")
    report_path = tmp_path / "report.json"
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    monkeypatch.setattr(runner, "REPORT_PATH", report_path)
    monkeypatch.delenv("EVAL_RESUME", raising=False)
    monkeypatch.delenv("EVAL_OVERWRITE", raising=False)
    monkeypatch.setenv("EVAL_MODE_REPORTS", "1")

    class Response:
        def raise_for_status(self):
            return self

        def json(self):
            return {"agent_mode": "deterministic", "llm_model": None}

    class Client:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def get(self, _path):
            return Response()

    monkeypatch.setattr(runner.httpx, "Client", Client)
    seen = []

    def run_intent(_client, intent):
        seen.append(intent["id"])
        if intent["id"] == 2 and seen.count(2) == 1:
            raise KeyboardInterrupt()
        return {
            "id": intent["id"], "text": intent["text"], "status": "passed",
            "mode": "deterministic",
            "tool_calls": 1, "latency_ms": 1, "tokens": 0, "cost_usd": 0,
            "constraint_violations": [], "failures": [],
        }

    monkeypatch.setattr(runner, "run_intent", run_intent)
    with pytest.raises(KeyboardInterrupt):
        runner.main()
    partial = json.loads(report_path.read_text(encoding="utf-8"))
    assert partial["passed"] == 1 and partial["not_run"] == 1

    monkeypatch.setenv("EVAL_RESUME", "1")
    assert runner.main() == 0
    result = json.loads(report_path.read_text(encoding="utf-8"))
    assert result["passed"] == 2 and result["not_run"] == 0
    split = json.loads((tmp_path / "report.deterministic.json").read_text(encoding="utf-8"))
    assert split["recorded"] == 2 and split["status_counts"]["passed"] == 2
    assert json.loads((tmp_path / "report.llm.json").read_text(encoding="utf-8"))["recorded"] == 0
    assert seen == [1, 2, 2]


def test_fallback_is_not_counted_as_real_llm_mode():
    script = Path(__file__).resolve().parents[2] / "scripts" / "run_evaluation.py"
    spec = importlib.util.spec_from_file_location("evaluation_modes_test", script)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    assert runner.result_mode({"mode": "llm", "status": "passed"}) == "llm"
    assert runner.result_mode({"mode": "deterministic", "status": "planner_fallback"}) == "mixed-fallback"


def test_successful_fallback_is_not_reported_as_provider_unavailable():
    script = Path(__file__).resolve().parents[2] / "scripts" / "run_evaluation.py"
    spec = importlib.util.spec_from_file_location("evaluation_status_test", script)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    assert runner.evaluation_status([], [], "passed", True, "AI unavailable (provider rate limit)") == "passed"
    assert runner.evaluation_status([], [], "not_exercised", True, "AI unavailable (provider HTTP 503)") == "not_exercised"
    assert runner.evaluation_status([], ["did not ask"], "failed", True, "AI unavailable") == "failed"
