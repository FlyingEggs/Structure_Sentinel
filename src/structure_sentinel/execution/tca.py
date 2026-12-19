"""TCA（最小闭环，卡 9-7）：把「成交价 vs 委托价」的实际滑点汇总，并与成本假设对照。

口径：

- ``slippage_bps`` **正数 = 不利成本**（``execution.paper_trader`` 的约定）；``None`` = 没测（老日志 /
  未做滑点模拟的记录）→ 不计入；**没有样本返回 ``None``**，不用 0 冒充「零滑点」；
- 对照的假设 = **单边**成本 ``(spread_bps + slippage_bps) / 2``（与 ``backtest.costs.one_side_fraction``
  同口径；这里就地算，避免 ``execution`` 依赖 ``backtest``）；``mean_bps > 假设`` → ``EXCEEDS_COST_MODEL``；
- 三态：``INSUFFICIENT``（没样本）/ ``WITHIN_COST_MODEL`` / ``EXCEEDS_COST_MODEL``。

诚实边界：纸交易默认滑点 0 → 当前记录的 realized 也是 0。本模块交付的是**记录口径 + 汇总 + 对照**；
真实滑点测量要等卡 4-10（LiveTrader）。
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from structure_sentinel.models.contracts import CostModel, TradeRecord

INSUFFICIENT = "INSUFFICIENT"
WITHIN_COST_MODEL = "WITHIN_COST_MODEL"
EXCEEDS_COST_MODEL = "EXCEEDS_COST_MODEL"
HALF = 2.0


@dataclass(frozen=True, slots=True)
class SlippageSummary:
    """一批成交的实际滑点摘要（bps，正=不利成本）。"""

    count: int
    mean_bps: float
    median_bps: float
    worst_bps: float


def summarize_slippage(records: Sequence[TradeRecord]) -> SlippageSummary | None:
    """只统计带 ``slippage_bps`` 的记录；没有样本返回 ``None``（不用 0 冒充）。"""
    values = [
        record.slippage_bps for record in records if record.slippage_bps is not None
    ]
    if not values:
        return None
    return SlippageSummary(
        count=len(values),
        mean_bps=statistics.fmean(values),
        median_bps=statistics.median(values),
        worst_bps=max(values),
    )


def assumed_one_side_bps(model: CostModel) -> float:
    """单边成本假设（bps）= ``(spread_bps + slippage_bps) / 2``（与回测 ``fill_price`` 同口径）。"""
    return (model.spread_bps + model.slippage_bps) / HALF


def compare_to_cost_model(summary: SlippageSummary | None, model: CostModel) -> str:
    """实际滑点均值 vs 单边假设：三态（没样本 → ``INSUFFICIENT``）。"""
    if summary is None:
        return INSUFFICIENT
    if summary.mean_bps > assumed_one_side_bps(model):
        return EXCEEDS_COST_MODEL
    return WITHIN_COST_MODEL
