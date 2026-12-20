"""商品季节性统计的纯函数层（卡 9-20）：月收益 → 月份效应 → 渲染。

职责边界（本模块**零 I/O**、不取当前时间、不发请求）：

- ``monthly_returns``：把（升序）日线折成「（日历月, 月收益%）」序列 —— 每月取**最后一根**收盘，
  月收益 = 本月末 ÷ 上月末 − 1；首月不计、缺月直接衔接、不补缺月；
- ``monthly_effects``：按日历月 1..12 汇总 ``count`` / 均值 / 胜率 / 中位数；**样本 < 5 的月份不出统计量**；
- ``render_markdown`` / ``render_json``：逐品种表格 + 固定免责（★ 只作参考，不接引擎阈值）。

输入复用 ``services.commodity_universe.DailyPoint``（date/close/volume/open_interest）。
"""

from __future__ import annotations

import itertools
import json
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.commodity_universe import DailyPoint

WHERE = "seasonality"
DASH = "-"
MONTHS_PER_YEAR = 12
MIN_SAMPLES = 5
PERCENT = 100.0
MEAN_DIGITS = 2
WIN_DIGITS = 1
MEDIAN_DIGITS = 2
INSUFFICIENT = "样本不足"
EMPTY = "（无）"
DAY_LENGTH = 10
MONTH_KEY_LENGTH = 7
MONTH_OFFSET = 5
MONTH_SLICE_END = 7

SEASONALITY_NOTES: tuple[str, ...] = (
    "季节性仅为历史统计参考：样本小、结构会变，不构成买卖建议、不作为引擎开关。",
    "月收益 = 本月末收盘 ÷ 上月末收盘 − 1（首月不计、缺月直接衔接、不补缺月）。",
    "样本 < 5 的月份不出均值/胜率/中位数（样本不足 → 不猜）。",
)

MONTH_HEADER = "| 月 | 样本 | 平均收益% | 胜率% | 中位数% |"
MONTH_RULE = "|---|---|---|---|---|"


@dataclass(frozen=True, slots=True)
class MonthStat:
    """某个日历月的历史统计（样本不足时三个统计量全 ``None``）。"""

    month: int
    count: int
    mean_pct: float | None = None
    win_rate: float | None = None
    median_pct: float | None = None


@dataclass(frozen=True, slots=True)
class SymbolSeasonality:
    """一个品种的月份效应（取数/计算失败时只带 ``error``）。"""

    symbol: str
    bars: int
    months: tuple[MonthStat, ...] = ()
    error: str | None = None


@dataclass(frozen=True, slots=True)
class SeasonalityReport:
    """一份季节性报告：生成时间 + 逐品种结果 + 口径。"""

    generated_at: str
    symbols: tuple[SymbolSeasonality, ...]
    notes: tuple[str, ...] = SEASONALITY_NOTES


def monthly_returns(points: Sequence[DailyPoint]) -> tuple[tuple[int, float], ...]:
    """把日线折成 ``(日历月, 月收益%)`` 序列（首月不计）。"""
    if not points:
        return ()
    closes: dict[str, float] = {}
    for point in points:
        closes[_month_key(point.date)] = point.close
    keys = sorted(closes)
    returns: list[tuple[int, float]] = []
    for prev_key, cur_key in itertools.pairwise(keys):
        prev_close = closes[prev_key]
        cur_close = closes[cur_key]
        if prev_close <= 0.0 or cur_close <= 0.0:
            raise SnapshotValidationError(f"{WHERE}.close", "收盘价必须为正")
        returns.append(
            (
                int(cur_key[MONTH_OFFSET:MONTH_SLICE_END]),
                (cur_close / prev_close - 1.0) * PERCENT,
            )
        )
    return tuple(returns)


def monthly_effects(returns: Sequence[tuple[int, float]]) -> tuple[MonthStat, ...]:
    """按日历月 1..12 汇总；样本 < ``MIN_SAMPLES`` 的月份三项统计量全 ``None``。"""
    stats: list[MonthStat] = []
    for month in range(1, MONTHS_PER_YEAR + 1):
        values = [pct for item_month, pct in returns if item_month == month]
        count = len(values)
        if count < MIN_SAMPLES:
            stats.append(MonthStat(month=month, count=count))
            continue
        stats.append(
            MonthStat(
                month=month,
                count=count,
                mean_pct=statistics.fmean(values),
                win_rate=sum(1 for value in values if value > 0.0) / count,
                median_pct=statistics.median(values),
            )
        )
    return tuple(stats)


def render_markdown(report: SeasonalityReport) -> str:
    """渲染 Markdown：逐品种 12 个月表格（样本不足写「样本不足」）。"""
    lines = [
        f"# 商品季节性（月份效应） · {_day(report.generated_at)}",
        "",
        f"- 生成时间（UTC）：{report.generated_at}",
        "",
    ]
    if not report.symbols:
        lines.extend([EMPTY, ""])
    for item in report.symbols:
        lines.extend(_symbol_block(item))
    lines.extend(["## 口径与免责", ""])
    lines.extend(f"- {_cell(note)}" for note in report.notes)
    return "\n".join(lines)


def render_json(report: SeasonalityReport) -> str:
    """机读 JSON（``generated_at`` / ``symbols[]`` / ``notes``；键稳定、``sort_keys=True``）。"""
    payload = {
        "generated_at": report.generated_at,
        "symbols": [_symbol_payload(item) for item in report.symbols],
        "notes": list(report.notes),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _symbol_block(item: SymbolSeasonality) -> list[str]:
    if item.error is not None:
        return [f"## {item.symbol}（取数失败）", "", f"- 错误：{_cell(item.error)}", ""]
    lines = [f"## {item.symbol}（{item.bars} 根）", ""]
    if not item.months:
        return [*lines, EMPTY, ""]
    lines.extend([MONTH_HEADER, MONTH_RULE])
    lines.extend(
        f"| {stat.month} | {stat.count} | {_mean(stat.mean_pct)} | {_win(stat.win_rate)} "
        f"| {_median(stat.median_pct)} |"
        for stat in item.months
    )
    lines.append("")
    return lines


def _symbol_payload(item: SymbolSeasonality) -> dict[str, object]:
    return {
        "symbol": item.symbol,
        "bars": item.bars,
        "error": item.error,
        "months": [
            {
                "month": stat.month,
                "count": stat.count,
                "mean_pct": stat.mean_pct,
                "win_rate": stat.win_rate,
                "median_pct": stat.median_pct,
            }
            for stat in item.months
        ],
    }


def _month_key(day: str) -> str:
    if len(day) < MONTH_KEY_LENGTH or day[4] != "-":
        raise SnapshotValidationError(f"{WHERE}.date", f"日期必须是 YYYY-MM：{day!r}")
    key = day[:MONTH_KEY_LENGTH]
    try:
        month = int(key[MONTH_OFFSET:MONTH_SLICE_END])
    except ValueError:
        raise SnapshotValidationError(
            f"{WHERE}.date", f"日期必须是 YYYY-MM：{day!r}"
        ) from None
    if not 1 <= month <= MONTHS_PER_YEAR:
        raise SnapshotValidationError(f"{WHERE}.date", f"月份越界：{day!r}")
    return key


def _mean(value: float | None) -> str:
    return INSUFFICIENT if value is None else f"{value:.{MEAN_DIGITS}f}"


def _win(value: float | None) -> str:
    return INSUFFICIENT if value is None else f"{value * PERCENT:.{WIN_DIGITS}f}"


def _median(value: float | None) -> str:
    return INSUFFICIENT if value is None else f"{value:.{MEDIAN_DIGITS}f}"


def _day(stamp: str) -> str:
    """章节标题里的日期：取前 10 个字符（短串切片即原样返回，不需要再分支）。"""
    return stamp[:DAY_LENGTH]


def _cell(value: object) -> str:
    text = DASH if value is None else str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")


__all__ = [
    "MIN_SAMPLES",
    "SEASONALITY_NOTES",
    "MonthStat",
    "SeasonalityReport",
    "SymbolSeasonality",
    "monthly_effects",
    "monthly_returns",
    "render_json",
    "render_markdown",
]
