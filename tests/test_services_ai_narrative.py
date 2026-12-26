"""卡 9-31：`services/ai_narrative.py` —— compact / 筛重点 / 三层 prompt / 解析 / 硬校验 / 渲染（纯函数）。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any, cast

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import ai_narrative as an

STAMP = "2026-12-21T12:00:00Z"
ROW_A = {
    "date": "2026-12-18",
    "open": 100.0,
    "high": 110.0,
    "low": 90.0,
    "close": 105.0,
    "volume": 1000.0,
}
ROW_B = {
    "date": "2026-12-19",
    "open": 105.0,
    "high": 120.0,
    "low": 100.0,
    "close": 115.0,
    "volume": 2000.0,
}
TWO = 2
FOUR = 4
PRICE_140 = 140.0
CONFIDENCE_062 = 0.62
EXPECTED_FOCUS_LIMIT = 12
EXPECTED_TAIL_ROWS = 5
EXPECTED_PRIORITY_RANGE = (1, 5)
EXPECTED_CONFIDENCE_RANGE = (0.0, 1.0)
EXPECTED_OBSERVATIONS = (3, 5)
NUMBER_CASES: tuple[tuple[object, float | None], ...] = (
    (3, 3.0),
    (2.5, 2.5),
    (" 140.5 ", 140.5),
    ("", None),
    ("   ", None),
    ("abc", None),
    (True, None),
    (None, None),
    ([1], None),
)


def _bars(
    status: str = "OK",
    *,
    tail: list[dict[str, object]] | None = None,
    change: float = 9.5,
    missing: int = 0,
    stale: int = TWO,
) -> dict[str, object]:
    rows = [ROW_A, ROW_B] if tail is None else tail
    return {
        "status": status,
        "source": "fake",
        "fetched_at": STAMP,
        "count": len(rows),
        "first": rows[0]["date"] if rows else None,
        "last": rows[-1]["date"] if rows else None,
        "missing_count": missing,
        "missing_dates": [],
        "missing_more": 0,
        "stale_days": stale,
        "tail_bars": len(rows),
        "tail": rows,
        "stats": {
            "last_close": 115.0,
            "change_pct": change,
            "period_high": 120.0,
            "period_low": 90.0,
            "avg_volume": 1500.0,
        },
    }


def _ten(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "tier": "WAIT",
        "decision": "WAIT_CONFIRMATION",
        "direction": "LONG",
        "entry": 140.0,
        "stop_loss": 132.0,
        "take_profit": 152.0,
        "reward_risk": 1.5,
        "gate_status": "APPROVE",
        "gate_reason": "APPROVED",
        "data_gaps": ["macro"],
        "error": None,
        "reasoning": {"layer_0_trend": "UP"},
        "extra_ignored": "x",
    }
    row.update(overrides)
    return row


def _full(
    symbol: str = "NVDA",
    asset: str = "us",
    *,
    tier: str = "WAIT",
    change: float = 9.5,
) -> dict[str, object]:
    return {
        "version": 1,
        "generated_at": STAMP,
        "asset": asset,
        "symbol": symbol,
        "bars": _bars(change=change),
        "ten_layer": _ten(tier=tier),
        "data_gaps": [],
    }


def _bars_only(
    symbol: str = "RB", asset: str = "commodity", *, change: float = -4.0
) -> dict[str, object]:
    return {
        "version": 1,
        "generated_at": STAMP,
        "asset": asset,
        "symbol": symbol,
        "bars": _bars(change=change),
        "ten_layer": an.MISSING,
        "data_gaps": ["ten_layer"],
    }


def _missing(symbol: str = "ETHUSDT", asset: str = "crypto") -> dict[str, object]:
    return {
        "version": 1,
        "generated_at": STAMP,
        "asset": asset,
        "symbol": symbol,
        "bars": {"status": an.MISSING},
        "ten_layer": an.MISSING,
        "data_gaps": ["bars", "ten_layer"],
    }


# ------------------------------------------------------------------- compact_row


def test_compact_row_full_packet() -> None:
    row = an.compact_row(_full())

    assert row == {
        "asset": "us",
        "symbol": "NVDA",
        "bars_status": "OK",
        "last_close": 115.0,
        "change_pct": 9.5,
        "gaps": 0,
        "stale": TWO,
        "tier": "WAIT",
        "decision": "WAIT_CONFIRMATION",
        "gate": "APPROVE",
        "data_gaps": [],
    }


def test_compact_row_missing_packet_marks_everything() -> None:
    row = an.compact_row(_missing())

    assert row["bars_status"] == an.MISSING
    assert row["tier"] == an.MISSING
    assert row["decision"] == an.MISSING
    assert row["gate"] == an.MISSING
    assert row["last_close"] is None
    assert row["change_pct"] is None
    assert row["data_gaps"] == ["bars", "ten_layer"]


# ------------------------------------------------------------------ select_focus


def test_select_focus_orders_ten_layer_first_then_change_then_symbol() -> None:
    packets = [
        _bars_only("RB", change=-4.0),
        _full("AAA", tier="WAIT", change=1.0),
        _full("BBB", tier="TRADE", change=-3.0),
        _full("CCC", tier="NO_TRADE", change=50.0),
        _missing("ETHUSDT"),
    ]

    focused = an.select_focus(packets, limit=10)

    assert [packet["symbol"] for packet in focused] == ["BBB", "AAA", "RB"]


def test_select_focus_respects_limit() -> None:
    packets = [_full("AAA"), _full("BBB")]

    assert [packet["symbol"] for packet in an.select_focus(packets, limit=1)] == ["AAA"]


@pytest.mark.parametrize("limit", [0, -2])
def test_select_focus_rejects_non_positive_limit(limit: int) -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        an.select_focus([], limit=limit)

    assert excinfo.value.field == "ai_narrative.limit"
    assert excinfo.value.detail == "limit 必须 ≥ 1"


# ----------------------------------------------------------------- 三层 prompt


def test_build_overview_prompt_contains_compact_rows_and_schema() -> None:
    messages = an.build_overview_prompt([_full(), _missing()])

    assert [message["role"] for message in messages] == ["system", "user"]
    assert messages[0]["content"] == an.SYSTEM_PROMPT
    user = messages[1]["content"]
    assert '"symbol":"NVDA"' in user
    assert '"bars_status":"MISSING"' in user
    assert "偏多 / 偏空 / 中性 / 不确定" in user
    assert '"missing_ack":[]' in user


def test_build_focus_prompt_limits_tail_and_marks_missing_ten_layer() -> None:
    rows = [dict(ROW_A, date=f"2026-12-{day:02d}") for day in range(10, 17)]
    packet = {
        **_bars_only("RB"),
        "bars": _bars(tail=rows),
    }

    user = an.build_focus_prompt("commodity", [packet])[1]["content"]

    assert "资产类：commodity" in user
    assert '"ten_layer":"MISSING"' in user
    assert '"date":"2026-12-16"' in user
    assert '"date":"2026-12-10"' not in user
    assert "禁止新造数字" in user
    assert f"末 {an.TAIL_ROWS} 根" in user


def test_build_focus_prompt_keeps_ten_layer_whitelist_only() -> None:
    user = an.build_focus_prompt("us", [_full()])[1]["content"]

    assert '"extra_ignored"' not in user
    assert '"tier":"WAIT"' in user
    assert '"layer_0_trend":"UP"' in user


def test_build_summary_prompt_uses_only_summary_fields() -> None:
    overview_items = [
        {"symbol": "NVDA", "verdict": "偏多", "priority": 1, "one_liner": "一句话"}
    ]
    focus_items = [
        {"symbol": "NVDA", "verdict": "偏多", "thesis": "论点", "secret_field": "x"}
    ]

    user = an.build_summary_prompt(overview_items, focus_items)[1]["content"]

    assert '"one_liner":"一句话"' in user
    assert '"thesis":"论点"' in user
    assert "secret_field" not in user
    assert f"{an.SUMMARY_MIN_OBSERVATIONS}–{an.MAX_OBSERVATIONS} 条" in user


# ------------------------------------------------------------------- parse_reply


def test_parse_reply_accepts_plain_and_fenced_json() -> None:
    assert an.parse_reply('{"a": 1}') == {"a": 1}
    assert an.parse_reply('```json\n{"a": 2}\n```') == {"a": 2}
    assert an.parse_reply('前缀 {"a": 3} 后缀') == {"a": 3}


def test_parse_reply_without_object_braces_raises() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        an.parse_reply("no json here")

    assert excinfo.value.field == "ai_narrative.reply"
    assert excinfo.value.detail == "回复里找不到 JSON 对象"


def test_parse_reply_rejects_json_array() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        an.parse_reply("[1, 2]")

    assert excinfo.value.field == "ai_narrative.reply"
    assert excinfo.value.detail == "回复 JSON 必须是对象"


def test_parse_reply_bad_json_raises() -> None:
    with pytest.raises(SnapshotValidationError) as excinfo:
        an.parse_reply("{not: valid}")

    assert excinfo.value.field == "ai_narrative.reply"
    assert excinfo.value.detail == "回复不是合法 JSON"


# ------------------------------------------------------------------- price_set


def test_price_set_collects_tail_ohlc_and_ten_layer_levels() -> None:
    prices = an.price_set(_full())

    assert prices == frozenset(
        {100.0, 110.0, 90.0, 105.0, 120.0, 115.0, 140.0, 132.0, 152.0}
    )


@pytest.mark.parametrize("packet", [_bars_only(), _missing(), {}])
def test_price_set_skips_missing_or_bad_values(packet: dict[str, object]) -> None:
    prices = an.price_set(packet)

    assert all(isinstance(price, float) for price in prices)
    assert PRICE_140 not in prices


def test_price_set_skips_non_mapping_rows_and_absent_keys() -> None:
    packet = {
        "bars": {"tail": ["junk", {"open": 1.0, "close": 2.0}]},
        "ten_layer": an.MISSING,
    }

    prices = an.price_set(packet)

    assert prices == frozenset({1.0, 2.0})


# ----------------------------------------------------------------- validate_overview


def test_validate_overview_accepts_valid_items() -> None:
    packets = [_full(), _bars_only()]
    reply = {
        "items": [
            {
                "symbol": "NVDA",
                "verdict": "偏多",
                "one_liner": "趋势延续",
                "priority": 1,
            },
            {
                "symbol": "RB",
                "verdict": "中性",
                "one_liner": "等确认",
                "priority": 3,
                "missing_ack": ["ten_layer"],
            },
        ]
    }

    validated, problems = an.validate_overview(reply, packets)

    assert problems == ()
    assert validated["items"] == [
        {"symbol": "NVDA", "verdict": "偏多", "one_liner": "趋势延续", "priority": 1},
        {"symbol": "RB", "verdict": "中性", "one_liner": "等确认", "priority": 3},
    ]


def test_validate_overview_drops_unknown_duplicate_and_non_mapping() -> None:
    packets = [_full()]
    reply = {
        "items": [
            "junk",
            {"symbol": "NOPE", "verdict": "偏多", "priority": 1},
            {"symbol": "NVDA", "verdict": "偏多", "one_liner": "first", "priority": 2},
            {"symbol": "NVDA", "verdict": "偏空", "one_liner": "dup", "priority": 1},
        ]
    }

    validated, problems = an.validate_overview(reply, packets)

    assert [item["one_liner"] for item in validated["items"]] == ["first"]
    assert "overview.items[0] 不是对象（丢弃）" in problems
    assert "overview: 未知 symbol NOPE（丢弃）" in problems
    assert "overview: NVDA 重复条目（丢弃后续）" in problems


def test_validate_overview_degrades_bad_verdict_and_priority() -> None:
    packets = [_full(), _full("MSFT")]
    reply = {
        "items": [
            {"symbol": "NVDA", "verdict": "看多", "one_liner": "x", "priority": 1},
            {"symbol": "MSFT", "verdict": "偏多", "one_liner": "y", "priority": 9},
        ]
    }

    validated, problems = an.validate_overview(reply, packets)

    assert [item["verdict"] for item in validated["items"]] == [
        an.VERDICT_UNKNOWN,
        an.VERDICT_UNKNOWN,
    ]
    assert validated["items"][1]["priority"] is None
    assert any("verdict 非法" in item for item in problems)
    assert any("priority 非法" in item for item in problems)


def test_validate_overview_requires_missing_ack_and_unknown_when_all_missing() -> None:
    packets = [_bars_only(), _missing()]
    reply = {
        "items": [
            {"symbol": "RB", "verdict": "中性", "one_liner": "x", "priority": 2},
            {"symbol": "ETHUSDT", "verdict": "偏多", "one_liner": "y", "priority": 1},
        ]
    }

    validated, problems = an.validate_overview(reply, packets)

    assert [item["verdict"] for item in validated["items"]] == [
        an.VERDICT_UNKNOWN,
        an.VERDICT_UNKNOWN,
    ]
    assert "RB: missing_ack 未声明缺失块 ten_layer" in problems
    assert any("全缺" in item for item in problems)


def test_validate_overview_accepts_all_missing_with_unknown_and_ack() -> None:
    reply = {
        "items": [
            {
                "symbol": "ETHUSDT",
                "verdict": an.VERDICT_UNKNOWN,
                "one_liner": "无数据",
                "priority": 5,
                "missing_ack": ["bars", "ten_layer"],
            }
        ]
    }

    validated, problems = an.validate_overview(reply, [_missing()])

    assert problems == ()
    assert validated["items"][0]["verdict"] == an.VERDICT_UNKNOWN


def test_validate_overview_rejects_non_array_items() -> None:
    validated, problems = an.validate_overview({"items": "x"}, [_full()])

    assert validated == {"items": []}
    assert problems == ("overview.items 缺失或非数组",)


# -------------------------------------------------------------------- validate_focus


def _focus_item(**overrides: object) -> dict[str, object]:
    item: dict[str, object] = {
        "symbol": "NVDA",
        "verdict": "偏多",
        "thesis": "t",
        "trigger": "g",
        "invalidation": "i",
        "levels": {"entry": 140, "stop": 132.0, "target": 152},
        "confidence": 0.62,
        "missing_ack": ["z", "a"],
    }
    item.update(overrides)
    return item


def test_validate_focus_accepts_fact_prices_and_sorts_missing_ack() -> None:
    validated, problems = an.validate_focus({"items": [_focus_item()]}, [_full()])

    assert problems == ()
    assert validated["items"] == [
        {
            "symbol": "NVDA",
            "verdict": "偏多",
            "thesis": "t",
            "trigger": "g",
            "invalidation": "i",
            "levels": {"entry": 140.0, "stop": 132.0, "target": 152.0},
            "confidence": 0.62,
            "missing_ack": ["a", "z"],
            "bias": "UNKNOWN",
            "bias_basis": [],
            "trigger_structure": "",
            "suggested_tier": None,
            "evidence": [],
            "bias_conflict": False,
            "evidence_checks": [],
        }
    ]


def test_validate_focus_treats_blank_levels_as_absent() -> None:
    item = _focus_item(levels={"entry": "  ", "stop": None, "target": ""})

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    assert problems == ()
    assert validated["items"][0]["levels"] == {
        "entry": None,
        "stop": None,
        "target": None,
    }
    assert validated["items"][0]["verdict"] == "偏多"


def test_validate_focus_accepts_price_within_tolerance() -> None:
    item = _focus_item(levels={"entry": 140.0000001, "stop": 132.0, "target": 152.0})

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    assert problems == ()
    levels = validated["items"][0]["levels"]
    assert isinstance(levels, dict)
    assert levels["entry"] == pytest.approx(140.0)


@pytest.mark.parametrize("bad", [141.0, 140.01, "abc", "141"])
def test_validate_focus_degrades_hallucinated_price(bad: object) -> None:
    item = _focus_item(levels={"entry": bad, "stop": 132.0, "target": 152.0})

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    assert validated["items"][0]["verdict"] == "不确定"
    assert validated["items"][0]["levels"] == {
        "entry": None,
        "stop": None,
        "target": None,
    }
    assert validated["items"][0]["confidence"] is None
    assert any("focus: NVDA levels.entry 不在事实价位集合" in item for item in problems)


def test_validate_focus_accepts_numeric_strings_after_fact_check() -> None:
    item = _focus_item(
        levels={"entry": "140", "stop": " 132.0 ", "target": "152"},
        confidence="0.62",
    )

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    assert problems == ()
    assert validated["items"][0]["levels"] == {
        "entry": 140.0,
        "stop": 132.0,
        "target": 152.0,
    }
    assert validated["items"][0]["confidence"] == CONFIDENCE_062


def test_validate_focus_confidence_out_of_range_clears_only_confidence() -> None:
    item = _focus_item(confidence=1.5)

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    assert validated["items"][0]["confidence"] is None
    assert validated["items"][0]["verdict"] == "偏多"
    assert "focus: NVDA confidence 非法 1.5（置空）" in problems


def test_validate_focus_degrades_illegal_verdict() -> None:
    validated, problems = an.validate_focus(
        {"items": [_focus_item(verdict="看多")]}, [_full()]
    )

    assert validated["items"][0]["verdict"] == "不确定"
    assert "focus: NVDA verdict 非法 '看多'（降级「不确定」）" in problems


def test_validate_focus_degrades_when_missing_ack_absent() -> None:
    item = _focus_item(symbol="RB", missing_ack=[])

    validated, problems = an.validate_focus({"items": [item]}, [_bars_only()])

    assert validated["items"][0]["verdict"] == "不确定"
    assert "RB: missing_ack 未声明缺失块 ten_layer" in problems


def test_validate_focus_all_missing_rejects_verdict_and_levels() -> None:
    item = _focus_item(symbol="ETHUSDT", missing_ack=["bars", "ten_layer"])

    validated, problems = an.validate_focus({"items": [item]}, [_missing()])

    assert validated["items"][0]["verdict"] == "不确定"
    assert any("全缺（bars/ten_layer）却给了结论或价位" in item for item in problems)


def test_validate_focus_all_missing_accepts_honest_unknown() -> None:
    item = _focus_item(
        symbol="ETHUSDT",
        verdict="不确定",
        levels={"entry": None, "stop": None, "target": None},
        confidence=None,
        missing_ack=["bars", "ten_layer"],
    )

    validated, problems = an.validate_focus({"items": [item]}, [_missing()])

    assert problems == ()
    assert validated["items"][0]["verdict"] == "不确定"
    assert validated["items"][0]["missing_ack"] == ["bars", "ten_layer"]


def test_validate_focus_drops_unknown_duplicate_and_non_mapping() -> None:
    reply = {
        "items": [
            3,
            _focus_item(symbol="NOPE"),
            _focus_item(),
            _focus_item(verdict="偏空"),
        ]
    }

    validated, problems = an.validate_focus(reply, [_full()])

    assert len(validated["items"]) == 1
    assert problems == (
        "focus.items[0] 不是对象（丢弃）",
        "focus: 未知 symbol NOPE（丢弃）",
        "focus: NVDA 重复条目（丢弃后续）",
    )


def test_validate_focus_non_array_items() -> None:
    validated, problems = an.validate_focus({"items": None}, [_full()])

    assert validated == {"items": []}
    assert problems == ("focus.items 缺失或非数组",)


# ------------------------------------------------------------------ validate_summary


def test_validate_summary_keeps_strings() -> None:
    validated, problems = an.validate_summary({"observations": ["观察一", " 观察二 "]})

    assert validated == {"observations": ["观察一", "观察二"]}
    assert problems == ()


def test_validate_summary_drops_junk_and_reports() -> None:
    validated, problems = an.validate_summary({"observations": ["a", 3, "  ", None]})

    assert validated == {"observations": ["a"]}
    assert problems == (
        "summary: observations[1] 不是非空字符串（丢弃）",
        "summary: observations[2] 不是非空字符串（丢弃）",
        "summary: observations[3] 不是非空字符串（丢弃）",
    )


def test_validate_summary_truncates_to_max() -> None:
    many = ["a", "b", "c", "d", "e", "f"]
    validated, problems = an.validate_summary({"observations": many})

    assert validated == {"observations": many[: an.MAX_OBSERVATIONS]}
    assert problems == (f"summary: observations 超过 {an.MAX_OBSERVATIONS} 条（截断）",)


@pytest.mark.parametrize("reply", [{}, {"observations": "x"}, {"observations": 3}])
def test_validate_summary_requires_array(reply: dict[str, object]) -> None:
    validated, problems = an.validate_summary(reply)

    assert validated == {"observations": []}
    assert problems == ("summary.observations 缺失或非数组",)


# --------------------------------------------------------------------- build_result


def test_build_result_shape_and_version() -> None:
    result = an.build_result(
        generated_at="2026-12-21T12:00:00Z",
        model="deepseek-chat",
        packets=2,
        overview={"items": []},
        focus={"groups": []},
        summary={"observations": []},
        problems=("p1",),
    )

    assert result == {
        "version": an.RESULT_VERSION,
        "generated_at": "2026-12-21T12:00:00Z",
        "model": "deepseek-chat",
        "prompt_version": an.PROMPT_VERSION,
        "packets": 2,
        "overview": {"items": []},
        "focus": {"groups": []},
        "summary": {"observations": []},
        "problems": ["p1"],
        "web_search": False,
        "searches": 0,
        "citations": [],
    }


# ------------------------------------------------------------------ render_markdown


def _rendered_result() -> dict[str, object]:
    return an.build_result(
        generated_at="2026-12-21T12:00:00Z",
        model="deepseek-chat",
        packets=2,
        overview={
            "items": [
                {
                    "symbol": "NVDA",
                    "verdict": "偏多",
                    "one_liner": "趋势延续",
                    "priority": 1,
                },
                {
                    "symbol": "RB",
                    "verdict": "中性",
                    "one_liner": "等确认",
                    "priority": None,
                },
            ]
        },
        focus={
            "groups": [
                {
                    "asset": "us",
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
                },
                {"asset": "commodity", "items": [], "error": "DataSourceError: boom"},
            ]
        },
        summary={"observations": ["观察一", "观察二"]},
        problems=["focus: RB 示例问题"],
    )


def test_render_markdown_golden() -> None:
    text = an.render_markdown(_rendered_result())

    expected = "\n".join(
        [
            "# DeepSeek 叙事 · 2026-12-21",
            "",
            "- 生成时间（UTC）：2026-12-21T12:00:00Z",
            f"- 模型：deepseek-chat · prompt v{an.PROMPT_VERSION} · 输入包：2",
            "- 说明：AI 在 packet 数据与联网证据内叙事；程序判定（decision / gate / tier）未被改写。",
            "",
            "## 一、概览",
            "",
            "| symbol | verdict | priority | 一句话 |",
            "|---|---|---|---|",
            "| NVDA | 偏多 | 1 | 趋势延续 |",
            "| RB | 中性 | - | 等确认 |",
            "",
            "## 二、重点",
            "",
            "### us",
            "",
            "#### NVDA · 偏多 · 置信度 0.62",
            "- thesis：论点",
            "- trigger：触发",
            "- invalidation：失效",
            "- levels：入场 140 / 止损 - / 目标 152",
            "- missing_ack：-",
            "",
            "### commodity",
            "",
            "- 错误：DataSourceError: boom",
            "",
            "## 三、跨品种观察",
            "",
            "- 观察一",
            "- 观察二",
            "",
            "## 四、校验问题（1）",
            "",
            "- focus: RB 示例问题",
            "",
            "## 五、口径与免责",
            "",
            *[f"- {note}" for note in an.NARRATIVE_NOTES],
        ]
    )
    assert text == expected


def test_render_markdown_empty_sections_use_placeholder() -> None:
    result = an.build_result(
        generated_at="2026-12-21T12:00:00Z",
        model="m",
        packets=0,
        overview={"items": []},
        focus={"groups": []},
        summary={"observations": []},
        problems=(),
    )

    text = an.render_markdown(result)

    expected = "\n".join(
        [
            "# DeepSeek 叙事 · 2026-12-21",
            "",
            f"- 生成时间（UTC）：{STAMP}",
            f"- 模型：m · prompt v{an.PROMPT_VERSION} · 输入包：0",
            "- 说明：AI 在 packet 数据与联网证据内叙事；程序判定（decision / gate / tier）未被改写。",
            "",
            "## 一、概览",
            "",
            an.EMPTY,
            "",
            "## 二、重点",
            "",
            an.EMPTY,
            "",
            "## 三、跨品种观察",
            "",
            an.EMPTY,
            "",
            "## 四、校验问题（0）",
            "",
            an.EMPTY,
            "",
            "## 五、口径与免责",
            "",
            *[f"- {note}" for note in an.NARRATIVE_NOTES],
        ]
    )
    assert text == expected
    assert text.count(an.EMPTY) == FOUR


def test_render_markdown_error_lines_without_placeholder() -> None:
    result = an.build_result(
        generated_at="2026-12-21T12:00:00Z",
        model="m",
        packets=1,
        overview={"items": [], "error": "boom"},
        focus={"groups": [{"asset": "us", "items": [], "error": "down"}]},
        summary={"observations": [], "error": "timeout"},
        problems=(),
    )

    text = an.render_markdown(result)

    assert "- 错误：boom" in text
    assert "- 错误：down" in text
    assert "- 错误：timeout" in text
    assert text.count(an.EMPTY) == 1


def test_render_markdown_placeholder_for_empty_group_without_error() -> None:
    result = an.build_result(
        generated_at="2026-12-21T12:00:00Z",
        model="m",
        packets=1,
        overview={"items": []},
        focus={"groups": [{"asset": "us", "items": []}]},
        summary={"observations": []},
        problems=(),
    )

    text = an.render_markdown(result)

    assert f"### us\n\n{an.EMPTY}\n" in text


# ------------------------------------------------------------------ golden prompts


def test_prompt_constants_are_pinned() -> None:
    assert an.SYSTEM_PROMPT == (
        "你是纪律执行的分析助手：以用户给出的 JSON 事实为基线输出结论，不编造任何事实里没有的价格或数据。"
        "需要时可用联网搜索补充实时数据（清算热图、资金费率、持仓、新闻等），但外部事实必须在 evidence 里给出 http(s) 来源 URL，"
        "正文引用外部数字须能追溯到该 URL；程序数据的数值以 JSON 为准。"
        "不改变程序结论（decision / gate_status / tier 只可引用，不可改写），suggested_tier 只是建议档位。"
        "缺失字段必须原样声明为 MISSING。只输出一个 JSON 对象（可用 json 代码块包裹），不要输出其它文字。"
    )
    assert an.NARRATIVE_NOTES == (
        "AI 在 packet 数据与联网证据内叙事，不构成买卖建议；程序判定（decision / gate_status / tier）未被改写。",
        "AI 可联网补充实时数据：外部事实必须带 http(s) 来源 URL（无来源的外部数字被丢弃）；suggested_tier 只是建议档位。",
        "价位只允许引用 packet 里出现过的数字（硬校验；违规条目已降级为「不确定」）。",
        "缺失层必须原样声明（MISSING / data_gaps），不脑补。",
    )
    assert an.VERDICTS == ("偏多", "偏空", "中性", "不确定")
    assert an.FOCUS_TIERS == ("TRADE", "NEED_CONFIRM", "WAIT")
    assert an.PRICE_KEYS == ("entry", "stop", "target")
    assert an.BAR_KEYS == ("date", "open", "high", "low", "close", "volume")
    assert an.STATS_KEYS == (
        "last_close",
        "change_pct",
        "period_high",
        "period_low",
        "avg_volume",
    )
    assert an.TEN_KEYS == (
        "tier",
        "decision",
        "direction",
        "entry",
        "stop_loss",
        "take_profit",
        "reward_risk",
        "gate_status",
        "gate_reason",
        "data_gaps",
        "error",
        "reasoning",
        "flow",
        "fragility",
        "liquidations",
    )
    assert an.FOCUS_LIMIT == EXPECTED_FOCUS_LIMIT
    assert an.TAIL_ROWS == EXPECTED_TAIL_ROWS
    assert (an.MIN_PRIORITY, an.MAX_PRIORITY) == EXPECTED_PRIORITY_RANGE
    assert (an.MIN_CONFIDENCE, an.MAX_CONFIDENCE) == EXPECTED_CONFIDENCE_RANGE
    assert (an.SUMMARY_MIN_OBSERVATIONS, an.MAX_OBSERVATIONS) == EXPECTED_OBSERVATIONS
    assert an.EMPTY == "（无）"
    assert an.DASH == "-"


def test_overview_prompt_golden() -> None:
    messages = an.build_overview_prompt([_full()])

    rows = [an.compact_row(_full())]
    body = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    expected_user = (
        "下面是品种池每品种一行的紧凑事实（JSON 数组；缺失是 MISSING）：\n"
        f"{body}\n"
        "\n"
        "请对每个 symbol 给出：verdict（只能取 偏多 / 偏空 / 中性 / 不确定）、"
        "one_liner（≤40 字）、priority（1–5，1 最优先）。\n"
        "每条必须带 missing_ack（数组）：把该品种 data_gaps 里的名字原样列出；data_gaps 为空给空数组。\n"
        '只输出 JSON：{"items":[{"symbol":"…","verdict":"…","one_liner":"…",'
        '"priority":1,"missing_ack":[]}]}'
    )
    assert messages == [
        {"role": "system", "content": an.SYSTEM_PROMPT},
        {"role": "user", "content": expected_user},
    ]


def test_focus_prompt_golden() -> None:
    messages = an.build_focus_prompt("us", [_full()])

    payload = [an._focus_payload(_full())]
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    expected_user = (
        "资产类：us。下面是候选品种的详细事实"
        "（stats、末 5 根日线、ten_layer 要点、data_gaps）：\n"
        f"{body}\n"
        "\n"
        "逐条输出：verdict（偏多 / 偏空 / 中性 / 不确定）、thesis（≤120 字）、"
        "trigger（≤60 字）、invalidation（≤60 字）、\n"
        "levels：{entry, stop, target}——只能填上面事实里出现过的价位，否则留空字符串；禁止新造数字；\n"
        "confidence（0–1）；missing_ack（数组：该品种 data_gaps 原样列出）。\n"
        "另加：bias（LONG / SHORT / NEUTRAL / UNKNOWN；方向倾斜，仅观察）、"
        "bias_basis（数组 ≤3 条：引用上面字段或层标签，如 layer_3_fuel=down_side_heavy）、\n"
        "trigger_structure（≤60 字：结构确认，如「放量跌破 X 后回抽不过 Y」；没有给空字符串）、"
        "suggested_tier（TRADE / NEED_CONFIRM / WAIT / NO_TRADE 或空字符串；建议档位，不是程序判定）、\n"
        "联网要求：对每个重点品种**先用联网搜索**核对上面没有的三件事——① 财报 / 评级 / 指引、"
        "② 期权隐含波动与 Put-Call、③ 最近 24h 重大消息；**查不到就把该条 evidence 留空、不要编数字**；\n"
        'evidence（数组：[{"url":"https://…","title":"…"}]：只放你实际检索到的 http(s) 来源；没有给空数组）。\n'
        '只输出 JSON：{"items":[{"symbol":"…","verdict":"…","thesis":"…","trigger":"…",'
        '"invalidation":"…","levels":{"entry":"","stop":"","target":""},'
        '"confidence":0.5,"missing_ack":[],"bias":"UNKNOWN","bias_basis":[],'
        '"trigger_structure":"","suggested_tier":"","evidence":[]}]}'
    )
    assert messages == [
        {"role": "system", "content": an.SYSTEM_PROMPT},
        {"role": "user", "content": expected_user},
    ]


def test_render_markdown_separates_items_with_blank_line() -> None:
    item: dict[str, object] = {
        "symbol": "NVDA",
        "verdict": "偏多",
        "thesis": "t",
        "trigger": "g",
        "invalidation": "i",
        "levels": {"entry": None, "stop": None, "target": None},
        "confidence": None,
        "missing_ack": [],
    }
    result = an.build_result(
        generated_at="2026-12-21T12:00:00Z",
        model="m",
        packets=2,
        overview={"items": []},
        focus={"groups": [{"asset": "us", "items": [item, item]}]},
        summary={"observations": []},
        problems=(),
    )

    text = an.render_markdown(result)

    assert text.count("#### NVDA · 偏多 · 置信度 -") == TWO
    assert "- missing_ack：-\n\n#### NVDA" in text


def test_summary_prompt_golden() -> None:
    overview_items = [
        {"symbol": "NVDA", "verdict": "偏多", "priority": 1, "one_liner": "一句话"}
    ]
    focus_items = [{"symbol": "NVDA", "verdict": "偏多", "thesis": "论点"}]

    messages = an.build_summary_prompt(overview_items, focus_items)

    payload = {
        "overview": [
            {
                "symbol": "NVDA",
                "verdict": "偏多",
                "priority": 1,
                "one_liner": "一句话",
            }
        ],
        "focus": [{"symbol": "NVDA", "verdict": "偏多", "thesis": "论点"}],
    }
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    expected_user = (
        "下面是全部品种的概览结论与重点结论的摘要（JSON）：\n"
        f"{body}\n"
        "\n"
        f"请给出 {an.SUMMARY_MIN_OBSERVATIONS}–{an.MAX_OBSERVATIONS} 条跨品种结构性观察"
        "（每条 ≤80 字），只基于上面摘要，不得引入新数字。\n"
        '只输出 JSON：{"observations":["…"]}'
    )
    assert messages == [
        {"role": "system", "content": an.SYSTEM_PROMPT},
        {"role": "user", "content": expected_user},
    ]


def test_focus_payload_full_equality() -> None:
    assert an._focus_payload(_full()) == {
        "asset": "us",
        "symbol": "NVDA",
        "bars_status": "OK",
        "stats": {
            "last_close": 115.0,
            "change_pct": 9.5,
            "period_high": 120.0,
            "period_low": 90.0,
            "avg_volume": 1500.0,
        },
        "tail": [ROW_A, ROW_B],
        "ten_layer": {
            "tier": "WAIT",
            "decision": "WAIT_CONFIRMATION",
            "direction": "LONG",
            "entry": 140.0,
            "stop_loss": 132.0,
            "take_profit": 152.0,
            "reward_risk": 1.5,
            "gate_status": "APPROVE",
            "gate_reason": "APPROVED",
            "data_gaps": ["macro"],
            "error": None,
            "reasoning": {"layer_0_trend": "UP"},
            "flow": None,
            "fragility": None,
            "liquidations": None,
        },
        "data_gaps": [],
    }


def test_focus_payload_without_ten_layer_and_bad_tail_rows() -> None:
    packet = {
        "asset": "commodity",
        "symbol": "RB",
        "bars": {
            "status": "GAPS",
            "tail": ["junk", ROW_A],
            "stats": {"change_pct": 1.0},
        },
        "ten_layer": an.MISSING,
        "data_gaps": ["ten_layer"],
    }

    payload = an._focus_payload(packet)

    assert payload["tail"] == [ROW_A]
    assert payload["ten_layer"] == an.MISSING
    assert payload["stats"] == {
        "last_close": None,
        "change_pct": 1.0,
        "period_high": None,
        "period_low": None,
        "avg_volume": None,
    }
    assert payload["data_gaps"] == ["ten_layer"]


# ------------------------------------------------------------- helper edge cases


def test_mapping_and_sequence_helpers() -> None:
    assert an._mapping({"a": 1}) == {"a": 1}
    assert an._mapping([]) == {}
    assert an._mapping(None) == {}
    assert an._sequence([1, 2]) == [1, 2]
    assert an._sequence("abc") == ()
    assert an._sequence(b"abc") == ()
    assert an._sequence(None) == ()


def test_text_helper_edges() -> None:
    assert an._text(None) == "-"
    assert an._text("  x ") == "x"
    assert an._text("   ") == "-"
    assert an._text(5) == "5"
    assert an._text(0) == "0"


def test_number_helper_edges() -> None:
    for raw, expected in NUMBER_CASES:
        assert an._number(raw) == expected


def test_gap_names_coerces_and_defaults() -> None:
    assert an._gap_names({"data_gaps": ["a", 1]}) == ("a", "1")
    assert an._gap_names({}) == ()


def test_price_matches_tolerance() -> None:
    prices = frozenset({100.0})

    assert an._price_matches(100.0, prices) is True
    assert an._price_matches(100.0000001, prices) is True
    assert an._price_matches(100.01, prices) is False
    assert an._price_matches(0.0, frozenset({-1.0})) is False
    # 边界：price=0.0 ⇒ 容差 = PRICE_TOLERANCE × max(1.0, 0.0) = 1e-6，正好取等号算命中
    assert an._price_matches(1e-6, frozenset({0.0})) is True
    # 容差下限是 1.0 倍（不是 2.0 倍）：price=1.0 时 1.5e-6 已超出
    assert an._price_matches(1.0 + 1.5e-6, frozenset({1.0})) is False


def test_is_focus_excludes_bars_without_status_key() -> None:
    packet = {
        "asset": "us",
        "symbol": "NVDA",
        "bars": {},
        "ten_layer": an.MISSING,
        "data_gaps": ["ten_layer"],
    }

    assert an._is_focus(packet) is False
    assert an.select_focus([packet]) == ()


def test_select_focus_missing_change_sorts_last_without_raising() -> None:
    no_change = {
        "asset": "us",
        "symbol": "A",
        "bars": {"status": "GAPS", "stats": {}},
        "ten_layer": an.MISSING,
        "data_gaps": ["ten_layer"],
    }
    small = {
        "asset": "us",
        "symbol": "B",
        "bars": {"status": "GAPS", "stats": {"change_pct": 0.5}},
        "ten_layer": an.MISSING,
        "data_gaps": ["ten_layer"],
    }
    big = {
        "asset": "us",
        "symbol": "C",
        "bars": {"status": "GAPS", "stats": {"change_pct": -2.0}},
        "ten_layer": an.MISSING,
        "data_gaps": ["ten_layer"],
    }

    ordered = an.select_focus([no_change, small, big])

    assert [packet["symbol"] for packet in ordered] == ["C", "B", "A"]


def test_overview_prompt_keeps_non_ascii_symbols_unescaped() -> None:
    packet = {
        "asset": "commodity",
        "symbol": "沪金主连",
        "bars": {"status": "OK", "stats": {}},
        "ten_layer": an.MISSING,
        "data_gaps": ["ten_layer"],
    }

    user = an.build_overview_prompt([packet])[1]["content"]

    assert '"symbol":"沪金主连"' in user
    assert "\\u6caa" not in user


# ---------------------------------------------------------- 变异对抗（卡 9-31 §8.4）


def test_both_missing_checks_bars_status_and_ten_layer() -> None:
    no_status = {"bars": {}, "ten_layer": an.MISSING}
    ten_present = {"bars": {"status": an.MISSING}, "ten_layer": _ten()}

    assert an._both_missing(no_status) is True
    assert an._both_missing(ten_present) is False
    assert an._both_missing(_missing()) is True
    assert an._both_missing(_full()) is False


@pytest.mark.parametrize("value", [0.0, 1.0])
def test_confidence_accepts_inclusive_bounds(value: float) -> None:
    problems: list[str] = []

    assert an._confidence(value, symbol="NVDA", problems=problems) == value
    assert problems == []


def test_levels_helper_normalizes_and_flags_hallucination() -> None:
    clean: list[str] = []
    out, hallucinated = an._levels(
        {"entry": 140.0, "stop": None, "target": "  "},
        symbol="NVDA",
        prices=frozenset({140.0}),
        problems=clean,
    )

    assert out == {"entry": 140.0, "stop": None, "target": None}
    assert hallucinated is False
    assert clean == []

    flagged: list[str] = []
    degraded, hallucinated = an._levels(
        {"entry": 141.0, "stop": 132.0, "target": 152.0},
        symbol="NVDA",
        prices=frozenset({132.0, 152.0}),
        problems=flagged,
    )

    assert degraded == {"entry": None, "stop": 132.0, "target": 152.0}
    assert hallucinated is True
    assert flagged == [
        "focus: NVDA levels.entry 不在事实价位集合（141.0）→ 降级「不确定」"
    ]


def test_join_helper_formats_items() -> None:
    assert an._join(["a", "b"]) == "a, b"
    assert an._join(["only"]) == "only"
    assert an._join([]) == "-"
    assert an._join(None) == "-"


def test_focus_key_orders_ten_layer_first_and_breaks_ties_by_symbol() -> None:
    assert an._focus_key(_full("AAA", change=9.5)) == (0, -9.5, "AAA")
    assert an._focus_key(_bars_only("RB", change=-4.0)) == (1, -4.0, "RB")

    reversed_packets = [_full("BBB", change=2.0), _full("AAA", change=-2.0)]

    assert [packet["symbol"] for packet in an.select_focus(reversed_packets)] == [
        "AAA",
        "BBB",
    ]


def test_absent_bars_status_falls_back_to_missing() -> None:
    packet = {
        "asset": "us",
        "symbol": "NVDA",
        "bars": {},
        "ten_layer": an.MISSING,
        "data_gaps": ["bars"],
    }

    assert an.compact_row(packet)["bars_status"] == an.MISSING
    assert an._focus_payload(packet)["bars_status"] == an.MISSING


def test_parse_reply_handles_nested_object_and_trailing_char() -> None:
    assert an.parse_reply('前缀 {"a": {"b": 1}} 后缀') == {"a": {"b": 1}}
    assert an.parse_reply('前缀 {"a": 3}x后缀') == {"a": 3}


def test_validate_overview_duplicate_does_not_stop_later_symbols() -> None:
    reply = {
        "items": [
            {"symbol": "NVDA", "verdict": "偏多", "one_liner": "first", "priority": 2},
            {"symbol": "NVDA", "verdict": "偏空", "one_liner": "dup", "priority": 1},
            {"symbol": "MSFT", "verdict": "偏空", "one_liner": "later", "priority": 1},
        ]
    }

    validated, problems = an.validate_overview(reply, [_full(), _full("MSFT")])

    assert [item["symbol"] for item in validated["items"]] == ["NVDA", "MSFT"]
    assert "overview: NVDA 重复条目（丢弃后续）" in problems


def test_validate_focus_duplicate_does_not_stop_later_symbols() -> None:
    reply = {
        "items": [
            _focus_item(),
            _focus_item(verdict="偏空"),
            _focus_item(symbol="MSFT"),
        ]
    }

    validated, problems = an.validate_focus(reply, [_full(), _full("MSFT")])

    assert [item["symbol"] for item in validated["items"]] == ["NVDA", "MSFT"]
    assert "focus: NVDA 重复条目（丢弃后续）" in problems


@pytest.mark.parametrize("priority", [True, False, 2.5, "1", None])
def test_validate_overview_rejects_non_int_priority(priority: object) -> None:
    reply = {
        "items": [
            {
                "symbol": "NVDA",
                "verdict": "偏多",
                "one_liner": "x",
                "priority": priority,
            }
        ]
    }

    validated, problems = an.validate_overview(reply, [_full()])

    assert validated["items"][0]["priority"] is None
    assert validated["items"][0]["verdict"] == an.VERDICT_UNKNOWN
    assert any("priority 非法" in item for item in problems)


def test_validate_summary_accepts_exact_max_without_truncating() -> None:
    exact = [f"obs{index}" for index in range(an.MAX_OBSERVATIONS)]

    validated, problems = an.validate_summary({"observations": exact})

    assert validated == {"observations": exact}
    assert problems == ()


def test_focus_prompt_keeps_non_ascii_unescaped() -> None:
    packet = {
        **_full("沪金主连", "commodity"),
        "ten_layer": _ten(reasoning={"layer_0_trend": "上行"}),
    }

    user = an.build_focus_prompt("commodity", [packet])[1]["content"]

    assert '"symbol":"沪金主连"' in user
    assert "上行" in user
    assert "\\u6caa" not in user


def test_render_markdown_keeps_rendering_groups_after_empty_one() -> None:
    item: dict[str, object] = {
        "symbol": "NVDA",
        "verdict": "偏多",
        "thesis": "论点",
        "trigger": "触发",
        "invalidation": "失效",
        "levels": {"entry": 140.0, "stop": 132.0, "target": 152.0},
        "confidence": 0.62,
        "missing_ack": ["bars", "ten_layer"],
    }
    result = an.build_result(
        generated_at=STAMP,
        model="m",
        packets=2,
        overview={"items": []},
        focus={
            "groups": [
                {"asset": "us", "items": [], "error": "down"},
                {"asset": "commodity", "items": [item]},
            ]
        },
        summary={"observations": []},
        problems=(),
    )

    text = an.render_markdown(result)

    assert "### us\n\n- 错误：down\n" in text
    assert "### commodity\n" in text
    assert "#### NVDA · 偏多 · 置信度 0.62" in text
    assert "- levels：入场 140 / 止损 132 / 目标 152" in text
    assert "- missing_ack：bars, ten_layer" in text


# ------------------------------------------------------ 卡 9-34：分级触发


def test_local_day_uses_beijing_offset() -> None:
    assert (
        an.local_day(datetime(2026, 12, 21, 15, 59, tzinfo=timezone.utc))
        == "2026-12-21"
    )
    assert (
        an.local_day(datetime(2026, 12, 21, 16, 0, tzinfo=timezone.utc)) == "2026-12-22"
    )


def test_classify_packets_splits_focus_and_skipped() -> None:
    packets = [_full("AAA"), _missing("ETHUSDT"), _bars_only("RB"), _missing("DOTUSDT")]

    focus, skipped = an.classify_packets(packets)

    assert [packet["symbol"] for packet in focus] == ["AAA", "RB"]
    assert [packet["symbol"] for packet in skipped] == ["ETHUSDT", "DOTUSDT"]


def test_classify_packets_respects_limit() -> None:
    packets = [_full("AAA"), _full("BBB"), _full("CCC")]

    focus, skipped = an.classify_packets(packets, limit=1)

    assert [packet["symbol"] for packet in focus] == ["AAA"]
    assert [packet["symbol"] for packet in skipped] == ["BBB", "CCC"]


def test_classify_packets_all_missing_gives_empty_focus() -> None:
    focus, skipped = an.classify_packets([_missing("ETHUSDT")])

    assert focus == ()
    assert len(skipped) == 1


def test_render_table_golden_rows() -> None:
    lines = an.render_table([_full("NVDA"), _missing("ETHUSDT")])

    assert lines[0] == an.TABLE_HEADER
    assert lines[1] == an.TABLE_RULE
    assert lines[2] == (
        "| NVDA | us | OK | 115 | 9.5 | WAIT | WAIT_CONFIRMATION | APPROVE | - |"
    )
    # 卡 9-45：`ten_layer` 与 bars 全缺 → 不进表，只在表尾留一行计数
    assert lines[3] == "> 已略过 1 个不适做品种（MISSING 1）"
    assert len(lines) == TABLE_WITH_MISSING_LINES


def test_focus_batch_prompt_carries_every_packet_and_asset() -> None:
    messages = an.build_focus_batch_prompt([_full("NVDA"), _bars_only("RB")])

    assert messages[0] == {"role": "system", "content": an.SYSTEM_PROMPT}
    user = messages[1]["content"]
    assert user.startswith(
        "下面是**重点候选**品种的详细事实（可跨多个资产类；每条自带 asset；"
    )
    assert f"末 {an.TAIL_ROWS} 根日线" in user
    assert "extra_ignored" not in user
    payload = json.loads(user.splitlines()[1])
    assert [row["symbol"] for row in payload] == ["NVDA", "RB"]
    assert [row["asset"] for row in payload] == ["us", "commodity"]


def test_focus_batch_prompt_golden() -> None:
    packet = _full("沪金主连", "commodity")
    messages = an.build_focus_batch_prompt([packet])

    payload = [an._focus_payload(packet)]
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    expected_user = (
        "下面是**重点候选**品种的详细事实（可跨多个资产类；每条自带 asset；"
        f"stats、末 {an.TAIL_ROWS} 根日线、ten_layer 要点、data_gaps）：\n"
        f"{body}\n"
        "\n"
        "逐条输出：verdict（偏多 / 偏空 / 中性 / 不确定）、thesis（≤120 字）、"
        "trigger（≤60 字）、invalidation（≤60 字）、\n"
        "levels：{entry, stop, target}——只能填上面事实里出现过的价位，否则留空字符串；禁止新造数字；\n"
        "confidence（0–1）；missing_ack（数组：该品种 data_gaps 原样列出）。\n"
        "另加：bias（LONG / SHORT / NEUTRAL / UNKNOWN；方向倾斜，仅观察）、"
        "bias_basis（数组 ≤3 条：引用上面字段或层标签，如 layer_3_fuel=down_side_heavy）、\n"
        "trigger_structure（≤60 字：结构确认，如「放量跌破 X 后回抽不过 Y」；没有给空字符串）、"
        "suggested_tier（TRADE / NEED_CONFIRM / WAIT / NO_TRADE 或空字符串；建议档位，不是程序判定）、\n"
        "联网要求：对每个重点品种**先用联网搜索**核对上面没有的三件事——① 交易所仓单 / 库存（含增减）、"
        "② 现货基差 / 月差 / 期限结构（contango / backwardation）、③ 最近 24h 政策 / 供需 / 开工消息；"
        "**查不到就把该条 evidence 留空、不要编数字**；\n"
        'evidence（数组：[{"url":"https://…","title":"…"}]：只放你实际检索到的 http(s) 来源；没有给空数组）。\n'
        '只输出 JSON：{"items":[{"symbol":"…","verdict":"…","thesis":"…","trigger":"…",'
        '"invalidation":"…","levels":{"entry":"","stop":"","target":""},'
        '"confidence":0.5,"missing_ack":[],"bias":"UNKNOWN","bias_basis":[],'
        '"trigger_structure":"","suggested_tier":"","evidence":[]}]}'
    )
    assert messages == [
        {"role": "system", "content": an.SYSTEM_PROMPT},
        {"role": "user", "content": expected_user},
    ]


def test_call_budget_spend_and_round_trip() -> None:
    state = an.CallBudget(day="2026-12-22")

    spent = an.spend_call(state, symbols=["NVDA", "RB"], stamp="2026-12-22T00:50:00Z")

    assert spent.calls == 1
    assert dict(spent.symbols) == {
        "NVDA": "2026-12-22T00:50:00Z",
        "RB": "2026-12-22T00:50:00Z",
    }
    text = an.dump_call_budget(spent)
    assert text == "\n".join(
        [
            "{",
            '  "calls": 1,',
            '  "day": "2026-12-22",',
            '  "symbols": {',
            '    "NVDA": "2026-12-22T00:50:00Z",',
            '    "RB": "2026-12-22T00:50:00Z"',
            "  },",
            '  "version": 1',
            "}",
        ]
    )
    assert an.parse_call_budget(text, day="2026-12-22") == spent
    # 同品种再送：时间戳保持首次（每品种每天 ≤1 次）
    again = an.spend_call(spent, symbols=["NVDA"], stamp="2026-12-22T05:00:00Z")
    assert dict(again.symbols)["NVDA"] == "2026-12-22T00:50:00Z"
    assert again.calls == TWO


def test_call_budget_parse_guards_fall_back_to_empty() -> None:
    day = "2026-12-22"

    assert an.parse_call_budget("{not json", day=day) == an.CallBudget(day=day)
    assert an.parse_call_budget("[]", day=day) == an.CallBudget(day=day)
    assert an.parse_call_budget('{"day": "2026-12-21", "calls": 1}', day=day) == (
        an.CallBudget(day=day)
    )
    assert an.parse_call_budget('{"day": "2026-12-22", "calls": -1}', day=day) == (
        an.CallBudget(day=day)
    )
    assert an.parse_call_budget('{"day": "2026-12-22", "calls": true}', day=day) == (
        an.CallBudget(day=day)
    )
    loose = an.parse_call_budget(
        '{"day": "2026-12-22", "calls": 1, "symbols": "x"}', day=day
    )
    assert loose == an.CallBudget(day=day, calls=1)
    zero = an.parse_call_budget(
        '{"day": "2026-12-22", "calls": 0, "symbols": {"NVDA": "t"}}', day=day
    )
    assert zero == an.CallBudget(day=day, calls=0, symbols=(("NVDA", "t"),))


def test_budget_allows_respects_limit() -> None:
    assert an.budget_allows(an.CallBudget(day="d", calls=1)) is True
    assert an.budget_allows(an.CallBudget(day="d", calls=2)) is False
    assert an.budget_allows(an.CallBudget(day="d", calls=2), budget=3) is True
    assert an.DAILY_CALL_BUDGET == TWO


def _focus_result(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "generated_at": STAMP,
        "model": "deepseek-chat",
        "packets": TWO,
        "table": an.render_table([_full("NVDA"), _missing("ETHUSDT")]),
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
        "problems": ("p1",),
        "called": 1,
        "skipped": ["ETHUSDT"],
        "skipped_budget": [],
        "reason": None,
    }
    base.update(overrides)
    return an.build_focus_result(**base)  # type: ignore[arg-type]  # reason: overrides 在测试里按关键字透传


def test_focus_result_shape_is_pinned() -> None:
    result = an.build_focus_result(
        generated_at=STAMP,
        model="deepseek-chat",
        packets=TWO,
        table=("| a |",),
        focus={"items": [{"symbol": "NVDA"}], "error": None},
        summary={"observations": ["观察"], "error": None},
        problems=("p",),
        called=1,
        skipped=["ETHUSDT"],
        skipped_budget=["RB"],
        reason="budget_exhausted",
    )

    assert result == {
        "version": an.RESULT_VERSION,
        "generated_at": STAMP,
        "model": "deepseek-chat",
        "prompt_version": an.PROMPT_VERSION,
        "mode": an.MODE_FOCUS,
        "packets": TWO,
        "called": 1,
        "reason": "budget_exhausted",
        "skipped": ["ETHUSDT"],
        "skipped_budget": ["RB"],
        "table": ["| a |"],
        "focus": {"items": [{"symbol": "NVDA"}], "error": None},
        "summary": {"observations": ["观察"], "error": None},
        "problems": ["p"],
        "web_search": False,
        "searches": 0,
        "citations": [],
    }


def test_focus_mode_render_sections_exact() -> None:
    items: list[dict[str, object]] = [
        {
            "symbol": "NVDA",
            "verdict": "偏多",
            "thesis": "t1",
            "trigger": "g1",
            "invalidation": "i1",
            "levels": {"entry": 140.0, "stop": None, "target": 152.0},
            "confidence": 0.62,
            "missing_ack": [],
        },
        {
            "symbol": "RB",
            "verdict": "中性",
            "thesis": "t2",
            "trigger": "g2",
            "invalidation": "i2",
            "levels": {"entry": None, "stop": None, "target": None},
            "confidence": None,
            "missing_ack": ["ten_layer"],
        },
    ]
    result = _focus_result(
        table=("| h |",),
        focus={"items": items, "error": None},
        summary={"observations": [], "error": None},
        problems=(),
        called=2,
        skipped=[],
        skipped_budget=[],
        reason=None,
    )

    lines = an.render_markdown(result).splitlines()

    start = lines.index("## 一、全品种规则概览（0 token，确定性）")
    assert lines[start : start + 5] == [
        "## 一、全品种规则概览（0 token，确定性）",
        "",
        "| h |",
        "",
        "- AI 调用：2 次（预算 ≤2 次/天） · 未送 AI（数据缺失）：0 个",
    ]
    focus_start = lines.index("## 二、重点（AI 叙事）")
    assert lines[focus_start - 1] == ""
    assert lines[focus_start : focus_start + 8] == [
        "## 二、重点（AI 叙事）",
        "",
        "#### NVDA · 偏多 · 置信度 0.62",
        "- thesis：t1",
        "- trigger：g1",
        "- invalidation：i1",
        "- levels：入场 140 / 止损 - / 目标 152",
        "- missing_ack：-",
    ]
    assert lines[focus_start + 8] == ""
    assert lines[focus_start + 9] == "#### RB · 中性 · 置信度 -"
    tail_start = lines.index("## 三、跨品种观察")
    assert lines[tail_start - 1] == ""


def test_focus_result_shape_and_render_markdown() -> None:
    result = _focus_result()

    assert result["mode"] == an.MODE_FOCUS
    assert result["called"] == 1
    assert result["skipped"] == ["ETHUSDT"]
    text = an.render_markdown(result)
    assert text.startswith("# DeepSeek 叙事 · 2026-12-21")
    assert "## 一、全品种规则概览（0 token，确定性）" in text
    assert an.TABLE_HEADER in text
    assert (
        "| NVDA | us | OK | 115 | 9.5 | WAIT | WAIT_CONFIRMATION | APPROVE | - |"
        in text
    )
    assert "- AI 调用：1 次（预算 ≤2 次/天） · 未送 AI（数据缺失）：1 个" in text
    assert "## 二、重点（AI 叙事）" in text
    assert "#### NVDA · 偏多 · 置信度 0.62" in text
    assert "## 三、跨品种观察" in text
    assert "- 观察一" in text
    assert "## 四、校验问题（1）" in text


def test_focus_result_render_shows_reason_budget_and_errors() -> None:
    result = _focus_result(
        table=(),
        focus={"items": [], "error": "DataSourceError: boom"},
        summary={"observations": [], "error": None},
        problems=(),
        called=0,
        skipped=[],
        skipped_budget=["NVDA", "RB"],
        reason="budget_exhausted",
    )

    text = an.render_markdown(result)

    assert f"## 一、全品种规则概览（0 token，确定性）\n\n{an.EMPTY}\n" in text
    assert "- 预算已用尽、本轮未送：NVDA, RB" in text
    assert "- 未调用原因：budget_exhausted" in text
    assert "- 错误：DataSourceError: boom" in text
    assert "## 二、重点（AI 叙事）" in text


def test_focus_result_render_empty_focus_without_error() -> None:
    result = _focus_result(
        focus={"items": [], "error": None},
        summary={"observations": [], "error": None},
        problems=(),
        called=0,
        skipped=["ETHUSDT"],
        reason="no_focus",
    )

    text = an.render_markdown(result)

    lines = text.splitlines()
    start = lines.index("## 二、重点（AI 叙事）")
    assert lines[start : lines.index("## 三、跨品种观察")] == [
        "## 二、重点（AI 叙事）",
        "",
        an.EMPTY,
        "",
    ]
    assert "- 未调用原因：no_focus" in text


# ------------------------------------------------ 卡 9-37：概览分批 chunk / merge


def _row(symbol: str) -> dict[str, object]:
    return {
        "symbol": symbol,
        "verdict": an.VERDICT_UNKNOWN,
        "priority": 1,
        "one_liner": "",
    }


def test_chunk_packets_boundaries() -> None:
    packets = [_row(f"S{index}") for index in range(31)]

    assert an.chunk_packets([], 30) == ()
    assert [len(chunk) for chunk in an.chunk_packets(packets[:30], 30)] == [30]
    assert [len(chunk) for chunk in an.chunk_packets(packets, 30)] == [30, 1]
    assert [len(chunk) for chunk in an.chunk_packets(packets[:3], 1)] == [1, 1, 1]
    assert [row["symbol"] for row in an.chunk_packets(packets, 30)[1]] == ["S30"]
    assert an.chunk_packets(packets, 30)[0][0]["symbol"] == "S0"
    with pytest.raises(ValueError) as error:
        an.chunk_packets(packets, 0)
    assert str(error.value) == "size 必须 ≥ 1"


def test_merge_overview_keeps_first_duplicate_and_orders_problems() -> None:
    first: an.ItemsPayload = {"items": [_row("AAA"), _row("BBB")]}
    second: Mapping[str, object] = {
        "items": [_row("BBB"), "not-a-row", {"symbol": "CCC"}]
    }

    payload, problems = an.merge_overview([(first, ("p1",)), (second, ("p2", "p3"))])

    assert [item["symbol"] for item in payload["items"]] == ["AAA", "BBB", "CCC"]
    assert problems == ("p1", "p2", "p3")
    assert payload["items"][1] == _row("BBB")


# ------------------------------------------------------ 卡 9-45：只呈现可做档

TABLE_WITH_MISSING_LINES = 4  # 表头 + 分隔 + 1 行可做档 + 1 行计数


def _variant(
    packet: Mapping[str, Any], *, asset: str | None = None, tier: str | None = None
) -> dict[str, Any]:
    """深拷贝一份 packet，按需改 `asset` / `ten_layer.tier`（构造 NO_TRADE / ERROR 行）。"""
    copy = cast("dict[str, Any]", json.loads(json.dumps(packet)))
    if asset is not None:
        copy["asset"] = asset
    if tier is not None:
        copy["ten_layer"]["tier"] = tier
    return copy


def _rows(lines: tuple[str, ...]) -> list[str]:
    return [line.split("|")[1].strip() for line in lines[2:] if line.startswith("|")]


def test_render_table_drops_unsuitable() -> None:
    """卡 9-45：`NO_TRADE` / `ERROR` 不进规则表，只在表尾一行计数（分档个数）。"""
    packets = [
        _full("NVDA"),
        _variant(_full("AMD"), tier="NO_TRADE"),
        _variant(_full("BTC"), tier="ERROR"),
    ]

    lines = an.render_table(packets)

    assert _rows(lines) == ["NVDA"]
    assert lines[-1].startswith("> ")
    assert "已略过 2 个不适做品种" in lines[-1]
    assert "NO_TRADE 1" in lines[-1] and "ERROR 1" in lines[-1]


def test_whole_class_error_is_counted() -> None:
    """整类 ERROR（该品类全被略过）只在计数行点名品类与个数，不出任何明细行。"""
    packets = [
        _full("NVDA"),
        _variant(_full("HC"), asset="commodity", tier="ERROR"),
        _variant(_full("RB"), asset="commodity", tier="ERROR"),
    ]

    lines = an.render_table(packets)

    assert _rows(lines) == ["NVDA"]
    assert "整类 ERROR：commodity 2" in lines[-1]
    assert not any("HC" in line for line in lines)


def test_speculative_stays_in_table() -> None:
    """卡 9-45 D3（用户拍板）：`WAIT`（含 SPECULATIVE 评级的）仍留在总结表里，不被剔除。"""
    lines = an.render_table([_full("COIN")])

    assert _rows(lines) == ["COIN"]
    assert not lines[-1].startswith("> ")


# ------------------------------------------------ 卡 9-59：方向倾斜 / 证据 / 建议档位


def test_bias_basis_trigger_structure_and_suggested_tier_are_parsed() -> None:
    """新字段按约定归一：bias 枚举、bias_basis ≤3 条非空串、trigger_structure 去空白、tier 枚举。"""
    item = _focus_item(
        bias="SHORT",
        bias_basis=["layer_3_fuel=down_side_heavy", "L0 DOWN", 5, "  ", "a", "b"],
        trigger_structure=" 放量跌破 44468 后回抽不过 45000 ",
        suggested_tier="NEED_CONFIRM",
    )

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    assert problems == ()
    out = validated["items"][0]
    assert out["bias"] == "SHORT"
    assert out["bias_basis"] == ["layer_3_fuel=down_side_heavy", "L0 DOWN", "a"]
    assert out["trigger_structure"] == "放量跌破 44468 后回抽不过 45000"
    assert out["suggested_tier"] == "NEED_CONFIRM"


def test_bias_and_suggested_tier_illegal_values_degrade_with_problems() -> None:
    """非法 bias → UNKNOWN、非法 suggested_tier → None，都记 problems（不猜）。"""
    item = _focus_item(bias="看多", suggested_tier="BUY")

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    out = validated["items"][0]
    assert out["bias"] == "UNKNOWN"
    assert out["suggested_tier"] is None
    assert any("bias 非法" in problem for problem in problems)
    assert any("suggested_tier 非法" in problem for problem in problems)


def test_evidence_keeps_only_http_urls_dedupes_and_caps() -> None:
    """evidence 只收 http(s)、同 url 去重、最多 MAX_EVIDENCE 条；缺 title 给空串。"""
    urls = [{"url": f"https://e{index}.test/x"} for index in range(an.MAX_EVIDENCE + 2)]
    item = _focus_item(
        evidence=[
            {"url": " https://a.test/liq ", "title": " 清算地图 "},
            {"url": "https://a.test/liq", "title": "dup"},
            {"url": "ftp://b.test", "title": "bad"},
            {"title": "no-url"},
            "junk",
            *urls,
        ]
    )

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    assert problems == ()
    evidence = cast(list[dict[str, str]], validated["items"][0]["evidence"])
    assert evidence[0] == {"url": "https://a.test/liq", "title": "清算地图"}
    assert len(evidence) == an.MAX_EVIDENCE
    assert all(entry["url"].startswith("https://") for entry in evidence)


def test_evidence_and_trigger_structure_absent_give_empty_defaults() -> None:
    """旧回复（没有这些字段）→ UNKNOWN / 空数组 / 空串 / None（向后兼容）。"""
    item = _focus_item(evidence="not-a-list", trigger_structure=5)

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    assert problems == ()
    out = validated["items"][0]
    assert out["evidence"] == []
    assert out["trigger_structure"] == ""
    assert out["bias"] == "UNKNOWN"


def test_focus_item_extra_lines_render_only_when_present() -> None:
    """缺省 → 不打印任何新行；有值 → 四行（方向倾斜 / 触发结构 / 建议档位 / 外部证据）。"""
    assert an.focus_item_extra_lines({"symbol": "NVDA"}) == []

    lines = an.focus_item_extra_lines(
        {
            "bias": "SHORT",
            "bias_basis": ["L0 DOWN"],
            "trigger_structure": "放量跌破后回抽不过",
            "suggested_tier": "WAIT",
            "evidence": [
                {"url": "https://a.test"},
                {"url": "https://b.test"},
                {"url": "https://c.test"},
                {"url": "https://d.test"},
            ],
        }
    )

    assert lines[0] == "- 方向倾斜：SHORT（依据：L0 DOWN）"
    assert lines[1] == "- 触发结构：放量跌破后回抽不过"
    assert lines[2] == "- 建议档位：WAIT（AI 建议，程序 tier 未被改写）"
    assert (
        lines[3] == "- 外部证据：4 条（https://a.test, https://b.test, https://c.test）"
    )


def test_render_markdown_adds_network_line_when_web_search_on() -> None:
    """卡 9-59：web_search 为真时头部多一行「联网：开启 · 搜索 N 次 · 引用 M 条」。"""
    result = an.build_result(
        generated_at="2026-12-21T12:00:00Z",
        model="deepseek-flash",
        packets=1,
        overview={"items": []},
        focus={"groups": []},
        summary={"observations": []},
        problems=(),
        web_search=True,
        searches=2,
        citations=[{"url": "https://a.test", "title": "t"}],
    )

    text = an.render_markdown(result)

    assert "- 联网：开启 · 搜索 2 次 · 引用 1 条" in text


# ------------------------------------------- 卡 9-61：外证交叉校验（cross_check_evidence）

CROSS_FLOW: dict[str, object] = {"funding_rate": 0.0005, "long_short_ratio": 2.0}
CROSS_LIQ: dict[str, object] = {
    "events": 3,
    "long_usd": 100.0,
    "short_usd": 300.0,
    "short_share": 0.75,
}


def _cross_packet(**ten: object) -> dict[str, object]:
    """带 flow / liquidations 的 packet（`_bars()` 的 last_close=115.0）。"""
    packet = _full()
    packet["ten_layer"] = {
        **_ten(),
        "flow": CROSS_FLOW,
        "liquidations": CROSS_LIQ,
        **ten,
    }
    return packet


def _evidence_item(title: str, *, thesis: str = "t") -> dict[str, object]:
    return {
        "thesis": thesis,
        "evidence": [{"url": "https://a.test", "title": title}],
    }


@pytest.mark.parametrize(
    ("title", "status"),
    [
        ("资金费率 +0.0078% 偏多", an.CHECK_MATCH),
        ("资金费率 -0.0078% 偏空", an.CHECK_CONFLICT),
        ("8h资金费率约+0.0017%接近中性", an.CHECK_MATCH),
    ],
)
def test_cross_check_funding_compares_sign_only(title: str, status: str) -> None:
    """资金费率只比符号（外部 8h / 我们口径不同，幅度不可比）。"""
    checks = an.cross_check_evidence(_evidence_item(title), _cross_packet())

    assert [check["status"] for check in checks] == [status]


def test_cross_check_funding_unverified_without_program_value() -> None:
    checks = an.cross_check_evidence(
        _evidence_item("资金费率0.0078%"), _cross_packet(flow=None)
    )

    assert checks == [
        {
            "claim": "资金费率 0.0078%",
            "status": an.CHECK_UNVERIFIED,
            "detail": "程序无 funding_rate",
        }
    ]


@pytest.mark.parametrize(
    ("title", "status"),
    [
        ("账户多空比 2.05 偏多拥挤", an.CHECK_MATCH),
        ("多空比 2.90 极度拥挤", an.CHECK_CONFLICT),
    ],
)
def test_cross_check_long_short_ratio_tolerance(title: str, status: str) -> None:
    """多空比：相对差 ≤10% 一致，否则冲突。"""
    checks = an.cross_check_evidence(_evidence_item(title), _cross_packet())

    assert [check["status"] for check in checks] == [status]


@pytest.mark.parametrize(
    ("title", "status"),
    [
        ("24h空单爆仓占 73%", an.CHECK_MATCH),
        ("空单爆仓占 40% 偏空", an.CHECK_CONFLICT),
        ("24h多单强平占 22%", an.CHECK_MATCH),
    ],
)
def test_cross_check_liquidation_share(title: str, status: str) -> None:
    """爆仓占比 ±10pp 内一致；`多单` 用 `1 - short_share`。"""
    checks = an.cross_check_evidence(_evidence_item(title), _cross_packet())

    assert [check["status"] for check in checks] == [status]


def test_cross_check_liquidation_share_unverified_without_local_stats() -> None:
    checks = an.cross_check_evidence(
        _evidence_item("24h空单爆仓占 66%"), _cross_packet(liquidations=None)
    )

    assert checks == [
        {
            "claim": "空单爆仓占 66%",
            "status": an.CHECK_UNVERIFIED,
            "detail": "程序无本地清算统计",
        }
    ]


@pytest.mark.parametrize(
    ("title", "status"),
    [
        ("上方空单清算区 48,600–49,700", an.CHECK_CONFLICT),
        ("阻力 110-120 区间", an.CHECK_UNVERIFIED),
    ],
)
def test_cross_check_price_band_deviation(title: str, status: str) -> None:
    """价位带：离 last_close >40% → 冲突（可疑）；否则未核实。"""
    checks = an.cross_check_evidence(_evidence_item(title), _cross_packet())

    assert [check["status"] for check in checks] == [status]


@pytest.mark.parametrize(
    "title",
    ["2026-12-25 库存数据", "12-14 现货报价", "2026-12 月度报告"],
)
def test_price_band_skips_date_fragments(title: str) -> None:
    """卡 9-67：日期片段（年-月 / 月-日）不算价位带（真跑：LLY 被误报 conflict）。"""
    assert an.cross_check_evidence(_evidence_item(title), _cross_packet()) == []


def test_cross_check_returns_empty_for_unparsable_claims() -> None:
    """解析不到任何数字断言 → 空列表（不猜、不加噪音）。"""
    assert (
        an.cross_check_evidence(_evidence_item("市场情绪偏谨慎"), _cross_packet()) == []
    )
    assert an.cross_check_evidence({"symbol": "NVDA"}, _cross_packet()) == []


def test_cross_check_caps_number_of_checks() -> None:
    """断言再多也只留 `MAX_EVIDENCE_CHECKS` 条。"""
    title = "资金费率+0.0078% 多空比 2.0 空单爆仓占 73% 阻力 110-120 支撑 100-105"

    checks = an.cross_check_evidence(_evidence_item(title), _cross_packet())

    assert len(checks) == an.MAX_EVIDENCE_CHECKS


def test_validate_focus_attaches_evidence_checks_and_records_conflict() -> None:
    """`validate_focus` 落 `evidence_checks`；冲突记一条 problem（不改 verdict）。"""
    item = _focus_item(
        evidence=[{"url": "https://a.test", "title": "资金费率 -0.0078%"}],
        thesis="t",
    )
    packet = _cross_packet()
    packet["symbol"] = "NVDA"

    validated, problems = an.validate_focus({"items": [item]}, [packet])

    entry = validated["items"][0]
    assert cast(list[dict[str, str]], entry["evidence_checks"])[0]["status"] == (
        an.CHECK_CONFLICT
    )
    assert any("外证与程序数字冲突" in text for text in problems)
    assert entry["verdict"] == "偏多"


def test_focus_item_extra_lines_adds_check_counts_and_conflict_line() -> None:
    """有对账结果 → 外部证据行加「已核 / 冲突 / 未核」，冲突单列 `⚠`。"""
    lines = an.focus_item_extra_lines(
        {
            "evidence": [{"url": "https://a.test", "title": "x"}],
            "evidence_checks": [
                {
                    "claim": "资金费率 -0.0078%",
                    "status": an.CHECK_CONFLICT,
                    "detail": "程序 +0.0500%",
                },
                {
                    "claim": "多空比 2.0",
                    "status": an.CHECK_MATCH,
                    "detail": "程序 2.00",
                },
                {
                    "claim": "空单爆仓占 66%",
                    "status": an.CHECK_UNVERIFIED,
                    "detail": "程序无本地清算统计",
                },
            ],
        }
    )

    assert lines[0] == "- 外部证据：1 条（已核 1 / 冲突 1 / 未核 1）（https://a.test）"
    assert lines[1] == "- ⚠ 外证冲突：资金费率 -0.0078%（程序 +0.0500%）"


# ------------------------------------------- 卡 9-62：bias 与触发结构方向一致性


@pytest.mark.parametrize(
    ("bias", "trigger", "structure", "conflict"),
    [
        ("SHORT", "放量站上62.69", "放量突破62.69后回抽不破", True),
        ("LONG", "跌破60.6", "跌破60.6则转弱", True),
        ("SHORT", "跌破60.6", "跌破60.6后反抽不过", False),
        ("LONG", "放量站上62.69", "突破62.69后回抽不破", False),
        ("SHORT", "站上62.69；跌破60.6则转弱", "双向", False),
        ("NEUTRAL", "放量站上62.69", "突破62.69", False),
        ("UNKNOWN", "跌破60.6", "跌破", False),
        ("LONG", "无方向词", "区间震荡", False),
    ],
)
def test_bias_conflict_only_flags_one_sided_opposite(
    bias: str, trigger: str, structure: str, conflict: bool
) -> None:
    """卡 9-62 D1：**单向**反向词才判矛盾；双向 / 无方向词 / NEUTRAL 不判。"""
    flagged = an.bias_conflict(bias=bias, trigger=trigger, trigger_structure=structure)
    assert flagged is conflict


@pytest.mark.parametrize(
    ("text", "direction"),
    [
        ("放量站上62.69", an.DIRECTION_UP),
        ("跌破60.6", an.DIRECTION_DOWN),
        ("站上后跌破", an.DIRECTION_BOTH),
        ("区间震荡", an.DIRECTION_NONE),
    ],
)
def test_direction_of_words(text: str, direction: str) -> None:
    assert an.direction_of(text) == direction


def test_validate_focus_sets_bias_conflict_flag_and_problem() -> None:
    """`SHORT` + 只写向上触发 → `bias_conflict=True` 且记一条 problem（verdict 不动）。"""
    item = _focus_item(
        bias="SHORT",
        trigger="放量站上62.69",
        trigger_structure="放量突破62.69后回抽不破",
    )

    validated, problems = an.validate_focus({"items": [item]}, [_full()])

    entry = validated["items"][0]
    assert entry["bias_conflict"] is True
    assert any("方向与触发结构矛盾" in text for text in problems)
    assert entry["verdict"] == "偏多"
    assert entry["bias"] == "SHORT"


def test_validate_focus_keeps_bias_conflict_false_by_default() -> None:
    """旧产物（没有 trigger_structure / bias=UNKNOWN）→ `bias_conflict=False`，不记 problem。"""
    validated, problems = an.validate_focus({"items": [_focus_item()]}, [_full()])

    assert validated["items"][0]["bias_conflict"] is False
    assert problems == ()


def test_focus_item_extra_lines_adds_direction_conflict_line() -> None:
    """`bias_conflict=True` → 多一行提示；False / 缺省 → 不多行。"""
    lines = an.focus_item_extra_lines({"bias": "SHORT", "bias_conflict": True})

    assert lines[-1] == an.BIAS_CONFLICT_LINE
    assert an.focus_item_extra_lines({"bias": "SHORT", "bias_conflict": False}) == [
        f"- 方向倾斜：SHORT（依据：{an.DASH}）"
    ]


# ------------------------------------------- 卡 9-64：AI 按资产类分流（prompt + 对账）


@pytest.mark.parametrize(
    ("asset", "needle"),
    [
        ("crypto", "① 当前清算集群/热图"),
        ("commodity", "① 交易所仓单 / 库存"),
        ("metal", "① CFTC 持仓与 ETF 流向"),
        ("us", "① 财报 / 评级 / 指引"),
        ("weird", "按该品种的 asset 选口径"),
    ],
)
def test_network_requirement_by_asset(asset: str, needle: str) -> None:
    """卡 9-64：联网核对口径按资产类分流；未知资产类 → 混合口径（不猜）。"""
    assert needle in an.network_requirement(asset)


def test_network_requirement_crypto_text_unchanged() -> None:
    """crypto 文案逐字保持 9-59 原样。"""
    assert an.network_requirement("crypto") == an.NETWORK_REQUIREMENT_CRYPTO
    assert "② 资金费率方向与拥挤度" in an.NETWORK_REQUIREMENT_CRYPTO


def test_batch_prompt_single_asset_uses_that_requirement() -> None:
    messages = an.build_focus_batch_prompt([_bars_only("RB")])

    assert an.NETWORK_REQUIREMENT_COMMODITY in messages[1]["content"]


def test_batch_prompt_mixed_assets_uses_mixed_requirement() -> None:
    messages = an.build_focus_batch_prompt([_full("NVDA"), _bars_only("RB")])

    assert "按该品种的 asset 选口径" in messages[1]["content"]


COMMODITY_SEAT = -6900.0
COMMODITY_WARRANT = 120000.0
METAL_CFTC = 170000.0


def _asset_packet(asset: str, *, cftc: float | None = METAL_CFTC) -> dict[str, object]:
    """带商品 / 金属 L4 事实的 packet（席位 / CFTC / 仓单）。"""
    packet = _full("RB", asset)
    packet["ten_layer"] = {
        **_ten(),
        "flow": {
            "seat_net_long_change": COMMODITY_SEAT,
            "cftc_net_long": cftc,
        },
        "inventory": {
            "date": "2026-12-26",
            "warrant": COMMODITY_WARRANT,
            "change": -500.0,
            "days": 9,
        },
    }
    return packet


@pytest.mark.parametrize(
    ("title", "asset", "status"),
    [
        ("席位净多变化 -6900 手", "commodity", an.CHECK_MATCH),
        ("席位净多 -2000 手（多头减仓）", "commodity", an.CHECK_CONFLICT),
        ("CFTC 净多 170000 手", "metal", an.CHECK_MATCH),
        ("CFTC 净多 90000 手", "metal", an.CHECK_CONFLICT),
        ("仓单 12 万吨", "commodity", an.CHECK_MATCH),
        ("仓单 30 万吨", "commodity", an.CHECK_CONFLICT),
        # 卡 9-67：无显式符号时按数字前的 增 / 减 方向词定号
        ("席位净多减6900 手", "commodity", an.CHECK_MATCH),
        ("席位净多增6900 手", "commodity", an.CHECK_CONFLICT),
        ("CFTC 净多增170000 手", "metal", an.CHECK_MATCH),
        ("CFTC 净多降 170000 手", "metal", an.CHECK_CONFLICT),
        ("仓单降 12 万吨", "commodity", an.CHECK_CONFLICT),
    ],
)
def test_asset_specific_cross_check(title: str, asset: str, status: str) -> None:
    """卡 9-64/9-67：商品 / 金属口径断言（席位 / CFTC / 仓单）与程序事实对账，方向词定号。"""
    checks = an.cross_check_evidence(_evidence_item(title), _asset_packet(asset))

    assert [check["status"] for check in checks] == [status]


def test_asset_specific_cross_check_unverified_without_program_value() -> None:
    """程序没有对应字段（如商品行没有 CFTC）→ unverified，不猜。"""
    checks = an.cross_check_evidence(
        _evidence_item("CFTC 净多 170000 手"), _asset_packet("commodity", cftc=None)
    )

    assert checks == [
        {
            "claim": "CFTC 净多 170000",
            "status": an.CHECK_UNVERIFIED,
            "detail": "程序无 cftc_net_long",
        }
    ]


def test_asset_specific_rules_are_skipped_for_crypto() -> None:
    """`asset=crypto` 不跑商品 / 金属口径的规则（D1 按资产类分流）。"""
    packet = _asset_packet("crypto")

    checks = an.cross_check_evidence(_evidence_item("席位净多变化 -6900 手"), packet)

    assert checks == []
