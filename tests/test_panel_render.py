"""卡 5：面板**渲染层**逐行契约（文本 / JSON 两条路都要钉死）。

为什么单独一个文件：``panel.py`` 的 33 个幸存变异体全是「文案 / 格式串 / 分支尾巴」——
端到端用例只做 `"已被定价" in text` 这类子串断言，改一个标点、少一个空行、把
"无未消耗燃料"改写成别的都不受影响。这里改成**整列表 / 整字符串相等**。
"""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from structure_sentinel.models.analysis import (
    Asymmetry,
    FuelStructure,
    OddsView,
    Panel,
    ScenarioVerdict,
)
from structure_sentinel.models.market import FuelType
from structure_sentinel.services.panel import (
    _baseline_line,
    _flow_lines,
    _fuel_lines,
    _fuel_type_line,
    _odds_lines,
    _pct,
    _pricing_lines,
    _scenario_lines,
    build_panel,
    render_json,
    render_text,
)
from structure_sentinel.services.snapshot_io import load_snapshot

EMPTY_FUEL = FuelStructure(
    nearest_above=None,
    nearest_below=None,
    zones=(),
    unconsumed_above_usd=0.0,
    unconsumed_below_usd=0.0,
    asymmetry_ratio=None,
    notes=(),
)
NO_SCENARIO = ScenarioVerdict(baseline=None, range_low=None, range_high=None, notes=())
FLAT_ODDS = OddsView(
    asymmetry="symmetric",
    up_side_distance_pct=None,
    down_side_distance_pct=None,
    alerts=(),
    notes=(),
)
# 文本面板至少要拼出这么多行（挡住"分隔符写错 → 全挤成一行"的变异）
MIN_TEXT_LINES = 40


# 四种不对称度各自的首行文案（`up_side_heavy` 在金标断言里，这里补其余三种）
ASYMMETRY_CASES: tuple[tuple[Asymmetry, str], ...] = (
    ("symmetric", "【⑤ 赔率与确认】赔率不对称度：基本对称"),
    (
        "down_side_heavy",
        "【⑤ 赔率与确认】赔率不对称度：下行空间更近（下方多单清算区更近/更厚）",
    ),
    ("unknown", "【⑤ 赔率与确认】赔率不对称度：未知（缺少单侧燃料结构）"),
)


@pytest.fixture(scope="module")
def golden(sample_snapshot_path: Path) -> Panel:
    """黄金样本跑完五步的面板（与 test_panel 用的是同一份快照）。"""
    return build_panel(load_snapshot(sample_snapshot_path))


# —— ① 事件定价 ——


def test_pricing_lines_are_exact(golden: Panel) -> None:
    """定价节逐行相等：标题、概率、两条理由、结尾空行都不能变。"""
    assert _pricing_lines(golden) == [
        "【① 事件定价】已被定价（市场隐含概率 94%）",
        "  - 事件动作本身已被市场充分定价，落地时冲击趋近于零。",
        "  - 真正的波动源是预期差：盯住点阵图/前瞻指引相对共识的偏离，而不是动作本身。",
        "",
    ]


def test_pricing_lines_skip_when_absent(golden: Panel) -> None:
    """没有事件信息时给"跳过"提示，而不是留白或崩掉。"""
    assert _pricing_lines(replace(golden, pricing=None)) == [
        "【① 事件定价】快照未提供事件信息，本步跳过。",
        "",
    ]


# —— ② 燃料结构 ——


def test_fuel_lines_are_exact(golden: Panel) -> None:
    """燃料节逐行相等：两档最近区、合计、不对称比、notes、结尾空行。"""
    assert _fuel_lines(golden) == [
        "【② 燃料结构】",
        "  - 燃料形态：未标注",
        "  - 上方最近空单清算区 $48,500（距离 0.21%），剩余燃料 $320,000,000",
        "  - 下方最近多单清算区 $48,325（距离 0.15%），剩余燃料 $160,000,000",
        "  - 未消耗燃料合计：上方 $1,230,000,000 / 下方 $901,000,000",
        "  - 燃料总量不对称比（全部未消耗燃料 ÷ 最近距离，仅作结构对比）：1.02",
        "  - $46,399 的多单清算区已消耗 35%，仅剩 $741,000,000 计入燃料。",
        "  - $48,325 的多单清算区已消耗 60%，仅剩 $160,000,000 计入燃料。",
        "  - $51,235 的空单清算区有 78% 名义额集中于单一地址，属大户单一头寸，不是散户拥挤。",
        "  - 燃料是消耗品：已被扫过的区域不再计入推力，追的是“还没被消耗的那部分”。",
        "  - 统计局限：价格触及清算集群的频率约 39%，触及随机水平约 38%，"
        "燃料结构只回答“到了那里可能发生什么”，不能预测“价格一定会去那里”。",
        "",
    ]


def test_fuel_lines_empty_says_no_fuel_twice(golden: Panel) -> None:
    """没有未消耗燃料时：上下两档都要明说"无未消耗燃料"，合计写 $0。"""
    assert _fuel_lines(replace(golden, fuel=EMPTY_FUEL)) == [
        "【② 燃料结构】",
        "  - 燃料形态：未标注",
        "  - 上方最近空单清算区：无未消耗燃料",
        "  - 下方最近多单清算区：无未消耗燃料",
        "  - 未消耗燃料合计：上方 $0 / 下方 $0",
        "",
    ]


@pytest.mark.parametrize(
    ("fuel_type", "expected"),
    [
        ("UNKNOWN", "  - 燃料形态：未标注"),
        ("FORCED_LIQUIDATION", "  - 燃料形态：强平清算（被动强平单）"),
        ("GAMMA_HEDGE", "  - 燃料形态：做市商 Gamma 对冲（GEX 墙）"),
        ("SEAT_SQUEEZE", "  - 燃料形态：席位/持仓驱动"),
        ("PASSIVE_FLOW", "  - 燃料形态：被动资金流（指数/ETF 再平衡）"),
    ],
)
def test_fuel_type_line_labels_are_exact(fuel_type: FuelType, expected: str) -> None:
    """卡 8-8：五态中文标签逐字钉死（中性文案，不含买卖/仓位指令词）。"""
    fuel = replace(EMPTY_FUEL, fuel_type=fuel_type)

    assert _fuel_type_line(fuel) == expected


def test_fuel_type_line_shows_negative_gamma_and_inversion() -> None:
    """非 UNKNOWN 的 gamma regime 与反转标记都要追加（顺序固定）。"""
    fuel = replace(
        EMPTY_FUEL,
        fuel_type="GAMMA_HEDGE",
        gamma_regime="NEGATIVE",
        resistance_inverted=True,
    )

    assert _fuel_type_line(fuel) == (
        "  - 燃料形态：做市商 Gamma 对冲（GEX 墙）"
        "（gamma_regime=NEGATIVE，上方墙按加速触发位解读）"
    )


def test_fuel_type_line_shows_positive_gamma_without_inversion() -> None:
    """正 Gamma 只显示 regime，不带反转说明（反转只在负 Gamma + GAMMA_HEDGE 出现）。"""
    fuel = replace(EMPTY_FUEL, fuel_type="GAMMA_HEDGE", gamma_regime="POSITIVE")

    assert _fuel_type_line(fuel) == (
        "  - 燃料形态：做市商 Gamma 对冲（GEX 墙）（gamma_regime=POSITIVE）"
    )


@pytest.mark.parametrize("proxy_side", ["above", "below", "both"])
def test_fuel_lines_titles_follow_the_actual_zone_source(
    golden: Panel, proxy_side: str
) -> None:
    """上下两档来源可以不同：只要**任一**是代理，两行标题都必须改成"成交密集带"。"""
    above = golden.fuel.nearest_above
    below = golden.fuel.nearest_below
    assert above is not None
    assert below is not None
    proxied = replace(
        golden,
        fuel=replace(
            golden.fuel,
            nearest_above=replace(
                above,
                source=(
                    "volume_profile" if proxy_side in {"above", "both"} else "coinglass"
                ),
            ),
            nearest_below=replace(
                below,
                source=(
                    "volume_profile" if proxy_side in {"below", "both"} else "coinglass"
                ),
            ),
        ),
    )

    lines = _fuel_lines(proxied)

    assert lines[1] == "  - 燃料形态：未标注"
    assert lines[2] == (
        "  - 上方最近成交密集带 $48,500（距离 0.21%），剩余燃料 $320,000,000"
    )
    assert lines[3] == (
        "  - 下方最近成交密集带 $48,325（距离 0.15%），剩余燃料 $160,000,000"
    )


# —— ③ 资金流向 ——


def test_flow_lines_are_exact(golden: Panel) -> None:
    """资金节逐行相等（标签译文 + 逐条理由 + 结尾空行）。"""
    assert _flow_lines(golden) == [
        "【③ 资金流向】还债（空头回补）",
        "  - 资金费率 -0.3500%，空头在付费维持仓位。",
        "  - 近 24 小时爆仓中空单占 67%，上涨由空头回补推动。",
        "  - 合约 CVD 为 -12,000,000，主动买盘并未接手；ETF 净流入 -350,000,000 美元。",
        "  - 结论：这是还债，不是建仓。还债能量有限、会耗尽——狗停下来它就不跑了。",
        "",
    ]


def test_flow_lines_skip_when_absent(golden: Panel) -> None:
    """没有资金数据时给"跳过"提示。"""
    assert _flow_lines(replace(golden, flow=None)) == [
        "【③ 资金流向】快照未提供资金数据，本步跳过。",
        "",
    ]


# —— ④ 情景概率 ——


def test_scenario_lines_are_exact(golden: Panel) -> None:
    """情景节逐行相等（基准行 = ``_baseline_line`` 的输出）。"""
    assert _scenario_lines(golden) == [
        "【④ 情景概率】",
        "  - 基准情景：符合（53%），区间 $48,000–$52,000",
        "  - 概率是估算区间而非精确预报：用它比较情景的相对可能性，"
        "不是当成天气预报。基准情景为「符合」，概率约 53%。",
        "  - 基准情景过半：单边清算行情不易出现，价格更可能在 $48,000–$52,000 之间拉锯。",
        "  - 现价 $48,400 位于基准区间内。",
        "",
    ]


def test_scenario_lines_without_baseline(golden: Panel) -> None:
    """没有情景时的回退行必须精确（防止改文案或漏掉空行）。"""
    assert _scenario_lines(replace(golden, scenarios=NO_SCENARIO)) == [
        "【④ 情景概率】",
        "  - 未提供情景，无法给出基准区间",
        "",
    ]


# —— ⑤ 赔率与确认 ——


def test_odds_lines_are_exact(golden: Panel) -> None:
    """赔率节逐行相等（不对称度译文 + 两侧距离 + 告警 + notes）。"""
    assert _odds_lines(golden) == [
        "【⑤ 赔率与确认】赔率不对称度：上行风险更近（上方空单清算区更近/更厚）",
        "  - 上方最近距离 0.21% / 下方最近距离 0.15%",
        "  - [observe] 现价 $48,400 距 $48,325 的多单清算区 0.15%（窗口 ≤1.00%），"
        "该区剩余燃料 $160,000,000，观察窗口已打开。",
        "  - [observe] 现价 $48,400 距 $48,500 的空单清算区 0.21%（窗口 ≤1.00%），"
        "该区剩余燃料 $320,000,000，观察窗口已打开。",
        "  - 第五步只把“观察窗口”与“需要人工复核”推给你，不产生任何买卖指令，"
        "也不替你决定扣扳机的时机。",
        "  - 赔率口径：最近清算区剩余燃料 ÷ 距离百分比；"
        "距离越近、燃料越厚的一侧更容易被引爆。",
        "  - 事件窗口 0–15 分钟是算法双向插针的屠宰场，只观察到第 15 分钟；"
        "第二波方向 + 回踩是否被破坏属于语境判断，必须人工完成。",
        "",
    ]


def test_odds_lines_without_alerts_or_distances(golden: Panel) -> None:
    """两侧都没有距离、没有告警时的三行必须精确（含"无"与"未触发"）。"""
    assert _odds_lines(replace(golden, odds=FLAT_ODDS)) == [
        "【⑤ 赔率与确认】赔率不对称度：基本对称",
        "  - 上方最近距离 无 / 下方最近距离 无",
        "  - 本轮未触发观察窗口。",
        "",
    ]


@pytest.mark.parametrize(
    ("asymmetry", "expected"),
    ASYMMETRY_CASES,
)
def test_asymmetry_text_covers_every_label(
    golden: Panel, asymmetry: Asymmetry, expected: str
) -> None:
    """四种不对称度都要有对应译文（漏一种就会 KeyError 或写错口径）。"""
    odds = replace(FLAT_ODDS, asymmetry=asymmetry)

    assert _odds_lines(replace(golden, odds=odds))[0] == expected


# —— 辅助渲染器 ——


def test_baseline_line_falls_back_when_any_part_missing(golden: Panel) -> None:
    """基准情景 / 区间上下界**任一**缺失都要回退（不能只判 baseline）。"""
    expected = "  - 未提供情景，无法给出基准区间"

    assert _baseline_line(NO_SCENARIO) == expected
    assert _baseline_line(replace(golden.scenarios, range_low=None)) == expected
    assert _baseline_line(replace(golden.scenarios, range_high=None)) == expected


def test_baseline_line_exact_when_complete(golden: Panel) -> None:
    """完整的基准行：译文 + 概率百分比（取整）+ 千分位区间。"""
    assert _baseline_line(golden.scenarios) == (
        "  - 基准情景：符合（53%），区间 $48,000–$52,000"
    )


@pytest.mark.parametrize(("value", "expected"), [(None, "无"), (1.234, "1.23%")])
def test_pct_formats(value: float | None, expected: str) -> None:
    """缺失要写"无"（不是 0.00%），有值保留两位小数。"""
    assert _pct(value) == expected


# —— 两条渲染入口 ——


def test_render_json_is_exact(golden: Panel) -> None:
    """JSON 渲染 = ``asdict`` + 不转义中文 + 两空格缩进（三者都不能变）。"""
    text = render_json(golden)

    assert text == json.dumps(asdict(golden), ensure_ascii=False, indent=2)
    assert "燃料结构" in text  # ensure_ascii=False：中文原样落地
    assert text.startswith('{\n  "as_of":')  # indent=2：首层缩进两格


def test_render_json_carries_flow_degraded_flag(golden: Panel) -> None:
    """卡 8-14：flow 对象必须带 degraded（缺数据降级 vs 真矛盾，下游脚本据此分辨）。"""
    payload = json.loads(render_json(golden))

    assert payload["flow"]["degraded"] is False
    stripped = json.loads(render_json(replace(golden, flow=None)))
    assert stripped["flow"] is None


def test_render_text_structure(golden: Panel) -> None:
    """文本渲染：首行格式、空行分隔、五节顺序、免责区、无 CR。"""
    text = render_text(golden)
    lines = text.split("\n")

    assert lines[0] == (
        "Structure_Sentinel 事件窗口面板  as_of=2025-12-10T20:30:00Z  现价=$48,400"
    )
    assert lines[1] == ""
    assert "【方法论局限】" in lines
    assert lines[-1] == "  - 确认信号依赖盘面语境，必须由人工完成。"
    assert "\r" not in text
    assert text.count("\n") >= MIN_TEXT_LINES  # 用 "\n".join 拼的，不是别的分隔符
    order = [
        "【① 事件定价】",
        "【② 燃料结构】",
        "【③ 资金流向】",
        "【④ 情景概率】",
        "【⑤ 赔率与确认】",
        "【方法论局限】",
    ]
    index = -1
    for marker in order:
        position = next(i for i, line in enumerate(lines) if line.startswith(marker))
        assert position > index
        index = position
