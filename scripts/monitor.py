"""实时监控守护 + 邮件 SMTP 提醒（卡 9-22 / 9-26，本机常驻进程）。

用法::

    uv run python scripts/monitor.py --once --no-mail          # 冒烟：一轮、只打印事件
    uv run python scripts/monitor.py --interval 180            # 常驻：每 3 分钟一轮
    uv run python scripts/monitor.py --once --cooldown-minutes 120
    uv run python scripts/monitor.py --digest --once --no-mail # 冒烟：十层分析邮件一轮、不发信
    uv run python scripts/monitor.py --digest                  # 常驻：工作日 08:50 起每小时一封、0 点后停

口径（卡 9-22 / 9-26）：

- 每轮用**子进程**跑 `scripts/watchlist_report.py --out-json <state>/latest.json`（9-17 的现成产物），
  读 JSON → ``tier_alerts`` 判定跃迁 → 有事件就发一封邮件 → 原子写 ``monitor_state.json`` → sleep；
- 只有 tier 跃迁到 ``TRADE`` / ``NEED_CONFIRM`` 且不在冷却期才提醒；``WAIT``/``NO_TRADE``/``ERROR`` 只更新状态；
- ``--digest``（卡 9-26）：改成**定时十层分析邮件** —— 工作日（UTC+8）**08:50 起每小时**（08:50…23:50，
  0 点后与周末不发）跑一轮 9-17 日报 → **整封报告**发邮箱（不看 tier 跃迁）；
  同一 slot 只发一次（``<state>/digest_state.json``）；发信/取数失败不记 slot，短睡 ``--interval`` 后重试；
- SMTP 只从环境变量读（``SMTP_HOST`` / ``SMTP_PORT`` / ``SMTP_USER`` / ``SMTP_PASSWORD`` / ``SMTP_FROM`` / ``MAIL_TO``）；
  ``--no-mail`` 时不读也不连；**日志/异常永不打印密码**；
- 发信失败：**不更新 last_alert_at**（下轮重试，不丢事件）；单轮失败不退出循环。
- 观察提醒（卡 9-55，**只观察，不是入场信号**）：每轮另跑 ``run_observe_round`` —— 只对默认范围的币圈 10 个取 bars
  （预算上限，见 ``services/sweep_observe``）+ 免费资金面，候选卡三行**原样**来自 9-52 ``render_reminder``；
  带**取数门**（``observe_state.json`` 的 ``last_sent_at``）与**逐卡冷却**（``品种|kind|side``）；``--no-observe`` 关掉整块；
  观察侧的失败只写日志，**不影响退出码与 tier 判定**；
- digest（卡 9-55）：有候选卡时在「二、逐品种详情」后插「三、观察」，其后顺延为 四、AI 叙事 / 五、口径与免责；
  **无候选 → 正文与 9-33 逐字相同**。
- 退出码：``0`` 正常（--once / --max-rounds 跑完或 Ctrl+C 中断）/ ``1`` 全部轮失败 / ``2`` 参数或配置非法。
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import smtplib
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.alerting import (
    AlertEvent,
    MonitorRow,
    dump_state,
    in_cooldown,
    parse_rows,
    parse_state,
    render_email,
    tier_alerts,
    updated_state,
)
from structure_sentinel.services.email_digest import (
    dump_digest_state,
    local_day,
    next_slot,
    parse_ai_result,
    parse_digest_state,
    parse_report,
    render_digest,
    should_fire,
    slot_of,
)
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.deepseek import API_KEY_ENV as AI_KEY_ENV
from structure_sentinel.services.sweep_observe import (
    DEFAULT_SOURCE,
    OBSERVE_RECENT_BARS,
    OBSERVE_TOP_N,
    ObserveCard,
    ObserveSource,
    collect_cards,
    compose_email,
    digest_lines,
    due_cards,
    dump_observe_state,
    parse_observe_state,
    stamp_cards,
)
from structure_sentinel.services.watchlist_report import InstrumentRow, tier_of

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
WATCHLIST_SCRIPT = ROOT / "scripts" / "watchlist_report.py"
AI_SCRIPT = ROOT / "scripts" / "ai_report.py"
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"

EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2

DEFAULT_INTERVAL_S = 180.0
DEFAULT_COOLDOWN_MIN = 120
DEFAULT_STATE_DIR = Path("data") / "state"
DEFAULT_AI_DIR = ROOT / "data" / "ai"
STATE_FILE = "monitor_state.json"
DIGEST_STATE_FILE = "digest_state.json"
OBSERVE_STATE_FILE = "observe_state.json"
REPORT_FILE = "latest.json"
REPORT_TIMEOUT_S = 600.0
AI_TIMEOUT_S = 900.0
SMTP_TIMEOUT_S = 30.0
DEFAULT_SMTP_PORT = 465

SMTP_HOST_ENV = "SMTP_HOST"
SMTP_PORT_ENV = "SMTP_PORT"
SMTP_USER_ENV = "SMTP_USER"
SMTP_PASSWORD_ENV = "SMTP_PASSWORD"
SMTP_FROM_ENV = "SMTP_FROM"
MAIL_TO_ENV = "MAIL_TO"

ReportRunner = Callable[[Sequence[str] | None, Path], tuple[int, str]]
Sender = Callable[["SmtpConfig", str, str], None]
AiRunner = Callable[[Path], tuple[int, str]]


@dataclass(frozen=True, slots=True)
class SmtpConfig:
    """SMTP 发送配置（全部来自环境变量；密码只留在内存里）。"""

    host: str
    port: int
    user: str
    password: str
    sender: str
    recipients: tuple[str, ...]


class ConfigError(Exception):
    """SMTP 环境变量缺失 / 非法（文案不含任何密码）。"""


def smtp_config(env: Mapping[str, str]) -> SmtpConfig:
    """从环境变量装配 SMTP 配置；缺项/坏端口 → ``ConfigError``（不打印值）。"""
    host = (env.get(SMTP_HOST_ENV) or "").strip()
    user = (env.get(SMTP_USER_ENV) or "").strip()
    password = env.get(SMTP_PASSWORD_ENV) or ""
    raw_to = env.get(MAIL_TO_ENV) or ""
    recipients = tuple(part.strip() for part in raw_to.split(",") if part.strip())
    missing = [
        name
        for name, value in (
            (SMTP_HOST_ENV, host),
            (SMTP_USER_ENV, user),
            (SMTP_PASSWORD_ENV, password.strip()),
            (MAIL_TO_ENV, ",".join(recipients)),
        )
        if not value
    ]
    if missing:
        raise ConfigError("缺少环境变量：" + "、".join(missing))
    try:
        port = int((env.get(SMTP_PORT_ENV) or str(DEFAULT_SMTP_PORT)).strip())
    except ValueError:
        raise ConfigError(f"{SMTP_PORT_ENV} 必须是整数") from None
    sender = (env.get(SMTP_FROM_ENV) or user).strip()
    return SmtpConfig(
        host=host,
        port=port,
        user=user,
        password=password,
        sender=sender,
        recipients=recipients,
    )


def send_mail(config: SmtpConfig, subject: str, body: str) -> None:
    """SMTP_SSL + 登录 + 发送（同步；失败向上抛，由调用方决定是否记录）。"""
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = config.sender
    message["To"] = ", ".join(config.recipients)
    message.set_content(body)
    with smtplib.SMTP_SSL(config.host, config.port, timeout=SMTP_TIMEOUT_S) as server:
        server.login(config.user, config.password)
        server.send_message(message)


def run_report(instruments: Sequence[str] | None, out_path: Path) -> tuple[int, str]:
    """子进程跑 9-17 日报（``--out-json``），返回 (退出码, stderr 摘要)。"""
    command = [sys.executable, str(WATCHLIST_SCRIPT), "--out-json", str(out_path)]
    if instruments:
        command.extend(["--instruments", ",".join(instruments)])
    completed = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=REPORT_TIMEOUT_S,
        check=False,
    )
    return completed.returncode, (completed.stderr or "")[-200:]


def _read_state(path: Path) -> tuple[dict[str, str], dict[str, str]]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}, {}
    tiers, last = parse_state(text)
    return tiers, last


def _write_state(path: Path, tiers: Mapping[str, str], last: Mapping[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(dump_state(tiers, last) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)


def run_cycle(  # noqa: PLR0913  # reason: 一轮监控的业务输入 + 3 个可注入依赖（run/send/clock），便于单测逐项替身
    *,
    state_dir: Path,
    instruments: Sequence[str] | None,
    cooldown_minutes: int,
    config: SmtpConfig | None,
    run: ReportRunner = run_report,
    send: Sender = send_mail,
    clock: Callable[[], datetime] = utc_now,
) -> tuple[tuple[AlertEvent, ...], bool]:
    """跑一轮：日报子进程 → 解析 → 判定跃迁 →（可选）发信 → 写状态。

    返回 ``(事件, 本轮成功?)``；发信失败时事件**不写入** ``last_alert_at``（下轮重试）。
    """
    report_path = state_dir / REPORT_FILE
    state_path = state_dir / STATE_FILE
    code, tail = run(instruments, report_path)
    if code != 0:
        LOGGER.warning("watchlist_report 退出码 %s：%s", code, tail)
        return (), False
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        rows = parse_rows(payload)
    except (OSError, ValueError, SnapshotValidationError) as exc:
        LOGGER.warning("日报输出不可用：%s", type(exc).__name__)
        return (), False
    prev_tiers, prev_last = _read_state(state_path)
    now = clock()
    events = tier_alerts(
        prev_tiers,
        rows,
        now=now,
        cooldown_minutes=cooldown_minutes,
        last_alert_at=prev_last,
    )
    delivered: tuple[AlertEvent, ...] = ()
    pending: tuple[AlertEvent, ...] = ()
    if events:
        subject, body = render_email(events, generated_at=now.strftime(STAMP_FORMAT))
        if config is None:
            sys.stdout.write(f"[no-mail] {subject}\n")
            delivered = events
        else:
            try:
                send(config, subject, body)
            except (OSError, smtplib.SMTPException) as exc:
                LOGGER.warning(
                    "邮件发送失败（%s）——事件保留，下轮重试", type(exc).__name__
                )
                pending = events
            else:
                delivered = events
    tiers, last = updated_state(
        prev_tiers,
        rows,
        delivered,
        now=now,
        last_alert_at=prev_last,
        pending=pending,
    )
    _write_state(state_path, tiers, last)
    return events, True


def _tier_pairs(rows: Sequence[MonitorRow]) -> tuple[tuple[str, str], ...]:
    """监控行 → ``(品种, tier)``（观察区只吃这两个字段）。"""
    return tuple((row.instrument, row.tier) for row in rows)


def _instrument_tiers(rows: Sequence[InstrumentRow]) -> tuple[tuple[str, str], ...]:
    """digest 行 → ``(品种, tier)``（9-17 ``tier_of`` 是 tier 的唯一事实来源）。"""
    return tuple((row.instrument, tier_of(row)) for row in rows)


def _read_observe_state(path: Path) -> tuple[str | None, dict[str, str]]:
    """读 ``observe_state.json``：缺文件/坏文件 → 空态（不崩、不猜历史）。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None, {}
    return parse_observe_state(text)


def _write_observe_state(
    path: Path, last_sent_at: str, cards: Mapping[str, str]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        dump_observe_state(last_sent_at, cards) + "\n", encoding="utf-8", newline="\n"
    )
    tmp.replace(path)


def run_observe_round(  # noqa: PLR0913  # reason: 一轮观察提醒的业务输入 + 4 个可注入依赖（send/clock/source/limit），便于单测逐项替身
    *,
    state_dir: Path,
    cooldown_minutes: int,
    config: SmtpConfig | None,
    send: Sender = send_mail,
    clock: Callable[[], datetime] = utc_now,
    source: ObserveSource = DEFAULT_SOURCE,
    limit: int = OBSERVE_TOP_N,
    recent: int = OBSERVE_RECENT_BARS,
) -> tuple[ObserveCard, ...]:
    """观察提醒一轮（卡 9-55，**只观察**）：取数门 → 取数 → 逐卡冷却 → 发一封 → 写状态。

    返回本轮已送达的卡；取数门冷却中 / 无候选 / 发信失败 → ``()``（发信失败**不写状态**，下轮重试）。
    """
    report_path = state_dir / REPORT_FILE
    state_path = state_dir / OBSERVE_STATE_FILE
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        rows = parse_rows(payload)
    except (OSError, ValueError, SnapshotValidationError) as exc:
        LOGGER.warning("观察区读不到日报输出：%s", type(exc).__name__)
        return ()
    last_sent, stamps = _read_observe_state(state_path)
    now = clock()
    if cooldown_minutes > 0 and in_cooldown(
        last_sent, now, timedelta(minutes=cooldown_minutes)
    ):
        return ()
    cards = collect_cards(_tier_pairs(rows), source=source, recent=recent, limit=limit)
    due = due_cards(cards, last_seen=stamps, now=now, cooldown_minutes=cooldown_minutes)
    if not due:
        _write_observe_state(state_path, now.isoformat(), stamps)
        return ()
    subject, body = compose_email(due, generated_at=now.strftime(STAMP_FORMAT))
    if config is None:
        sys.stdout.write(f"[no-mail] {subject}\n")
    else:
        try:
            send(config, subject, body)
        except (OSError, smtplib.SMTPException) as exc:
            LOGGER.warning(
                "观察提醒发送失败（%s）——本轮不写状态，下轮重试", type(exc).__name__
            )
            return ()
    _write_observe_state(
        state_path, now.isoformat(), stamp_cards(due, last_seen=stamps, now=now)
    )
    return due


def run_ai_report(out_path: Path) -> tuple[int, str]:
    """子进程跑 9-31/9-34 的 ``ai_report.py --out <path>``，返回 (退出码, stderr 摘要)。"""
    command = [sys.executable, str(AI_SCRIPT), "--out", str(out_path)]
    completed = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=AI_TIMEOUT_S,
        check=False,
    )
    return completed.returncode, (completed.stderr or "")[-200:]


def _load_ai(path: Path) -> tuple[Mapping[str, object] | None, str | None]:
    """读当天 AI 产物 → ``(映射, 状态文案)``；坏文件/非对象只给状态，不抛。"""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, f"（AI 产物读不了：{type(exc).__name__}）"
    result = parse_ai_result(payload)
    if result is None:
        return None, "（AI 产物不是 JSON 对象）"
    return result, None


def _ai_section(  # noqa: PLR0913  # reason: AI 段的 6 个决策输入（目录/开关/强制/注入 runner/env），逐项传参便于单测
    now: datetime,
    *,
    ai_dir: Path,
    ai_enabled: bool,
    ai_force: bool,
    ai_run: AiRunner,
    env: Mapping[str, str],
) -> tuple[Mapping[str, object] | None, str | None]:
    """AI 叙事段的数据源（卡 9-33 D4/D6）：当天产物在就复用；不在且配了 key 才调一次。"""
    if not ai_enabled:
        return None, "（AI 叙事已关闭：--no-ai）"
    path = ai_dir / f"{local_day(now)}.json"
    if path.is_file() and not ai_force:
        return _load_ai(path)
    if not (env.get(AI_KEY_ENV) or "").strip():
        return None, f"（未配置 {AI_KEY_ENV}，跳过 AI 叙事）"
    code, tail = ai_run(path)
    if code != 0:
        LOGGER.warning("ai_report 退出码 %s：%s", code, tail)
        return None, f"（AI 生成失败：exit={code}）"
    return _load_ai(path)


def run_digest_round(  # noqa: PLR0913  # reason: 一轮 digest 的业务输入 + 注入依赖（run/send/clock/ai_run/env/source），便于单测逐项替身
    *,
    state_dir: Path,
    instruments: Sequence[str] | None,
    config: SmtpConfig | None,
    run: ReportRunner = run_report,
    send: Sender = send_mail,
    clock: Callable[[], datetime] = utc_now,
    ai_dir: Path = DEFAULT_AI_DIR,
    ai_enabled: bool = True,
    ai_force: bool = False,
    ai_run: AiRunner = run_ai_report,
    env: Mapping[str, str] | None = None,
    source: ObserveSource = DEFAULT_SOURCE,
    observe_enabled: bool = True,
) -> tuple[bool, str | None]:
    """十层分析邮件一轮：日报子进程 → 解析 → AI 段（缓存复用）→（卡 9-55）观察段 → 渲染 → 发信；
    返回 ``(成功?, slot)``。

    只有发送成功才返回 slot（调用方据此写 ``digest_state.json``）；取数/解析/发信失败 → ``(False, None)``。
    AI 段失败**不阻断**发信（卡 9-33 D5）；观察段无候选 → 不传 ``observe``（正文与 9-33 逐字相同，D4）。
    """
    report_path = state_dir / REPORT_FILE
    # 卡 9-38：``now`` 取「本轮开始时刻」——报告子进程可能跑 4–5 分钟，跑完再取会把 slot 算成 None
    now = clock()
    code, tail = run(instruments, report_path)
    if code != 0:
        LOGGER.warning("watchlist_report 退出码 %s：%s", code, tail)
        return False, None
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        rows = parse_report(payload)
    except (OSError, ValueError, SnapshotValidationError) as exc:
        LOGGER.warning("日报输出不可用：%s", type(exc).__name__)
        return False, None
    ai, ai_status = _ai_section(
        now,
        ai_dir=ai_dir,
        ai_enabled=ai_enabled,
        ai_force=ai_force,
        ai_run=ai_run,
        env=env if env is not None else os.environ,
    )
    observe = (
        digest_lines(_instrument_tiers(rows), source=source)
        if observe_enabled
        else None
    )
    subject, body = render_digest(
        rows, now=now, ai=ai, ai_status=ai_status, observe=observe
    )
    if config is None:
        sys.stdout.write(f"[no-mail] {subject}\n")
        return True, None
    try:
        send(config, subject, body)
    except (OSError, smtplib.SMTPException) as exc:
        LOGGER.warning(
            "邮件发送失败（%s）——本轮不记 slot，稍后重试", type(exc).__name__
        )
        return False, None
    slot = slot_of(now)
    return True, (slot.isoformat() if slot is not None else None)


def _read_last_slot(path: Path) -> str | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    return parse_digest_state(text)


def _write_last_slot(path: Path, last_slot: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(dump_digest_state(last_slot) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)


def _seconds_until_next_slot(now: datetime) -> float:
    return max(0.0, (next_slot(now) - now).total_seconds())


def _digest_main(  # noqa: PLR0913  # reason: 公开入口的参数 + 7 个可注入依赖（run/send/clock/sleep/ai_run/env/source），便于单测逐项替身
    args: argparse.Namespace,
    *,
    config: SmtpConfig | None,
    instruments: Sequence[str] | None,
    run: ReportRunner,
    send: Sender,
    clock: Callable[[], datetime],
    sleep: Callable[[float], None],
    ai_run: AiRunner = run_ai_report,
    env: Mapping[str, str] | None = None,
    source: ObserveSource = DEFAULT_SOURCE,
) -> int:
    """定时模式（``--digest``）：工作日 08:50 起每小时一封十层分析；返回退出码。"""
    state_path = args.state_dir / DIGEST_STATE_FILE
    last_slot = _read_last_slot(state_path)
    rounds = 0
    any_ok = False
    try:
        while True:
            now = clock()
            if args.once or should_fire(now, last_slot):
                ok, fired = run_digest_round(
                    state_dir=args.state_dir,
                    instruments=instruments,
                    config=config,
                    run=run,
                    send=send,
                    clock=clock,
                    ai_dir=args.ai_dir,
                    ai_enabled=not args.no_ai,
                    ai_force=args.ai_force,
                    ai_run=ai_run,
                    env=env,
                    source=source,
                    observe_enabled=not args.no_observe,
                )
                rounds += 1
                any_ok = any_ok or ok
                if ok and fired is not None:
                    last_slot = fired
                    _write_last_slot(state_path, last_slot)
                if args.once or (args.max_rounds and rounds >= args.max_rounds):
                    break
                delay = _seconds_until_next_slot(clock()) if ok else args.interval
            else:
                if args.max_rounds and rounds >= args.max_rounds:
                    break
                delay = _seconds_until_next_slot(now)
            sleep(delay)
    except KeyboardInterrupt:
        LOGGER.info("收到中断，退出监控")
    return EXIT_OK if any_ok or rounds == 0 else EXIT_ALL_FAILED


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="实时监控守护 + 邮件 SMTP 提醒（卡 9-22 / 9-26）"
    )
    parser.add_argument(
        "--interval", type=float, default=DEFAULT_INTERVAL_S, help="轮询间隔秒"
    )
    parser.add_argument(
        "--cooldown-minutes", type=int, default=DEFAULT_COOLDOWN_MIN, dest="cooldown"
    )
    parser.add_argument(
        "--state-dir", type=Path, default=DEFAULT_STATE_DIR, dest="state_dir"
    )
    parser.add_argument("--instruments", help="逗号分隔的品种子集（缺省=注册表全部）")
    parser.add_argument("--once", action="store_true", help="只跑一轮")
    parser.add_argument("--max-rounds", type=int, default=0, dest="max_rounds")
    parser.add_argument("--no-mail", action="store_true", dest="no_mail")
    parser.add_argument(
        "--digest",
        action="store_true",
        help="定时十层分析邮件（工作日 08:50 起每小时、0 点后停）",
    )
    parser.add_argument(
        "--ai-dir",
        type=Path,
        default=DEFAULT_AI_DIR,
        dest="ai_dir",
        help="AI 叙事产物目录（默认 data/ai；按北京日期缓存）",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        dest="no_ai",
        help="关闭邮件里的 AI 叙事段（不调用、不读产物）",
    )
    parser.add_argument(
        "--ai-force",
        action="store_true",
        dest="ai_force",
        help="强制重跑当天 AI 叙事（忽略已有产物）",
    )
    parser.add_argument(
        "--no-observe",
        action="store_true",
        dest="no_observe",
        help="关闭观察区（扫荡候选卡：不取数、不发信、不写状态）",
    )
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    if args.interval <= 0.0:
        return "--interval 必须 > 0"
    if args.cooldown < 0:
        return "--cooldown-minutes 不能为负"
    if args.max_rounds < 0:
        return "--max-rounds 不能为负"
    return None


def _observe_after_cycle(
    args: argparse.Namespace,
    *,
    config: SmtpConfig | None,
    send: Sender,
    clock: Callable[[], datetime],
    source: ObserveSource,
) -> None:
    """一轮 tier 提醒之后跑观察提醒（卡 9-55）：``--no-observe`` 关掉整块，失败只写日志（D1）。"""
    if args.no_observe:
        return
    run_observe_round(
        state_dir=args.state_dir,
        cooldown_minutes=args.cooldown,
        config=config,
        send=send,
        clock=clock,
        source=source,
    )


def main(  # noqa: PLR0913  # reason: 公开入口 + 6 个可注入依赖（run/send/clock/sleep/ai_run/env/source），便于单测逐项替身
    argv: Sequence[str] | None = None,
    *,
    run: ReportRunner = run_report,
    send: Sender = send_mail,
    clock: Callable[[], datetime] = utc_now,
    sleep: Callable[[float], None] = time.sleep,
    env: Mapping[str, str] = os.environ,
    ai_run: AiRunner = run_ai_report,
    source: ObserveSource = DEFAULT_SOURCE,
) -> int:
    """常驻监控循环；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    instruments: tuple[str, ...] | None = None
    if args.instruments is not None:
        instruments = tuple(
            part.strip() for part in args.instruments.split(",") if part.strip()
        )
        if not instruments:
            sys.stderr.write("--instruments 不能为空\n")
            return EXIT_INPUT_ERROR
    config: SmtpConfig | None = None
    if not args.no_mail:
        try:
            config = smtp_config(env)
        except ConfigError as exc:
            sys.stderr.write(f"{exc}\n")
            return EXIT_INPUT_ERROR
    if args.digest:
        return _digest_main(
            args,
            config=config,
            instruments=instruments,
            run=run,
            send=send,
            clock=clock,
            sleep=sleep,
            ai_run=ai_run,
            env=env,
            source=source,
        )
    rounds = 0
    any_ok = False
    try:
        while True:
            _, ok = run_cycle(
                state_dir=args.state_dir,
                instruments=instruments,
                cooldown_minutes=args.cooldown,
                config=config,
                run=run,
                send=send,
                clock=clock,
            )
            _observe_after_cycle(
                args, config=config, send=send, clock=clock, source=source
            )
            rounds += 1
            any_ok = any_ok or ok
            if args.once or (args.max_rounds and rounds >= args.max_rounds):
                break
            sleep(args.interval)
    except KeyboardInterrupt:
        LOGGER.info("收到中断，退出监控")
    return EXIT_OK if any_ok else EXIT_ALL_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
