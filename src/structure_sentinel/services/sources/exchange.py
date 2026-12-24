"""交易所行情客户端（卡 9-43）：东方财富 ``push2his`` 主连日线 → 报价（零 key）。

口径（本机实测 2026-12-23）：

- 请求：``GET https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=113.hcm&klt=101&fqt=0&lmt=1…``；
- ``secid`` = ``<市场>.<品种小写>m``：``SHFE → 113.``、``DCE → 114.``、``CZCE → 115.``（``m`` = 主连）；
- 响应：``{"data": {"name": "热卷主连", "klines": ["2026-12-23,3108,3120,3129,3106,414560", …]}}``；
- ``klines`` 每行字段序是 **日期, 开, 收, 高, 低, 量**（**不是** O/H/L/C，与新浪 ``o,h,l,c`` 不同！）；
- 只取最后一行（``lmt=1``）→ ``{"trade_date","open","last","high","low","volume","name"}``；
- 合约规格（``tick_size`` / ``min_order_size``）**不在此源**：由 `services.adapters.commodity.CONTRACT_SPECS` 提供；
- 席位、期限结构不在本客户端范围（卡 9-43 D5：席位可降级「无席位」）。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, cast

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTextTransport, HttpTransport
from structure_sentinel.services.sources.sina_futures import SinaFuturesClient

DEFAULT_BASE_URL = "https://push2his.eastmoney.com"
KLINE_PATH = "/api/qt/stock/kline/get"
# 降级源（卡 9-43）：`push2his` 被限流时用另一个 host 的实时快照
SNAPSHOT_BASE_URL = "https://push2.eastmoney.com"
SNAPSHOT_PATH = "/api/qt/stock/get"
SNAPSHOT_FIELDS = "f43,f44,f45,f46,f57,f58,f59,f161"
SNAPSHOT_LAST = "f43"
SNAPSHOT_HIGH = "f44"
SNAPSHOT_LOW = "f45"
SNAPSHOT_OPEN = "f46"
SNAPSHOT_NAME = "f58"
SNAPSHOT_DECIMALS = "f59"
SNAPSHOT_VOLUME = "f161"
DEFAULT_ATTEMPTS = 3
DEFAULT_CACHE_TTL_S = 0.0
ACCEPT_JSON = {
    "accept": "application/json",
    "referer": "https://quote.eastmoney.com/",
    # 实测（2026-12-23）：不带浏览器 UA 时 push2his 会「Server disconnected」（httpx 默认 UA 被拒）
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
}
WHERE = "exchange"
# 三级源的日志/错误标签（卡 9-43）
KLINE_SOURCE = "push2his"
SNAPSHOT_SOURCE = "push2"
SINA_SOURCE = "sina"
SINA_LAST_ROWS = 1
DEFAULT_EXCHANGE = "SHFE"
EXCHANGE_MARKETS: dict[str, str] = {"SHFE": "113", "DCE": "114", "CZCE": "115"}
MAIN_CONTRACT_SUFFIX = "m"
FIELDS1 = "f1,f2,f3,f4,f5,f6"
FIELDS2 = "f51,f52,f53,f54,f55,f56"
DAILY_KLT = "101"
NO_ADJUST = "0"
FAR_FUTURE = "20500101"
LAST_ROWS = "1"
KLINE_SEPARATOR = ","
DATE_INDEX = 0
OPEN_INDEX = 1
CLOSE_INDEX = 2
HIGH_INDEX = 3
LOW_INDEX = 4
VOLUME_INDEX = 5
KLINE_ARITY = 6
# 旧「探测源」载荷与未来扩展端点的附加段：原样带回给适配器（真实东财 kline 没有这些键）
PASSTHROUGH_KEYS: tuple[str, ...] = (
    "last",
    "high",
    "low",
    "rules",
    "term_structure",
    "taker_buy_ratio",
    "volume_change_pct",
)


def exchange_secid(exchange: str, symbol: str) -> str:
    """交易所 + 品种代码 → 东财 ``secid``：``("SHFE", "HC") → "113.hcm"``（主连）。"""
    market = EXCHANGE_MARKETS.get(exchange.strip().upper())
    if market is None:
        raise DataSourceError(f"{WHERE}.exchange 不支持的交易所：{exchange}")
    return f"{market}.{symbol.strip().lower()}{MAIN_CONTRACT_SUFFIX}"


class ExchangeClient(DataSourceBase):
    """商品期货日线行情（东财主连）数据源。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        snapshot_base_url: str = SNAPSHOT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = DEFAULT_CACHE_TTL_S,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._base_url = base_url
        self._snapshot_base_url = snapshot_base_url

    def fetch(
        self, symbol: str, *, exchange: str = DEFAULT_EXCHANGE
    ) -> Mapping[str, Any]:
        """取回某品种主连的**最近一根日线**（``trade_date/open/last/high/low/volume/name``）。

        三级源，**逐级降级**（实测 2026-12-23：东财对本机 IP 限流时 ``push2his`` 与 ``push2`` 都会
        ``Server disconnected``）：① ``push2his`` 日线；② ``push2`` 快照（按 ``f59`` 小数位缩放）；
        ③ **新浪期货日线**（另一家，复用 `SinaFuturesClient` 的 JSONP 解析）。全部失败 → 抛出（不编造价格）。
        """
        failures: list[str] = []
        for name, source in (
            (KLINE_SOURCE, self._from_kline),
            (SNAPSHOT_SOURCE, self._from_snapshot),
            (SINA_SOURCE, self._from_sina),
        ):
            quote = self._attempt(name, source, symbol, exchange, failures)
            if quote is not None:
                return quote
        raise DataSourceError(f"{WHERE} 全部行情源失败（{' / '.join(failures)}）")

    def _attempt(
        self,
        name: str,
        source: Callable[[str, str], Mapping[str, Any]],
        symbol: str,
        exchange: str,
        failures: list[str],
    ) -> Mapping[str, Any] | None:
        """跑一级源：成功返回报价，失败把「源名 + 原因」记进 ``failures`` 并返回 ``None``。"""
        try:
            return source(symbol, exchange)
        except DataSourceError as exc:
            failures.append(f"{name}: {exc}")
            return None

    def _from_kline(self, symbol: str, exchange: str) -> Mapping[str, Any]:
        payload = self.get_json(
            f"{self._base_url}{KLINE_PATH}",
            params=_kline_params(exchange, symbol),
            headers=dict(ACCEPT_JSON),
        )
        return quote_from_payload(payload)

    def _from_snapshot(self, symbol: str, exchange: str) -> Mapping[str, Any]:
        payload = self.get_json(
            f"{self._snapshot_base_url}{SNAPSHOT_PATH}",
            params=_snapshot_params(exchange, symbol),
            headers=dict(ACCEPT_JSON),
        )
        return quote_from_snapshot(payload)

    def _from_sina(self, symbol: str, _exchange: str) -> Mapping[str, Any]:
        """第三级：新浪期货日线（JSONP）。传输没有 ``get_text`` → 直接失败，交给上层汇总。"""
        if not hasattr(self._transport, "get_text"):
            raise DataSourceError(f"{WHERE}.sina 传输不支持 get_text")
        rows = SinaFuturesClient(
            cast(HttpTextTransport, self._transport)
        ).fetch_daily_bars(symbol, SINA_LAST_ROWS)
        row = rows[-1]
        return {
            "name": None,
            "trade_date": row.date,
            "open": row.open,
            "last": row.close,
            "high": row.high,
            "low": row.low,
            "volume": row.volume,
        }


def _kline_params(exchange: str, symbol: str) -> dict[str, str]:
    return {
        "secid": exchange_secid(exchange, symbol),
        "fields1": FIELDS1,
        "fields2": FIELDS2,
        "klt": DAILY_KLT,
        "fqt": NO_ADJUST,
        "end": FAR_FUTURE,
        "lmt": LAST_ROWS,
    }


def quote_from_payload(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    """``data.klines`` 的最后一行 → 报价段；缺段/空数组/字段不足一律 ``DataSourceError``。

    ``data`` 里若另有 ``PASSTHROUGH_KEYS``（旧探测源 / 未来的扩展端点），**原样带回**：
    适配器会用它覆盖静态规格表（真实东财 kline 响应没有这些键）。
    """
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise DataSourceError(f"{WHERE}.data 必须是 JSON 对象")
    klines = data.get("klines")
    if not isinstance(klines, list) or not klines:
        raise DataSourceError(f"{WHERE}.klines 为空：{data.get('name')}")
    quote = dict(_quote_from_row(str(klines[-1]), name=data.get("name")))
    for key in PASSTHROUGH_KEYS:
        if key in data:
            quote[key] = data[key]
    return quote


def _quote_from_row(row: str, *, name: object) -> Mapping[str, Any]:
    """东财 kline 行（日期, 开, 收, 高, 低, 量）→ 报价字典（字段序**不能**按 O/H/L/C 猜）。"""
    parts = row.split(KLINE_SEPARATOR)
    if len(parts) < KLINE_ARITY:
        raise DataSourceError(f"{WHERE}.klines 行字段不足：{row}")
    return {
        "name": name,
        "trade_date": parts[DATE_INDEX],
        "open": _number(parts[OPEN_INDEX], row),
        "last": _number(parts[CLOSE_INDEX], row),
        "high": _number(parts[HIGH_INDEX], row),
        "low": _number(parts[LOW_INDEX], row),
        "volume": _number(parts[VOLUME_INDEX], row),
    }


def _number(text: str, row: str) -> float:
    try:
        return float(text)
    except ValueError as exc:
        raise DataSourceError(f"{WHERE}.klines 数值非法：{row}") from exc


def _snapshot_params(exchange: str, symbol: str) -> dict[str, str]:
    return {"secid": exchange_secid(exchange, symbol), "fields": SNAPSHOT_FIELDS}


def quote_from_snapshot(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    """``push2`` 快照（``f43/f44/f45/f46/f161``，按 ``f59`` 小数位缩放）→ 同形报价。

    实测 2026-12-23：``113.hcm`` → ``f43=3120 f44=3129 f45=3106 f46=3108 f59=0 f161=178929``；
    ``114.im`` → ``f43=6215 … f59=1``（⇒ 621.5，**必须按小数位缩放**）。
    """
    data = payload.get("data")
    if not isinstance(data, Mapping):
        raise DataSourceError(f"{WHERE}.snapshot.data 必须是 JSON 对象")
    decimals = data.get(SNAPSHOT_DECIMALS)
    if isinstance(decimals, bool) or not isinstance(decimals, int) or decimals < 0:
        raise DataSourceError(f"{WHERE}.snapshot.f59 非法小数位：{decimals!r}")
    scale = 10**decimals
    return {
        "name": data.get(SNAPSHOT_NAME),
        "trade_date": None,
        "open": _scaled(data, SNAPSHOT_OPEN, scale),
        "last": _scaled(data, SNAPSHOT_LAST, scale),
        "high": _scaled(data, SNAPSHOT_HIGH, scale),
        "low": _scaled(data, SNAPSHOT_LOW, scale),
        "volume": _scaled(data, SNAPSHOT_VOLUME, scale),
    }


def _scaled(data: Mapping[str, Any], key: str, scale: int) -> float:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataSourceError(f"{WHERE}.snapshot.{key} 缺失或非数值：{value!r}")
    return float(value) / scale


__all__ = [
    "DEFAULT_BASE_URL",
    "EXCHANGE_MARKETS",
    "KLINE_PATH",
    "SNAPSHOT_BASE_URL",
    "SNAPSHOT_PATH",
    "ExchangeClient",
    "exchange_secid",
    "quote_from_payload",
    "quote_from_snapshot",
]
