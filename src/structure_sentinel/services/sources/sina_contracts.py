"""新浪财经-期货-品种映射（node）与全合约报价（卡 9-24）。

口径（本机实测 2026-12-20）：

- 品种 → node（mark）：``GET https://vip.stock.finance.sina.com.cn/quotes_service/view/js/qihuohangqing.js``
  （**是 JS 不是 JSON**：``ARRFUTURESNODES = { czce : ['郑州商品交易所', ['PTA', 'pta_qh', '16'], …] }``；
  响应头是 ``application/javascript`` **不带 charset** ⇒ 必须自己解码：``get_bytes`` → utf-8 严格失败回退 gb18030）
  —— 用正则取 ``['中文名', 'mark', …]``（**3 元组与 4 元组都有**，如 ``['黄金', 'hj_qh', '19', 'futures.fu_dig2']``），
  并跳过 ``//`` 注释行；螺纹钢实测 = ``['螺纹钢', 'lwg_qh', '21']``；
  **node 用 mark（``lwg_qh``）而不是序号**：实测 ``node=21`` / ``node=shfe`` 都返回 ``[]``；
- 全合约：``GET .../Market_Center.getHQFuturesData?page=1&sort=position&asc=0&node={mark}&base=futures``
  （顶层是**数组**，用 ``HttpValueTransport.get_json_value``）；
- 每项：``symbol``（``RB0`` 连续 / ``RB2705`` 具体合约）、``name``、``exchange``、``trade``（最新价）、
  ``high`` / ``low``、``volume``、``position``（持仓量）、``tradedate``；数值都是**字符串**；
- 一次调用只发一次请求（新浪注明采集速度易封 IP）。本模块只取数，不做业务判断。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError

WHERE = "sina_contracts"
MARKS_URL = (
    "https://vip.stock.finance.sina.com.cn/quotes_service/view/js/qihuohangqing.js"
)
CONTRACTS_URL = (
    "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
    "Market_Center.getHQFuturesData"
)
HEADERS: dict[str, str] = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
    "Referer": "https://finance.sina.com.cn/futuremarket/",
}
# JS 里的 `['中文名', 'mark', ...]`（单引号、键名未加引号，不是合法 JSON；3 元组与 4 元组都有）
MARK_PATTERN = re.compile(r"\[\s*'([^']+)'\s*,\s*'([^']+)'\s*,\s*[^\[\]]*\]")
COMMENT_PREFIX = "//"
SYMBOL_PATTERN = re.compile(r"^[A-Za-z]{1,2}\d{0,4}$")
QUOTE_PARAMS: dict[str, str] = {
    "page": "1",
    "sort": "position",
    "asc": "0",
    "base": "futures",
}


@dataclass(frozen=True, slots=True)
class SymbolMark:
    """品种中文名 → 新浪 node（mark）。"""

    name: str
    mark: str


@dataclass(frozen=True, slots=True)
class ContractQuote:
    """一个合约的实时快照（新浪字段是字符串，这里转 float；缺 / 坏 → 报错，不填 0）。"""

    symbol: str
    name: str
    exchange: str
    trade: float
    high: float
    low: float
    position: float
    volume: float
    trade_date: str


def parse_marks(js: str) -> tuple[SymbolMark, ...]:
    """从 ``qihuohangqing.js`` 里正则取 ``['中文名', 'mark', …]``（跳过 ``//`` 注释行）。"""
    pairs: list[tuple[str, str]] = []
    for line in js.splitlines():
        if line.strip().startswith(COMMENT_PREFIX):
            continue
        pairs.extend(MARK_PATTERN.findall(line))
    if not pairs:
        raise DataSourceError(f"{WHERE}.marks 未解析到品种映射（JS 可能已改版）")
    return tuple(
        SymbolMark(name=name.strip(), mark=mark.strip()) for name, mark in pairs
    )


def _decode(body: bytes) -> str:
    """``qihuohangqing.js`` 响应头不带 charset ⇒ utf-8 严格失败回退 gb18030。"""
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        return body.decode("gb18030", errors="replace")


def parse_contracts(payload: object) -> tuple[ContractQuote, ...]:
    """``getHQFuturesData`` 的数组 → ``ContractQuote``；非数组 / 空数组 → ``DataSourceError``。"""
    if not isinstance(payload, list):
        raise DataSourceError(f"{WHERE}.contracts 顶层必须是数组")
    if not payload:
        raise DataSourceError(f"{WHERE}.contracts 全合约为空（node 可能不对）")
    return tuple(_quote(item, index) for index, item in enumerate(payload))


def _quote(item: object, index: int) -> ContractQuote:
    where = f"{WHERE}.contracts[{index}]"
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    symbol = _text(item.get("symbol"), f"{where}.symbol")
    if SYMBOL_PATTERN.match(symbol) is None:
        raise DataSourceError(f"{where}.symbol 不是合约代码：{symbol!r}")
    return ContractQuote(
        symbol=symbol,
        name=_text(item.get("name"), f"{where}.name"),
        exchange=_text(item.get("exchange"), f"{where}.exchange"),
        trade=_number(item.get("trade"), f"{where}.trade"),
        high=_number(item.get("high"), f"{where}.high"),
        low=_number(item.get("low"), f"{where}.low"),
        position=_number(item.get("position"), f"{where}.position"),
        volume=_number(item.get("volume"), f"{where}.volume"),
        trade_date=_text(item.get("tradedate"), f"{where}.tradedate"),
    )


def _text(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DataSourceError(f"{where} 必须是非空字符串")
    return value.strip()


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise DataSourceError(f"{where} 不是数字：{value!r}")
    try:
        return float(value)
    except ValueError:
        raise DataSourceError(f"{where} 不是数字：{value!r}") from None


class SinaContractsTransport(Protocol):
    """这条线要的两个端口：GBK 字节（映射 JS）+ 任意 JSON 值（全合约数组）。"""

    def get_bytes(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> bytes: ...

    def get_json_value(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Any: ...


class SinaContractsClient:
    """新浪品种映射（字节 → 解码）+ 全合约（JSON 数组）客户端；注入同一 transport，不缓存。"""

    def __init__(self, transport: SinaContractsTransport) -> None:
        self._transport = transport

    def fetch_marks(self) -> tuple[SymbolMark, ...]:
        """取 ``qihuohangqing.js`` 并解析出全部 「中文名 → mark」。"""
        raw = self._transport.get_bytes(MARKS_URL, params={}, headers=dict(HEADERS))
        return parse_marks(_decode(raw))

    def mark_for(self, name: str) -> str:
        """按品种中文名查 mark；空名 → ``SnapshotValidationError``，查不到 → ``DataSourceError``。"""
        key = name.strip()
        if not key:
            raise SnapshotValidationError(f"{WHERE}.name", "品种名不能为空")
        for item in self.fetch_marks():
            if item.name == key:
                return item.mark
        raise DataSourceError(f"{WHERE}.marks 找不到品种：{name!r}")

    def fetch_contracts(self, mark: str) -> tuple[ContractQuote, ...]:
        """按 node（mark）取该品种全部可交易合约 + 最新价 / 持仓量。"""
        key = mark.strip()
        if not key:
            raise SnapshotValidationError(f"{WHERE}.mark", "mark 不能为空")
        value = self._transport.get_json_value(
            CONTRACTS_URL,
            params={**QUOTE_PARAMS, "node": key},
            headers=dict(HEADERS),
        )
        return parse_contracts(value)


__all__ = [
    "CONTRACTS_URL",
    "HEADERS",
    "MARKS_URL",
    "ContractQuote",
    "SinaContractsClient",
    "SinaContractsTransport",
    "SymbolMark",
    "parse_contracts",
    "parse_marks",
]
