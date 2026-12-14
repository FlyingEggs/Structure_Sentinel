"""端到端：用 12/10 黄金样本跑完五步，结论必须与手工分析一致。"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from structure_sentinel.models.analysis import Panel, ZoneView
from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.services.panel import (
    _fuel_titles,
    build_panel,
    render_json,
    render_text,
)
from structure_sentinel.services.snapshot_io import load_snapshot
from structure_sentinel.services.sources.volume_profile import build_zones

FORBIDDEN_INSTRUCTIONS = (
    "buy",
    "sell",
    "开仓",
    "平仓",
    "加仓",
    "减仓",
    "止损",
    "止盈",
    "做多",
    "做空",
)

EXPECTED_OBSERVE_PRICES = frozenset({48_325.0, 48_500.0})


@pytest.fixture(scope="module")
def panel(sample_snapshot_path: Path) -> Panel:
    """读取黄金样本并完成五步编排。"""
    return build_panel(load_snapshot(sample_snapshot_path))


def test_event_is_already_priced(panel: Panel) -> None:
    """CPI 已被 94% 定价，动作本身不是下跌触发器。"""
    assert panel.pricing is not None
    assert panel.pricing.kind == "priced"


def test_fuel_uses_unconsumed_zones_only(panel: Panel) -> None:
    """上方最近空单区与下方最近多单区都按剩余燃料计算。"""
    fuel = panel.fuel

    assert fuel.nearest_above is not None
    assert fuel.nearest_below is not None
    assert fuel.nearest_above.price == pytest.approx(48_500.0)
    assert fuel.nearest_below.price == pytest.approx(48_325.0)
    assert fuel.nearest_below.consumed_ratio == pytest.approx(0.6)
    assert fuel.nearest_below.remaining_usd == pytest.approx(160_000_000.0)


def test_large_wallet_concentration_is_flagged(panel: Panel) -> None:
    """9.1 亿空单区里 78% 集中在单一地址，必须标注大户头寸。"""
    assert any("大户单一头寸" in note for note in panel.fuel.notes)


# —— 卡 7-2 Phase 2：成交密集区代理必须改口，不能继续叫"清算区"——

PROFILE_BINS = 2
CLEARING_TITLES = ("上方最近空单清算区", "下方最近多单清算区")
PROFILE_TITLES = ("上方最近成交密集带", "下方最近成交密集带")


def test_volume_profile_zones_are_not_rendered_as_liquidation(
    sample_snapshot_path: Path,
) -> None:
    """代理数据渲染成"清算区"就是口径造假：标题必须跟着来源改。"""
    snapshot = load_snapshot(sample_snapshot_path)
    bars = (
        PriceBar(close=48_400.0, volume=10.0, high=48_600.0, low=48_200.0),
        PriceBar(close=48_800.0, volume=5.0, high=49_000.0, low=48_600.0),
    )
    proxy = build_zones(bars, snapshot.price, bins=PROFILE_BINS, lookback_bars=10)
    assert proxy

    text = render_text(build_panel(replace(snapshot, zones=proxy)))

    assert "上方最近成交密集带" in text
    assert "下方最近成交密集带" in text
    assert "上方最近空单清算区" not in text
    assert "下方最近多单清算区" not in text


def _view(side: str, source: str) -> ZoneView:
    return ZoneView(
        price=1.0,
        side=side,  # type: ignore[arg-type]  # reason: 测试只传 long/short
        remaining_usd=1.0,
        distance_pct=1.0,
        consumed_ratio=0.0,
        top_address_share=None,
        source=source,
    )


@pytest.mark.parametrize(
    ("above", "below", "expected"),
    [
        (None, None, CLEARING_TITLES),
        (_view("short", "coinglass"), _view("long", "coinglass"), CLEARING_TITLES),
        (_view("short", "volume_profile"), None, PROFILE_TITLES),
        (None, _view("long", "volume_profile"), PROFILE_TITLES),
        # 混合来源：只要最近的一档是代理，标题就必须改口
        (_view("short", "volume_profile"), _view("long", "coinglass"), PROFILE_TITLES),
    ],
)
def test_fuel_titles_follow_zone_source(
    above: ZoneView | None, below: ZoneView | None, expected: tuple[str, str]
) -> None:
    """标题只由 ``zone.source`` 决定：缺一档、只有一档、混合来源都要对。"""
    assert _fuel_titles(above, below) == expected


def test_rebound_is_short_covering_repayment(panel: Panel) -> None:
    """负费率 + 空单爆仓占多数 + CVD 净流出 → 还债，不是建仓。"""
    assert panel.flow is not None
    assert panel.flow.label == "repayment"


def test_baseline_scenario_is_inline_range(panel: Panel) -> None:
    """基准情景为符合预期，价格更可能在区间内拉锯。"""
    assert panel.scenarios.baseline is not None
    assert panel.scenarios.baseline.label == "inline"
    assert panel.scenarios.range_low == pytest.approx(48_000.0)
    assert panel.scenarios.range_high == pytest.approx(52_000.0)


def test_odds_show_near_upside_risk(panel: Panel) -> None:
    """上方空单清算区更近更厚，上行风险近在咫尺。"""
    assert panel.odds.asymmetry == "up_side_heavy"
    assert panel.odds.up_side_distance_pct == pytest.approx(0.21, abs=0.01)
    assert panel.odds.down_side_distance_pct == pytest.approx(0.16, abs=0.01)


def test_observation_windows_are_open(panel: Panel) -> None:
    """现价同时贴近上下两个清算区，两条观察窗口都应打开。"""
    observes = [alert for alert in panel.odds.alerts if alert.trigger == "zone_window"]

    assert {alert.price_level for alert in observes} == EXPECTED_OBSERVE_PRICES
    assert len(observes) == len(EXPECTED_OBSERVE_PRICES)


def test_panel_carries_methodology_disclaimer(panel: Panel) -> None:
    """面板必须随身携带方法论局限，避免被当成方向预言机使用。"""
    assert any("39%" in note for note in panel.disclaimer)
    assert any("不构成任何买卖建议" in note for note in panel.disclaimer)


def test_render_text_reports_all_five_steps(panel: Panel) -> None:
    """文本面板要覆盖五步结论，并且带上关键数值（防止渲染被静默改坏）。"""
    text = render_text(panel)

    assert "已被定价" in text
    assert "还债" in text
    assert "观察窗口已打开" in text
    assert "赔率" in text
    assert "$48,500" in text
    assert "0.21%" in text
    assert "剩余燃料 $320,000,000" in text
    assert "1,230,000,000" in text
    assert "基准情景：符合" in text
    assert "$48,000–$52,000" in text
    assert "[observe]" in text
    assert "上行风险更近" in text


@pytest.mark.parametrize("renderer", [render_text, render_json])
def test_rendered_output_contains_no_trading_instruction(
    panel: Panel, renderer: Callable[[Panel], str]
) -> None:
    """硬约束：任何渲染结果都不得出现买卖/开平仓等指令词。"""
    rendered = renderer(panel).lower()
    offenders = [word for word in FORBIDDEN_INSTRUCTIONS if word in rendered]

    assert offenders == []


def test_render_json_is_machine_readable(panel: Panel) -> None:
    """JSON 面板要能被下游程序直接解析。"""
    payload = json.loads(render_json(panel))

    assert payload["price"] == pytest.approx(48_400.0)
    assert payload["flow"]["label"] == "repayment"
    assert len(payload["odds"]["alerts"]) == len(EXPECTED_OBSERVE_PRICES)
