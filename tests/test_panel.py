"""端到端：用 12/10 黄金样本跑完五步，结论必须与手工分析一致。"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from structure_sentinel.models.analysis import Panel
from structure_sentinel.services.panel import build_panel, render_json, render_text
from structure_sentinel.services.snapshot_io import load_snapshot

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
