"""回测诚实性审计：把"看起来赚钱"拆成证据（卡 4-12）。

设计边界：
- **只读**回测产物（``BacktestResult`` / ``CostModel`` / 字段序列），不改引擎、不改执行层；
- 纯 stdlib（``math`` / ``random`` / ``hashlib`` / ``json``），不引入 numpy/pandas/scipy；
- 检验项设计与判定词汇参照开源项目 ``quant-backtest-validator``（MIT, AuroraCode），
  **算法为本项目自写**；
- 没做的检验输出 ``NOT VERIFIED`` / ``INSUFFICIENT``，绝不用"没发现问题"冒充通过。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from structure_sentinel.backtest.audit.costs import check_costs
from structure_sentinel.backtest.audit.expansion import check_period_expansion
from structure_sentinel.backtest.audit.fill_timing import check_fill_timing
from structure_sentinel.backtest.audit.independence import check_independence
from structure_sentinel.backtest.audit.lookahead import check_lookahead
from structure_sentinel.backtest.audit.oos import check_oos
from structure_sentinel.backtest.audit.randomized import check_randomized_control
from structure_sentinel.backtest.audit.report import assemble
from structure_sentinel.backtest.audit.types import AuditReport
from structure_sentinel.models.contracts import BacktestResult, CostModel

__all__ = [
    "AuditInput",
    "audit",
    "net_total",
    "returns_of",
]

DEFAULT_BAR_SECONDS = 300.0


def returns_of(result: BacktestResult) -> tuple[float, ...]:
    """逐笔净收益（只取已平仓的成交）。"""
    return tuple(
        item.net_return for item in result.outcomes if item.exit_price is not None
    )


def net_total(result: BacktestResult) -> float:
    """总净收益（各笔净收益率求和；用于两个版本之间的相对比较）。"""
    return sum(returns_of(result))


@dataclass(frozen=True, slots=True)
class AuditInput:
    """一次审计的全部输入；缺哪块由对应的检验自己报 NOT VERIFIED。"""

    result: BacktestResult
    optimistic: BacktestResult | None = None
    lagged: BacktestResult | None = None
    out_of_sample: BacktestResult | None = None
    params_hash_in: str | None = None
    params_hash_out: str | None = None
    fields: Mapping[str, Sequence[float]] = field(default_factory=dict)
    bar_seconds: float = DEFAULT_BAR_SECONDS
    expansion_confirmed: str | None = None
    cost_model: CostModel = field(default_factory=CostModel)
    costs_verified_against: str | None = None
    seed: int = 0


def audit(inp: AuditInput) -> AuditReport:
    """跑全部检验并汇总。"""
    returns = returns_of(inp.result)
    baseline = sum(returns)
    sections = (
        check_fill_timing(baseline, _total_or_none(inp.optimistic)),
        check_lookahead(baseline, _total_or_none(inp.lagged)),
        check_period_expansion(
            inp.fields,
            bar_seconds=inp.bar_seconds,
            confirmed=inp.expansion_confirmed,
        ),
        check_randomized_control(returns, seed=inp.seed),
        check_independence(returns),
        check_oos(
            baseline,
            _oos_total(inp.out_of_sample),
            params_hash_in=inp.params_hash_in,
            params_hash_out=inp.params_hash_out,
        ),
        check_costs(inp.cost_model, verified_against=inp.costs_verified_against),
    )
    return assemble(
        sections, backtest_id=inp.result.manifest.backtest_id, trades=len(returns)
    )


def _total_or_none(result: BacktestResult | None) -> float | None:
    """没有对照回测就返回 None（让检验标 NOT VERIFIED，绝不用基准值顶替）。"""
    return None if result is None else net_total(result)


def _oos_total(result: BacktestResult | None) -> float | None:
    return None if result is None else net_total(result)
