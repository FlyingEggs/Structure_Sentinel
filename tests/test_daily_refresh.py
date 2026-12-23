"""卡 9-35：`scripts/daily_refresh.py` —— 每日预处理四步编排（替身 runner，不跑子进程）。"""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import daily_refresh as script

NOW = datetime(2026, 12, 22, 0, 20, tzinfo=timezone.utc)  # 北京 08:20
DAY = "2026-12-22"
STAMP = "2026-12-22T00:20:00Z"
TWO = 2
FOUR = 4
ALL_STEPS = ["bars", "watchlist", "packets", "ai"]


def _name_of(command: tuple[str, ...]) -> str:
    for name, expected in script.STEPS.items():
        if expected == tuple(command):
            return name
    raise AssertionError(f"未知命令：{command}")


class _Runner:
    """离线替身：记录 ``(command, timeout_s)``，按步骤名返回预置 ``(rc, tail)``。"""

    def __init__(self, outcomes: dict[str, tuple[int, str]] | None = None) -> None:
        self.outcomes = outcomes or {}
        self.calls: list[tuple[tuple[str, ...], float]] = []

    def __call__(self, command: tuple[str, ...], timeout_s: float) -> tuple[int, str]:
        self.calls.append((tuple(command), timeout_s))
        return self.outcomes.get(_name_of(command), (0, ""))

    def names(self) -> list[str]:
        return [_name_of(command) for command, _ in self.calls]


def _state_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "daily_refresh.json"
    monkeypatch.setattr(script, "STATE_FILE", path)
    return path


def _write(path: Path, payload: dict[str, object]) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


# --------------------------------------------------------------- helpers / 常量


def test_local_day_uses_beijing_offset() -> None:
    assert script.local_day(datetime(2026, 12, 22, 15, 59, tzinfo=timezone.utc)) == DAY
    assert (
        script.local_day(datetime(2026, 12, 22, 16, 0, tzinfo=timezone.utc))
        == "2026-12-23"
    )


def test_read_state_tolerates_bad_files(tmp_path: Path) -> None:
    missing = tmp_path / "nope.json"
    bad = tmp_path / "bad.json"
    bad.write_text("{bad", encoding="utf-8")
    array = tmp_path / "array.json"
    array.write_text("[1]", encoding="utf-8")

    assert script._read_state(missing) == {}
    assert script._read_state(bad) == {}
    assert script._read_state(array) == {}


def test_write_state_is_atomic(tmp_path: Path) -> None:
    path = tmp_path / "state" / "daily_refresh.json"

    script._write_state(path, {"ok": True})

    assert json.loads(path.read_text(encoding="utf-8")) == {"ok": True}
    assert list(tmp_path.rglob("*.tmp")) == []


def test_parse_steps_rejects_unknown_and_blank() -> None:
    with pytest.raises(ValueError):
        script._parse_steps("nope")
    with pytest.raises(ValueError):
        script._parse_steps(" , ")
    assert script._parse_steps("ai,bars") == ["bars", "ai"]


def test_default_runner_returns_rc_and_tail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _Done:
        returncode = 0
        stderr = ""

    monkeypatch.setattr(script.subprocess, "run", lambda *a, **kw: _Done())

    assert script._default_runner(("scripts/x.py",), 5.0) == (0, "")


def test_default_runner_maps_timeout_to_124(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired(cmd="x", timeout=1)

    monkeypatch.setattr(script.subprocess, "run", boom)

    assert script._default_runner(("scripts/x.py",), 1.0) == (
        script.TIMEOUT_RC,
        "TimeoutExpired",
    )


def test_default_runner_forces_utf8_io(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _Done:
        returncode = 0
        stderr = ""

    def fake_run(*args: object, **kwargs: object) -> _Done:
        captured.update(kwargs)
        return _Done()

    monkeypatch.setattr(script.subprocess, "run", fake_run)

    script._default_runner(("scripts/x.py",), 5.0)

    env = captured["env"]
    assert isinstance(env, dict)
    assert env["PYTHONIOENCODING"] == "utf-8"
    assert captured["encoding"] == "utf-8"


def test_emit_survives_console_that_cannot_encode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written: list[str] = []

    class _GbkConsole:
        encoding = "gbk"

        def write(self, text: str) -> int:
            text.encode("gbk")
            written.append(text)
            return len(text)

    monkeypatch.setattr(script.sys, "stdout", _GbkConsole())

    script._emit({"steps": {"watchlist": {"rc": 0, "stderr": "鈱?"}}}, as_json=False)

    assert "watchlist" in "".join(written)


# ------------------------------------------------------------------ dry-run


def test_dry_run_json_lists_four_steps_without_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    state_path = _state_path(tmp_path, monkeypatch)
    runner = _Runner()

    rc = script.main(["--dry-run", "--json"], runner=runner, clock=lambda: NOW)

    payload = json.loads(capsys.readouterr().out)
    assert rc == script.EXIT_OK
    assert runner.calls == []
    assert payload["dry_run"] is True
    assert [item["name"] for item in payload["steps"]] == ALL_STEPS
    assert payload["steps"][0]["command"] == list(script.STEPS["bars"])
    assert not state_path.exists()


def test_dry_run_text_mode_lists_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _state_path(tmp_path, monkeypatch)

    rc = script.main(["--dry-run"], runner=_Runner(), clock=lambda: NOW)

    text = capsys.readouterr().out
    assert rc == script.EXIT_OK
    assert text.startswith("dry-run: 计划步骤")
    assert "scripts/batch_bars.py" in text
    assert "scripts/build_packets.py" in text
    assert "scripts/ai_report.py" in text


# --------------------------------------------------------------- 真实执行路径


def test_full_run_runs_all_steps_in_order_and_writes_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    state_path = _state_path(tmp_path, monkeypatch)
    runner = _Runner()

    rc = script.main(["--json"], runner=runner, clock=lambda: NOW)

    payload = json.loads(capsys.readouterr().out)
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert rc == script.EXIT_OK
    assert runner.names() == ALL_STEPS
    assert payload["ok"] is True
    assert state["version"] == script.STATE_VERSION
    assert state["day"] == DAY
    assert state["generated_at"] == STAMP
    assert state["ok"] is True
    assert state["partial"] is False
    assert sorted(state["steps"]) == sorted(ALL_STEPS)
    assert all(step["rc"] == 0 for step in state["steps"].values())
    assert list(tmp_path.rglob("*.tmp")) == []


def test_text_mode_summarises_each_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _state_path(tmp_path, monkeypatch)

    rc = script.main([], runner=_Runner(), clock=lambda: NOW)

    text = capsys.readouterr().out
    assert rc == script.EXIT_OK
    assert text.startswith(f"daily_refresh: day={DAY} ok=True")
    assert "  bars: rc=0 " in text
    assert "  ai: rc=0 " in text


def test_runner_receives_configured_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _state_path(tmp_path, monkeypatch)
    runner = _Runner()

    rc = script.main(["--timeout-s", "12.5"], runner=runner, clock=lambda: NOW)

    assert rc == script.EXIT_OK
    assert [timeout for _, timeout in runner.calls] == [12.5] * FOUR


def test_failure_stops_remaining_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    state_path = _state_path(tmp_path, monkeypatch)
    runner = _Runner({"watchlist": (1, "boom")})

    rc = script.main([], runner=runner, clock=lambda: NOW)

    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert rc == script.EXIT_FAIL
    assert runner.names() == ["bars", "watchlist"]
    assert state["ok"] is False
    assert sorted(state["steps"]) == ["bars", "watchlist"]
    assert state["steps"]["watchlist"]["stderr"] == "boom"


def test_today_done_skips_without_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    state_path = _state_path(tmp_path, monkeypatch)
    _write(state_path, {"day": DAY, "ok": True, "partial": False, "steps": {}})
    runner = _Runner()

    rc = script.main(["--json"], runner=runner, clock=lambda: NOW)

    payload = json.loads(capsys.readouterr().out)
    assert rc == script.EXIT_OK
    assert runner.calls == []
    assert payload["skipped"] == "today_done"


def test_force_reruns_even_if_today_done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_path = _state_path(tmp_path, monkeypatch)
    _write(state_path, {"day": DAY, "ok": True, "partial": False, "steps": {}})
    runner = _Runner()

    rc = script.main(["--force"], runner=runner, clock=lambda: NOW)

    assert rc == script.EXIT_OK
    assert runner.names() == ALL_STEPS


def test_partial_run_does_not_mark_today_done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_path = _state_path(tmp_path, monkeypatch)
    partial = _Runner()

    rc1 = script.main(["--steps", "packets"], runner=partial, clock=lambda: NOW)
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert rc1 == script.EXIT_OK
    assert partial.names() == ["packets"]
    assert state["partial"] is True

    full = _Runner()
    rc2 = script.main([], runner=full, clock=lambda: NOW)

    assert rc2 == script.EXIT_OK
    assert full.names() == ALL_STEPS


def test_explicit_steps_are_canonical_and_ignore_today_done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_path = _state_path(tmp_path, monkeypatch)
    _write(state_path, {"day": DAY, "ok": True, "partial": False, "steps": {}})
    runner = _Runner()

    rc = script.main(["--steps", "ai,bars"], runner=runner, clock=lambda: NOW)

    assert rc == script.EXIT_OK
    assert runner.names() == ["bars", "ai"]


@pytest.mark.parametrize("raw", ["nope", " , ", "bars,,nope"])
def test_unknown_steps_rejected(
    raw: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _state_path(tmp_path, monkeypatch)
    runner = _Runner()

    rc = script.main(["--steps", raw], runner=runner, clock=lambda: NOW)

    assert rc == script.EXIT_INPUT_ERROR
    assert "未知或空的 --steps" in capsys.readouterr().err
    assert runner.calls == []


@pytest.mark.parametrize("raw", ["0", "-1"])
def test_non_positive_timeout_rejected(
    raw: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _state_path(tmp_path, monkeypatch)

    rc = script.main(["--timeout-s", raw], runner=_Runner(), clock=lambda: NOW)

    assert rc == script.EXIT_INPUT_ERROR
    assert capsys.readouterr().err.strip() == "--timeout-s 必须 > 0"
