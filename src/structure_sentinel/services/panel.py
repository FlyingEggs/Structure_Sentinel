"""五步编排与双格式渲染（人读文本 / 机器读 JSON）。

``build_panel`` 是唯一的编排点：把快照依次喂给五个纯函数步骤，
再把结论与“方法论局限”打包成 ``Panel``。
"""

from __future__ import annotations

import json
from dataclasses import asdict

from structure_sentinel.models.analysis import (
    Asymmetry,
    FlowLabel,
    FuelStructure,
    OddsInputs,
    Panel,
    PricingKind,
    ScenarioVerdict,
    ZoneView,
)
from structure_sentinel.models.market import (
    FUEL_SOURCE_VOLUME_PROFILE,
    FuelType,
    MarketSnapshot,
    ScenarioLabel,
)
from structure_sentinel.services.event_pricing import classify_event_pricing
from structure_sentinel.services.fuel_structure import analyze_fuel
from structure_sentinel.services.funding_flow import classify_flow
from structure_sentinel.services.odds import assess_odds
from structure_sentinel.services.scenarios import evaluate_scenarios
from structure_sentinel.services.thresholds import resolve_thresholds

DISCLAIMER: tuple[str, ...] = (
    "本面板只描述结构、燃料与赔率，不构成任何买卖建议。",
    "燃料结构是结构坐标，不是方向预言机：触及清算集群约 39%，触及随机水平约 38%。",
    "概率是估算区间，用于比较情景的相对可能性，不是精确预报。",
    "确认信号依赖盘面语境，必须由人工完成。",
)

_PRICING_TEXT: dict[PricingKind, str] = {
    "priced": "已被定价",
    "partially_priced": "部分定价",
    "unpriced": "未被定价",
}
_FLOW_TEXT: dict[FlowLabel, str] = {
    "repayment": "还债（空头回补）",
    "accumulation": "建仓（主动买盘）",
    "conflict": "矛盾待复核",
}
_SCENARIO_TEXT: dict[ScenarioLabel, str] = {
    "hot": "偏热",
    "inline": "符合",
    "cold": "偏冷",
}
_ASYM_TEXT: dict[Asymmetry, str] = {
    "up_side_heavy": "上行风险更近（上方空单清算区更近/更厚）",
    "down_side_heavy": "下行空间更近（下方多单清算区更近/更厚）",
    "symmetric": "基本对称",
    "unknown": "未知（缺少单侧燃料结构）",
}
# 卡 8-8：燃料形态的中性中文（禁词表：buy/sell/开仓/平仓/加仓/减仓/止损/止盈/做多/做空 一律不出现）
_FUEL_TYPE_TEXT: dict[FuelType, str] = {
    "UNKNOWN": "未标注",
    "FORCED_LIQUIDATION": "强平清算（被动强平单）",
    "GAMMA_HEDGE": "做市商 Gamma 对冲（GEX 墙）",
    "SEAT_SQUEEZE": "席位/持仓驱动",
    "PASSIVE_FLOW": "被动资金流（指数/ETF 再平衡）",
}


def build_panel(snapshot: MarketSnapshot) -> Panel:
    """把一份快照跑完五步，产出结构化面板。"""
    thresholds = resolve_thresholds(snapshot.threshold_overrides)
    pricing = (
        None
        if snapshot.event is None
        else classify_event_pricing(snapshot.event, thresholds)
    )
    flow = (
        None
        if snapshot.funding is None
        else classify_flow(snapshot.funding, thresholds)
    )
    fuel = analyze_fuel(snapshot.zones, snapshot.price, thresholds)
    scenarios = evaluate_scenarios(snapshot.scenarios, snapshot.price, thresholds)
    odds = assess_odds(
        OddsInputs(
            price=snapshot.price,
            change_24h_pct=snapshot.change_24h_pct,
            pricing=pricing,
            fuel=fuel,
            flow=flow,
            scenarios=scenarios,
        ),
        thresholds,
    )
    return Panel(
        as_of=snapshot.as_of,
        price=snapshot.price,
        pricing=pricing,
        fuel=fuel,
        flow=flow,
        scenarios=scenarios,
        odds=odds,
        disclaimer=DISCLAIMER,
    )


def render_text(panel: Panel) -> str:
    """渲染人读文本面板。"""
    lines: list[str] = [
        f"Structure_Sentinel 事件窗口面板  as_of={panel.as_of}  "
        f"现价=${panel.price:,.0f}",
        "",
    ]
    lines.extend(_pricing_lines(panel))
    lines.extend(_fuel_lines(panel))
    lines.extend(_flow_lines(panel))
    lines.extend(_scenario_lines(panel))
    lines.extend(_odds_lines(panel))
    lines.append("【方法论局限】")
    lines.extend(f"  - {note}" for note in panel.disclaimer)
    return "\n".join(lines)


def render_json(panel: Panel) -> str:
    """渲染机器读 JSON 面板。"""
    return json.dumps(asdict(panel), ensure_ascii=False, indent=2)


def _pricing_lines(panel: Panel) -> list[str]:
    pricing = panel.pricing
    if pricing is None:
        return ["【① 事件定价】快照未提供事件信息，本步跳过。", ""]
    lines = [
        f"【① 事件定价】{_PRICING_TEXT[pricing.kind]}"
        f"（市场隐含概率 {pricing.implied_probability:.0%}）"
    ]
    lines.extend(f"  - {reason}" for reason in pricing.reasons)
    lines.append("")
    return lines


_CLEARING_TITLES = ("上方最近空单清算区", "下方最近多单清算区")
# 卡 7-2 Phase 2：成交密集区是**代理**数据，标题必须跟着改口
_VOLUME_PROFILE_TITLES = ("上方最近成交密集带", "下方最近成交密集带")


def _fuel_titles(above: ZoneView | None, below: ZoneView | None) -> tuple[str, str]:
    """按 zone 来源选标题：代理数据不许被渲染成"清算区"。"""
    nearest = (above, below)
    if any(
        view is not None and view.source == FUEL_SOURCE_VOLUME_PROFILE
        for view in nearest
    ):
        return _VOLUME_PROFILE_TITLES
    return _CLEARING_TITLES


def _fuel_lines(panel: Panel) -> list[str]:
    fuel = panel.fuel
    above_title, below_title = _fuel_titles(fuel.nearest_above, fuel.nearest_below)
    lines = [
        "【② 燃料结构】",
        _fuel_type_line(fuel),
        _nearest_line(above_title, fuel.nearest_above),
        _nearest_line(below_title, fuel.nearest_below),
        f"  - 未消耗燃料合计：上方 ${fuel.unconsumed_above_usd:,.0f} / "
        f"下方 ${fuel.unconsumed_below_usd:,.0f}",
    ]
    if fuel.asymmetry_ratio is not None:
        lines.append(
            "  - 燃料总量不对称比（全部未消耗燃料 ÷ 最近距离，仅作结构对比）："
            f"{fuel.asymmetry_ratio:.2f}"
        )
    lines.extend(f"  - {note}" for note in fuel.notes)
    lines.append("")
    return lines


def _nearest_line(title: str, view: ZoneView | None) -> str:
    if view is None:
        return f"  - {title}：无未消耗燃料"
    return (
        f"  - {title} ${view.price:,.0f}（距离 {view.distance_pct:.2f}%），"
        f"剩余燃料 ${view.remaining_usd:,.0f}"
    )


def _fuel_type_line(fuel: FuelStructure) -> str:
    """燃料形态行（卡 8-8）：中性中文；gamma regime / 反转标记仅在非默认时追加。"""
    details: list[str] = []
    if fuel.gamma_regime != "UNKNOWN":
        details.append(f"gamma_regime={fuel.gamma_regime}")
    if fuel.resistance_inverted:
        details.append("上方墙按加速触发位解读")
    suffix = f"（{'，'.join(details)}）" if details else ""
    return f"  - 燃料形态：{_FUEL_TYPE_TEXT[fuel.fuel_type]}{suffix}"


def _flow_lines(panel: Panel) -> list[str]:
    flow = panel.flow
    if flow is None:
        return ["【③ 资金流向】快照未提供资金数据，本步跳过。", ""]
    lines = [f"【③ 资金流向】{_FLOW_TEXT[flow.label]}"]
    lines.extend(f"  - {reason}" for reason in flow.reasons)
    lines.append("")
    return lines


def _scenario_lines(panel: Panel) -> list[str]:
    verdict = panel.scenarios
    lines = ["【④ 情景概率】", _baseline_line(verdict)]
    lines.extend(f"  - {note}" for note in verdict.notes)
    lines.append("")
    return lines


def _baseline_line(verdict: ScenarioVerdict) -> str:
    if (
        verdict.baseline is None
        or verdict.range_low is None
        or verdict.range_high is None
    ):
        return "  - 未提供情景，无法给出基准区间"
    return (
        f"  - 基准情景：{_SCENARIO_TEXT[verdict.baseline.label]}"
        f"（{verdict.baseline.probability:.0%}），区间 "
        f"${verdict.range_low:,.0f}–${verdict.range_high:,.0f}"
    )


def _odds_lines(panel: Panel) -> list[str]:
    odds = panel.odds
    lines = [
        f"【⑤ 赔率与确认】赔率不对称度：{_ASYM_TEXT[odds.asymmetry]}",
        f"  - 上方最近距离 {_pct(odds.up_side_distance_pct)} / "
        f"下方最近距离 {_pct(odds.down_side_distance_pct)}",
    ]
    if odds.alerts:
        lines.extend(f"  - [{alert.level}] {alert.message}" for alert in odds.alerts)
    else:
        lines.append("  - 本轮未触发观察窗口。")
    lines.extend(f"  - {note}" for note in odds.notes)
    lines.append("")
    return lines


def _pct(value: float | None) -> str:
    return "无" if value is None else f"{value:.2f}%"
