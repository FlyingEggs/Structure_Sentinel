"""卡 9-27：`services/layer_notes.py` —— 十层标签的中文解读（纯函数）。"""

from __future__ import annotations

import pytest

from structure_sentinel.services import layer_notes as ln
from structure_sentinel.services.thresholds import Thresholds

LAYER_KEYS = [
    "layer_0_trend",
    "layer_0_5_state",
    "layer_2_event",
    "layer_3_fuel",
    "layer_3_5_anchor",
    "layer_3_6_fragility",
    "layer_4_capital",
    "layer_5_odds",
    "layer_5_alerts",
    "layer_6_confirmation",
    "layer_7_position",
    "layer_8_exit",
    "layer_9_discipline",
    "layer_10_tail_risk",
    "layer_11_portfolio",
]


def test_layers_cover_fifteen_keys_in_order() -> None:
    assert [key for key, _ in ln.LAYERS] == LAYER_KEYS


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("layer_0_trend", "UP", "上升趋势"),
        ("layer_0_trend", "DOWN", "下降趋势"),
        ("layer_0_trend", "RANGE", "区间震荡"),
        ("layer_0_trend", "UP|DEGRADED", "上升趋势（降级：这次没看宏观）"),
        ("layer_0_trend", "DOWN|DEGRADED", "下降趋势（降级：这次没看宏观）"),
        ("layer_0_trend", "RANGE|DEGRADED", "区间震荡（降级：这次没看宏观）"),
        ("layer_0_trend", "WEIRD", "WEIRD"),
        ("layer_0_trend", "WEIRD|DEGRADED", "WEIRD（降级：这次没看宏观）"),
        ("layer_0_5_state", "UP|ADX=22.3|TREND", "UP / ADX=22.3 / TREND"),
        ("layer_2_event", "NO_EVENT", "无事件"),
        ("layer_2_event", "priced", "已定价"),
        ("layer_2_event", "partially_priced", "部分定价"),
        ("layer_2_event", "unpriced", "未定价（回避）"),
        ("layer_2_event", "weird", "weird"),
        ("layer_3_fuel", "up_side_heavy", "上方燃料更厚（偏多）"),
        ("layer_3_fuel", "down_side_heavy", "下方燃料更厚（偏空）"),
        ("layer_3_fuel", "symmetric", "上下对称（无方向）"),
        ("layer_3_fuel", "unknown", "未知"),
        ("layer_3_fuel", "weird", "weird"),
        ("layer_3_5_anchor", "ALIGNED", "与基本面锚定一致"),
        ("layer_3_5_anchor", "CONFLICT", "与基本面锚定冲突"),
        ("layer_3_5_anchor", "UNKNOWN", "无锚定数据"),
        ("layer_3_6_fragility", "SKIPPED|NO_INPUT", "SKIPPED|NO_INPUT"),
        ("layer_4_capital", "accumulation", "吸筹（净流入）"),
        ("layer_4_capital", "repayment", "派发（净流出）"),
        ("layer_4_capital", "conflict", "信号冲突"),
        ("layer_4_capital", "NO_FLOW", "无资金数据"),
        ("layer_4_capital", "weird", "weird"),
        ("layer_5_odds", "1.842", "1.842 ≥ 门槛 1.5（通过）"),
        ("layer_5_odds", "1.5", "1.5 ≥ 门槛 1.5（通过）"),
        ("layer_5_odds", "0.900", "0.900 < 门槛 1.5（不通过）"),
        ("layer_5_odds", "abc", "abc"),
        ("layer_5_alerts", "2", "观察预警 2 条"),
        (
            "layer_6_confirmation",
            "VOLUME_EXPANSION,RETEST_HELD",
            "信号 VOLUME_EXPANSION, RETEST_HELD",
        ),
        ("layer_6_confirmation", "", "无确认信号"),
        ("layer_7_position", "size=0.0100", "仓位 1.00%（size=0.0100）"),
        ("layer_7_position", "size=oops", "size=oops"),
        ("layer_7_position", "size_other", "size_other"),
        ("layer_8_exit", "stop=132.00|ATR", "止损 132.00（来源 ATR）"),
        ("layer_8_exit", "stop=132.00|", "止损 132.00（来源 -）"),
        ("layer_8_exit", "stop=132.00", "止损 132.00（来源 -）"),
        ("layer_8_exit", "weird", "weird"),
        ("layer_9_discipline", "OK", "通过"),
        ("layer_9_discipline", "SKIPPED", "未启用"),
        ("layer_9_discipline", "weird", "weird"),
        ("layer_10_tail_risk", "SKIPPED", "未启用（无事件日历）"),
        ("layer_10_tail_risk", "multiplier=0.50", "仓位乘数 0.50"),
        ("layer_10_tail_risk", "weird", "weird"),
        ("layer_11_portfolio", "SKIPPED", "未注入组合上下文"),
        (
            "layer_11_portfolio",
            "scale=0.60|PORTFOLIO_TOTAL_RISK",
            "组合缩放 0.60（PORTFOLIO_TOTAL_RISK）",
        ),
        ("layer_11_portfolio", "scale=0.60|", "组合缩放 0.60（-）"),
        ("layer_11_portfolio", "scale=a|b|c", "组合缩放 a（b|c）"),
        ("layer_11_portfolio", "weird", "weird"),
        ("layer_unknown", "x", "x"),
    ],
)
def test_translate(key: str, value: str, expected: str) -> None:
    assert ln.translate(key, value) == expected


def test_translate_odds_uses_passed_thresholds() -> None:
    tight = Thresholds(odds_threshold=5.0)

    assert ln.translate("layer_5_odds", "1.842", tight) == "1.842 < 门槛 5（不通过）"


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        (None, None),
        ("DATA_QUALITY_BELOW_GATE", None),
        ("L0_TREND_BLOCKS", "layer_0_trend"),
        ("L0_DIRECTION_NOT_ALLOWED", "layer_0_trend"),
        ("L2_UNPRICED_EVENT", "layer_2_event"),
        ("L3_NO_DIRECTIONAL_BIAS", "layer_3_fuel"),
        ("L5_ODDS_UNAVAILABLE", "layer_5_odds"),
        ("L5_ODDS_BELOW_THRESHOLD", "layer_5_odds"),
        ("L6_NOT_CONFIRMED", "layer_6_confirmation"),
        ("L8_REWARD_RISK_BELOW_MIN", "layer_8_exit"),
        ("L9_TRADES_LIMIT", "layer_9_discipline"),
        ("SOMETHING_ELSE", None),
    ],
)
def test_early_exit_layer(reason: str | None, expected: str | None) -> None:
    assert ln.early_exit_layer(reason) == expected


@pytest.mark.parametrize(
    ("reason", "expected"),
    [
        (None, "-"),
        ("DATA_QUALITY_BELOW_GATE", "数据质量不达标（过旧 / 缺口过大）"),
        ("L0_TREND_BLOCKS", "大趋势层不允许开单（多空都不允许）"),
        ("L5_ODDS_BELOW_THRESHOLD", "赔率低于门槛"),
        ("L6_NOT_CONFIRMED", "确认信号不足（等人工确认）"),
        ("L9_TRADES_LIMIT", "纪律层拒绝（TRADES_LIMIT）"),
        ("SOMETHING_ELSE", "SOMETHING_ELSE"),
    ],
)
def test_early_exit_note(reason: str | None, expected: str) -> None:
    assert ln.early_exit_note(reason) == expected


def test_describe_layers_marks_ok_blocked_and_unassessed() -> None:
    notes = ln.describe_layers(
        (("layer_0_trend", "UP"), ("layer_5_alerts", "0")),
        early_exit="L5_ODDS_BELOW_THRESHOLD",
    )
    by_key = {note.key: note for note in notes}

    assert [note.key for note in notes] == LAYER_KEYS
    assert by_key["layer_0_trend"].title == "L0 趋势"
    assert by_key["layer_0_trend"].status == "ok"
    assert by_key["layer_0_trend"].line == "L0 趋势：上升趋势"
    assert by_key["layer_5_alerts"].status == "ok"
    assert by_key["layer_5_alerts"].line == "L5 观察预警：观察预警 0 条"
    assert by_key["layer_5_odds"].title == "L5 赔率比"
    assert by_key["layer_5_odds"].status == "blocked"
    assert by_key["layer_5_odds"].line == (
        "L5 赔率比：未通过（L5_ODDS_BELOW_THRESHOLD：赔率低于门槛）"
    )
    assert by_key["layer_6_confirmation"].title == "L6 确认信号"
    assert by_key["layer_6_confirmation"].status == "unassessed"
    assert by_key["layer_6_confirmation"].line == "L6 确认信号：—（未评估）"


def test_describe_layers_accepts_mapping() -> None:
    notes = ln.describe_layers({"layer_0_trend": "DOWN"})

    assert notes[0].line == "L0 趋势：下降趋势"


def test_describe_layers_prefers_reasoning_over_early_exit() -> None:
    """已评估层有标签就按标签渲染（不会同时再画一条「未通过」）。"""
    notes = ln.describe_layers(
        {"layer_5_odds": "1.842"}, early_exit="L5_ODDS_BELOW_THRESHOLD"
    )
    by_key = {note.key: note for note in notes}

    assert by_key["layer_5_odds"].status == "ok"


def test_describe_layers_passes_thresholds() -> None:
    notes = ln.describe_layers(
        {"layer_5_odds": "1.842"}, thresholds=Thresholds(odds_threshold=5.0)
    )
    by_key = {note.key: note for note in notes}

    assert by_key["layer_5_odds"].line == "L5 赔率比：1.842 < 门槛 5（不通过）"
