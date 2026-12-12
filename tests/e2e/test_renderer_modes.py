"""E2E for --json and --plain renderer modes.

Default mode (no flags) under subprocess is PlainRenderer (non-TTY).
--json must emit NDJSON; --plain produces line-streamed text with no JSON
on stdout. Validates JSON event shape against a permissive schema.
"""
from __future__ import annotations

import json

from .runner import CliRunner


REQUIRED_EVENT_KEYS = {
    "banner": {"type", "model", "cwd", "git", "v"},
    "user": {"type", "task", "v"},
    "plan": {"type", "confidence", "steps", "cost_usd", "v"},
    "final": {"type", "text", "confidence", "cost_usd", "v"},
}


def test_json_mode_emits_valid_ndjson(cli_runner: CliRunner) -> None:
    r = cli_runner.run("do", "--json", "task")
    assert r.returncode == 0, r.output
    payloads = r.json_payloads()
    types = [p.get("type") for p in payloads]
    # 'plan' is shape-checked when present but is NOT guaranteed: a stepless
    # terminating plan (the stub's plain Q&A) deliberately emits no 'plan'
    # event (agent.py: show_plan only fires when the plan proposes work).
    for kind in REQUIRED_EVENT_KEYS:
        if kind == "plan":
            continue
        assert kind in types, f"missing {kind!r} event"
    for payload in payloads:
        kind = payload.get("type")
        if kind in REQUIRED_EVENT_KEYS:
            missing = REQUIRED_EVENT_KEYS[kind] - set(payload)
            assert not missing, f"{kind!r} missing keys {missing}"


def test_json_mode_stdout_is_ndjson(cli_runner: CliRunner) -> None:
    r = cli_runner.run("do", "--json", "task")
    assert r.returncode == 0, r.output
    assert r.stdout.strip()
    for line in r.stdout.splitlines():
        json.loads(line)
    assert "[auth:" in r.stderr


def test_chat_json_startup_is_ndjson(cli_runner: CliRunner) -> None:
    r = cli_runner.run("chat", "--json", stdin="")
    assert r.returncode == 0, r.output
    events = [json.loads(line) for line in r.stdout.splitlines()]
    assert events[0]["type"] == "banner"
    assert "[auth:" in r.stderr


def test_plain_mode_does_not_emit_ndjson(cli_runner: CliRunner) -> None:
    r = cli_runner.run("do", "--plain", "task")
    assert r.returncode == 0, r.output
    # Plain renderer prints human-readable text; no `{"type":` JSON lines.
    json_lines = [ln for ln in r.stdout.splitlines() if ln.strip().startswith('{"type":')]
    assert not json_lines, f"plain mode leaked JSON lines: {json_lines}"


def test_compact_renderer_env_is_low_chrome(cli_runner: CliRunner) -> None:
    r = cli_runner.run("do", "task", env_overrides={"VOSS_RENDERER": "compact"})
    assert r.returncode == 0, r.output
    assert "voss" in r.stdout
    assert "▌" in r.stdout
    assert "╭" not in r.stdout
    assert "╰" not in r.stdout
    json_lines = [ln for ln in r.stdout.splitlines() if ln.strip().startswith('{"type":')]
    assert not json_lines, f"compact mode leaked JSON lines: {json_lines}"


def test_default_mode_runs_under_subprocess(cli_runner: CliRunner) -> None:
    """Default renderer falls through to PlainRenderer under non-TTY stdin."""
    r = cli_runner.run("do", "task")
    assert r.returncode == 0, r.output
