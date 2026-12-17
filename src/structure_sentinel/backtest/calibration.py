"""策略验收脚手架：阈值网格 → 样本内选优 → 样本外判定（卡 7-5）。

为什么要有它：``docs/architecture.md`` §10.3 的验收标准（≥3 年历史、胜率 >45%、盈亏比 >1.5、
MDD <20%、样本外不显著劣于）此前只写在文档里，没有任何可执行判定；本模块把它变成一段
**确定性**代码。

诚实边界（每条都对应卡 7-5 的一条裁决）：
- **不改系统行为**：选中阈值只进报表，不回写 ``Thresholds`` 默认值（D5）；
- **不造数据**：跨度不够 / 成交太少就判 ``INSUFFICIENT``，不拿 0 笔或短期样本宣称通过（D6）；
- **不新造词汇**：``PASS / FAIL / INSUFFICIENT`` 与审计（卡 4-12）同一套；
- **输入装配注入**：``build_inputs`` 由调用方传入（脚本传 ``services.backtest_inputs``），
  这样 ``backtest`` 包不必（也不许）依赖 ``services.sources``（D9）。
"""

from __future__ import annotations

import itertools
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from typing import Any

from structure_sentinel.backtest.audit import AuditInput, audit
from structure_sentinel.backtest.audit.types import AuditReport
from structure_sentinel.backtest.loader import split_by_time
from structure_sentinel.backtest.manifest import canonical_json, sha256_text
from structure_sentinel.backtest.runner import run_backtest
from structure_sentinel.models.contracts import (
    BacktestResult,
    Bar,
    CostModel,
    EngineInput,
    InstrumentParams,
    Metrics,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.thresholds import (
    CALIBRATION_GRID,
    DEFAULT_THRESHOLDS,
    THRESHOLD_NAMES,
    Thresholds,
)

WHERE = "calibration"
PASS = "PASS"
FAIL = "FAIL"
INSUFFICIENT = "INSUFFICIENT"

# —— §10.3 的量化门槛（改这里就是改验收标准，必须走新卡）——
MIN_SPAN_DAYS = 1095.0  # 历史回测 ≥ 3 年
OUT_FRACTION = 0.20  # 留出最后 20% 作为样本外
MIN_TRADES = 20  # 样本内选优与样本外判定的最小成交数
WIN_RATE_FLOOR = 0.45
PROFIT_FACTOR_FLOOR = 1.5
MAX_DRAWDOWN_CEIL = 0.20
# §10.3「样本外不显著劣于样本内」的可执行近似：样本外期望 ≥ 0.5 × 样本内期望
OOS_DEGRADATION_FLOOR = 0.5

MAX_GRID_POINTS = 24
SECONDS_PER_DAY = 86_400.0
# 默认网格住在阈值模块（回测子包不许出现判定阈值名，见 architecture 测试）
DEFAULT_GRID: Mapping[str, tuple[float, ...]] = CALIBRATION_GRID

# 输入装配器：由调用方注入（见模块 docstring 的 D9）
InputBuilder = Callable[[Sequence[Bar]], tuple[EngineInput, ...]]


@dataclass(frozen=True, slots=True)
class SplitResult:
    """一段数据上的汇总指标（样本内 / 样本外各一份）。"""

    trades: int
    win_rate: float | None
    profit_factor: float | None
    expectancy: float | None
    max_drawdown: float | None
    final_equity: float


@dataclass(frozen=True, slots=True)
class CalibrationRow:
    """网格里的一个点：覆盖项 + 样本内结果。"""

    overrides: tuple[tuple[str, float], ...]
    in_sample: SplitResult


@dataclass(frozen=True, slots=True)
class CalibrationReport:
    """一次校准的完整结论（可渲染成文本/JSON，供报表归档）。"""

    rows: tuple[CalibrationRow, ...]
    chosen: tuple[tuple[str, float], ...] | None
    in_sample: SplitResult | None
    out_of_sample: SplitResult | None
    span_days: float
    verdict: str
    reasons: tuple[str, ...]
    thresholds_hash: str
    audit_verdict: str | None


@dataclass(frozen=True, slots=True)
class CalibrationConfig:
    """一次校准的全部可调项（默认值对齐 §10.3）。"""

    grid: Mapping[str, tuple[float, ...]] | None = None
    out_fraction: float = OUT_FRACTION
    min_trades: int = MIN_TRADES
    cost_model: CostModel = field(default_factory=CostModel)
    thresholds: Thresholds = DEFAULT_THRESHOLDS


def grid_points(
    grid: Mapping[str, Sequence[float]],
) -> tuple[tuple[tuple[str, float], ...], ...]:
    """网格的笛卡尔积（键按字母序、值按给定顺序）——确定性，便于复算。

    空网格 = 只跑基线（一个「无覆盖」点）；取值有空序列或点数超上限都直接报错。
    """
    if not grid:
        return ((),)
    keys = tuple(sorted(grid))
    points = tuple(
        tuple(zip(keys, combo, strict=True))
        for combo in itertools.product(*(tuple(grid[key]) for key in keys))
    )
    if not points:
        raise SnapshotValidationError(f"{WHERE}.grid", "网格没有任何取值组合")
    if len(points) > MAX_GRID_POINTS:
        raise SnapshotValidationError(
            f"{WHERE}.grid",
            f"网格点过多（{len(points)} > {MAX_GRID_POINTS}）：请缩小网格",
        )
    return points


def thresholds_hash(thresholds: Thresholds) -> str:
    """阈值的规范化哈希（样本内外必须是同一份，否则审计会报参数漂移）。"""
    return sha256_text(canonical_json(asdict(thresholds)))


def select_best(
    rows: Sequence[CalibrationRow], *, min_trades: int = MIN_TRADES
) -> CalibrationRow | None:
    """样本内选优：过滤成交不足的点，再按 ``(-期望, -成交数, 覆盖键)`` 取第一个。"""
    eligible = [row for row in rows if _eligible(row, min_trades)]
    if not eligible:
        return None
    return min(eligible, key=_rank_key)


def grade(
    *,
    span_days: float,
    in_sample: SplitResult | None,
    out_of_sample: SplitResult | None,
) -> tuple[str, tuple[str, ...]]:
    """按 §10.3 出三态结论（**不产出 CONDITIONAL PASS**）。"""
    if span_days < MIN_SPAN_DAYS:
        return INSUFFICIENT, ("DATA_SPAN_TOO_SHORT",)
    if in_sample is None or out_of_sample is None:
        return INSUFFICIENT, ("NO_CANDIDATE",)
    if out_of_sample.trades < MIN_TRADES:
        return INSUFFICIENT, ("TOO_FEW_OOS_TRADES",)
    values = (
        out_of_sample.win_rate,
        out_of_sample.profit_factor,
        out_of_sample.expectancy,
        out_of_sample.max_drawdown,
        in_sample.expectancy,
    )
    if any(value is None for value in values):
        return INSUFFICIENT, ("MISSING_METRIC",)
    fails = _failures(in_sample, out_of_sample)
    if fails:
        return FAIL, fails
    return PASS, ()


def calibrate(
    bars: Sequence[Bar],
    params: InstrumentParams,
    *,
    build_inputs: InputBuilder,
    config: CalibrationConfig = CalibrationConfig(),
) -> CalibrationReport:
    """样本内扫网格选优 → 样本外用选中阈值复算 → 按 §10.3 出三态结论。"""
    history = tuple(bars)
    grid = config.grid if config.grid is not None else DEFAULT_GRID
    in_bars, out_bars = split_by_time(history, config.out_fraction)
    in_inputs = build_inputs(in_bars)
    rows, results = _sweep(in_bars, in_inputs, params, grid, config)
    chosen = select_best(rows, min_trades=config.min_trades)
    in_sample: SplitResult | None = None
    out_of_sample: SplitResult | None = None
    chosen_hash = ""
    audit_verdict: str | None = None
    if chosen is not None:
        chosen_thresholds = _point_thresholds(config.thresholds, chosen.overrides)
        chosen_hash = thresholds_hash(chosen_thresholds)
        in_sample = chosen.in_sample
        out_result = _run(
            out_bars, build_inputs(out_bars), params, chosen_thresholds, config
        )
        out_of_sample = _split(out_result.metrics)
        audit_verdict = _audit(
            results[chosen.overrides], out_result, chosen_hash, config
        ).verdict
    span_days = _span_days(history)
    verdict, reasons = grade(
        span_days=span_days, in_sample=in_sample, out_of_sample=out_of_sample
    )
    return CalibrationReport(
        rows=rows,
        chosen=chosen.overrides if chosen is not None else None,
        in_sample=in_sample,
        out_of_sample=out_of_sample,
        span_days=span_days,
        verdict=verdict,
        reasons=reasons,
        thresholds_hash=chosen_hash,
        audit_verdict=audit_verdict,
    )


def render_text(
    report: CalibrationReport, *, meta: Mapping[str, str] | None = None
) -> str:
    """人读报表（含数据指纹与判定）。"""
    lines = ["== 卡 7-5 · 策略验收（§10.3） =="]
    for key, value in (meta or {}).items():
        lines.append(f"{key}: {value}")
    lines.append(f"verdict: {report.verdict}")
    lines.append(f"reasons: {', '.join(report.reasons) or '-'}")
    lines.append(f"span_days: {report.span_days:.2f}")
    lines.append(f"thresholds_hash: {report.thresholds_hash or '-'}")
    lines.append(f"audit_verdict: {report.audit_verdict or '-'}")
    lines.append("")
    lines.append(f"-- 样本内网格（{len(report.rows)} 点）--")
    lines.extend(
        f"{_overrides_text(row.overrides)} :: {_split_text(row.in_sample)}"
        for row in report.rows
    )
    lines.append("")
    lines.append(f"chosen: {_overrides_text(report.chosen)}")
    lines.append(f"in_sample: {_split_text(report.in_sample)}")
    lines.append(f"out_of_sample: {_split_text(report.out_of_sample)}")
    return "\n".join(lines)


def render_json(
    report: CalibrationReport, *, meta: Mapping[str, str] | None = None
) -> str:
    """机器可读报表（键排序、非 ASCII 原样输出）。"""
    payload = {"meta": dict(meta or {}), "report": asdict(report)}
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _eligible(row: CalibrationRow, min_trades: int) -> bool:
    return row.in_sample.trades >= min_trades and row.in_sample.expectancy is not None


def _rank_key(row: CalibrationRow) -> tuple[float, int, tuple[tuple[str, float], ...]]:
    """选优键：期望降序 → 成交数降序 → 覆盖键升序（完全确定，无并列歧义）。"""
    expectancy = _metric(row.in_sample.expectancy, "expectancy")
    return (-expectancy, -row.in_sample.trades, row.overrides)


def _metric(value: float | None, name: str) -> float:
    """取非空指标：缺失就是 bug（``grade`` 已在更上游拦过），直接报错而不是往下算。"""
    if value is None:
        raise SnapshotValidationError(
            f"{WHERE}.{name}", "指标缺失，无法比对 §10.3 门槛"
        )
    return value


def _failures(in_sample: SplitResult, out_of_sample: SplitResult) -> tuple[str, ...]:
    """逐条比对 §10.3 的量化门槛，收集全部不达标原因（顺序固定）。"""
    win_rate = _metric(out_of_sample.win_rate, "win_rate")
    profit_factor = _metric(out_of_sample.profit_factor, "profit_factor")
    oos_expectancy = _metric(out_of_sample.expectancy, "expectancy")
    drawdown = _metric(out_of_sample.max_drawdown, "max_drawdown")
    is_expectancy = _metric(in_sample.expectancy, "in_sample_expectancy")
    reasons: list[str] = []
    if win_rate <= WIN_RATE_FLOOR:
        reasons.append("WIN_RATE_BELOW_45")
    if profit_factor <= PROFIT_FACTOR_FLOOR:
        reasons.append("PROFIT_FACTOR_BELOW_1_5")
    if drawdown >= MAX_DRAWDOWN_CEIL:
        reasons.append("MAX_DRAWDOWN_ABOVE_20")
    if oos_expectancy < OOS_DEGRADATION_FLOOR * is_expectancy:
        reasons.append("OOS_DEGRADED")
    return tuple(reasons)


def _sweep(
    in_bars: Sequence[Bar],
    in_inputs: Sequence[EngineInput],
    params: InstrumentParams,
    grid: Mapping[str, Sequence[float]],
    config: CalibrationConfig,
) -> tuple[
    tuple[CalibrationRow, ...], dict[tuple[tuple[str, float], ...], BacktestResult]
]:
    """样本内逐点回测，返回网格行与每点的原始结果（选优后要复算别的东西）。"""
    rows: list[CalibrationRow] = []
    results: dict[tuple[tuple[str, float], ...], BacktestResult] = {}
    for point in grid_points(grid):
        thresholds = _point_thresholds(config.thresholds, point)
        result = _run(in_bars, in_inputs, params, thresholds, config)
        results[point] = result
        rows.append(CalibrationRow(overrides=point, in_sample=_split(result.metrics)))
    return tuple(rows), results


def _point_thresholds(
    base: Thresholds, overrides: tuple[tuple[str, float], ...]
) -> Thresholds:
    """把网格点套在基准阈值上；未知键与 ``resolve_thresholds`` 同样报错。"""
    unknown = sorted(key for key, _ in overrides if key not in THRESHOLD_NAMES)
    if unknown:
        raise SnapshotValidationError(
            f"{WHERE}.grid", f"未知阈值键：{', '.join(unknown)}"
        )
    changes: dict[str, Any] = {key: float(value) for key, value in overrides}
    return replace(base, **changes)


def _run(
    bars: Sequence[Bar],
    inputs: Sequence[EngineInput],
    params: InstrumentParams,
    thresholds: Thresholds,
    config: CalibrationConfig,
) -> BacktestResult:
    return run_backtest(
        bars, inputs, params, thresholds=thresholds, model=config.cost_model
    )


def _split(metrics: Metrics) -> SplitResult:
    return SplitResult(
        trades=metrics.trades,
        win_rate=metrics.win_rate,
        profit_factor=metrics.profit_factor,
        expectancy=metrics.expectancy,
        max_drawdown=metrics.max_drawdown,
        final_equity=metrics.final_equity,
    )


def _audit_input(
    in_result: BacktestResult,
    out_result: BacktestResult,
    params_hash_in: str,
    params_hash_out: str,
    config: CalibrationConfig,
) -> AuditInput:
    """装配审计入参（**只喂能喂的**）：缺项留 ``None``，由审计自己标 NOT VERIFIED。

    哈希非空是硬要求：两条哈希任一为空，审计的「参数冻结」检验（`PARAM_PROVENANCE`）
    就永远不会触发 —— 那等于把防重拟合的哨兵静默关掉。
    """
    if not params_hash_in or not params_hash_out:
        raise SnapshotValidationError(
            f"{WHERE}.params_hash",
            "审计必须带样本内外的参数哈希（否则参数冻结检验失效）",
        )
    return AuditInput(
        result=in_result,
        out_of_sample=out_result,
        params_hash_in=params_hash_in,
        params_hash_out=params_hash_out,
        cost_model=config.cost_model,
    )


def _audit(
    in_result: BacktestResult,
    out_result: BacktestResult | None,
    params_hash: str,
    config: CalibrationConfig,
) -> AuditReport:
    """跑审计：样本内外用同一份阈值（同一哈希），缺项由审计自己标 NOT VERIFIED。

    样本外那条腿缺失必须**报错**而不是静默放过 —— 一旦没喂进去，审计的 OOS 检验
    就变成 `INSUFFICIENT / NOT VERIFIED`，而 `verdict` 可能依然是 PASS（假绿灯）。
    """
    if out_result is None:
        raise SnapshotValidationError(
            f"{WHERE}.out_of_sample", "审计必须带样本外结果（否则 OOS 检验失效）"
        )
    return audit(_audit_input(in_result, out_result, params_hash, params_hash, config))


def _span_days(bars: Sequence[Bar]) -> float:
    first = datetime.fromisoformat(bars[0].timestamp)
    last = datetime.fromisoformat(bars[-1].timestamp)
    return (last - first).total_seconds() / SECONDS_PER_DAY


def _overrides_text(overrides: tuple[tuple[str, float], ...] | None) -> str:
    if not overrides:
        return "(基线)"
    return ", ".join(f"{key}={value:g}" for key, value in overrides)


def _split_text(result: SplitResult | None) -> str:
    if result is None:
        return "(无)"
    return (
        f"trades={result.trades} win_rate={_num(result.win_rate)} "
        f"profit_factor={_num(result.profit_factor)} expectancy={_num(result.expectancy)} "
        f"max_drawdown={_num(result.max_drawdown)} final_equity={result.final_equity:.4f}"
    )


def _num(value: float | None) -> str:
    return "null" if value is None else f"{value:.4f}"
