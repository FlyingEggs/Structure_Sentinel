"""卡 9-26：`services/email_digest.py` —— 十层分析邮件（解析 / 渲染 / 时段调度，纯函数）。"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import email_digest as ed
from structure_sentinel.services.expectancy import SetupModel
from structure_sentinel.services.watchlist_report import WATCHLIST_NOTES, InstrumentRow

CST = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 21, 0, 50, 30, tzinfo=timezone.utc)  # 周一 08:50:30（北京）
SLOT = "2026-12-21T08:50:00+08:00"
TWO = 2
ONE_SEPARATOR = 1
ROW: dict[str, object] = {
    "tier": "WAIT",
    "instrument": "nvda",
    "asset_class": "US_STOCK",
    "symbol": "NVDA",
    "decision": "WAIT_CONFIRMATION",
    "direction": "LONG",
    "no_trade_reason": "L6_NOT_CONFIRMED",
    "entry": 140.0,
    "stop_loss": 132.0,
    "take_profit": 152.0,
    "reward_risk": 1.5,
    "risk_pct": 5.714285,
    "reward_pct": 8.571428,
    "position_size_pct": 0.1,
    "leverage": 2.0,
    "confidence": 0.62,
    "gate_status": "APPROVE",
    "gate_reason": "APPROVED",
    "data_gaps": ["macro"],
    "swing_hits": ["DONCHIAN_BREAKOUT/long"],
    "notes": ["l2"],
    "error": None,
    "reasoning": {
        "layer_0_trend": "UP",
        "layer_5_odds": "1.842",
        "layer_5_alerts": "0",
    },
    "model": {
        "reward_risk": 1.5,
        "breakeven_win_rate": 0.4,
        "win_rate": 0.42,
        "risk_probability": 0.58,
        "expectancy_r": 0.05,
        "expectancy_pct": 0.3,
        "kelly_fraction": 0.02,
    },
}
TRADE_ROW: dict[str, object] = {
    **ROW,
    "tier": "TRADE",
    "instrument": "rebar",
    "asset_class": "COMMODITY",
    "symbol": "RB",
    "decision": "TRADE",
    "direction": "SHORT",
    "no_trade_reason": None,
    "entry": 3100.0,
    "stop_loss": 3160.0,
    "take_profit": 2980.0,
    "reward_risk": 2.0,
    "risk_pct": 1.935484,
    "reward_pct": 3.870968,
    "position_size_pct": 0.25,
    "leverage": 1.0,
    "confidence": 0.71,
    "data_gaps": ["capital"],
    "swing_hits": [],
    "notes": ["商品期货：只认主力连续"],
    "reasoning": {
        "layer_0_trend": "UP|DEGRADED",
        "layer_5_odds": "0.900",
        "layer_11_portfolio": "scale=0.60|PORTFOLIO_TOTAL_RISK",
    },
    "model": {"reward_risk": 2.0},
}
NO_TRADE_ROW: dict[str, object] = {
    **ROW,
    "tier": "NO_TRADE",
    "instrument": "btc",
    "asset_class": "CRYPTO",
    "symbol": "BTCUSDT",
    "decision": "NO_TRADE",
    "direction": "-",
    "no_trade_reason": "趋势不确认",
    "entry": None,
    "stop_loss": None,
    "take_profit": None,
    "reward_risk": None,
    "risk_pct": None,
    "reward_pct": None,
    "position_size_pct": None,
    "leverage": None,
    "confidence": None,
    "data_gaps": ["macro", "events", "capital", "fragility"],
    "swing_hits": [],
    "notes": ["l3=volume_profile(proxy)", "capital(L4 未生效)"],
}
ERROR_ROW: dict[str, object] = {
    "tier": "ERROR",
    "instrument": "gold",
    "asset_class": "METAL",
    "symbol": "XAUUSD",
    "decision": "-",
    "direction": "-",
    "no_trade_reason": None,
    "entry": None,
    "stop_loss": None,
    "take_profit": None,
    "reward_risk": None,
    "risk_pct": None,
    "reward_pct": None,
    "position_size_pct": None,
    "leverage": None,
    "confidence": None,
    "gate_status": "-",
    "gate_reason": "-",
    "data_gaps": [],
    "swing_hits": [],
    "notes": [],
    "error": "DataSourceError: HTTP 500",
}


def _payload(*rows: dict[str, object]) -> dict[str, object]:
    return {
        "meta": {"title": "全品种十层日报 · 2026-12-21", "generated_at": "t"},
        "instruments": list(rows),
    }


def _local(text: str) -> datetime:
    return datetime.fromisoformat(text)


# ------------------------------------------------------------------ parse_report


def test_parse_report_maps_into_instrument_rows() -> None:
    (row,) = ed.parse_report(_payload(ROW))

    assert row == InstrumentRow(
        instrument="nvda",
        asset_class="US_STOCK",
        symbol="NVDA",
        decision="WAIT_CONFIRMATION",
        direction="LONG",
        no_trade_reason="L6_NOT_CONFIRMED",
        entry=140.0,
        stop_loss=132.0,
        take_profit=152.0,
        reward_risk=1.5,
        risk_pct=5.714285,
        reward_pct=8.571428,
        position_size_pct=0.1,
        leverage=2.0,
        confidence=0.62,
        gate_status="APPROVE",
        gate_reason="APPROVED",
        data_gaps=("macro",),
        swing_hits=("DONCHIAN_BREAKOUT/long",),
        notes=("l2",),
        error=None,
        reasoning=(
            ("layer_0_trend", "UP"),
            ("layer_5_odds", "1.842"),
            ("layer_5_alerts", "0"),
        ),
        model=SetupModel(
            reward_risk=1.5,
            breakeven_win_rate=0.4,
            win_rate=0.42,
            risk_probability=0.58,
            expectancy_r=0.05,
            expectancy_pct=0.3,
            kelly_fraction=0.02,
        ),
    )


def test_parse_report_empty_instruments_is_empty_tuple() -> None:
    assert ed.parse_report(_payload()) == ()


def test_parse_report_missing_fields_use_dash_and_none() -> None:
    (row,) = ed.parse_report(_payload({"instrument": "btc"}))

    assert row == InstrumentRow(
        instrument="btc",
        asset_class="-",
        symbol="-",
        decision="-",
        direction="-",
        gate_status="-",
        gate_reason="-",
    )


@pytest.mark.parametrize("payload", [[], "x", None, 3])
def test_parse_report_requires_object(payload: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(payload)
    assert excinfo.value.field == "email_digest.payload"
    assert excinfo.value.detail == "十层日报必须是 JSON 对象"


@pytest.mark.parametrize("payload", [{}, {"instruments": {}}, {"instruments": "x"}])
def test_parse_report_requires_instruments_array(payload: dict[str, object]) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(payload)
    assert excinfo.value.field == "email_digest.instruments"
    assert excinfo.value.detail == "instruments 必须是数组"


@pytest.mark.parametrize("item", [[], "row", 3, None])
def test_parse_report_row_must_be_mapping(item: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report({"instruments": [item]})
    assert excinfo.value.field == "email_digest.instruments[0]"
    assert excinfo.value.detail == "每一行必须是 JSON 对象"


@pytest.mark.parametrize("bad", ["", "  ", 5, None])
def test_parse_report_requires_instrument(bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(_payload({"instrument": bad}))
    assert excinfo.value.field == "email_digest.instruments[0].instrument"
    assert excinfo.value.detail == "instrument 必须是非空字符串"


@pytest.mark.parametrize(
    "key",
    ["asset_class", "symbol", "decision", "direction", "gate_status", "gate_reason"],
)
def test_parse_report_requires_text_fields(key: str) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(_payload({"instrument": "nvda", key: 5}))
    assert excinfo.value.field == f"email_digest.instruments[0].{key}"
    assert excinfo.value.detail == "必须是字符串或 null"


@pytest.mark.parametrize("key", ["no_trade_reason", "error"])
def test_parse_report_optional_text_fields(key: str) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(_payload({"instrument": "nvda", key: 5}))
    assert excinfo.value.field == f"email_digest.instruments[0].{key}"
    assert excinfo.value.detail == "必须是字符串或 null"


@pytest.mark.parametrize(
    "key",
    [
        "entry",
        "stop_loss",
        "take_profit",
        "reward_risk",
        "risk_pct",
        "reward_pct",
        "position_size_pct",
        "leverage",
        "confidence",
    ],
)
@pytest.mark.parametrize("bad", ["x", True, [1]])
def test_parse_report_requires_numbers(key: str, bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(_payload({"instrument": "nvda", key: bad}))
    assert excinfo.value.field == f"email_digest.instruments[0].{key}"
    assert excinfo.value.detail == "必须是数字或 null"


@pytest.mark.parametrize("key", ["data_gaps", "swing_hits", "notes"])
@pytest.mark.parametrize("bad", ["x", [1], {}])
def test_parse_report_requires_text_lists(key: str, bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(_payload({"instrument": "nvda", key: bad}))
    assert excinfo.value.field == f"email_digest.instruments[0].{key}"
    assert excinfo.value.detail == "必须是字符串数组"


@pytest.mark.parametrize("bad", ["x", [], 3])
def test_parse_report_rejects_non_mapping_reasoning(bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(_payload({"instrument": "nvda", "reasoning": bad}))
    assert excinfo.value.field == "email_digest.instruments[0].reasoning"
    assert excinfo.value.detail == "必须是 JSON 对象或 null"


@pytest.mark.parametrize("bad", [{"layer_0_trend": 5}, {1: "UP"}])
def test_parse_report_rejects_non_string_reasoning_entries(
    bad: dict[object, object],
) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(_payload({"instrument": "nvda", "reasoning": bad}))
    assert excinfo.value.field == "email_digest.instruments[0].reasoning"
    assert excinfo.value.detail == "键和值都必须是字符串"


def test_parse_report_reasoning_keeps_declared_order() -> None:
    (row,) = ed.parse_report(
        _payload(
            {
                "instrument": "nvda",
                "reasoning": {"layer_5_odds": "1.842", "layer_0_trend": "UP"},
            }
        )
    )

    assert row.reasoning == (("layer_5_odds", "1.842"), ("layer_0_trend", "UP"))


@pytest.mark.parametrize("bad", ["x", [], 3])
def test_parse_report_rejects_non_mapping_model(bad: object) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(_payload({"instrument": "nvda", "model": bad}))
    assert excinfo.value.field == "email_digest.instruments[0].model"
    assert excinfo.value.detail == "必须是 JSON 对象或 null"


@pytest.mark.parametrize(
    "key",
    [
        "reward_risk",
        "breakeven_win_rate",
        "win_rate",
        "risk_probability",
        "expectancy_r",
        "expectancy_pct",
        "kelly_fraction",
    ],
)
def test_parse_report_rejects_bad_model_numbers(key: str) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        ed.parse_report(_payload({"instrument": "nvda", "model": {key: "x"}}))
    assert excinfo.value.field == f"email_digest.instruments[0].model.{key}"
    assert excinfo.value.detail == "必须是数字或 null"


def test_parse_report_missing_model_fields_are_none() -> None:
    (row,) = ed.parse_report(
        _payload({"instrument": "nvda", "model": {"reward_risk": 1.5}})
    )

    assert row.model == SetupModel(reward_risk=1.5)


# ------------------------------------------------------------------- tier_counts


def test_tier_counts_orders_all_five_tiers() -> None:
    need_confirm = {**ROW, "instrument": "msft", "gate_status": "NEED_CONFIRM"}
    rows = ed.parse_report(
        _payload(ROW, TRADE_ROW, NO_TRADE_ROW, ERROR_ROW, need_confirm, TRADE_ROW)
    )

    assert ed.tier_counts(rows) == (
        ("TRADE", 2),
        ("NEED_CONFIRM", 1),
        ("WAIT", 1),
        ("NO_TRADE", 1),
        ("ERROR", 1),
    )


def test_tier_counts_empty_rows_are_all_zero() -> None:
    assert ed.tier_counts(()) == (
        ("TRADE", 0),
        ("NEED_CONFIRM", 0),
        ("WAIT", 0),
        ("NO_TRADE", 0),
        ("ERROR", 0),
    )


# ----------------------------------------------------------------- render_digest


def test_render_digest_subject_and_summary_verbatim() -> None:
    rows = ed.parse_report(_payload(ROW, TRADE_ROW, NO_TRADE_ROW, ERROR_ROW))

    subject, body = ed.render_digest(rows, now=NOW)

    assert subject == (
        "[Structure_Sentinel] 十层分析 2026-12-21 08:50（北京）· "
        "TRADE 1 / NEED_CONFIRM 0 / WAIT 1 / NO_TRADE 1 / ERROR 1"
    )
    lines = body.splitlines()
    assert lines[:13] == [
        "Structure_Sentinel 十层分析",
        "生成时间（UTC）：2026-12-21T00:50:30Z",
        "生成时间（北京）：2026-12-21 08:50",
        "",
        "一、总结",
        "概览：TRADE 1 / NEED_CONFIRM 0 / WAIT 1 / NO_TRADE 1 / ERROR 1",
        "- 数据完整性提示：入场信号评级 MEDIUM"
        "（缺层导致可信度折扣；SPECULATIVE = 仅候选、不建议直接执行）",
        "- 入场候选（TRADE）1 个：rebar（COMMODITY · RB）[MEDIUM]",
        "- 待观察（NEED_CONFIRM / WAIT）1 个：nvda（US_STOCK · NVDA）[HIGH]",
        "- 不满足（NO_TRADE）1 个",
        "- 异常（ERROR）1 个",
        "",
        "二、逐品种详情",
    ]


def test_render_digest_body_verbatim() -> None:
    rows = ed.parse_report(_payload(ROW, TRADE_ROW, NO_TRADE_ROW, ERROR_ROW))

    _, body = ed.render_digest(rows, now=NOW)

    assert body == "\n".join(
        [
            "Structure_Sentinel 十层分析",
            "生成时间（UTC）：2026-12-21T00:50:30Z",
            "生成时间（北京）：2026-12-21 08:50",
            "",
            "一、总结",
            "概览：TRADE 1 / NEED_CONFIRM 0 / WAIT 1 / NO_TRADE 1 / ERROR 1",
            "- 数据完整性提示：入场信号评级 MEDIUM"
            "（缺层导致可信度折扣；SPECULATIVE = 仅候选、不建议直接执行）",
            "- 入场候选（TRADE）1 个：rebar（COMMODITY · RB）[MEDIUM]",
            "- 待观察（NEED_CONFIRM / WAIT）1 个：nvda（US_STOCK · NVDA）[HIGH]",
            "- 不满足（NO_TRADE）1 个",
            "- 异常（ERROR）1 个",
            "",
            "二、逐品种详情",
            "",
            "### rebar（COMMODITY · RB）· TRADE · TRADE / SHORT",
            "- 理由：-",
            "- 入场 3100 / 止损 3160 / 目标 2980",
            "- R:R 2.00（风险 1.94% · 目标 3.87%）",
            "- 仓位 25.00% / 杠杆 1x / 置信度 0.71（赔率口径 min(1, 赔率/3)）",
            "- 信号可信度 MEDIUM（折扣 ×0.70 · 建议 可按计划（注意缺口）） · 参考置信度 0.50",
            "- 证据完整度 2/3（缺：L4 资金面）",
            "- 参考模型：盈亏比 2.00",
            "- 闸门 APPROVE：APPROVED",
            "- 缺失层：capital",
            "- 波段命中：-",
            "- 逐层：",
            "  - L0 趋势：上升趋势（降级：这次没看宏观）",
            "  - L0.5 市况：—（未评估）",
            "  - L2 事件定价：—（未评估）",
            "  - L3 燃料不对称：—（未评估）",
            "  - L3.5 基本面锚定：—（未评估）",
            "  - L3.6 脆弱性：—（未评估）",
            "  - L4 资金面：—（未评估）",
            "  - L5 赔率比：0.900 < 门槛 1.5（不通过）",
            "  - L5 观察预警：—（未评估）",
            "  - L6 确认信号：—（未评估）",
            "  - L7 仓位：—（未评估）",
            "  - L8 出场：—（未评估）",
            "  - L9 纪律：—（未评估）",
            "  - L10 尾部风险：—（未评估）",
            "  - L11 组合：组合缩放 0.60（PORTFOLIO_TOTAL_RISK）",
            "- 备注：商品期货：只认主力连续",
            "",
            ed.DIGEST_SEPARATOR,
            "",
            "### nvda（US_STOCK · NVDA）· WAIT · WAIT_CONFIRMATION / LONG",
            "- 理由：确认信号不足（等人工确认）",
            "- 入场 140 / 止损 132 / 目标 152",
            "- R:R 1.50（风险 5.71% · 目标 8.57%）",
            "- 仓位 10.00% / 杠杆 2x / 置信度 0.62（赔率口径 min(1, 赔率/3)）",
            "- 信号可信度 HIGH（折扣 ×1.00 · 建议 可按计划） · 参考置信度 0.62",
            "- 证据完整度 3/3（缺：-）",
            "- 参考模型：盈亏比 1.50 ｜ 保本胜率 40.0% ｜ 几何参考胜率 42.0% ｜ "
            "止损概率 58.0% ｜ 期望 +0.05R ｜ 期望幅度 +0.30% ｜ "
            "满 Kelly 2.0%（半 Kelly 1.0%）",
            "- 闸门 APPROVE：APPROVED",
            "- 缺失层：macro",
            "- 波段命中：DONCHIAN_BREAKOUT/long",
            "- 逐层：",
            "  - L0 趋势：上升趋势",
            "  - L0.5 市况：—（未评估）",
            "  - L2 事件定价：—（未评估）",
            "  - L3 燃料不对称：—（未评估）",
            "  - L3.5 基本面锚定：—（未评估）",
            "  - L3.6 脆弱性：—（未评估）",
            "  - L4 资金面：—（未评估）",
            "  - L5 赔率比：1.842 ≥ 门槛 1.5（通过）",
            "  - L5 观察预警：观察预警 0 条",
            "  - L6 确认信号：未通过（L6_NOT_CONFIRMED：确认信号不足（等人工确认））",
            "  - L7 仓位：—（未评估）",
            "  - L8 出场：—（未评估）",
            "  - L9 纪律：—（未评估）",
            "  - L10 尾部风险：—（未评估）",
            "  - L11 组合：—（未评估）",
            "- 备注：l2",
            "",
            "- 已略过 2 个不适做品种（ERROR 1 / NO_TRADE 1）",
            "",
            "三、AI 叙事（DeepSeek）",
            "",
            "- （无）",
            "",
            "四、口径与免责",
            "",
            *(f"- {note}" for note in WATCHLIST_NOTES),
            f"- {ed.MODEL_DISCLAIMER}",
            *(f"- {note}" for note in ed.AI_NOTES),
        ]
    )


def test_detail_blocks_expand_focus_tiers_only() -> None:
    """卡 9-36 D-D3 + 9-45：详情段只展开重点档，其余档收成**一行计数**（不再逐品种一行）。"""
    rows = ed.parse_report(_payload(ROW, TRADE_ROW, NO_TRADE_ROW, ERROR_ROW))

    _, body = ed.render_digest(rows, now=NOW)

    assert body.count(ed.DIGEST_SEPARATOR) == ONE_SEPARATOR
    assert "### btc" not in body
    assert "### gold" not in body
    assert "- 已略过 2 个不适做品种（ERROR 1 / NO_TRADE 1）" in body
    assert "· NO_TRADE · NO_TRADE ·" not in body


def test_detail_blocks_without_focus_tiers_have_no_separator() -> None:
    """全部落在 NO_TRADE / ERROR 时不展开任何块，也就不出现虚线。"""
    rows = ed.parse_report(_payload(NO_TRADE_ROW, ERROR_ROW))

    _, body = ed.render_digest(rows, now=NOW)

    assert ed.DIGEST_SEPARATOR not in body
    assert "### " not in body
    assert "- 已略过 2 个不适做品种（ERROR 1 / NO_TRADE 1）" in body


def test_render_digest_summary_lists_multiple_names() -> None:
    copper = {**TRADE_ROW, "instrument": "copper", "symbol": "CU"}
    rows = ed.parse_report(_payload(TRADE_ROW, copper, ROW, ROW))

    _, body = ed.render_digest(rows, now=NOW)

    assert (
        "- 入场候选（TRADE）2 个：rebar（COMMODITY · RB）[MEDIUM]、"
        "copper（COMMODITY · CU）[MEDIUM]" in body
    )
    assert (
        "- 待观察（NEED_CONFIRM / WAIT）2 个：nvda（US_STOCK · NVDA）[HIGH]、"
        "nvda（US_STOCK · NVDA）[HIGH]" in body
    )


def test_render_digest_marks_empty_sections() -> None:
    _, body = ed.render_digest((), now=NOW)

    assert "- 入场候选（TRADE）0 个：（无）" in body
    assert "- 待观察（NEED_CONFIRM / WAIT）0 个：（无）" in body
    assert "- 不满足（NO_TRADE）0 个" in body
    assert "- 异常（ERROR）0 个" in body
    assert "二、逐品种详情\n\n- （无）\n" in body


def test_render_digest_renders_dashes_for_missing_numbers() -> None:
    """重点档里价位 / R:R / 仓位 / 杠杆 / 置信度全缺 → 全部渲染成 ``-``（不抛错、不填 0）。"""
    empty = {
        **ROW,
        "instrument": "gold",
        "entry": None,
        "stop_loss": None,
        "take_profit": None,
        "reward_risk": None,
        "risk_pct": None,
        "reward_pct": None,
        "position_size_pct": None,
        "leverage": None,
        "confidence": None,
    }

    _, body = ed.render_digest(ed.parse_report(_payload(empty)), now=NOW)

    assert "- 入场 - / 止损 - / 目标 -" in body
    assert "- R:R -（风险 - · 目标 -）" in body
    assert "- 仓位 - / 杠杆 - / 置信度 -" in body


def test_render_digest_converts_utc_to_beijing() -> None:
    _, body = ed.render_digest((), now=datetime(2026, 12, 21, 16, 50, tzinfo=CST))

    assert "生成时间（UTC）：2026-12-21T08:50:00Z" in body
    assert "生成时间（北京）：2026-12-21 16:50" in body


def test_render_digest_model_line_when_model_missing() -> None:
    """参考模型缺失（旧日报 / 无价位）→ 明说算不出，不编数。"""
    row = {key: value for key, value in ROW.items() if key != "model"}

    _, body = ed.render_digest(ed.parse_report(_payload(row)), now=NOW)

    assert "- 参考模型：-（缺价位，算不出）" in body


# ------------------------------------------------- 卡 9-33：AI 叙事段 / 日期键

AI_RESULT: dict[str, object] = {
    "mode": "focus",
    "called": TWO,
    "reason": None,
    "skipped": ["ETHUSDT", "MSFT"],
    "skipped_budget": [],
    "table": ["| symbol |", "|---|", "| NVDA |"],
    "focus": {
        "items": [
            {
                "symbol": "NVDA",
                "verdict": "偏多",
                "thesis": "论点",
                "trigger": "触发",
                "invalidation": "失效",
                "levels": {"entry": 140.0, "stop": None, "target": 152.0},
                "confidence": 0.62,
                "missing_ack": [],
            }
        ],
        "error": None,
    },
    "summary": {"observations": ["观察一"], "error": None},
    "problems": ["p1"],
}


def test_local_day_uses_beijing_offset() -> None:
    assert ed.local_day(NOW) == "2026-12-21"
    assert (
        ed.local_day(datetime(2026, 12, 21, 16, 0, tzinfo=timezone.utc)) == "2026-12-22"
    )


def test_parse_ai_result_requires_mapping() -> None:
    assert ed.parse_ai_result({"called": 1}) == {"called": 1}
    assert ed.parse_ai_result([1]) is None
    assert ed.parse_ai_result("x") is None


def test_render_ai_block_with_result_renders_all_sections() -> None:
    assert ed.render_ai_block(AI_RESULT) == [
        "三、AI 叙事（DeepSeek）",
        "",
        "- AI 调用：2 次 · 未送 AI（数据缺失）：2 个",
        "",
        "规则概览（0 token，确定性）：",
        "| symbol |",
        "|---|",
        "| NVDA |",
        "",
        "重点（AI 叙事）：",
        "- NVDA · 偏多 · 置信度 0.62",
        "  - thesis：论点",
        "  - trigger：触发",
        "  - invalidation：失效",
        "  - levels：入场 140 / 止损 - / 目标 152",
        "",
        "跨品种观察：",
        "- 观察一",
        "",
        "校验问题：1 条（前 3 条）",
        "- p1",
        "",
    ]


def test_render_ai_block_levels_and_error_only_focus() -> None:
    with_levels = ed.render_ai_block(
        {
            "called": 1,
            "focus": {
                "items": [
                    {
                        "symbol": "NVDA",
                        "verdict": "偏多",
                        "levels": {"entry": 140.0, "stop": 132.0, "target": 152.0},
                    }
                ],
                "error": None,
            },
            "summary": {"observations": [], "error": None},
            "problems": [],
        }
    )

    assert "  - levels：入场 140 / 止损 132 / 目标 152" in with_levels

    only_error = ed.render_ai_block(
        {
            "called": 1,
            "focus": {"items": [], "error": "boom"},
            "summary": {"observations": [], "error": None},
            "problems": [],
        }
    )

    assert "- 重点层错误：boom" in only_error
    assert "- 重点：（无）" in only_error


def test_render_ai_block_empty_focus_without_error_is_omitted() -> None:
    lines = ed.render_ai_block(
        {
            "called": 1,
            "focus": {"items": [], "error": None},
            "summary": {"observations": [], "error": None},
            "problems": [],
        }
    )

    assert lines == [
        "三、AI 叙事（DeepSeek）",
        "",
        "- AI 调用：1 次 · 未送 AI（数据缺失）：0 个",
        "",
        "校验问题：0 条",
        "",
    ]


def test_render_ai_block_status_and_missing() -> None:
    assert ed.render_ai_block(
        None, status="（未配置 DEEPSEEK_API_KEY，跳过 AI 叙事）"
    ) == [
        "三、AI 叙事（DeepSeek）",
        "",
        "- （未配置 DEEPSEEK_API_KEY，跳过 AI 叙事）",
        "",
    ]
    assert ed.render_ai_block(None) == ["三、AI 叙事（DeepSeek）", "", "- （无）", ""]


def test_render_ai_block_tolerates_messy_shapes() -> None:
    text = "\n".join(
        ed.render_ai_block(
            {
                "called": None,
                "reason": "no_focus",
                "skipped": "x",
                "skipped_budget": ["NVDA"],
                "table": "x",
                "focus": {
                    "items": [{"symbol": 123, "verdict": None, "levels": "x"}],
                    "error": "boom",
                },
                "summary": {"observations": "x", "error": "down"},
                "problems": "x",
            }
        )
    )

    assert "- AI 调用：- 次 · 未送 AI（数据缺失）：0 个" in text
    assert "- 未调用原因：no_focus" in text
    assert "- 预算已用尽、本轮未送：NVDA" in text
    assert "- 重点层错误：boom" in text
    assert "- - · - · 置信度 -" in text
    assert "  - levels：入场 - / 止损 - / 目标 -" in text
    assert "- 跨品种错误：down" in text
    assert "校验问题：0 条" in text


def test_render_digest_passes_ai_section_through() -> None:
    _, body = ed.render_digest(
        ed.parse_report(_payload(TRADE_ROW)), now=NOW, ai=AI_RESULT
    )

    assert "三、AI 叙事（DeepSeek）" in body
    assert "- AI 调用：2 次" in body
    assert "- NVDA · 偏多 · 置信度 0.62" in body
    assert "四、口径与免责" in body


# ---------------------------------------------------------------- 时段调度 / 状态


def test_fixture_now_is_monday_slot_in_beijing() -> None:
    """NOW = 周一 00:50:30 UTC = 周一 08:50:30 北京 → 落在 08:50 这个 slot 里。"""
    assert ed.slot_of(NOW) == _local(SLOT)
    assert ed.next_slot(NOW) == _local("2026-12-21T09:50:00+08:00")


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("2026-12-21T08:50:00+08:00", "2026-12-21T08:50:00+08:00"),
        ("2026-12-21T08:50:30+08:00", "2026-12-21T08:50:00+08:00"),
        ("2026-12-21T08:50:59.500000+08:00", "2026-12-21T08:50:00+08:00"),
        ("2026-12-21T09:50:59+08:00", "2026-12-21T09:50:00+08:00"),
        ("2026-12-21T23:50:00+08:00", "2026-12-21T23:50:00+08:00"),
        ("2026-12-25T23:50:00+08:00", "2026-12-25T23:50:00+08:00"),
        ("2026-12-21T00:50:00+00:00", "2026-12-21T08:50:00+08:00"),
        ("2026-12-21T08:49:59+08:00", None),
        ("2026-12-21T07:50:00+08:00", None),
        ("2026-12-21T00:50:00+08:00", None),
        ("2026-12-26T10:50:00+08:00", None),
        ("2026-12-27T10:50:00+08:00", None),
    ],
)
def test_slot_of(now: str, expected: str | None) -> None:
    result = ed.slot_of(datetime.fromisoformat(now))

    assert (None if result is None else result.isoformat()) == expected


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("2026-12-21T08:49:59+08:00", "2026-12-21T08:50:00+08:00"),
        ("2026-12-21T08:50:00+08:00", "2026-12-21T09:50:00+08:00"),
        ("2026-12-21T08:50:30+08:00", "2026-12-21T09:50:00+08:00"),
        ("2026-12-21T09:20:00+08:00", "2026-12-21T09:50:00+08:00"),
        ("2026-12-21T09:20:00.500000+08:00", "2026-12-21T09:50:00+08:00"),
        ("2026-12-21T23:50:00+08:00", "2026-12-22T08:50:00+08:00"),
        ("2026-12-25T23:50:00+08:00", "2026-12-28T08:50:00+08:00"),
        ("2026-12-26T10:00:00+08:00", "2026-12-28T08:50:00+08:00"),
        ("2026-12-27T23:59:00+08:00", "2026-12-28T08:50:00+08:00"),
        ("2026-12-21T00:50:00+00:00", "2026-12-21T09:50:00+08:00"),
    ],
)
def test_next_slot(now: str, expected: str) -> None:
    assert ed.next_slot(datetime.fromisoformat(now)).isoformat() == expected


@pytest.mark.parametrize(
    ("now", "last_slot", "expected"),
    [
        ("2026-12-21T08:50:30+08:00", None, True),
        ("2026-12-21T08:50:30+08:00", SLOT, False),
        ("2026-12-21T08:50:30+08:00", "2026-12-21T07:50:00+08:00", True),
        ("2026-12-21T08:49:00+08:00", None, False),
        ("2026-12-21T00:50:00+08:00", None, False),
        ("2026-12-26T10:50:00+08:00", None, False),
    ],
)
def test_should_fire(now: str, last_slot: str | None, expected: bool) -> None:
    assert ed.should_fire(datetime.fromisoformat(now), last_slot) is expected


def test_digest_state_round_trip() -> None:
    text = ed.dump_digest_state(SLOT)

    assert json.loads(text) == {"version": 1, "last_slot": SLOT}
    assert ed.parse_digest_state(text) == SLOT


def test_dump_digest_state_pins_exact_text() -> None:
    """键序（sort_keys）+ 缩进（indent=2）逐字钉死：状态文件可复现、可 diff。"""
    assert ed.dump_digest_state(SLOT) == (
        '{\n  "last_slot": "2026-12-21T08:50:00+08:00",\n  "version": 1\n}'
    )


@pytest.mark.parametrize(
    "text",
    [
        "",
        "not json",
        "[]",
        '{"version": 1}',
        '{"last_slot": 5}',
        '{"last_slot": "  "}',
    ],
)
def test_parse_digest_state_rejects_bad_text(text: str) -> None:
    assert ed.parse_digest_state(text) is None


# ---------------------------------------------- 卡 9-36 D-D4：batch57 复跑补的两处断言


def test_join_separator_is_comma_space() -> None:
    """`_join` 的分隔符必须是 `", "`（空 / 单元素看不出差别，两元素才钉得住）。"""
    assert ed._join(["a", "b"]) == "a, b"
    assert ed._join([]) == ed.DASH


def test_name_list_is_untagged_by_default() -> None:
    """`_name_list` 默认**不带**评级标签（`tagged=False`）；点名时才追加 `[RATING]`。"""
    row = InstrumentRow(
        instrument="btc",
        asset_class="CRYPTO",
        symbol="BTCUSDT",
        decision="WAIT_CONFIRMATION",
        direction="NONE",
    )

    untagged = ed._name_list((row,))
    tagged = ed._name_list((row,), tagged=True)

    assert untagged == "btc（CRYPTO · BTCUSDT）"
    assert tagged.startswith(untagged)
    assert tagged.endswith("]")


def test_compact_rows_collapsed_to_count() -> None:
    """卡 9-45：NO_TRADE / ERROR 的逐品种行全部消失，只剩一行计数（不能静默少行）。"""
    rows = ed.parse_report(_payload(ROW, TRADE_ROW, NO_TRADE_ROW, ERROR_ROW))

    _, body = ed.render_digest(rows, now=NOW)

    assert "- 已略过 2 个不适做品种（ERROR 1 / NO_TRADE 1）" in body
    assert "BTCUSDT" not in body.split("二、")[1].split("三、")[0]
    assert "XAUUSD" not in body.split("二、")[1].split("三、")[0]


# ---------------------------------------------- 卡 9-55：观察段（只加展示，D4）

OBSERVE_LINES = (
    "## btc（TRADE）",
    "候选衰竭点（只观察，不是入场信号）：上方扫荡 @ 4.996e+04",
    "三态=RELAY_UNKNOWN（OI 缺 · CVD 缺 · 量能 缺 缺）",
    "口径：卡 9-51 读数 ⇒ 扫荡→反转无统计优势",
)


def test_render_digest_observe_section_pushes_later_sections_down() -> None:
    """有候选卡 → 插「三、观察」，AI 顺延四、口径顺延五；卡行原样落进观察段。"""
    rows = ed.parse_report(_payload(ROW))

    _, body = ed.render_digest(rows, now=NOW, observe=OBSERVE_LINES)

    assert ed.OBSERVE_HEADING in body
    assert "四、AI 叙事（DeepSeek）" in body
    assert "五、口径与免责" in body
    assert "三、AI 叙事（DeepSeek）" not in body
    assert "四、口径与免责" not in body
    assert (
        body.index("二、逐品种详情")
        < body.index(ed.OBSERVE_HEADING)
        < body.index("四、AI 叙事（DeepSeek）")
        < body.index("五、口径与免责")
    )
    assert OBSERVE_LINES[1] in body
    assert body.index(OBSERVE_LINES[1]) > body.index(ed.OBSERVE_HEADING)


def test_render_digest_without_observe_keeps_old_numbering() -> None:
    """不传 / 传空 → 正文与 9-33 逐字相同（没有观察段，仍是 三、AI / 四、口径）。"""
    rows = ed.parse_report(_payload(ROW))

    plain = ed.render_digest(rows, now=NOW)
    empty = ed.render_digest(rows, now=NOW, observe=())

    assert plain == empty
    body = plain[1]
    assert ed.OBSERVE_HEADING not in body
    assert "三、AI 叙事（DeepSeek）" in body
    assert "四、口径与免责" in body


def test_render_ai_block_heading_defaults_and_can_be_overridden() -> None:
    """`render_ai_block` 的标题默认仍是 9-33 的「三、AI 叙事」（只有观察段顺延时才换）。"""
    assert ed.render_ai_block(None)[0] == ed.AI_TITLE == "三、AI 叙事（DeepSeek）"
    assert ed.render_ai_block(None, heading="四、AI 叙事（DeepSeek）")[0] == (
        "四、AI 叙事（DeepSeek）"
    )


def test_render_ai_block_prints_bias_trigger_tier_and_evidence() -> None:
    """卡 9-59：重点条目有方向倾斜 / 触发结构 / 建议档位 / 外部证据时多打印；缺省逐字不变。"""
    item: dict[str, object] = {
        "symbol": "NVDA",
        "verdict": "偏空",
        "thesis": "论点",
        "trigger": "触发",
        "invalidation": "失效",
        "levels": {"entry": None, "stop": None, "target": None},
        "confidence": 0.62,
        "missing_ack": [],
        "bias": "SHORT",
        "bias_basis": ["layer_3_fuel=down_side_heavy"],
        "trigger_structure": "放量跌破 44468 后回抽不过 45000",
        "suggested_tier": "NEED_CONFIRM",
        "evidence": [{"url": "https://a.test/liq", "title": "清算地图"}],
    }
    payload: dict[str, object] = {
        "called": 1,
        "table": [],
        "focus": {"items": [item], "error": None},
        "summary": {"observations": [], "error": None},
        "skipped": [],
    }

    lines = ed.render_ai_block(payload)

    assert "  - 方向倾斜：SHORT（依据：layer_3_fuel=down_side_heavy）" in lines
    assert "  - 触发结构：放量跌破 44468 后回抽不过 45000" in lines
    assert "  - 建议档位：NEED_CONFIRM（AI 建议，程序 tier 未被改写）" in lines
    assert "  - 外部证据：1 条（https://a.test/liq）" in lines
    assert all("方向倾斜" not in line for line in ed.render_ai_block(AI_RESULT))


def test_render_ai_block_prints_evidence_cross_check() -> None:
    """卡 9-61：有 `evidence_checks` → 外部证据行带「已核/冲突/未核」，冲突行 `⚠`。"""
    item: dict[str, object] = {
        "symbol": "NVDA",
        "verdict": "偏空",
        "thesis": "论点",
        "trigger": "触发",
        "invalidation": "失效",
        "levels": {"entry": None, "stop": None, "target": None},
        "confidence": 0.62,
        "missing_ack": [],
        "evidence": [{"url": "https://a.test/liq", "title": "清算地图"}],
        "evidence_checks": [
            {
                "claim": "资金费率 -0.0078%",
                "status": "conflict",
                "detail": "程序 +0.0500%（只比符号）",
            },
            {"claim": "多空比 2.0", "status": "match", "detail": "程序 2.00（差 0%）"},
        ],
    }
    payload: dict[str, object] = {
        "called": 1,
        "table": [],
        "focus": {"items": [item], "error": None},
        "summary": {"observations": [], "error": None},
        "skipped": [],
    }

    lines = ed.render_ai_block(payload)

    assert (
        "  - 外部证据：1 条（已核 1 / 冲突 1 / 未核 0）（https://a.test/liq）" in lines
    )
    assert "  - ⚠ 外证冲突：资金费率 -0.0078%（程序 +0.0500%（只比符号））" in lines


def test_ai_block_groups_by_suggested_tier_with_summary() -> None:
    """卡 9-62：AI 段按建议档位分组（TRADE → NEED_CONFIRM → WAIT）+ 段首汇总行。"""
    base: dict[str, object] = {
        "verdict": "中性",
        "thesis": "论点",
        "trigger": "触发",
        "invalidation": "失效",
        "levels": {"entry": None, "stop": None, "target": None},
        "confidence": 0.4,
        "missing_ack": [],
    }
    items = [
        {**base, "symbol": "BTCUSDT", "suggested_tier": "WAIT"},
        {**base, "symbol": "SOLUSDT", "suggested_tier": "NEED_CONFIRM"},
        {**base, "symbol": "ADAUSDT", "suggested_tier": "NEED_CONFIRM"},
    ]
    payload: dict[str, object] = {
        "called": 1,
        "table": [],
        "focus": {"items": items, "error": None},
        "summary": {"observations": [], "error": None},
        "skipped": [],
    }

    lines = ed.render_ai_block(payload)

    assert "- AI 建议档位：NEED_CONFIRM 2 / WAIT 1" in lines
    tiers = [line for line in lines if line.startswith("【建议档位")]
    assert tiers == [
        "【建议档位 NEED_CONFIRM】（AI 建议，非程序判定）",
        "【建议档位 WAIT】（AI 建议，非程序判定）",
    ]
    symbols = [
        line.split(" · ")[0]
        for line in lines
        if line.startswith("- ") and "· 置信度" in line
    ]
    assert symbols == ["- SOLUSDT", "- ADAUSDT", "- BTCUSDT"]


def test_ai_block_keeps_flat_output_without_suggested_tier() -> None:
    """没有任何 `suggested_tier` → 不分组、不打印汇总（旧文案逐字不变）。"""
    lines = ed.render_ai_block(AI_RESULT)

    assert all("AI 建议档位" not in line for line in lines)
    assert all(not line.startswith("【建议档位") for line in lines)
