"""ETF 流向 / 份额数据集客户端（卡 9-10）。

来源（GitHub 仓库 ``isaergun/etf-flows-data``，GitHub Actions 每天 00:00 / 12:00 UTC 自动更新）：

    https://raw.githubusercontent.com/isaergun/etf-flows-data/main/data/etf_flows.csv   date,ticker,flow_usd
    https://raw.githubusercontent.com/isaergun/etf-flows-data/main/data/etf_shares.csv  date,ticker,shares,price

为什么用它：卡 8-17 的 ETF 份额是 stockanalysis 页面「Assets ÷ price」的**估算**，这里给出份额与净流入的直接序列；
`us_stock._etf_flow` 的占位端点（``etf.example.test``）也不是真源。

诚实边界：这是**第三方个人仓库**（供应链风险）——URL 固定；表头/列数/数值不符一律 ``DataSourceError``（不猜）；
停更或改列由调用方降级。本模块只做「拉取 + 解析 + 取最新一行」，不接 adapter / 脚本（接入点见卡 9-10 §1）。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpTextTransport

BASE_URL = "https://raw.githubusercontent.com/isaergun/etf-flows-data/main/data"
FLOWS_PATH = "/etf_flows.csv"
SHARES_PATH = "/etf_shares.csv"
REQUEST_HEADERS: dict[str, str] = {"User-Agent": "StructureSentinel/0.1"}
FLOWS_HEADER = "date,ticker,flow_usd"
SHARES_HEADER = "date,ticker,shares,price"
WHERE = "etf_flows_data"
_FLOW_COLUMNS = 3
_SHARES_COLUMNS = 4


@dataclass(frozen=True, slots=True)
class EtfFlowRow:
    """``etf_flows.csv`` 的一行（日期 / ticker / 净流入美元）。"""

    day: str
    ticker: str
    flow_usd: float


@dataclass(frozen=True, slots=True)
class EtfSharesRow:
    """``etf_shares.csv`` 的一行（日期 / ticker / 份额 / 价格）。"""

    day: str
    ticker: str
    shares: float
    price: float


def parse_flows_csv(text: str) -> tuple[EtfFlowRow, ...]:
    """解析 ``etf_flows.csv``；表头 / 列数 / 数值不合法 → ``DataSourceError``（带行号）。"""
    rows: list[EtfFlowRow] = []
    for number, line in enumerate(_data_lines(text, FLOWS_HEADER), start=2):
        parts = line.split(",")
        if len(parts) != _FLOW_COLUMNS:
            raise DataSourceError(
                f"{WHERE}: 第 {number} 行列数不是 {_FLOW_COLUMNS}：{len(parts)}"
            )
        rows.append(
            EtfFlowRow(
                day=parts[0].strip(),
                ticker=parts[1].strip(),
                flow_usd=_float(parts[2], number),
            )
        )
    return tuple(rows)


def parse_shares_csv(text: str) -> tuple[EtfSharesRow, ...]:
    """解析 ``etf_shares.csv``；错误口径同 ``parse_flows_csv``。"""
    rows: list[EtfSharesRow] = []
    for number, line in enumerate(_data_lines(text, SHARES_HEADER), start=2):
        parts = line.split(",")
        if len(parts) != _SHARES_COLUMNS:
            raise DataSourceError(
                f"{WHERE}: 第 {number} 行列数不是 {_SHARES_COLUMNS}：{len(parts)}"
            )
        rows.append(
            EtfSharesRow(
                day=parts[0].strip(),
                ticker=parts[1].strip(),
                shares=_float(parts[2], number),
                price=_float(parts[3], number),
            )
        )
    return tuple(rows)


def latest_flow(rows: Sequence[EtfFlowRow], ticker: str) -> EtfFlowRow | None:
    """该 ticker 日期最新的一行（同日多行取最后出现者）；没有该 ticker → ``None``。"""
    matches = [row for row in rows if row.ticker == ticker]
    if not matches:
        return None
    best = max(row.day for row in matches)
    return [row for row in matches if row.day == best][-1]


def latest_shares(rows: Sequence[EtfSharesRow], ticker: str) -> EtfSharesRow | None:
    """该 ticker 日期最新的一行（同日多行取最后出现者）；没有该 ticker → ``None``。"""
    matches = [row for row in rows if row.ticker == ticker]
    if not matches:
        return None
    best = max(row.day for row in matches)
    return [row for row in matches if row.day == best][-1]


def _data_lines(text: str, header: str) -> list[str]:
    """校验表头并返回数据行（空内容 / 表头不符 / 无数据行 → 报错）。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise DataSourceError(f"{WHERE}: CSV 为空")
    if lines[0] != header:
        raise DataSourceError(
            f"{WHERE}: CSV 表头不符（期望 {header}，实际 {lines[0]}）"
        )
    if len(lines) == 1:
        raise DataSourceError(f"{WHERE}: CSV 没有数据行")
    return lines[1:]


def _float(raw: str, number: int) -> float:
    try:
        return float(raw)
    except ValueError as exc:
        raise DataSourceError(f"{WHERE}: 第 {number} 行数值非法：{raw!r}") from exc


class EtfFlowsDataClient:
    """拉 ETF flows / shares CSV（GitHub 数据集，第三方仓库，见卡 9-10）。"""

    def __init__(
        self, transport: HttpTextTransport, *, base_url: str = BASE_URL
    ) -> None:
        self._transport = transport
        self._base_url = base_url

    def flows(self) -> tuple[EtfFlowRow, ...]:
        """返回 ``etf_flows.csv`` 的全部行（按文件顺序）。"""
        text = self._transport.get_text(
            f"{self._base_url}{FLOWS_PATH}", params={}, headers=REQUEST_HEADERS
        )
        return parse_flows_csv(text)

    def shares(self) -> tuple[EtfSharesRow, ...]:
        """返回 ``etf_shares.csv`` 的全部行（按文件顺序）。"""
        text = self._transport.get_text(
            f"{self._base_url}{SHARES_PATH}", params={}, headers=REQUEST_HEADERS
        )
        return parse_shares_csv(text)
