"""十层分析定时邮件（卡 9-26）：日报解析 / 摘要渲染 / 发送时段调度（纯函数层）。

口径（卡 9-26 D1..D7）：

- 输入是 9-17 ``scripts/watchlist_report.py --out-json`` 的 JSON（``instruments[]``），
  逐行折成 9-17 的 ``InstrumentRow``（**不重算任何指标**）；坏形状一律 ``SnapshotValidationError``；
  **tier 不信 JSON 里的字段**，一律用 9-17 ``tier_of`` 重算（唯一事实来源）；
- 时段（UTC+8；中国无夏令时，不用 ``zoneinfo`` —— Windows 缺 tzdata 会炸）：**周一至周五**，
  **08:50 起每小时**（08:50 / 09:50 / … / 23:50，共 16 个 slot）；00:00–08:49 与周末不发；
- 渲染：标题带北京时间 + 五档计数；正文 = 概览 + 重点档逐条 + 其余一行 + ``WATCHLIST_NOTES`` 免责；纯文本单封；
- 去重：``should_fire(now, last_slot)`` —— 落在 slot 且该 slot 还没发过；
- 零 I/O、不取当前时间、不连 SMTP（发送在 ``scripts/monitor.py --digest``）。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.expectancy import MODEL_DISCLAIMER, SetupModel
from structure_sentinel.services.layer_notes import describe_layers, early_exit_note
from structure_sentinel.services.watchlist_report import (
    FOCUS_TIERS,
    TIER_ERROR,
    TIER_NEED_CONFIRM,
    TIER_NO_TRADE,
    TIER_TRADE,
    TIER_WAIT,
    WATCHLIST_NOTES,
    InstrumentRow,
    tier_of,
)

WHERE = "email_digest"
DASH = "-"
EMPTY = "（无）"
PERCENT = 100.0
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
LOCAL_FORMAT = "%Y-%m-%d %H:%M"
UTC = timezone.utc
CST_OFFSET = timedelta(hours=8)
CST = timezone(CST_OFFSET)
ONE_HOUR = timedelta(hours=1)
SLOT_MINUTE = 50
FIRST_SLOT_HOUR = 8
LAST_SLOT_HOUR = 23
ACTIVE_WEEKDAYS: frozenset[int] = frozenset({0, 1, 2, 3, 4})
STATE_VERSION = 1
PERCENT = 100.0
PRICE_DIGITS = 6
RR_DIGITS = 2
PCT_DIGITS = 2
CONF_DIGITS = 2
TIERS: tuple[str, ...] = (
    TIER_TRADE,
    TIER_NEED_CONFIRM,
    TIER_WAIT,
    TIER_NO_TRADE,
    TIER_ERROR,
)
TEXT_KEYS: tuple[str, ...] = (
    "asset_class",
    "symbol",
    "decision",
    "direction",
    "gate_status",
    "gate_reason",
)
NUMBER_KEYS: tuple[str, ...] = (
    "entry",
    "stop_loss",
    "take_profit",
    "reward_risk",
    "risk_pct",
    "reward_pct",
    "position_size_pct",
    "leverage",
    "confidence",
)
LIST_KEYS: tuple[str, ...] = ("data_gaps", "swing_hits", "notes")


def parse_report(payload: object) -> tuple[InstrumentRow, ...]:
    """9-17 ``--out-json`` 的 JSON 对象 → ``InstrumentRow`` 元组（坏形状报错）。"""
    if not isinstance(payload, Mapping):
        raise SnapshotValidationError(f"{WHERE}.payload", "十层日报必须是 JSON 对象")
    items = payload.get("instruments")
    if not isinstance(items, list):
        raise SnapshotValidationError(f"{WHERE}.instruments", "instruments 必须是数组")
    return tuple(_row(item, index) for index, item in enumerate(items))


def _row(item: object, index: int) -> InstrumentRow:
    where = f"{WHERE}.instruments[{index}]"
    if not isinstance(item, Mapping):
        raise SnapshotValidationError(where, "每一行必须是 JSON 对象")
    instrument = item.get("instrument")
    if not isinstance(instrument, str) or not instrument.strip():
        raise SnapshotValidationError(
            f"{where}.instrument", "instrument 必须是非空字符串"
        )
    texts = {key: _text(item.get(key), f"{where}.{key}") for key in TEXT_KEYS}
    numbers = {key: _number(item.get(key), f"{where}.{key}") for key in NUMBER_KEYS}
    lists = {key: _texts(item.get(key), f"{where}.{key}") for key in LIST_KEYS}
    return InstrumentRow(
        instrument=instrument,
        asset_class=texts["asset_class"],
        symbol=texts["symbol"],
        decision=texts["decision"],
        direction=texts["direction"],
        no_trade_reason=_optional_text(
            item.get("no_trade_reason"), f"{where}.no_trade_reason"
        ),
        entry=numbers["entry"],
        stop_loss=numbers["stop_loss"],
        take_profit=numbers["take_profit"],
        reward_risk=numbers["reward_risk"],
        risk_pct=numbers["risk_pct"],
        reward_pct=numbers["reward_pct"],
        position_size_pct=numbers["position_size_pct"],
        leverage=numbers["leverage"],
        confidence=numbers["confidence"],
        gate_status=texts["gate_status"],
        gate_reason=texts["gate_reason"],
        data_gaps=lists["data_gaps"],
        swing_hits=lists["swing_hits"],
        notes=lists["notes"],
        error=_optional_text(item.get("error"), f"{where}.error"),
        reasoning=_reasoning(item.get("reasoning"), f"{where}.reasoning"),
        model=_model(item.get("model"), f"{where}.model"),
    )


def _text(value: object, where: str) -> str:
    if value is None:
        return DASH
    if not isinstance(value, str):
        raise SnapshotValidationError(where, "必须是字符串或 null")
    return value or DASH


def _optional_text(value: object, where: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise SnapshotValidationError(where, "必须是字符串或 null")
    return value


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


def _reasoning(value: object, where: str) -> tuple[tuple[str, str], ...]:
    """逐层留痕：``{layer_*: 标签}`` → 有序对；缺 → ``()``，坏形状报错。"""
    if value is None:
        return ()
    if not isinstance(value, Mapping):
        raise SnapshotValidationError(where, "必须是 JSON 对象或 null")
    pairs: list[tuple[str, str]] = []
    for key, item in value.items():
        if not isinstance(key, str) or not isinstance(item, str):
            raise SnapshotValidationError(where, "键和值都必须是字符串")
        pairs.append((key, item))
    return tuple(pairs)


def _model(value: object, where: str) -> SetupModel | None:
    """参考模型：``{字段: 数字|null}`` → ``SetupModel``；缺 → ``None``，坏形状报错。"""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise SnapshotValidationError(where, "必须是 JSON 对象或 null")
    return SetupModel(
        reward_risk=_number(value.get("reward_risk"), f"{where}.reward_risk"),
        breakeven_win_rate=_number(
            value.get("breakeven_win_rate"), f"{where}.breakeven_win_rate"
        ),
        win_rate=_number(value.get("win_rate"), f"{where}.win_rate"),
        risk_probability=_number(
            value.get("risk_probability"), f"{where}.risk_probability"
        ),
        expectancy_r=_number(value.get("expectancy_r"), f"{where}.expectancy_r"),
        expectancy_pct=_number(value.get("expectancy_pct"), f"{where}.expectancy_pct"),
        kelly_fraction=_number(value.get("kelly_fraction"), f"{where}.kelly_fraction"),
    )


def _beijing(now: datetime) -> datetime:
    """任意带时区时间 → 北京时间（固定 +8 偏移；**不依赖机器本地时区**）。"""
    return (now.astimezone(UTC) + CST_OFFSET).replace(tzinfo=CST)


def tier_counts(rows: Sequence[InstrumentRow]) -> tuple[tuple[str, int], ...]:
    """五档有序计数（``TIERS`` 顺序；缺失档记 0）。"""
    counts = {tier: 0 for tier in TIERS}
    for row in rows:
        counts[tier_of(row)] += 1
    return tuple((tier, counts[tier]) for tier in TIERS)


def render_digest(rows: Sequence[InstrumentRow], *, now: datetime) -> tuple[str, str]:
    """十层分析邮件 ``(subject, body)``；``now`` 必须带时区（UTC 与北京时间都写进邮件）。"""
    local = _beijing(now)
    summary = " / ".join(f"{tier} {count}" for tier, count in tier_counts(rows))
    subject = f"[Structure_Sentinel] 十层分析 {local.strftime(LOCAL_FORMAT)}（北京）· {summary}"
    lines = [
        "Structure_Sentinel 十层分析",
        f"生成时间（UTC）：{now.astimezone(UTC).strftime(STAMP_FORMAT)}",
        f"生成时间（北京）：{local.strftime(LOCAL_FORMAT)}",
        "",
        f"概览：{summary}",
        "",
        "重点（TRADE / NEED_CONFIRM / WAIT）：",
    ]
    lines.extend(_blocks(_focus(rows)))
    lines.extend(["", "其余（NO_TRADE / ERROR）："])
    lines.extend(_rest_lines(_rest(rows)))
    lines.extend(["", "口径与免责："])
    lines.extend(f"- {note}" for note in (*WATCHLIST_NOTES, MODEL_DISCLAIMER))
    return subject, "\n".join(lines)


def _focus(rows: Sequence[InstrumentRow]) -> list[InstrumentRow]:
    return [row for row in rows if tier_of(row) in FOCUS_TIERS]


def _rest(rows: Sequence[InstrumentRow]) -> list[InstrumentRow]:
    return [row for row in rows if tier_of(row) not in FOCUS_TIERS]


def _blocks(rows: Sequence[InstrumentRow]) -> list[str]:
    if not rows:
        return [f"- {EMPTY}"]
    lines: list[str] = []
    for row in rows:
        lines.extend(_card(row))
    return lines[:-1]


def _card(row: InstrumentRow) -> list[str]:
    """重点档逐条：理由 / 价位 / R:R / 仓位 / 参考模型 / 闸门 / 逐层 / 波段 / 备注。"""
    return [
        f"### {row.instrument}（{row.asset_class} · {row.symbol}）· {tier_of(row)} · "
        f"{row.decision} / {row.direction}",
        f"- 理由：{early_exit_note(row.no_trade_reason)}",
        f"- 入场 {_price(row.entry)} / 止损 {_price(row.stop_loss)} / 目标 {_price(row.take_profit)}",
        f"- R:R {_num(row.reward_risk, RR_DIGITS)}"
        f"（风险 {_pct(row.risk_pct)} · 目标 {_pct(row.reward_pct)}）",
        f"- 仓位 {_fraction_pct(row.position_size_pct)} / 杠杆 {_leverage(row.leverage)}"
        f" / 置信度 {_num(row.confidence, CONF_DIGITS)}",
        f"- 参考模型：{_model_text(row.model)}",
        f"- 闸门 {row.gate_status}：{row.gate_reason}",
        f"- 缺失层：{_join(row.data_gaps)}",
        f"- 波段命中：{_join(row.swing_hits)}",
        "- 逐层：",
        *(
            f"  - {note.line}"
            for note in describe_layers(
                dict(row.reasoning), early_exit=row.no_trade_reason
            )
        ),
        f"- 备注：{_join(row.notes)}",
        "",
    ]


def _model_text(model: SetupModel | None) -> str:
    """参考模型一行（缺哪项就少哪项；盈亏比算不出 → 明说算不出）。"""
    if model is None or model.reward_risk is None:
        return f"{DASH}（缺价位，算不出）"
    parts: list[str] = [f"盈亏比 {model.reward_risk:.2f}"]
    if model.breakeven_win_rate is not None:
        parts.append(f"保本胜率 {model.breakeven_win_rate * PERCENT:.1f}%")
    if model.win_rate is not None:
        parts.append(f"几何参考胜率 {model.win_rate * PERCENT:.1f}%")
    if model.risk_probability is not None:
        parts.append(f"止损概率 {model.risk_probability * PERCENT:.1f}%")
    if model.expectancy_r is not None:
        parts.append(f"期望 {model.expectancy_r:+.2f}R")
    if model.expectancy_pct is not None:
        parts.append(f"期望幅度 {model.expectancy_pct:+.2f}%")
    if model.kelly_fraction is not None:
        half = model.kelly_fraction * PERCENT / 2.0
        parts.append(
            f"满 Kelly {model.kelly_fraction * PERCENT:.1f}%（半 Kelly {half:.1f}%）"
        )
    return " ｜ ".join(parts)


def _rest_lines(rows: Sequence[InstrumentRow]) -> list[str]:
    if not rows:
        return [f"- {EMPTY}"]
    return [_rest_line(row) for row in rows]


def _rest_line(row: InstrumentRow) -> str:
    return (
        f"- {row.instrument}（{row.asset_class} · {row.symbol}）· {tier_of(row)} · "
        f"{row.decision} / {row.direction} · 原因 {early_exit_note(row.no_trade_reason)} · "
        f"闸门 {row.gate_status} · 缺失层 {_join(row.data_gaps)} · 错误 {_or_dash(row.error)}"
    )


def _or_dash(value: str | None) -> str:
    if value is None or not value.strip():
        return DASH
    return value


def _price(value: float | None) -> str:
    return DASH if value is None else f"{value:.{PRICE_DIGITS}g}"


def _num(value: float | None, digits: int) -> str:
    return DASH if value is None else f"{value:.{digits}f}"


def _pct(value: float | None) -> str:
    return DASH if value is None else f"{value:.{PCT_DIGITS}f}%"


def _fraction_pct(value: float | None) -> str:
    return DASH if value is None else f"{value * PERCENT:.{PCT_DIGITS}f}%"


def _leverage(value: float | None) -> str:
    return DASH if value is None else f"{value:g}x"


def _join(values: Sequence[str]) -> str:
    return ", ".join(values) if values else DASH


def slot_of(now: datetime) -> datetime | None:
    """``now`` 所在的发送时段起点（UTC+8，秒归零）；不在时段（或周末 / 0 点后）→ ``None``。"""
    start = _beijing(now).replace(second=0, microsecond=0)
    return start if _is_slot_start(start) else None


def next_slot(now: datetime) -> datetime:
    """严格晚于 ``now`` 的下一个发送时段起点（UTC+8；周五 23:50 之后 = 下周一 08:50）。"""
    local = _beijing(now)
    probe = local.replace(minute=SLOT_MINUTE, second=0, microsecond=0)
    if probe <= local:
        probe += ONE_HOUR
    while not _is_slot_start(probe):
        probe += ONE_HOUR
    return probe


def _is_slot_start(candidate: datetime) -> bool:
    return (
        candidate.weekday() in ACTIVE_WEEKDAYS
        and FIRST_SLOT_HOUR <= candidate.hour <= LAST_SLOT_HOUR
        and candidate.minute == SLOT_MINUTE
    )


def should_fire(now: datetime, last_slot: str | None) -> bool:
    """落在发送时段且该时段还没发过 → ``True``。"""
    slot = slot_of(now)
    return slot is not None and slot.isoformat() != last_slot


def parse_digest_state(text: str) -> str | None:
    """解析 ``digest_state.json``：坏 JSON / 缺 ``last_slot`` → ``None``（不崩、不猜历史）。"""
    try:
        payload = json.loads(text)
    except ValueError:
        return None
    if not isinstance(payload, Mapping):
        return None
    value = payload.get("last_slot")
    if not isinstance(value, str) or not value.strip():
        return None
    return value


def dump_digest_state(last_slot: str) -> str:
    """序列化 digest 状态（键稳定 ``sort_keys=True``、缩进 2：逐字可 diff）。

    状态里只有 ISO 时间戳（纯 ASCII），所以**不设** ``ensure_ascii``
    （设成 ``False`` 会多出三个永远等价的变异体，见卡 9-26 §8.4）。
    """
    payload = {"version": STATE_VERSION, "last_slot": last_slot}
    return json.dumps(payload, indent=2, sort_keys=True)


__all__ = [
    "ACTIVE_WEEKDAYS",
    "CST",
    "FIRST_SLOT_HOUR",
    "LAST_SLOT_HOUR",
    "SLOT_MINUTE",
    "TIERS",
    "dump_digest_state",
    "next_slot",
    "parse_digest_state",
    "parse_report",
    "render_digest",
    "should_fire",
    "slot_of",
    "tier_counts",
]
