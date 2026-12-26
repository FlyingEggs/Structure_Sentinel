"""卡 9-17：`services/watchlist_report.py` —— R:R / 分档 / 富信息渲染（纯函数）。"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from structure_sentinel.models.analysis import (
    FlowEvidence,
    FragilityEvidence,
    InventoryEvidence,
    LiquidationEvidence,
)
from structure_sentinel.services import watchlist_report as wr
from structure_sentinel.services.daily_report import DISCLAIMER_LINES, ReportMeta
from structure_sentinel.services.expectancy import SetupModel

META = ReportMeta(
    title="全品种十层日报 · 2026-12-20", generated_at="2026-12-21T00:00:00Z"
)
ENTRY = 100.0
STOP = 95.0
TARGET = 110.0
EXPECTED_RR = 2.0
EXPECTED_RISK_PCT = 5.0
EXPECTED_REWARD_PCT = 10.0
SIZE = 0.08
LEVERAGE = 2.0
CONFIDENCE = 0.72
ETF_FLOW_USD = 1_000_000.0
PUT_CALL_RATIO = 0.61
# 空报告里「（无）」出现次数：TRADE / NEED_CONFIRM / WAIT 三个空档 + 空的「其余」
EMPTY_MARKERS = 4


def _trade_row() -> wr.InstrumentRow:
    return wr.InstrumentRow(
        instrument="nvda",
        asset_class="US_STOCK",
        symbol="NVDA",
        decision="TRADE",
        direction="LONG",
        entry=ENTRY,
        stop_loss=STOP,
        take_profit=TARGET,
        reward_risk=EXPECTED_RR,
        risk_pct=EXPECTED_RISK_PCT,
        reward_pct=EXPECTED_REWARD_PCT,
        position_size_pct=SIZE,
        leverage=LEVERAGE,
        confidence=CONFIDENCE,
        gate_status="APPROVE",
        gate_reason="APPROVED",
        data_gaps=("macro",),
        swing_hits=("DONCHIAN_BREAKOUT/LONG",),
        notes=("l3=volume_profile(proxy)",),
    )


def _wait_row() -> wr.InstrumentRow:
    return wr.InstrumentRow(
        instrument="msft",
        asset_class="US_STOCK",
        symbol="MSFT",
        decision="WAIT_CONFIRMATION",
        direction="NONE",
        no_trade_reason="L6_NOT_CONFIRMED",
        gate_status="APPROVE",
        gate_reason="APPROVED",
    )


def _rest_rows() -> tuple[wr.InstrumentRow, ...]:
    return (
        wr.InstrumentRow(
            instrument="btc",
            asset_class="CRYPTO",
            symbol="BTCUSDT",
            decision="NO_TRADE",
            direction="NONE",
            no_trade_reason="L5_ODDS_BELOW_THRESHOLD",
            gate_status="APPROVE",
            gate_reason="APPROVED",
            data_gaps=("macro", "capital"),
        ),
        wr.InstrumentRow(
            instrument="rebar",
            asset_class="COMMODITY",
            symbol="RB",
            error="DataSourceError: exchange.example.test",
        ),
    )


def _report(rows: tuple[wr.InstrumentRow, ...]) -> wr.WatchlistReport:
    return wr.WatchlistReport(meta=META, rows=rows)


# ------------------------------------------------------------------ risk_reward


def test_risk_reward_long_side() -> None:
    reward = wr.risk_reward(ENTRY, STOP, TARGET)
    assert reward.reward_risk == pytest.approx(EXPECTED_RR)
    assert reward.risk_pct == pytest.approx(EXPECTED_RISK_PCT)
    assert reward.reward_pct == pytest.approx(EXPECTED_REWARD_PCT)


def test_risk_reward_accepts_small_positive_entry() -> None:
    """入场价只要 > 0 就合法（0.5 这类小正价不能被当成 0 拒绝）。"""
    reward = wr.risk_reward(0.5, 0.4, 0.6)
    assert reward.reward_risk == pytest.approx(1.0)
    assert reward.risk_pct == pytest.approx(20.0)
    assert reward.reward_pct == pytest.approx(20.0)


def test_risk_reward_short_side_uses_abs() -> None:
    """做空：止损在入场上方、目标在下方——幅度与 R:R 都用绝对值。"""
    reward = wr.risk_reward(100.0, 105.0, 90.0)
    assert reward.reward_risk == pytest.approx(2.0)
    assert reward.risk_pct == pytest.approx(5.0)
    assert reward.reward_pct == pytest.approx(10.0)


@pytest.mark.parametrize(
    ("entry", "stop", "take_profit"),
    [
        (None, STOP, TARGET),
        (ENTRY, None, TARGET),
        (ENTRY, STOP, None),
        (0.0, STOP, TARGET),
        (-1.0, STOP, TARGET),
        (ENTRY, ENTRY, TARGET),
    ],
)
def test_risk_reward_returns_all_none_when_unusable(
    entry: float | None, stop: float | None, take_profit: float | None
) -> None:
    """缺价 / 非正入场 / 止损等于入场 → 三项全 None（不猜）。"""
    assert wr.risk_reward(entry, stop, take_profit) == wr.NO_RISK_REWARD


# --------------------------------------------------------------------- tier_of


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (wr.InstrumentRow("x", "CRYPTO", "X", error="boom"), wr.TIER_ERROR),
        (
            wr.InstrumentRow(
                "x", "CRYPTO", "X", decision="TRADE", gate_status="APPROVE"
            ),
            wr.TIER_TRADE,
        ),
        (
            wr.InstrumentRow(
                "x", "CRYPTO", "X", decision="TRADE", gate_status="NEED_CONFIRM"
            ),
            wr.TIER_TRADE,
        ),
        (
            wr.InstrumentRow(
                "x", "CRYPTO", "X", decision="NO_TRADE", gate_status="NEED_CONFIRM"
            ),
            wr.TIER_NEED_CONFIRM,
        ),
        (
            wr.InstrumentRow("x", "CRYPTO", "X", decision="WAIT_CONFIRMATION"),
            wr.TIER_WAIT,
        ),
        (wr.InstrumentRow("x", "CRYPTO", "X", decision="NO_TRADE"), wr.TIER_NO_TRADE),
        (wr.InstrumentRow("x", "CRYPTO", "X", decision="WEIRD"), wr.TIER_ERROR),
    ],
)
def test_tier_of_five_buckets(row: wr.InstrumentRow, expected: str) -> None:
    assert wr.tier_of(row) == expected


# ------------------------------------------------------------ render_markdown


def test_render_markdown_structure() -> None:
    report = _report((_trade_row(), _wait_row(), *_rest_rows()))
    expected = "\n".join(
        [
            "# 全品种十层日报 · 2026-12-20",
            "",
            "- 生成时间（UTC）：2026-12-21T00:00:00Z",
            "",
            "## 一、重点候选（TRADE / NEED_CONFIRM / WAIT）",
            "",
            "### TRADE（1）",
            "",
            "#### nvda（US_STOCK · NVDA）· TRADE / LONG",
            "- 理由：-",
            "- 入场 100 / 止损 95 / 目标 110",
            "- R:R 2.00（风险 5.00% · 目标 10.00%）",
            "- 仓位 8.00% / 杠杆 2x / 置信度 0.72（赔率口径 min(1, 赔率/3)）",
            "- 信号可信度 LOW（折扣 ×0.45 · 建议 降半仓候选） · 参考置信度 0.32",
            "- 证据完整度 2/3（缺：L3 代理）",
            "- 闸门 APPROVE：APPROVED",
            "- 缺失层：macro",
            "- 波段命中：DONCHIAN_BREAKOUT/LONG",
            "- 备注：l3=volume_profile(proxy)",
            "",
            "### NEED_CONFIRM（0）",
            "",
            wr.EMPTY,
            "",
            "### WAIT（1）",
            "",
            "#### msft（US_STOCK · MSFT）· WAIT_CONFIRMATION / NONE",
            "- 理由：L6_NOT_CONFIRMED",
            "- 入场 - / 止损 - / 目标 -",
            "- R:R -（风险 - · 目标 -）",
            "- 仓位 - / 杠杆 - / 置信度 -（赔率口径 min(1, 赔率/3)）",
            "- 信号可信度 HIGH（折扣 ×1.00 · 建议 可按计划） · 参考置信度 -",
            "- 证据完整度 3/3（缺：-）",
            "- 闸门 APPROVE：APPROVED",
            "- 缺失层：-",
            "- 波段命中：-",
            "- 备注：-",
            "",
            "## 二、其余（NO_TRADE / ERROR）",
            "",
            wr.REST_HEADER,
            wr.REST_RULE,
            "| btc | CRYPTO | NO_TRADE | NONE | L5_ODDS_BELOW_THRESHOLD | APPROVE "
            "| macro, capital | - |",
            "| rebar | COMMODITY | - | - | - | - | - "
            "| DataSourceError: exchange.example.test |",
            "",
            "## 三、口径与免责",
            "",
            *(f"- {note}" for note in wr.WATCHLIST_NOTES),
        ]
    )
    assert wr.render_markdown(report) == expected


def test_render_markdown_empty_report_marks_every_section() -> None:
    text = wr.render_markdown(_report(()))
    assert "### TRADE（0）" in text
    assert "### NEED_CONFIRM（0）" in text
    assert "### WAIT（0）" in text
    assert text.count(wr.EMPTY) == EMPTY_MARKERS
    assert "## 三、口径与免责" in text


def test_render_markdown_escapes_pipes_and_newlines() -> None:
    row = wr.InstrumentRow(
        instrument="x|y\nz\rw",
        asset_class="CRYPTO",
        symbol="X",
        decision="NO_TRADE",
        no_trade_reason="r|1",
        gate_status="APPROVE",
        data_gaps=("a\nb", "c"),
        error="E|1",
    )
    text = wr.render_markdown(_report((row,)))
    assert "| x\\|y z w | CRYPTO | NO_TRADE |" in text
    assert "r\\|1" in text
    assert "| a b, c |" in text
    assert "E\\|1 |" in text


def test_watchlist_notes_keep_disclaimer_and_futures_note() -> None:
    assert wr.WATCHLIST_NOTES[: len(DISCLAIMER_LINES)] == DISCLAIMER_LINES
    assert "主力连续" in wr.WATCHLIST_NOTES[-1]
    assert "换月" in wr.WATCHLIST_NOTES[-1]


# ---------------------------------------------------------------- render_json


def test_render_json_round_trip() -> None:
    report = _report((_trade_row(), *_rest_rows()))
    text = wr.render_json(report)
    payload = json.loads(text)
    assert payload["meta"] == {"title": META.title, "generated_at": META.generated_at}
    assert payload["notes"] == list(wr.WATCHLIST_NOTES)
    first = payload["instruments"][0]
    assert first == {
        "tier": "TRADE",
        "instrument": "nvda",
        "asset_class": "US_STOCK",
        "symbol": "NVDA",
        "decision": "TRADE",
        "direction": "LONG",
        "no_trade_reason": None,
        "entry": ENTRY,
        "stop_loss": STOP,
        "take_profit": TARGET,
        "reward_risk": EXPECTED_RR,
        "risk_pct": EXPECTED_RISK_PCT,
        "reward_pct": EXPECTED_REWARD_PCT,
        "position_size_pct": SIZE,
        "leverage": LEVERAGE,
        "confidence": CONFIDENCE,
        "gate_status": "APPROVE",
        "gate_reason": "APPROVED",
        "data_gaps": ["macro"],
        "swing_hits": ["DONCHIAN_BREAKOUT/LONG"],
        "notes": ["l3=volume_profile(proxy)"],
        "signal_credibility": {
            "rating": "LOW",
            "factor": 0.45,
            "missing": ["L3 代理"],
            "proxy_l3": True,
            "coverage": 2,
            "coverage_total": 3,
            "discounted_confidence": 0.32,
            "action_hint": "降半仓候选",
        },
        "error": None,
        "reasoning": {},
        "model": None,
        "flow": None,
        "fragility": None,
        "liquidations": None,
        "inventory": None,
    }
    assert payload["instruments"][1]["tier"] == "NO_TRADE"
    assert payload["instruments"][2]["tier"] == "ERROR"
    assert (
        payload["instruments"][2]["error"] == "DataSourceError: exchange.example.test"
    )
    assert text == json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def test_render_json_emits_reasoning_and_model() -> None:
    """卡 9-27：逐层留痕写成 JSON 对象、参考模型按字段透传（让邮件能直接读）。"""
    row = replace(
        _trade_row(),
        reasoning=(("layer_0_trend", "UP"), ("layer_5_odds", "4.000")),
        model=SetupModel(
            reward_risk=2.0,
            breakeven_win_rate=0.3333,
            win_rate=0.35,
            risk_probability=0.65,
            expectancy_r=0.05,
            expectancy_pct=0.3,
            kelly_fraction=0.02,
        ),
    )

    payload = json.loads(wr.render_json(_report((row,))))
    first = payload["instruments"][0]

    assert first["reasoning"] == {"layer_0_trend": "UP", "layer_5_odds": "4.000"}
    assert first["model"] == {
        "reward_risk": 2.0,
        "breakeven_win_rate": 0.3333,
        "win_rate": 0.35,
        "risk_probability": 0.65,
        "expectancy_r": 0.05,
        "expectancy_pct": 0.3,
        "kelly_fraction": 0.02,
    }


# ---------------------------------------------------- 卡 9-39：信号可信度（数据完整性折扣）

L36_SKIPPED = ("layer_3_6_fragility", "SKIPPED|NO_INPUT")
L36_PARTIAL = ("layer_3_6_fragility", "PARTIAL|CROWDING_LONG")
PROXY_NOTE = ("l3=volume_profile(proxy)",)


def _cred(
    *,
    data_gaps: tuple[str, ...] | None = None,
    notes: tuple[str, ...] | None = None,
    reasoning: tuple[tuple[str, str], ...] | None = None,
) -> wr.SignalCredibility:
    base = _trade_row()
    return wr.signal_credibility(
        replace(
            base,
            data_gaps=base.data_gaps if data_gaps is None else data_gaps,
            notes=base.notes if notes is None else notes,
            reasoning=base.reasoning if reasoning is None else reasoning,
        )
    )


def test_credibility_high_when_all_critical_layers_present() -> None:
    cred = _cred(data_gaps=(), notes=(), reasoning=())

    assert (cred.rating, cred.factor, cred.coverage) == (wr.RATING_HIGH, 1.0, 3)
    assert cred.missing == ()
    assert cred.proxy_l3 is False
    assert cred.discounted_confidence == pytest.approx(CONFIDENCE)
    assert cred.action_hint == wr.ACTION_HINTS[wr.RATING_HIGH]


def test_credibility_medium_when_one_critical_layer_missing() -> None:
    cred = _cred(data_gaps=("capital",), notes=(), reasoning=())

    assert (cred.rating, cred.factor, cred.coverage) == (wr.RATING_MEDIUM, 0.70, 2)
    assert cred.missing == ("L4 资金面",)
    assert cred.discounted_confidence == pytest.approx(0.50)


def test_credibility_l3_proxy_alone_downgrades_to_low() -> None:
    cred = _cred(data_gaps=(), notes=PROXY_NOTE, reasoning=())

    assert (cred.rating, cred.factor, cred.coverage) == (wr.RATING_LOW, 0.45, 2)
    assert cred.missing == ("L3 代理",)
    assert cred.proxy_l3 is True
    assert cred.discounted_confidence == pytest.approx(0.32)
    assert cred.action_hint == wr.ACTION_HINTS[wr.RATING_LOW]


def test_credibility_two_gaps_without_proxy_is_low() -> None:
    cred = _cred(data_gaps=("capital", "fragility"), notes=(), reasoning=())

    assert (cred.rating, cred.coverage) == (wr.RATING_LOW, 1)
    assert cred.missing == ("L4 资金面", "L3.6 脆弱性")


def test_credibility_capital_missing_plus_proxy_is_speculative() -> None:
    cred = _cred(data_gaps=("capital",), notes=PROXY_NOTE, reasoning=())

    assert (cred.rating, cred.factor, cred.coverage) == (wr.RATING_SPECULATIVE, 0.30, 1)
    assert cred.missing == ("L4 资金面", "L3 代理")
    assert cred.discounted_confidence == pytest.approx(0.22)
    assert cred.action_hint == wr.ACTION_HINTS[wr.RATING_SPECULATIVE]


def test_credibility_l36_skipped_reasoning_counts_as_missing() -> None:
    skipped = _cred(data_gaps=(), notes=(), reasoning=(L36_SKIPPED,))
    partial = _cred(data_gaps=(), notes=(), reasoning=(L36_PARTIAL,))

    assert (skipped.rating, skipped.missing) == (wr.RATING_MEDIUM, ("L3.6 脆弱性",))
    assert partial.rating == wr.RATING_HIGH


def test_credibility_without_confidence_keeps_discounted_none() -> None:
    cred = wr.signal_credibility(replace(_wait_row(), confidence=None))

    assert cred.discounted_confidence is None
    assert cred.rating == wr.RATING_HIGH


def test_credibility_tag_is_bracketed_rating() -> None:
    assert wr.credibility_tag(_trade_row()) == "[LOW]"
    assert wr.credibility_tag(replace(_trade_row(), data_gaps=(), notes=())) == "[HIGH]"


# ---------------------------------------- 卡 9-42：ERROR 行没有信号 → 评级 N/A

ERROR_ROW = wr.InstrumentRow("silver", "COMMODITY", "AG", error="DataSourceError: down")


def test_error_row_credibility_is_not_applicable() -> None:
    """卡 9-42：取数失败的行 `data_gaps` / `reasoning` 都是空 → 不许因此被评成 HIGH。"""
    assert wr.tier_of(ERROR_ROW) == wr.TIER_ERROR

    cred = wr.signal_credibility(ERROR_ROW)

    assert cred.rating == wr.RATING_NOT_APPLICABLE
    assert cred.factor == 0.0
    assert cred.missing == ()
    assert cred.proxy_l3 is False
    assert (cred.coverage, cred.coverage_total) == (0, 3)
    assert cred.discounted_confidence is None
    assert cred.action_hint == wr.ACTION_HINT_ERROR
    assert wr.credibility_tag(ERROR_ROW) == "[N/A]"


def test_error_row_json_payload_uses_not_applicable() -> None:
    """JSON 消费者看到的也是 `N/A`（不是 `tier=ERROR` + `rating=HIGH` 这种自相矛盾组合）。"""
    payload = json.loads(wr.render_json(_report((ERROR_ROW,))))
    first = payload["instruments"][0]

    assert first["tier"] == wr.TIER_ERROR
    assert first["signal_credibility"]["rating"] == wr.RATING_NOT_APPLICABLE
    assert first["signal_credibility"]["factor"] == 0.0
    assert first["signal_credibility"]["discounted_confidence"] is None


def test_non_error_rows_keep_gap_based_rating() -> None:
    """卡 9-42 只短路 ERROR 行：齐全的 TRADE / 有缺口行的评级口径一字不变。"""
    assert wr.signal_credibility(
        replace(_trade_row(), data_gaps=(), notes=())
    ).rating == (wr.RATING_HIGH)
    assert wr.signal_credibility(
        replace(ERROR_ROW, error=None, decision="NO_TRADE")
    ).rating == (wr.RATING_HIGH)


# ------------------------------------------- 卡 9-59：flow / fragility 证据进 JSON


def test_flow_and_fragility_evidence_serialize_in_json() -> None:
    """`flow`（币圈四项 + missing）与 `fragility`（三分位 + assessed）按字段进 JSON；缺 → null。"""
    row = replace(
        _trade_row(),
        flow=FlowEvidence(
            funding_rate=0.0001,
            open_interest_change_pct=1.5,
            long_short_ratio=2.0,
            taker_buy_sell_ratio=1.2,
            missing=("long_short_ratio",),
        ),
        fragility=FragilityEvidence(
            compression_percentile=10.0,
            crowding_percentile=92.0,
            deviation_percentile=97.0,
            assessed=True,
        ),
    )

    payload = json.loads(wr.render_json(_report((row,))))

    first = payload["instruments"][0]
    assert first["flow"] == {
        "funding_rate": 0.0001,
        "open_interest_change_pct": 1.5,
        "long_short_ratio": 2.0,
        "taker_buy_sell_ratio": 1.2,
        "etf_flow": None,
        "put_call_ratio": None,
        "gex_flip_level": None,
        "roll_yield": None,
        "term_structure": None,
        "seat_net_long_change": None,
        "seat_consensus": None,
        "net_buy_ratio": None,
        "volume_change_pct": None,
        "cftc_net_long": None,
        "etf_gold_flow": None,
        "missing": ["long_short_ratio"],
    }
    assert first["fragility"] == {
        "compression_percentile": 10.0,
        "crowding_percentile": 92.0,
        "deviation_percentile": 97.0,
        "assessed": True,
    }


def test_capital_flow_evidence_serializes_into_flow() -> None:
    """卡 9-60：非加密的 `flow` 装 capital 三项（ETF / Put-Call / GEX flip）+ missing。"""
    row = replace(
        _trade_row(),
        flow=FlowEvidence(
            etf_flow=ETF_FLOW_USD,
            put_call_ratio=PUT_CALL_RATIO,
            missing=("gex_flip_level",),
        ),
    )

    payload = json.loads(wr.render_json(_report((row,))))

    first = payload["instruments"][0]
    assert first["flow"]["etf_flow"] == ETF_FLOW_USD
    assert first["flow"]["put_call_ratio"] == PUT_CALL_RATIO
    assert first["flow"]["gex_flip_level"] is None
    assert first["flow"]["missing"] == ["gex_flip_level"]


def test_liquidations_evidence_serializes_in_json() -> None:
    """卡 9-61：`liquidations` 按字段进 JSON（采样统计）；缺 → null。"""
    row = replace(
        _trade_row(),
        liquidations=LiquidationEvidence(
            events=12,
            long_usd=300.0,
            short_usd=900.0,
            short_share=0.75,
        ),
    )

    payload = json.loads(wr.render_json(_report((row,))))

    assert payload["instruments"][0]["liquidations"] == {
        "events": 12,
        "long_usd": 300.0,
        "short_usd": 900.0,
        "short_share": 0.75,
        "window_hours": 24.0,
        "sampled": True,
    }


def test_inventory_evidence_serializes_in_json() -> None:
    """卡 9-66：`inventory` 按字段进 JSON（日期 / 仓单量 / 增减 / 覆盖天数）；缺 → null。"""
    row = replace(
        _trade_row(),
        inventory=InventoryEvidence(
            date="2026-12-26", warrant=123456.0, change=-789.0, days=9
        ),
    )

    payload = json.loads(wr.render_json(_report((row,))))

    assert payload["instruments"][0]["inventory"] == {
        "date": "2026-12-26",
        "warrant": 123456.0,
        "change": -789.0,
        "days": 9,
    }
