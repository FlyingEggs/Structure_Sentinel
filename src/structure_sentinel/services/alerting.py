"""实时监控提醒的纯函数层（卡 9-22）：tier 跃迁判定 + 邮件渲染 + 监控状态。

职责边界（本模块**零 I/O**、不取当前时间、不发邮件）：

- ``MonitorRow`` / ``parse_rows``：把 9-17 `watchlist_report --out-json` 的 JSON 折成行（坏形状报错，不静默跳过）；
- ``tier_alerts``：**只在 tier 跃迁到 ``TRADE`` / ``NEED_CONFIRM`` 且不在冷却期**时产生事件；
  ``WAIT`` / ``NO_TRADE`` / ``ERROR`` 永不触发（只更新状态供下次比较）；
- ``render_email``：一封邮件汇总全部事件（标题 + 正文 + 固定免责，免责复用 9-17 ``WATCHLIST_NOTES``）；
- ``parse_state`` / ``dump_state``：``monitor_state.json`` 的读写（坏 JSON / 坏形状 → 空态，不崩）。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.watchlist_report import WATCHLIST_NOTES

WHERE = "alerting"
DASH = "-"
ALERT_TIERS: tuple[str, ...] = ("TRADE", "NEED_CONFIRM")
STATE_VERSION = 1
PERCENT = 100.0
PRICE_DIGITS = 6
RR_DIGITS = 2
PCT_DIGITS = 2
TEXT_KEYS: tuple[str, ...] = ("decision", "direction", "gate_status", "gate_reason")
FLOAT_KEYS: tuple[str, ...] = (
    "entry",
    "stop_loss",
    "take_profit",
    "reward_risk",
    "risk_pct",
    "reward_pct",
)
LIST_KEYS: tuple[str, ...] = ("data_gaps", "notes")


@dataclass(frozen=True, slots=True)
class MonitorRow:
    """一只品种的监控行（来自 9-17 的 JSON；缺失字段按默认 ``-`` / ``None``）。"""

    instrument: str
    tier: str
    decision: str = DASH
    direction: str = DASH
    entry: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    reward_risk: float | None = None
    risk_pct: float | None = None
    reward_pct: float | None = None
    gate_status: str = DASH
    gate_reason: str = DASH
    data_gaps: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    error: str | None = None


@dataclass(frozen=True, slots=True)
class AlertEvent:
    """一次「跃迁到可提醒档」的事件。"""

    instrument: str
    tier: str
    prev_tier: str | None
    row: MonitorRow


def parse_rows(payload: object) -> tuple[MonitorRow, ...]:
    """把 9-17 的 JSON 对象折成 ``MonitorRow``（``instruments`` 必须是数组；坏行报错）。"""
    if not isinstance(payload, Mapping):
        raise SnapshotValidationError(f"{WHERE}.payload", "监控输入必须是 JSON 对象")
    items = payload.get("instruments")
    if not isinstance(items, list):
        raise SnapshotValidationError(f"{WHERE}.instruments", "instruments 必须是数组")
    return tuple(_row(item, index) for index, item in enumerate(items))


def _row(item: object, index: int) -> MonitorRow:
    where = f"{WHERE}.instruments[{index}]"
    if not isinstance(item, Mapping):
        raise SnapshotValidationError(where, "每一行必须是 JSON 对象")
    instrument = item.get("instrument")
    tier = item.get("tier")
    if not isinstance(instrument, str) or not instrument.strip():
        raise SnapshotValidationError(
            f"{where}.instrument", "instrument 必须是非空字符串"
        )
    if not isinstance(tier, str) or not tier.strip():
        raise SnapshotValidationError(f"{where}.tier", "tier 必须是非空字符串")
    texts = {key: _text(item.get(key), f"{where}.{key}") for key in TEXT_KEYS}
    floats = {key: _number(item.get(key), f"{where}.{key}") for key in FLOAT_KEYS}
    lists = {key: _texts(item.get(key), f"{where}.{key}") for key in LIST_KEYS}
    error = item.get("error")
    if error is not None and not isinstance(error, str):
        raise SnapshotValidationError(f"{where}.error", "error 必须是字符串或 null")
    return MonitorRow(
        instrument=instrument,
        tier=tier,
        decision=texts["decision"],
        direction=texts["direction"],
        gate_status=texts["gate_status"],
        gate_reason=texts["gate_reason"],
        entry=floats["entry"],
        stop_loss=floats["stop_loss"],
        take_profit=floats["take_profit"],
        reward_risk=floats["reward_risk"],
        risk_pct=floats["risk_pct"],
        reward_pct=floats["reward_pct"],
        data_gaps=lists["data_gaps"],
        notes=lists["notes"],
        error=error,
    )


def _text(value: object, where: str) -> str:
    if value is None:
        return DASH
    if not isinstance(value, str):
        raise SnapshotValidationError(where, "必须是字符串或 null")
    return value or DASH


def _number(value: object, where: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SnapshotValidationError(where, "必须是数字或 null")
    return float(value)


def _texts(value: object, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or any(not isinstance(part, str) for part in value):
        raise SnapshotValidationError(where, "必须是字符串数组")
    return tuple(value)


def parse_state(text: str) -> tuple[dict[str, str], dict[str, str]]:
    """解析 ``monitor_state.json``：坏 JSON / 坏形状 → 空态（不崩、不猜历史）。"""
    try:
        payload = json.loads(text)
    except ValueError:
        return {}, {}
    if not isinstance(payload, Mapping):
        return {}, {}
    return _text_map(payload.get("tiers")), _text_map(payload.get("last_alert_at"))


def _text_map(value: object) -> dict[str, str]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): item for key, item in value.items() if isinstance(item, str)}


def dump_state(tiers: Mapping[str, str], last_alert_at: Mapping[str, str]) -> str:
    """序列化监控状态（键稳定、``sort_keys=True``、``ensure_ascii=False``）。"""
    payload = {
        "version": STATE_VERSION,
        "tiers": dict(tiers),
        "last_alert_at": dict(last_alert_at),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def tier_alerts(
    prev_tiers: Mapping[str, str],
    rows: Sequence[MonitorRow],
    *,
    now: datetime,
    cooldown_minutes: int = 0,
    last_alert_at: Mapping[str, str] | None = None,
) -> tuple[AlertEvent, ...]:
    """跃迁到 ``ALERT_TIERS`` 且不在冷却期的事件（顺序与 ``rows`` 一致）。"""
    if cooldown_minutes < 0:
        raise SnapshotValidationError(
            f"{WHERE}.cooldown_minutes", "cooldown_minutes 不能为负"
        )
    stamps = {} if last_alert_at is None else last_alert_at
    cooldown = timedelta(minutes=cooldown_minutes)
    events: list[AlertEvent] = []
    for row in rows:
        if row.tier not in ALERT_TIERS:
            continue
        previous = prev_tiers.get(row.instrument)
        if previous == row.tier:
            continue
        if cooldown_minutes > 0 and in_cooldown(
            stamps.get(row.instrument), now, cooldown
        ):
            continue
        events.append(AlertEvent(row.instrument, row.tier, previous, row))
    return tuple(events)


def in_cooldown(stamp: str | None, now: datetime, cooldown: timedelta) -> bool:
    """上一次提醒时间不可解析 → 视为不在冷却期（宁可多提醒，不静默吞）。

    卡 9-55 起公开：观察卡的逐卡冷却复用同一份判定（口径零改动）。
    """
    if stamp is None:
        return False
    try:
        last = datetime.fromisoformat(stamp)
    except ValueError:
        return False
    if last.tzinfo is None:
        last = last.replace(tzinfo=now.tzinfo)
    return now - last < cooldown


def updated_state(  # noqa: PLR0913  # reason: 纯函数需要一个输入状态 + 一轮行 + 送达/未送达事件 + 时间，便于逐项单测
    prev_tiers: Mapping[str, str],
    rows: Sequence[MonitorRow],
    events: Sequence[AlertEvent],
    *,
    now: datetime,
    last_alert_at: Mapping[str, str] | None = None,
    pending: Sequence[AlertEvent] = (),
) -> tuple[dict[str, str], dict[str, str]]:
    """写回状态：``tiers`` = 本轮全部行（**未送达事件保留旧 tier**）；``last_alert_at`` 只盖已送达事件。

    保留旧 tier 是「发信失败下轮重试」的关键：若照样把新 tier 写回，下轮
    ``tier_alerts`` 会因「同 tier」判为未跃迁，事件就被静默吞掉。
    """
    pending_instruments = {event.instrument for event in pending}
    tiers = {
        row.instrument: row.tier
        for row in rows
        if row.instrument not in pending_instruments
    }
    for instrument in pending_instruments:
        if instrument in prev_tiers:
            tiers[instrument] = prev_tiers[instrument]
    last = dict({} if last_alert_at is None else last_alert_at)
    stamp = now.isoformat()
    for event in events:
        last[event.instrument] = stamp
    return tiers, last


def render_email(events: Sequence[AlertEvent], *, generated_at: str) -> tuple[str, str]:
    """一封邮件：``(subject, body)``（正文自包含：价位 / R:R / 幅度 / 闸门 / 缺口 / 备注）。"""
    instruments = ", ".join(event.instrument for event in events) or DASH
    subject = f"[Structure_Sentinel] 触发提醒 {len(events)} 条 · {instruments}"
    lines = [
        "Structure_Sentinel 实时提醒",
        f"生成时间（UTC）：{generated_at}",
        "",
    ]
    for event in events:
        lines.extend(_event_block(event))
    lines.append("免责与口径：")
    lines.extend(f"- {note}" for note in WATCHLIST_NOTES)
    return subject, "\n".join(lines)


def _event_block(event: AlertEvent) -> list[str]:
    row = event.row
    previous = event.prev_tier or "首次"
    return [
        f"### {event.instrument}：{previous} → {event.tier}",
        f"- 决策：{row.decision} / 方向：{row.direction}",
        f"- 入场 {_price(row.entry)} / 止损 {_price(row.stop_loss)} / 目标 {_price(row.take_profit)}",
        f"- R:R {_num(row.reward_risk, RR_DIGITS)}（风险 {_pct(row.risk_pct)} · 目标 {_pct(row.reward_pct)}）",
        f"- 闸门 {row.gate_status}：{row.gate_reason}",
        f"- 缺失层：{_join(row.data_gaps)}",
        f"- 备注：{_join(row.notes)}",
        "",
    ]


def _price(value: float | None) -> str:
    return DASH if value is None else f"{value:.{PRICE_DIGITS}g}"


def _num(value: float | None, digits: int) -> str:
    return DASH if value is None else f"{value:.{digits}f}"


def _pct(value: float | None) -> str:
    return DASH if value is None else f"{value:.{PCT_DIGITS}f}%"


def _join(values: Sequence[str]) -> str:
    return ", ".join(values) if values else DASH


__all__ = [
    "ALERT_TIERS",
    "TEXT_KEYS",
    "AlertEvent",
    "MonitorRow",
    "dump_state",
    "in_cooldown",
    "parse_rows",
    "parse_state",
    "render_email",
    "tier_alerts",
    "updated_state",
]
