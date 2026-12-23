"""十层逐层留痕的中文解读（卡 9-27，纯函数、零 I/O）。

输入是引擎 ``TradePlan.reasoning``（``layer_*`` 标签）与早退原因码（``no_trade_reason``）；
输出是「层名：结论（中文）」的有序行。**只翻译、不判定**：未收录的键 / 值原样返回，不猜。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS, Thresholds

WHERE = "layer_notes"
DASH = "-"
PERCENT = 100.0
UNASSESSED = "未评估"
L9_PREFIX = "L9_"

LAYERS: tuple[tuple[str, str], ...] = (
    ("layer_0_trend", "L0 趋势"),
    ("layer_0_5_state", "L0.5 市况"),
    ("layer_2_event", "L2 事件定价"),
    ("layer_3_fuel", "L3 燃料不对称"),
    ("layer_3_5_anchor", "L3.5 基本面锚定"),
    ("layer_3_6_fragility", "L3.6 脆弱性"),
    ("layer_4_capital", "L4 资金面"),
    ("layer_5_odds", "L5 赔率比"),
    ("layer_5_alerts", "L5 观察预警"),
    ("layer_6_confirmation", "L6 确认信号"),
    ("layer_7_position", "L7 仓位"),
    ("layer_8_exit", "L8 出场"),
    ("layer_9_discipline", "L9 纪律"),
    ("layer_10_tail_risk", "L10 尾部风险"),
    ("layer_11_portfolio", "L11 组合"),
)
TREND_LABELS: dict[str, str] = {
    "UP": "上升趋势",
    "DOWN": "下降趋势",
    "RANGE": "区间震荡",
}
EVENT_LABELS: dict[str, str] = {
    "NO_EVENT": "无事件",
    "priced": "已定价",
    "partially_priced": "部分定价",
    "unpriced": "未定价（回避）",
}
FUEL_LABELS: dict[str, str] = {
    "up_side_heavy": "上方燃料更厚（偏多）",
    "down_side_heavy": "下方燃料更厚（偏空）",
    "symmetric": "上下对称（无方向）",
    "unknown": "未知",
}
ANCHOR_LABELS: dict[str, str] = {
    "ALIGNED": "与基本面锚定一致",
    "CONFLICT": "与基本面锚定冲突",
    "UNKNOWN": "无锚定数据",
}
CAPITAL_LABELS: dict[str, str] = {
    "accumulation": "吸筹（净流入）",
    "repayment": "派发（净流出）",
    "conflict": "信号冲突",
    "NO_FLOW": "无资金数据",
}
DISCIPLINE_LABELS: dict[str, str] = {"OK": "通过", "SKIPPED": "未启用"}
EARLY_EXIT_LAYER: dict[str, str] = {
    "L0_TREND_BLOCKS": "layer_0_trend",
    "L0_DIRECTION_NOT_ALLOWED": "layer_0_trend",
    "L2_UNPRICED_EVENT": "layer_2_event",
    "L3_NO_DIRECTIONAL_BIAS": "layer_3_fuel",
    "L5_ODDS_UNAVAILABLE": "layer_5_odds",
    "L5_ODDS_BELOW_THRESHOLD": "layer_5_odds",
    "L6_NOT_CONFIRMED": "layer_6_confirmation",
    "L8_REWARD_RISK_BELOW_MIN": "layer_8_exit",
    # 卡 9-40：证据不足弃权（不落在 15 层的某一行，归到证据折扣这一层）
    "EVIDENCE_INCOMPLETE": "layer_evidence",
}
EARLY_EXIT_NOTES: dict[str, str] = {
    "DATA_QUALITY_BELOW_GATE": "数据质量不达标（过旧 / 缺口过大）",
    "EVIDENCE_INCOMPLETE": "证据不足（关键层缺失 / L3 代理）→ 弃权，等人工确认",
    "L0_TREND_BLOCKS": "大趋势层不允许开单（多空都不允许）",
    "L0_DIRECTION_NOT_ALLOWED": "方向与趋势层允许的方向冲突",
    "L2_UNPRICED_EVENT": "存在未定价事件 → 回避",
    "L3_NO_DIRECTIONAL_BIAS": "燃料不对称没有方向（对称 / 未知）",
    "L5_ODDS_UNAVAILABLE": "赔率不可用（缺燃料比）",
    "L5_ODDS_BELOW_THRESHOLD": "赔率低于门槛",
    "L6_NOT_CONFIRMED": "确认信号不足（等人工确认）",
    "L8_REWARD_RISK_BELOW_MIN": "盈亏比低于门槛",
}


@dataclass(frozen=True, slots=True)
class LayerNote:
    """一层一句话：「层名：结论（中文）」。``status`` ∈ ok / blocked / unassessed。"""

    key: str
    title: str
    line: str
    status: str


def early_exit_layer(reason: str | None) -> str | None:
    """早退原因码 → 卡在哪一层（``L9_*`` 前缀一律归纪律层）；未知 / 无 → ``None``。"""
    if reason is None:
        return None
    if reason.startswith(L9_PREFIX):
        return "layer_9_discipline"
    return EARLY_EXIT_LAYER.get(reason)


def early_exit_note(reason: str | None) -> str:
    """早退原因码的中文释义；``None`` → ``-``，未收录 → 原样返回。"""
    if reason is None:
        return DASH
    if reason.startswith(L9_PREFIX):
        return f"纪律层拒绝（{reason.removeprefix(L9_PREFIX)}）"
    return EARLY_EXIT_NOTES.get(reason, reason)


def translate(key: str, value: str, thresholds: Thresholds = DEFAULT_THRESHOLDS) -> str:
    """一层标签 → 中文；未收录的键 / 值原样返回（不猜）。"""
    special = SPECIAL_FORMATTERS.get(key)
    if special is not None:
        return special(value, thresholds)
    table = LABEL_TABLES.get(key)
    if table is None:
        return value
    return table.get(value, value)


def describe_layers(
    reasoning: Mapping[str, str] | Sequence[tuple[str, str]],
    *,
    early_exit: str | None = None,
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
) -> tuple[LayerNote, ...]:
    """把 reasoning + 早退原因码折成 15 层的「层名：结论」有序行（缺的层标未评估）。"""
    values = dict(reasoning)
    blocked = early_exit_layer(early_exit)
    notes: list[LayerNote] = []
    for key, title in LAYERS:
        if key in values:
            line = f"{title}：{translate(key, values[key], thresholds)}"
            notes.append(LayerNote(key, title, line, "ok"))
        elif key == blocked:
            line = f"{title}：未通过（{early_exit}：{early_exit_note(early_exit)}）"
            notes.append(LayerNote(key, title, line, "blocked"))
        else:
            line = f"{title}：—（{UNASSESSED}）"
            notes.append(LayerNote(key, title, line, "unassessed"))
    return tuple(notes)


def _trend(value: str, _thresholds: Thresholds) -> str:
    if value.endswith("|DEGRADED"):
        core = value.removesuffix("|DEGRADED")
        return f"{TREND_LABELS.get(core, core)}（降级：这次没看宏观）"
    return TREND_LABELS.get(value, value)


def _state(value: str, _thresholds: Thresholds) -> str:
    return value.replace("|", " / ")


def _alerts(value: str, _thresholds: Thresholds) -> str:
    return f"观察预警 {value} 条"


def _as_float(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def _odds(value: str, thresholds: Thresholds) -> str:
    number = _as_float(value)
    if number is None:
        return value
    if number >= thresholds.odds_threshold:
        return f"{value} ≥ 门槛 {thresholds.odds_threshold:g}（通过）"
    return f"{value} < 门槛 {thresholds.odds_threshold:g}（不通过）"


def _confirmation(value: str, _thresholds: Thresholds) -> str:
    signals = [part for part in value.split(",") if part]
    if not signals:
        return "无确认信号"
    return f"信号 {', '.join(signals)}"


def _position(value: str, _thresholds: Thresholds) -> str:
    if not value.startswith("size="):
        return value
    number = _as_float(value.removeprefix("size="))
    if number is None:
        return value
    return f"仓位 {number * PERCENT:.2f}%（{value}）"


def _exit(value: str, _thresholds: Thresholds) -> str:
    stop, _, source = value.partition("|")
    if not stop.startswith("stop="):
        return value
    return f"止损 {stop.removeprefix('stop=')}（来源 {source or DASH}）"


def _tail_risk(value: str, _thresholds: Thresholds) -> str:
    if value == "SKIPPED":
        return "未启用（无事件日历）"
    if value.startswith("multiplier="):
        return f"仓位乘数 {value.removeprefix('multiplier=')}"
    return value


def _portfolio(value: str, _thresholds: Thresholds) -> str:
    if value == "SKIPPED":
        return "未注入组合上下文"
    if value.startswith("scale="):
        scale, _, reason = value.removeprefix("scale=").partition("|")
        return f"组合缩放 {scale}（{reason or DASH}）"
    return value


SPECIAL_FORMATTERS: dict[str, Callable[[str, Thresholds], str]] = {
    "layer_0_trend": _trend,
    "layer_0_5_state": _state,
    "layer_5_odds": _odds,
    "layer_5_alerts": _alerts,
    "layer_6_confirmation": _confirmation,
    "layer_7_position": _position,
    "layer_8_exit": _exit,
    "layer_10_tail_risk": _tail_risk,
    "layer_11_portfolio": _portfolio,
}
LABEL_TABLES: dict[str, dict[str, str]] = {
    "layer_2_event": EVENT_LABELS,
    "layer_3_fuel": FUEL_LABELS,
    "layer_3_5_anchor": ANCHOR_LABELS,
    "layer_4_capital": CAPITAL_LABELS,
    "layer_9_discipline": DISCIPLINE_LABELS,
}


__all__ = [
    "EARLY_EXIT_LAYER",
    "EARLY_EXIT_NOTES",
    "LABEL_TABLES",
    "LAYERS",
    "SPECIAL_FORMATTERS",
    "UNASSESSED",
    "LayerNote",
    "describe_layers",
    "early_exit_layer",
    "early_exit_note",
    "translate",
]
