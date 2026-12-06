"""The Anthropic path, tested with a fake client: no network, no key."""
import json
import sys
import types

import pytest

from triage.llm import Router, load_env

PRICES = {"claude-haiku-5-5": {"input": 0.10, "output": 0.50}}


class FakeAnthropic:
    """Stands in for anthropic.Anthropic; records the request and returns a canned reply."""

    reply = '{"category": "disk", "severity": "P2", "confidence": 0.9}'
    seen: dict = {}

    def __init__(self, *a, **k):
        self.messages = self

    def create(self, **kw):
        FakeAnthropic.seen = kw
        usage = types.SimpleNamespace(input_tokens=1000, output_tokens=200)
        return types.SimpleNamespace(content=[types.SimpleNamespace(text=FakeAnthropic.reply)], usage=usage)


@pytest.fixture
def router(monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=FakeAnthropic))
    return Router(provider="anthropic", model="claude-haiku-5-5", prices=PRICES)


def test_classify_parses_json_and_accounts_tokens_and_cost(router):
    out = router.classify({"title": "disk full"})
    assert out == {"category": "disk", "severity": "P2", "confidence": 0.9}
    assert (router.usage.input_tokens, router.usage.output_tokens, router.usage.calls) == (1000, 200, 1)
    assert router.usage.cost_usd == pytest.approx((1000 * 0.10 + 200 * 0.50) / 1_000_000)
    assert FakeAnthropic.seen["model"] == "claude-haiku-5-5"
    assert FakeAnthropic.seen["thinking"] == {"type": "disabled"}  # thinking tokens would eat max_tokens


def test_fenced_json_is_accepted(router):
    FakeAnthropic.reply = '```json\n{"category": "auth", "severity": "P3", "confidence": 0.8}\n```'
    assert router.classify({})["category"] == "auth"


def test_unusable_output_is_counted_and_defaults_safely(router):
    FakeAnthropic.reply = "I cannot help with that."
    out = router.classify({})
    assert out["category"] == "other" and out["confidence"] == 0.0 and router.usage.errors == 1
    p = router.propose({}, {"category": "disk"}, [])
    assert p["action"] == "no_action" and router.usage.errors == 2


def test_propose_keeps_only_articles_that_were_retrieved(router):
    FakeAnthropic.reply = json.dumps({"action": "extend_disk", "steps": ["df -h"], "rationale": "r",
                                      "knowledge_refs": ["KB-DISK-01", "KB-MADE-UP"]})
    arts = [{"id": "KB-DISK-01", "title": "t", "summary": "s", "steps": ["a"]}]
    p = router.propose({}, {"category": "disk"}, arts)
    assert p["knowledge_refs"] == ["KB-DISK-01"] and p["action"] == "extend_disk"


def test_load_env_sets_missing_vars_only_and_never_prints(tmp_path, monkeypatch, capsys):
    f = tmp_path / ".env"
    f.write_text('# comment\nFOO_TEST_KEY="secret-value"\nexport BAR_TEST_KEY=abc\nEXISTING_TEST_KEY=from-file\nEMPTY_TEST_KEY=\n')
    monkeypatch.setenv("EXISTING_TEST_KEY", "from-shell")
    for k in ("FOO_TEST_KEY", "BAR_TEST_KEY", "EMPTY_TEST_KEY"):
        monkeypatch.delenv(k, raising=False)
    load_env(f)
    import os
    assert os.environ["FOO_TEST_KEY"] == "secret-value" and os.environ["BAR_TEST_KEY"] == "abc"
    assert os.environ["EXISTING_TEST_KEY"] == "from-shell" and "EMPTY_TEST_KEY" not in os.environ
    out = capsys.readouterr()
    assert out.out == "" and out.err == ""
    for k in ("FOO_TEST_KEY", "BAR_TEST_KEY"):
        monkeypatch.delenv(k, raising=False)


def test_env_files_are_gitignored():
    import subprocess
    r = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=".")
    assert r.returncode == 0


def test_env_example_is_an_empty_template():
    """The tracked template must never hold a real key (it is easy to paste one into the wrong file)."""
    from pathlib import Path

    for line in (Path(__file__).resolve().parent.parent / ".env.example").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            assert line.split("=", 1)[1].strip() == "", f"{line.split('=', 1)[0]} has a value in .env.example"
