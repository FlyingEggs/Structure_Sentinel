"""卡 9-22：`scripts/monitor.py` —— 监控编排（单轮 / 循环 / SMTP 配置 / 退出码）。"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import ClassVar

import pytest

from scripts import monitor as script
from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.market import FundingFlowSnapshot
from structure_sentinel.services.sweep_observe import ObserveSource

NOW = datetime(2026, 12, 20, 5, 0, 0, tzinfo=timezone.utc)
COOLDOWN = 120
INTERVAL = 5.0
ONE = 1
TWO_ROUNDS = 2
SECRET = "授权码-secret"


def _row(instrument: str, tier: str) -> dict[str, object]:
    return {
        "instrument": instrument,
        "tier": tier,
        "decision": "TRADE",
        "direction": "LONG",
        "entry": 140.0,
        "stop_loss": 132.0,
        "take_profit": 152.0,
        "reward_risk": 1.5,
        "risk_pct": 5.71,
        "reward_pct": 8.57,
        "gate_status": "APPROVE",
        "gate_reason": "APPROVED",
        "data_gaps": ["macro"],
        "notes": ["l2"],
        "error": None,
    }


class _Reporter:
    """离线替身：把预置 payload 写到 report_path，并记录每次调用。"""

    def __init__(self, payload: object, *, code: int = 0, write: bool = True) -> None:
        self.payload = payload
        self.code = code
        self.write = write
        self.calls: list[tuple[tuple[str, ...] | None, Path]] = []

    def __call__(
        self, instruments: Sequence[str] | None, out_path: Path
    ) -> tuple[int, str]:
        recorded = None if instruments is None else tuple(instruments)
        self.calls.append((recorded, out_path))
        if self.write:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(self.payload), encoding="utf-8")
        return self.code, "stderr-tail"


class _Sender:
    """离线替身：记录 ``(config, subject, body)``；构造时给 ``fail`` 则抛。"""

    def __init__(self, *, fail: Exception | None = None) -> None:
        self.fail = fail
        self.sent: list[tuple[script.SmtpConfig, str, str]] = []

    def __call__(self, config: script.SmtpConfig, subject: str, body: str) -> None:
        if self.fail is not None:
            raise self.fail
        self.sent.append((config, subject, body))


def _config() -> script.SmtpConfig:
    return script.SmtpConfig(
        host="smtp.example.test",
        port=script.DEFAULT_SMTP_PORT,
        user="bot@example.test",
        password=SECRET,
        sender="bot@example.test",
        recipients=("me@example.test", "ops@example.test"),
    )


def _env(**overrides: str) -> dict[str, str]:
    base = {
        "SMTP_HOST": "smtp.example.test",
        "SMTP_USER": "bot@example.test",
        "SMTP_PASSWORD": SECRET,
        "MAIL_TO": "me@example.test, ops@example.test",
    }
    return {**base, **overrides}


def _state_path(state_dir: Path) -> Path:
    return state_dir / script.STATE_FILE


def _write_state(state_dir: Path, tiers: dict[str, str], last: dict[str, str]) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    _state_path(state_dir).write_text(script.dump_state(tiers, last), encoding="utf-8")


def _read_state(state_dir: Path) -> dict[str, object]:
    payload: dict[str, object] = json.loads(
        _state_path(state_dir).read_text(encoding="utf-8")
    )
    return payload


# ------------------------------------------------------------------ run_cycle


def test_run_cycle_no_mail_prints_event_and_writes_state(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reporter = _Reporter({"instruments": [_row("nvda", "TRADE")]})
    events, ok = script.run_cycle(
        state_dir=tmp_path,
        instruments=None,
        cooldown_minutes=COOLDOWN,
        config=None,
        run=reporter,
        send=_Sender(),
        clock=lambda: NOW,
    )
    assert ok is True
    assert [event.instrument for event in events] == ["nvda"]
    assert (
        capsys.readouterr().out
        == "[no-mail] [Structure_Sentinel] 触发提醒 1 条 · nvda\n"
    )
    state = _read_state(tmp_path)
    assert state["tiers"] == {"nvda": "TRADE"}
    assert state["last_alert_at"] == {"nvda": NOW.isoformat()}
    assert reporter.calls == [(None, tmp_path / script.REPORT_FILE)]
    assert not (tmp_path / f"{script.STATE_FILE}.tmp").exists()


def test_run_cycle_sends_mail_on_transition(tmp_path: Path) -> None:
    sender = _Sender()
    config = _config()
    reporter = _Reporter({"instruments": [_row("nvda", "NEED_CONFIRM")]})
    events, ok = script.run_cycle(
        state_dir=tmp_path,
        instruments=("nvda",),
        cooldown_minutes=COOLDOWN,
        config=config,
        run=reporter,
        send=sender,
        clock=lambda: NOW,
    )
    assert ok is True
    assert [event.instrument for event in events] == ["nvda"]
    assert reporter.calls == [(("nvda",), tmp_path / script.REPORT_FILE)]
    ((sent_config, subject, body),) = sender.sent
    assert sent_config is config
    assert subject == "[Structure_Sentinel] 触发提醒 1 条 · nvda"
    assert f"生成时间（UTC）：{NOW.strftime('%Y-%m-%dT%H:%M:%SZ')}" in body
    assert "### nvda：首次 → NEED_CONFIRM" in body


def test_run_cycle_same_tier_is_silent(tmp_path: Path) -> None:
    _write_state(tmp_path, {"nvda": "TRADE"}, {})
    sender = _Sender()
    events, ok = script.run_cycle(
        state_dir=tmp_path,
        instruments=None,
        cooldown_minutes=COOLDOWN,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: NOW,
    )
    assert ok is True
    assert events == ()
    assert sender.sent == []
    assert _read_state(tmp_path)["tiers"] == {"nvda": "TRADE"}


def test_run_cycle_report_failure_is_not_ok(tmp_path: Path) -> None:
    reporter = _Reporter({"instruments": []}, code=1, write=False)
    events, ok = script.run_cycle(
        state_dir=tmp_path,
        instruments=None,
        cooldown_minutes=COOLDOWN,
        config=None,
        run=reporter,
        send=_Sender(),
        clock=lambda: NOW,
    )
    assert ok is False
    assert events == ()
    assert not _state_path(tmp_path).exists()


@pytest.mark.parametrize("text", ["{not json", json.dumps({"instruments": {}})])
def test_run_cycle_unusable_report_is_not_ok(tmp_path: Path, text: str) -> None:
    def run(instruments: Sequence[str] | None, out_path: Path) -> tuple[int, str]:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        return 0, ""

    events, ok = script.run_cycle(
        state_dir=tmp_path,
        instruments=None,
        cooldown_minutes=COOLDOWN,
        config=None,
        run=run,
        send=_Sender(),
        clock=lambda: NOW,
    )
    assert ok is False
    assert events == ()
    assert not _state_path(tmp_path).exists()


def test_run_cycle_missing_report_file_is_not_ok(tmp_path: Path) -> None:
    events, ok = script.run_cycle(
        state_dir=tmp_path,
        instruments=None,
        cooldown_minutes=COOLDOWN,
        config=None,
        run=_Reporter({"instruments": []}, write=False),
        send=_Sender(),
        clock=lambda: NOW,
    )
    assert ok is False
    assert events == ()


def test_run_cycle_mail_failure_keeps_event_for_next_round(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _write_state(tmp_path, {"nvda": "WAIT"}, {})
    failed = _Sender(fail=OSError("网络挂了"))
    with caplog.at_level(logging.WARNING):
        events, ok = script.run_cycle(
            state_dir=tmp_path,
            instruments=None,
            cooldown_minutes=COOLDOWN,
            config=_config(),
            run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
            send=failed,
            clock=lambda: NOW,
        )
    assert ok is True
    assert [event.instrument for event in events] == ["nvda"]
    assert failed.sent == []
    state = _read_state(tmp_path)
    assert state["tiers"] == {"nvda": "WAIT"}  # 旧 tier 保留 → 下轮仍算跃迁
    assert state["last_alert_at"] == {}
    assert "邮件发送失败（OSError）——事件保留，下轮重试" in caplog.text
    assert SECRET not in caplog.text

    retry = _Sender()
    events2, ok2 = script.run_cycle(
        state_dir=tmp_path,
        instruments=None,
        cooldown_minutes=COOLDOWN,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=retry,
        clock=lambda: NOW,
    )
    assert ok2 is True
    assert [event.instrument for event in events2] == ["nvda"]
    assert len(retry.sent) == ONE
    state2 = _read_state(tmp_path)
    assert state2["tiers"] == {"nvda": "TRADE"}
    assert state2["last_alert_at"] == {"nvda": NOW.isoformat()}


def test_run_cycle_drops_tier_after_failed_first_alert(tmp_path: Path) -> None:
    events, ok = script.run_cycle(
        state_dir=tmp_path,
        instruments=None,
        cooldown_minutes=COOLDOWN,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE"), _row("btc", "WAIT")]}),
        send=_Sender(fail=OSError("网络挂了")),
        clock=lambda: NOW,
    )
    assert ok is True
    assert [event.instrument for event in events] == ["nvda"]
    state = _read_state(tmp_path)
    assert state["tiers"] == {"btc": "WAIT"}
    assert state["last_alert_at"] == {}


def test_run_cycle_ignores_corrupt_state_file(tmp_path: Path) -> None:
    _state_path(tmp_path).write_text("not json", encoding="utf-8")
    events, ok = script.run_cycle(
        state_dir=tmp_path,
        instruments=None,
        cooldown_minutes=COOLDOWN,
        config=None,
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=_Sender(),
        clock=lambda: NOW,
    )
    assert ok is True
    assert [event.instrument for event in events] == ["nvda"]
    assert _read_state(tmp_path)["tiers"] == {"nvda": "TRADE"}


# ----------------------------------------------------------------- smtp_config


def test_smtp_config_defaults_port_and_sender() -> None:
    config = script.smtp_config(_env())
    assert config.host == "smtp.example.test"
    assert config.port == script.DEFAULT_SMTP_PORT
    assert config.user == "bot@example.test"
    assert config.password == SECRET
    assert config.sender == "bot@example.test"
    assert config.recipients == ("me@example.test", "ops@example.test")


def test_smtp_config_reads_port_and_sender_overrides() -> None:
    port = 2525
    config = script.smtp_config(
        _env(SMTP_PORT=f" {port} ", SMTP_FROM=" alerts@example.test ")
    )
    assert config.port == port
    assert config.sender == "alerts@example.test"


@pytest.mark.parametrize(
    "missing", ["SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "MAIL_TO"]
)
def test_smtp_config_names_the_missing_variable_only(missing: str) -> None:
    with pytest.raises(script.ConfigError) as excinfo:
        script.smtp_config(_env(**{missing: "   "}))
    message = str(excinfo.value)
    assert message == f"缺少环境变量：{missing}"
    assert SECRET not in message


def test_smtp_config_lists_every_missing_variable_in_order() -> None:
    with pytest.raises(script.ConfigError) as excinfo:
        script.smtp_config({})
    assert str(excinfo.value) == (
        "缺少环境变量：SMTP_HOST、SMTP_USER、SMTP_PASSWORD、MAIL_TO"
    )


@pytest.mark.parametrize("port", ["abc", "46.5"])
def test_smtp_config_rejects_bad_port(port: str) -> None:
    with pytest.raises(script.ConfigError) as excinfo:
        script.smtp_config(_env(SMTP_PORT=port))
    assert str(excinfo.value) == "SMTP_PORT 必须是整数"


def test_smtp_config_keeps_password_verbatim() -> None:
    """只判「纯空白 = 缺项」，真实密码一个空格都不能改。"""
    config = script.smtp_config(_env(SMTP_PASSWORD=" 授权码 "))
    assert config.password == " 授权码 "


# ------------------------------------------------------------------- send_mail


class _FakeSmtp:
    """离线替身：替掉 ``smtplib.SMTP_SSL``，记录构造参数与 login / send_message。"""

    instances: ClassVar[list[_FakeSmtp]] = []

    def __init__(self, host: str, port: int, *, timeout: float) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout
        self.logins: list[tuple[str, str]] = []
        self.messages: list[EmailMessage] = []
        _FakeSmtp.instances.append(self)

    def __enter__(self) -> _FakeSmtp:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def login(self, user: str, password: str) -> None:
        self.logins.append((user, password))

    def send_message(self, message: EmailMessage) -> None:
        self.messages.append(message)


@pytest.fixture
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[_FakeSmtp]:
    _FakeSmtp.instances.clear()
    monkeypatch.setattr(script.smtplib, "SMTP_SSL", _FakeSmtp)
    return _FakeSmtp


def test_send_mail_logs_in_and_sends_message(
    fake_smtp: type[_FakeSmtp],
) -> None:
    config = _config()
    script.send_mail(config, "主题", "正文")
    (server,) = fake_smtp.instances
    assert (server.host, server.port) == (config.host, config.port)
    assert server.timeout == script.SMTP_TIMEOUT_S
    assert server.logins == [(config.user, config.password)]
    (message,) = server.messages
    assert message["Subject"] == "主题"
    assert message["From"] == config.sender
    assert message["To"] == "me@example.test, ops@example.test"
    assert "正文" in message.get_content()


# ------------------------------------------------------------------------ main


def test_main_once_no_mail_runs_single_round(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    reporter = _Reporter({"instruments": [_row("nvda", "TRADE")]})
    slept: list[float] = []
    code = script.main(
        ["--once", "--no-mail", "--state-dir", str(tmp_path)],
        run=reporter,
        send=_Sender(),
        clock=lambda: NOW,
        sleep=slept.append,
        env={},
    )
    assert code == script.EXIT_OK
    assert slept == []
    assert len(reporter.calls) == ONE
    assert capsys.readouterr().out == (
        "[no-mail] [Structure_Sentinel] 触发提醒 1 条 · nvda\n"
    )


def test_main_max_rounds_sleeps_between_rounds(tmp_path: Path) -> None:
    reporter = _Reporter({"instruments": [_row("nvda", "WAIT")]})
    slept: list[float] = []
    code = script.main(
        [
            "--max-rounds",
            str(TWO_ROUNDS),
            "--interval",
            str(INTERVAL),
            "--no-mail",
            "--state-dir",
            str(tmp_path),
        ],
        run=reporter,
        send=_Sender(),
        clock=lambda: NOW,
        sleep=slept.append,
        env={},
    )
    assert code == script.EXIT_OK
    assert len(reporter.calls) == TWO_ROUNDS
    assert slept == [INTERVAL]


def test_main_forwards_instrument_subset(tmp_path: Path) -> None:
    reporter = _Reporter({"instruments": []})
    code = script.main(
        [
            "--once",
            "--no-mail",
            "--instruments",
            "nvda, btc",
            "--state-dir",
            str(tmp_path),
        ],
        run=reporter,
        send=_Sender(),
        clock=lambda: NOW,
        sleep=lambda _s: None,
        env={},
    )
    assert code == script.EXIT_OK
    assert reporter.calls == [(("nvda", "btc"), tmp_path / script.REPORT_FILE)]


def test_main_requires_smtp_env_when_mail_enabled(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = script.main(
        ["--once", "--state-dir", str(tmp_path)],
        run=_Reporter({"instruments": []}),
        send=_Sender(),
        clock=lambda: NOW,
        sleep=lambda _s: None,
        env={},
    )
    captured = capsys.readouterr()
    assert code == script.EXIT_INPUT_ERROR
    assert captured.out == ""
    assert captured.err.strip() == (
        "缺少环境变量：SMTP_HOST、SMTP_USER、SMTP_PASSWORD、MAIL_TO"
    )


def test_main_sends_mail_when_env_is_present(tmp_path: Path) -> None:
    sender = _Sender()
    code = script.main(
        ["--once", "--state-dir", str(tmp_path)],
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: NOW,
        sleep=lambda _s: None,
        env=_env(),
    )
    assert code == script.EXIT_OK
    ((config, subject, body),) = sender.sent
    assert config.password == SECRET
    assert subject == "[Structure_Sentinel] 触发提醒 1 条 · nvda"
    assert "### nvda：首次 → TRADE" in body


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--interval", "0"], "--interval 必须 > 0"),
        (["--cooldown-minutes", "-1"], "--cooldown-minutes 不能为负"),
        (["--max-rounds", "-1"], "--max-rounds 不能为负"),
        (["--instruments", " , "], "--instruments 不能为空"),
    ],
)
def test_main_rejects_bad_args(
    argv: list[str],
    message: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = script.main(
        [*argv, "--once", "--no-mail", "--state-dir", str(tmp_path)],
        run=_Reporter({"instruments": []}),
        send=_Sender(),
        clock=lambda: NOW,
        sleep=lambda _s: None,
        env={},
    )
    captured = capsys.readouterr()
    assert code == script.EXIT_INPUT_ERROR
    assert captured.out == ""
    assert captured.err.strip() == message


def test_main_all_rounds_failed_returns_exit_1(tmp_path: Path) -> None:
    code = script.main(
        ["--once", "--no-mail", "--state-dir", str(tmp_path)],
        run=_Reporter({"instruments": []}, code=1, write=False),
        send=_Sender(),
        clock=lambda: NOW,
        sleep=lambda _s: None,
        env={},
    )
    assert code == script.EXIT_ALL_FAILED


def test_main_keyboard_interrupt_returns_ok(tmp_path: Path) -> None:
    reporter = _Reporter({"instruments": [_row("nvda", "WAIT")]})

    def sleep_with_interrupt(seconds: float) -> None:
        raise KeyboardInterrupt

    code = script.main(
        ["--interval", str(INTERVAL), "--no-mail", "--state-dir", str(tmp_path)],
        run=reporter,
        send=_Sender(),
        clock=lambda: NOW,
        sleep=sleep_with_interrupt,
        env={},
    )
    assert code == script.EXIT_OK
    assert len(reporter.calls) == ONE


def test_main_uses_sys_argv_when_argv_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reporter = _Reporter({"instruments": []})
    monkeypatch.setattr(
        sys,
        "argv",
        ["monitor.py", "--once", "--no-mail", "--state-dir", str(tmp_path)],
    )
    code = script.main(
        None,
        run=reporter,
        send=_Sender(),
        clock=lambda: NOW,
        sleep=lambda _s: None,
        env={},
    )
    assert code == script.EXIT_OK
    assert len(reporter.calls) == ONE


# ----------------------------------------------------------- --digest（卡 9-26）

DIGEST_NOW = datetime(
    2026, 12, 21, 0, 50, 30, tzinfo=timezone.utc
)  # 周一 08:50:30（北京）
DIGEST_SLOT = "2026-12-21T08:50:00+08:00"
NEXT_DELAY = 3570.0  # 08:50:30 → 09:50:00


def _digest_state_path(state_dir: Path) -> Path:
    return state_dir / script.DIGEST_STATE_FILE


def _write_digest_state(state_dir: Path, slot: str) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    _digest_state_path(state_dir).write_text(
        script.dump_digest_state(slot), encoding="utf-8"
    )


def test_main_digest_once_no_mail_prints_subject(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = script.main(
        ["--digest", "--once", "--no-mail", "--state-dir", str(tmp_path)],
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=_Sender(),
        clock=lambda: DIGEST_NOW,
        sleep=lambda _s: None,
        env={},
    )

    assert code == script.EXIT_OK
    assert capsys.readouterr().out == (
        "[no-mail] [Structure_Sentinel] 十层分析 2026-12-21 08:50（北京）· "
        "TRADE 1 / NEED_CONFIRM 0 / WAIT 0 / NO_TRADE 0 / ERROR 0\n"
    )
    assert not _digest_state_path(tmp_path).exists()


def test_main_digest_requires_smtp_env(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = script.main(
        ["--digest", "--once", "--state-dir", str(tmp_path)],
        run=_Reporter({"instruments": []}),
        send=_Sender(),
        clock=lambda: DIGEST_NOW,
        sleep=lambda _s: None,
        env={},
    )

    captured = capsys.readouterr()
    assert code == script.EXIT_INPUT_ERROR
    assert captured.out == ""
    assert captured.err.strip() == (
        "缺少环境变量：SMTP_HOST、SMTP_USER、SMTP_PASSWORD、MAIL_TO"
    )


def test_main_digest_sends_and_records_slot(tmp_path: Path) -> None:
    sender = _Sender()
    code = script.main(
        ["--digest", "--once", "--state-dir", str(tmp_path)],
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        sleep=lambda _s: None,
        env=_env(),
    )

    assert code == script.EXIT_OK
    ((config, subject, body),) = sender.sent
    assert config.password == SECRET
    assert subject == (
        "[Structure_Sentinel] 十层分析 2026-12-21 08:50（北京）· "
        "TRADE 1 / NEED_CONFIRM 0 / WAIT 0 / NO_TRADE 0 / ERROR 0"
    )
    assert "### nvda" in body
    payload = json.loads(_digest_state_path(tmp_path).read_text(encoding="utf-8"))
    assert payload == {"version": 1, "last_slot": DIGEST_SLOT}


def test_main_digest_skips_slot_already_sent(tmp_path: Path) -> None:
    _write_digest_state(tmp_path, DIGEST_SLOT)
    reporter = _Reporter({"instruments": [_row("nvda", "TRADE")]})
    slept: list[float] = []

    def sleep_with_interrupt(seconds: float) -> None:
        slept.append(seconds)
        raise KeyboardInterrupt

    code = script.main(
        ["--digest", "--state-dir", str(tmp_path)],
        run=reporter,
        send=_Sender(),
        clock=lambda: DIGEST_NOW,
        sleep=sleep_with_interrupt,
        env=_env(),
    )

    assert code == script.EXIT_OK
    assert reporter.calls == []
    assert slept == [NEXT_DELAY]


def test_main_digest_sleeps_until_next_slot(tmp_path: Path) -> None:
    reporter = _Reporter({"instruments": [_row("nvda", "TRADE")]})
    slept: list[float] = []

    def sleep_with_interrupt(seconds: float) -> None:
        slept.append(seconds)
        raise KeyboardInterrupt

    code = script.main(
        ["--digest", "--state-dir", str(tmp_path)],
        run=reporter,
        send=_Sender(),
        clock=lambda: DIGEST_NOW,
        sleep=sleep_with_interrupt,
        env=_env(),
    )

    assert code == script.EXIT_OK
    assert len(reporter.calls) == ONE
    assert slept == [NEXT_DELAY]


def test_run_digest_round_report_failure_returns_false(tmp_path: Path) -> None:
    ok, slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": []}, code=1, write=False),
        send=_Sender(),
        clock=lambda: DIGEST_NOW,
    )

    assert (ok, slot) == (False, None)


def test_run_digest_round_bad_payload_returns_false(tmp_path: Path) -> None:
    ok, slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": "x"}),
        send=_Sender(),
        clock=lambda: DIGEST_NOW,
    )

    assert (ok, slot) == (False, None)


def test_run_digest_round_send_failure_returns_false(tmp_path: Path) -> None:
    ok, slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=_Sender(fail=OSError("smtp down")),
        clock=lambda: DIGEST_NOW,
    )

    assert (ok, slot) == (False, None)


def test_run_digest_round_no_mail_does_not_record_slot(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ok, slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=None,
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=_Sender(),
        clock=lambda: DIGEST_NOW,
    )

    assert (ok, slot) == (True, None)
    assert capsys.readouterr().out.startswith("[no-mail] ")


def test_run_digest_round_slot_uses_round_start_time(tmp_path: Path) -> None:
    """卡 9-38：报告耗时 4.5 分钟也记「本轮开始」的 slot（不是报告跑完的时刻）。"""
    ticks = (DIGEST_NOW, DIGEST_NOW + timedelta(minutes=4, seconds=30))
    countdown = iter(ticks)

    ok, slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=_Sender(),
        clock=lambda: next(countdown),
    )

    assert (ok, slot) == (True, DIGEST_SLOT)


def test_run_digest_round_outside_window_sends_without_slot(tmp_path: Path) -> None:
    sender = _Sender()
    ok, slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: NOW,  # 周日 13:00（北京）→ 不在窗口
    )

    assert (ok, slot) == (True, None)
    assert len(sender.sent) == ONE


def test_main_digest_retries_after_send_failure(tmp_path: Path) -> None:
    reporter = _Reporter({"instruments": [_row("nvda", "TRADE")]})
    slept: list[float] = []

    def sleep_then_interrupt(seconds: float) -> None:
        slept.append(seconds)
        if len(slept) == TWO_ROUNDS:
            raise KeyboardInterrupt

    code = script.main(
        ["--digest", "--interval", str(INTERVAL), "--state-dir", str(tmp_path)],
        run=reporter,
        send=_Sender(fail=OSError("smtp down")),
        clock=lambda: DIGEST_NOW,
        sleep=sleep_then_interrupt,
        env=_env(),
    )

    assert code == script.EXIT_ALL_FAILED
    assert slept == [INTERVAL, INTERVAL]
    assert len(reporter.calls) == TWO_ROUNDS
    assert not _digest_state_path(tmp_path).exists()


def test_main_digest_ignores_corrupt_state(tmp_path: Path) -> None:
    _digest_state_path(tmp_path).write_text("not json", encoding="utf-8")
    sender = _Sender()

    code = script.main(
        ["--digest", "--once", "--state-dir", str(tmp_path)],
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        sleep=lambda _s: None,
        env=_env(),
    )

    assert code == script.EXIT_OK
    assert len(sender.sent) == ONE


# ------------------------------------------------- 卡 9-33：邮件 AI 段与降频

AI_DAY = "2026-12-21"
AI_PAYLOAD: dict[str, object] = {
    "mode": "focus",
    "called": 2,
    "reason": None,
    "skipped": ["ETHUSDT"],
    "skipped_budget": [],
    "table": ["| symbol |", "|---|", "| NVDA |"],
    "focus": {
        "items": [
            {
                "symbol": "NVDA",
                "verdict": "偏多",
                "thesis": "t",
                "trigger": "g",
                "invalidation": "i",
                "levels": {"entry": 140.0, "stop": None, "target": 152.0},
                "confidence": 0.62,
                "missing_ack": [],
            }
        ],
        "error": None,
    },
    "summary": {"observations": ["观察"], "error": None},
    "problems": [],
}


class _AiRunner:
    """离线替身：记录调用路径，可选写产物 / 返回失败码。"""

    def __init__(
        self, payload: object | None = AI_PAYLOAD, *, code: int = 0, write: bool = True
    ) -> None:
        self.payload = payload
        self.code = code
        self.write = write
        self.calls: list[Path] = []

    def __call__(self, out_path: Path) -> tuple[int, str]:
        self.calls.append(out_path)
        if self.write:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(self.payload, ensure_ascii=False), encoding="utf-8"
            )
        return self.code, "ai-tail"


def _ai_dir(tmp_path: Path) -> Path:
    return tmp_path / "ai"


def _seed_ai(tmp_path: Path, payload: object = AI_PAYLOAD) -> Path:
    ai_dir = _ai_dir(tmp_path)
    ai_dir.mkdir(parents=True, exist_ok=True)
    (ai_dir / f"{AI_DAY}.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    return ai_dir


def test_digest_ai_cached_result_is_reused_without_calls(tmp_path: Path) -> None:
    ai_dir = _seed_ai(tmp_path)
    runner = _AiRunner()
    sender = _Sender()

    ok, slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        ai_dir=ai_dir,
        ai_run=runner,
        env={},
    )

    assert (ok, slot) == (True, DIGEST_SLOT)
    assert runner.calls == []
    body = sender.sent[0][2]
    assert "三、AI 叙事（DeepSeek）" in body
    assert "- AI 调用：2 次 · 未送 AI（数据缺失）：1 个" in body
    assert "- NVDA · 偏多 · 置信度 0.62" in body


def test_digest_ai_generates_once_when_missing_and_key_present(tmp_path: Path) -> None:
    runner = _AiRunner()
    sender = _Sender()

    ok, _slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        ai_dir=_ai_dir(tmp_path),
        ai_run=runner,
        env={"DEEPSEEK_API_KEY": "k"},
    )

    assert ok is True
    assert runner.calls == [_ai_dir(tmp_path) / f"{AI_DAY}.json"]
    assert "三、AI 叙事（DeepSeek）" in sender.sent[0][2]


def test_digest_ai_missing_key_writes_status_without_calls(tmp_path: Path) -> None:
    runner = _AiRunner()
    sender = _Sender()

    ok, _slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        ai_dir=_ai_dir(tmp_path),
        ai_run=runner,
        env={},
    )

    assert ok is True
    assert runner.calls == []
    assert "（未配置 DEEPSEEK_API_KEY，跳过 AI 叙事）" in sender.sent[0][2]


def test_digest_ai_runner_failure_does_not_block_mail(tmp_path: Path) -> None:
    runner = _AiRunner(write=False, code=2)
    sender = _Sender()

    ok, slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        ai_dir=_ai_dir(tmp_path),
        ai_run=runner,
        env={"DEEPSEEK_API_KEY": "k"},
    )

    assert (ok, slot) == (True, DIGEST_SLOT)
    assert "（AI 生成失败：exit=2）" in sender.sent[0][2]


def test_digest_ai_broken_file_is_reported(tmp_path: Path) -> None:
    ai_dir = _ai_dir(tmp_path)
    ai_dir.mkdir(parents=True)
    (ai_dir / f"{AI_DAY}.json").write_text("{bad", encoding="utf-8")
    sender = _Sender()

    ok, _slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        ai_dir=ai_dir,
        ai_run=_AiRunner(),
        env={},
    )

    assert ok is True
    assert "（AI 产物读不了：JSONDecodeError）" in sender.sent[0][2]


def test_digest_ai_non_object_file_is_reported(tmp_path: Path) -> None:
    ai_dir = _ai_dir(tmp_path)
    ai_dir.mkdir(parents=True)
    (ai_dir / f"{AI_DAY}.json").write_text("[1]", encoding="utf-8")
    sender = _Sender()

    script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        ai_dir=ai_dir,
        ai_run=_AiRunner(),
        env={},
    )

    assert "（AI 产物不是 JSON 对象）" in sender.sent[0][2]


def test_main_digest_no_ai_flag_disables_section(tmp_path: Path) -> None:
    sender = _Sender()

    code = script.main(
        [
            "--digest",
            "--once",
            "--state-dir",
            str(tmp_path),
            "--ai-dir",
            str(_ai_dir(tmp_path)),
            "--no-ai",
        ],
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        sleep=lambda _s: None,
        env=_env(),
        ai_run=_AiRunner(),
    )

    assert code == script.EXIT_OK
    assert "（AI 叙事已关闭：--no-ai）" in sender.sent[0][2]


def test_main_digest_ai_force_reruns_when_file_exists(tmp_path: Path) -> None:
    ai_dir = _seed_ai(tmp_path)
    runner = _AiRunner()

    code = script.main(
        [
            "--digest",
            "--once",
            "--state-dir",
            str(tmp_path),
            "--ai-dir",
            str(ai_dir),
            "--ai-force",
        ],
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=_Sender(),
        clock=lambda: DIGEST_NOW,
        sleep=lambda _s: None,
        env=_env(DEEPSEEK_API_KEY="k"),
        ai_run=runner,
    )

    assert code == script.EXIT_OK
    assert runner.calls == [ai_dir / f"{AI_DAY}.json"]


# ------------------------------------------------- 卡 9-55：观察提醒（只观察）

OBSERVE_BARS = 30
OBSERVE_RECENT = 3
OBSERVE_SUBJECT = "[Structure_Sentinel] 观察提醒 3 条（只观察，不是入场信号）"


def _rising_bars(count: int = OBSERVE_BARS) -> tuple[PriceBar, ...]:
    """每根都在抬高：第 20 根起每根都是上方 swing 扫荡（30 根 → 10 个事件）。"""
    return tuple(
        PriceBar(close=100.0 + index, volume=10.0, high=101.0 + index, low=99.0 + index)
        for index in range(count)
    )


def _observe_source(calls: list[str] | None = None) -> ObserveSource:
    """离线取数替身：bars 抬高（有扫荡）、资金面缺 taker（三态如实 UNKNOWN）。"""
    recorded = [] if calls is None else calls

    def bars(instrument: str) -> tuple[PriceBar, ...]:
        recorded.append(f"bars:{instrument}")
        return _rising_bars()

    def funding(instrument: str) -> FundingFlowSnapshot | None:
        recorded.append(f"funding:{instrument}")
        return FundingFlowSnapshot(open_interest_change_pct=1.0)

    return ObserveSource(bars=bars, funding=funding)


def _observe_state_path(state_dir: Path) -> Path:
    return state_dir / script.OBSERVE_STATE_FILE


def _write_report(state_dir: Path, payload: object) -> None:
    _Reporter(payload)(None, state_dir / script.REPORT_FILE)


def _observe_payload() -> dict[str, object]:
    return {"instruments": [_row("btc", "TRADE")]}


def test_observe_round_sends_and_cools_down(tmp_path: Path) -> None:
    """首轮：取数 → 发一封观察提醒 → 写状态（取数门 + 逐卡戳）；冷却期内取数门压住，不再取数。"""
    calls: list[str] = []
    sender = _Sender()
    _write_report(tmp_path, _observe_payload())

    cards = script.run_observe_round(
        state_dir=tmp_path,
        cooldown_minutes=COOLDOWN,
        config=_config(),
        send=sender,
        clock=lambda: NOW,
        source=_observe_source(calls),
        recent=OBSERVE_RECENT,
    )

    assert [card.instrument for card in cards] == ["btc"]
    ((_, subject, body),) = sender.sent
    assert subject == OBSERVE_SUBJECT
    assert "候选衰竭点（只观察，不是入场信号）" in body
    assert "9-51" in body
    state = json.loads(_observe_state_path(tmp_path).read_text(encoding="utf-8"))
    assert state["last_sent_at"] == NOW.isoformat()
    assert set(state["cards"]) == {"btc|swing_sweep|above"}
    assert calls == ["bars:btc", "funding:btc"]

    again = script.run_observe_round(
        state_dir=tmp_path,
        cooldown_minutes=COOLDOWN,
        config=_config(),
        send=sender,
        clock=lambda: NOW + timedelta(minutes=ONE),
        source=_observe_source(calls),
        recent=OBSERVE_RECENT,
    )

    assert again == ()
    assert len(sender.sent) == ONE
    assert calls == ["bars:btc", "funding:btc"]


def test_observe_round_gate_blocks_refetch(tmp_path: Path) -> None:
    """取数门（``last_sent_at``）在冷却期内 → 连 bars 都不取，也不发信。"""
    _write_report(tmp_path, _observe_payload())
    _observe_state_path(tmp_path).write_text(
        script.dump_observe_state((NOW - timedelta(minutes=ONE)).isoformat(), {}),
        encoding="utf-8",
    )
    calls: list[str] = []
    sender = _Sender()

    cards = script.run_observe_round(
        state_dir=tmp_path,
        cooldown_minutes=COOLDOWN,
        config=_config(),
        send=sender,
        clock=lambda: NOW,
        source=_observe_source(calls),
    )

    assert cards == ()
    assert calls == []
    assert sender.sent == []


def test_observe_round_no_candidates_refreshes_gate_without_mail(
    tmp_path: Path,
) -> None:
    """本轮无候选（非币圈）→ 不发信，但刷新取数门（否则每轮都要重取）。"""
    _write_report(tmp_path, {"instruments": [_row("nvda", "TRADE")]})
    sender = _Sender()

    cards = script.run_observe_round(
        state_dir=tmp_path,
        cooldown_minutes=COOLDOWN,
        config=_config(),
        send=sender,
        clock=lambda: NOW,
        source=_observe_source(),
    )

    assert cards == ()
    assert sender.sent == []
    state = json.loads(_observe_state_path(tmp_path).read_text(encoding="utf-8"))
    assert state["last_sent_at"] == NOW.isoformat()
    assert state["cards"] == {}


def test_observe_round_zero_cooldown_sends_every_round(tmp_path: Path) -> None:
    """``--cooldown-minutes 0`` → 取数门与逐卡冷却都关闭（每轮都提醒）。"""
    _write_report(tmp_path, _observe_payload())
    sender = _Sender()
    source = _observe_source()

    for _round in range(TWO_ROUNDS):
        script.run_observe_round(
            state_dir=tmp_path,
            cooldown_minutes=0,
            config=_config(),
            send=sender,
            clock=lambda: NOW,
            source=source,
            recent=OBSERVE_RECENT,
        )

    assert len(sender.sent) == TWO_ROUNDS


def test_observe_round_send_failure_keeps_state_for_retry(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """发信失败 → **不写状态**（下轮重试，不吞卡）。"""
    _write_report(tmp_path, _observe_payload())
    sender = _Sender(fail=OSError("网络挂了"))

    with caplog.at_level(logging.WARNING):
        cards = script.run_observe_round(
            state_dir=tmp_path,
            cooldown_minutes=COOLDOWN,
            config=_config(),
            send=sender,
            clock=lambda: NOW,
            source=_observe_source(),
            recent=OBSERVE_RECENT,
        )

    assert cards == ()
    assert not _observe_state_path(tmp_path).exists()
    assert "观察提醒发送失败" in caplog.text


def test_observe_round_no_mail_prints_subject(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--no-mail`` 冒烟：只打印 subject，状态照旧写（与 9-22 同口径）。"""
    _write_report(tmp_path, _observe_payload())

    cards = script.run_observe_round(
        state_dir=tmp_path,
        cooldown_minutes=COOLDOWN,
        config=None,
        clock=lambda: NOW,
        source=_observe_source(),
        recent=OBSERVE_RECENT,
    )

    assert [card.instrument for card in cards] == ["btc"]
    assert capsys.readouterr().out == f"[no-mail] {OBSERVE_SUBJECT}\n"
    assert _observe_state_path(tmp_path).is_file()


@pytest.mark.parametrize(
    "text",
    ["{not json", json.dumps({"instruments": {}}), None],
    ids=["not-json", "bad-shape", "missing"],
)
def test_observe_round_unusable_report_is_silent(
    tmp_path: Path, text: str | None
) -> None:
    """日报缺失 / 坏形状 → 观察轮静默返回空（不崩、不写状态）。"""
    if text is not None:
        (tmp_path / script.REPORT_FILE).write_text(text, encoding="utf-8")
    sender = _Sender()

    cards = script.run_observe_round(
        state_dir=tmp_path,
        cooldown_minutes=COOLDOWN,
        config=_config(),
        send=sender,
        clock=lambda: NOW,
        source=_observe_source(),
    )

    assert cards == ()
    assert sender.sent == []
    assert not _observe_state_path(tmp_path).exists()


def test_main_no_observe_flag_skips_observe_round(tmp_path: Path) -> None:
    """``--no-observe`` 整块不跑；不加开关时主循环每轮接上观察提醒（触发邮件 + 观察邮件各一封）。"""
    calls: list[str] = []
    sender = _Sender()

    code = script.main(
        ["--once", "--state-dir", str(tmp_path), "--no-observe"],
        run=_Reporter(_observe_payload()),
        send=sender,
        clock=lambda: NOW,
        sleep=lambda _s: None,
        env=_env(),
        source=_observe_source(calls),
    )

    assert code == script.EXIT_OK
    assert calls == []
    assert [subject for _, subject, _ in sender.sent] == [
        "[Structure_Sentinel] 触发提醒 1 条 · btc"
    ]
    assert not _observe_state_path(tmp_path).exists()

    wired = _Sender()
    code2 = script.main(
        ["--once", "--state-dir", str(tmp_path / "wired")],
        run=_Reporter(_observe_payload()),
        send=wired,
        clock=lambda: NOW,
        sleep=lambda _s: None,
        env=_env(),
        source=_observe_source(calls),
    )

    assert code2 == script.EXIT_OK
    assert calls == ["bars:btc", "funding:btc"]
    assert [subject for _, subject, _ in wired.sent] == [
        "[Structure_Sentinel] 触发提醒 1 条 · btc",
        "[Structure_Sentinel] 观察提醒 10 条（只观察，不是入场信号）",
    ]


def test_run_digest_round_passes_observe_section(tmp_path: Path) -> None:
    """digest 有候选卡 → 插「三、观察」，AI / 口径顺延为 四 / 五。"""
    sender = _Sender()

    ok, slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter(_observe_payload()),
        send=sender,
        clock=lambda: DIGEST_NOW,
        ai_dir=_ai_dir(tmp_path),
        ai_run=_AiRunner(),
        env={},
        source=_observe_source(),
    )

    assert (ok, slot) == (True, DIGEST_SLOT)
    body = sender.sent[0][2]
    assert "三、观察（扫荡候选，只观察，不是入场信号）" in body
    assert "候选衰竭点（只观察，不是入场信号）" in body
    assert "四、AI 叙事（DeepSeek）" in body
    assert "五、口径与免责" in body
    assert (
        body.index("二、逐品种详情")
        < body.index("三、观察")
        < body.index("四、AI 叙事")
        < body.index("五、口径与免责")
    )


def test_run_digest_round_observe_absent_keeps_numbering(tmp_path: Path) -> None:
    """无候选（非币圈品种）→ 观察段不出现，编号仍是 三、AI / 四、口径（D4）。"""
    sender = _Sender()

    ok, _slot = script.run_digest_round(
        state_dir=tmp_path,
        instruments=None,
        config=_config(),
        run=_Reporter({"instruments": [_row("nvda", "TRADE")]}),
        send=sender,
        clock=lambda: DIGEST_NOW,
        ai_dir=_ai_dir(tmp_path),
        ai_run=_AiRunner(),
        env={},
        source=_observe_source(),
    )

    body = sender.sent[0][2]
    assert ok is True
    assert "三、观察" not in body
    assert "三、AI 叙事（DeepSeek）" in body
    assert "四、口径与免责" in body


def test_main_digest_no_observe_flag_skips_observe_section(tmp_path: Path) -> None:
    """``--digest --no-observe`` → 即使有币圈候选也不取数、不插观察段。"""
    calls: list[str] = []
    sender = _Sender()

    code = script.main(
        [
            "--digest",
            "--once",
            "--state-dir",
            str(tmp_path),
            "--ai-dir",
            str(_ai_dir(tmp_path)),
            "--no-observe",
        ],
        run=_Reporter(_observe_payload()),
        send=sender,
        clock=lambda: DIGEST_NOW,
        sleep=lambda _s: None,
        env=_env(),
        ai_run=_AiRunner(),
        source=_observe_source(calls),
    )

    assert code == script.EXIT_OK
    assert calls == []
    assert "三、观察" not in sender.sent[0][2]
