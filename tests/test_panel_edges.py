"""卡 6a：panel 的「降级路径」——缺数据时文本必须说清跳过原因，而不是崩或空转。

覆盖率从 89% → 90%+ 的缺口全在这里：`pricing is None` / `flow is None` /
`nearest_* is None` / `asymmetry_ratio is None` / `baseline is None` / 无 alert 六个分支。
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from structure_sentinel.models.analysis import FuelStructure, Panel, ScenarioVerdict
from structure_sentinel.services.panel import build_panel, render_json, render_text
from structure_sentinel.services.snapshot_io import load_snapshot


@pytest.fixture(scope="module")
def full_panel(sample_snapshot_path: Path) -> Panel:
    return build_panel(load_snapshot(sample_snapshot_path))


def test_missing_pricing_is_reported(full_panel: Panel) -> None:
    """没有事件信息时，① 段必须写「本步跳过」，不能假装算过。"""
    text = render_text(replace(full_panel, pricing=None))

    assert "【① 事件定价】快照未提供事件信息，本步跳过。" in text


def test_missing_flow_is_reported(full_panel: Panel) -> None:
    """没有资金数据时，③ 段同样要说清跳过。"""
    text = render_text(replace(full_panel, flow=None))

    assert "【③ 资金流向】快照未提供资金数据，本步跳过。" in text


def test_missing_nearest_zones_are_reported(full_panel: Panel) -> None:
    """上下都没有未消耗燃料时，两行都要写「无未消耗燃料」。"""
    bare = FuelStructure(
        nearest_above=None,
        nearest_below=None,
        zones=(),
        unconsumed_above_usd=0.0,
        unconsumed_below_usd=0.0,
        asymmetry_ratio=None,
        notes=(),
    )

    text = render_text(replace(full_panel, fuel=bare))

    assert "上方最近空单清算区：无未消耗燃料" in text
    assert "下方最近多单清算区：无未消耗燃料" in text


def test_missing_asymmetry_ratio_omits_the_line(full_panel: Panel) -> None:
    """不对称比为 None 时整行不出现（不打印「None」）。"""
    bare = FuelStructure(
        nearest_above=full_panel.fuel.nearest_above,
        nearest_below=full_panel.fuel.nearest_below,
        zones=full_panel.fuel.zones,
        unconsumed_above_usd=full_panel.fuel.unconsumed_above_usd,
        unconsumed_below_usd=full_panel.fuel.unconsumed_below_usd,
        asymmetry_ratio=None,
        notes=(),
    )

    text = render_text(replace(full_panel, fuel=bare))

    assert "燃料总量不对称比" not in text


def test_missing_scenarios_are_reported(full_panel: Panel) -> None:
    """情景缺失时 ④ 段必须说明"无法给出基准区间"。"""
    empty = ScenarioVerdict(baseline=None, range_low=None, range_high=None, notes=())

    text = render_text(replace(full_panel, scenarios=empty))

    assert "未提供情景，无法给出基准区间" in text


def test_no_alerts_is_reported(full_panel: Panel) -> None:
    """没有观察窗口触发时写明"本轮未触发"，而不是留空。"""
    quiet = replace(full_panel.odds, alerts=())

    text = render_text(replace(full_panel, odds=quiet))

    assert "本轮未触发观察窗口。" in text


def test_odds_without_distances_prints_placeholder(full_panel: Panel) -> None:
    """距离为 None 时渲染成「无」，不能冒出 None。"""
    odds = replace(
        full_panel.odds, up_side_distance_pct=None, down_side_distance_pct=None
    )

    text = render_text(replace(full_panel, odds=odds))

    assert "上方最近距离 无 / 下方最近距离 无" in text


def test_render_json_keeps_null_fields(full_panel: Panel) -> None:
    """JSON 面板里缺失项必须是 null（下游脚本据此判断），不能省略键。"""
    payload = json.loads(render_json(replace(full_panel, pricing=None)))

    assert payload["pricing"] is None
    assert payload["as_of"] == full_panel.as_of
