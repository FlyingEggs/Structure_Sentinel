"""期限结构（展期收益率）纯函数（卡 9-24）。

口径（与 4-6 的 fixture 同符号：``annualized_roll_yield=0.118 → BACKWARDATION``）：

- 只用**具体合约**（如 ``AB2705``）：连续合约（``AB0`` / ``AB``）没有 4 位月份后缀，不进期限结构；
  非法月份（``00`` / ``13``）同样丢掉；
- 选合约对：按 ``position``（持仓量）**降序**取前 2（同值按 ``symbol`` 升序定序），
  再按 ``(年, 月)`` 升序定为 near / far；
- 年化展期收益率：``ln(P_near / P_far) / months × 12``，``months = (fy−ny)×12 + (fm−nm)``；
  ``> 0`` → ``BACKWARDATION``（近月贵 / 贴水）；``< 0`` → ``CONTANGO``；``== 0`` → ``FLAT``；
- **价格用新浪 ``trade``（最新价）** —— 其 ``close / settlement`` 盘中是 ``0.00``；这是**估算口径**
  （非结算价），不接引擎阈值；任一步给不出就返回 ``None``（不猜）。

零 I/O、不取当前时间。
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass

from structure_sentinel.models.contracts import TermStructure
from structure_sentinel.services.sources.sina_contracts import ContractQuote

MONTH_PATTERN = re.compile(r"^[A-Za-z]{1,2}(\d{2})(\d{2})$")
MONTHS_PER_YEAR = 12
CENTURY = 2000
MIN_CONTRACTS = 2


@dataclass(frozen=True, slots=True)
class MonthPair:
    """主力 / 次主力（按持仓量取前 2，再按月份排序）。"""

    near: str
    far: str
    months: int


@dataclass(frozen=True, slots=True)
class TermSignal:
    """期限结构结论：年化展期收益率 + 档位 + 用的两个合约。"""

    roll_yield: float
    term_structure: TermStructure
    near: str
    far: str
    months: int


def is_continuous(symbol: str) -> bool:
    """没有 4 位月份后缀 → 连续合约（``AB0`` / ``AB``）。"""
    return MONTH_PATTERN.match(symbol.strip()) is None


def pick_pair(quotes: Sequence[ContractQuote]) -> MonthPair | None:
    """按持仓量取前 2 个具体合约，按月份升序定为 near / far；凑不出 → ``None``（不猜）。"""
    picked = _picked(quotes)
    if picked is None:
        return None
    near, far, months = picked
    return MonthPair(near=near.symbol, far=far.symbol, months=months)


def annualized_roll_yield(
    near_price: float, far_price: float, months: int
) -> float | None:
    """``ln(P_near / P_far) / months × 12``；价格非正或月数非正 → ``None``。"""
    if near_price <= 0.0 or far_price <= 0.0 or months <= 0:
        return None
    return math.log(near_price / far_price) / months * MONTHS_PER_YEAR


def term_type(value: float) -> TermStructure:
    """> 0 → BACKWARDATION（近月贵）；< 0 → CONTANGO；== 0 → FLAT。"""
    if value > 0.0:
        return "BACKWARDATION"
    if value < 0.0:
        return "CONTANGO"
    return "FLAT"


def term_signal(quotes: Sequence[ContractQuote]) -> TermSignal | None:
    """全合约报价 → 期限结构结论；任一步给不出 → ``None``。"""
    picked = _picked(quotes)
    if picked is None:
        return None
    near, far, months = picked
    roll = annualized_roll_yield(near.trade, far.trade, months)
    if roll is None:
        return None
    return TermSignal(
        roll_yield=roll,
        term_structure=term_type(roll),
        near=near.symbol,
        far=far.symbol,
        months=months,
    )


def _picked(
    quotes: Sequence[ContractQuote],
) -> tuple[ContractQuote, ContractQuote, int] | None:
    items = _month_quotes(quotes)
    if len(items) < MIN_CONTRACTS:
        return None
    ranked = sorted(items, key=lambda item: (-item[0].position, item[0].symbol))[
        :MIN_CONTRACTS
    ]
    ranked.sort(key=lambda item: item[1])
    (near, near_ym), (far, far_ym) = ranked
    months = (far_ym[0] - near_ym[0]) * MONTHS_PER_YEAR + (far_ym[1] - near_ym[1])
    if months <= 0:
        return None
    return near, far, months


def _month_quotes(
    quotes: Sequence[ContractQuote],
) -> list[tuple[ContractQuote, tuple[int, int]]]:
    """带有效月份后缀的合约 + 解析出的 (年, 月)；连续合约与非法月份被丢掉。"""
    items: list[tuple[ContractQuote, tuple[int, int]]] = []
    for quote in quotes:
        year_month = _year_month(quote.symbol)
        if year_month is not None:
            items.append((quote, year_month))
    return items


def _year_month(symbol: str) -> tuple[int, int] | None:
    match = MONTH_PATTERN.match(symbol.strip())
    if match is None:
        return None
    month = int(match.group(2))
    if not 1 <= month <= MONTHS_PER_YEAR:
        return None
    return CENTURY + int(match.group(1)), month


__all__ = [
    "MonthPair",
    "TermSignal",
    "annualized_roll_yield",
    "is_continuous",
    "pick_pair",
    "term_signal",
    "term_type",
]
