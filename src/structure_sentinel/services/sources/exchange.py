"""交易所行情客户端（卡 9-43）：东方财富 ``push2his`` 主连日线 → 报价（零 key）。

卡 9-46 追加（三级源的健康记忆 + 分类重试，**不猜数据**）：

- **源健康记忆**：进程内 ``_SOURCE_HEALTH`` 按源名记「连续失败次数 + 熔断到期时刻」；连续
  ``FAIL_THRESHOLD=2`` 次失败 → 该源熔断 ``OPEN_SECONDS=120`` 秒（本轮其余品种直接跳过，省掉
  每品种白等的 3 次 attempts）；到点自动半开（再试一次，成功即清零恢复）。熔断只影响「先试谁」，
  三级全挂照样抛 ``全部行情源失败``（D1）。
- **分类重试**：限流/断连/SSL（传输层，收敛成 ``_RetryableError``）→ 短退避 ``BACKOFF_S`` 重试；
  响应结构错（``klines 为空`` / ``数值非法`` / 字段不足）→ **不重试**，立刻降级下一源（D2）。
- **诚实标注**：每份报价带 ``source``（``push2his`` / ``push2`` / ``sina``），见 ``fetch``。
- **顺序可配**：默认 ``SOURCE_ORDER``；只有 ``SENTINEL_EXCHANGE_SOURCE_ORDER`` 能改主源（D5）。

卡 9-47 追加（**只抽公共 helper，三级口径与字段序一字未动**）：熔断记忆与退避刻度原本只在
``ExchangeClient`` 里，金属报价源（``binance:PAXGUSDT``）要复用同一份 ``_SOURCE_HEALTH`` ⇒ 把
``breaker_available`` / ``record_source_failure`` / ``record_source_success`` / ``pauses``
提到模块级，``ExchangeClient`` 改为委托。阈值（``FAIL_THRESHOLD`` / ``OPEN_SECONDS`` /
``BACKOFF_S``）仍然只有这一处。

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

import logging
import os
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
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
# —— 卡 9-46：源健康记忆（熔断）+ 分类重试 + 顺序可配 ——
SINGLE_ATTEMPT = 1
FAIL_THRESHOLD = 2
OPEN_SECONDS = 120.0
# 第 1/2 次重试前的等待（秒）；重试次数多于刻度时沿用最后一档
BACKOFF_S: tuple[float, ...] = (0.5, 1.5)
SOURCE_ORDER_ENV = "SENTINEL_EXCHANGE_SOURCE_ORDER"
SOURCE_ORDER_SEPARATOR = ","
# 默认顺序（D5）：改主源只允许经环境变量，不在代码里写死另一套
SOURCE_ORDER: tuple[str, ...] = (KLINE_SOURCE, SNAPSHOT_SOURCE, SINA_SOURCE)
BREAKER_SKIPPED = "熔断中（跳过）"
DEFAULT_SLEEPER: Callable[[float], None] = time.sleep
_LOGGER = logging.getLogger(__name__)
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


@dataclass(frozen=True, slots=True)
class SourceHealth:
    """一级行情源的熔断记忆（卡 9-46）：连续失败次数 + 熔断到期时刻（monotonic 秒）。"""

    failures: int = 0
    open_until: float | None = None


# 进程内熔断记忆（按**源名**）：商品全量扫描时 90 个品种共用一个进程，
# 每个品种都新建 ExchangeClient —— 记忆必须放模块级，否则跨品种不生效。
# 无锁：条目是 frozen dataclass 整体替换，最坏情况是并发下多试一次（宁多问一次，不误判健康）。
_SOURCE_HEALTH: dict[str, SourceHealth] = {}


def source_health(name: str) -> SourceHealth:
    """某源当前的熔断记忆（缺省 = 从未失败）。"""
    return _SOURCE_HEALTH.get(name, SourceHealth())


def reset_source_health() -> None:
    """清空熔断记忆（只给单测用：避免用例之间互相熔断）。"""
    _SOURCE_HEALTH.clear()


def breaker_available(name: str, now: float) -> bool:
    """该源现在能不能试（卡 9-46 D1）：熔断中 → False；到点自动半开（只试一次）。

    卡 9-47：提到模块级 —— 非东财系的报价源（金属的 ``binance:PAXGUSDT``）也用这一份
    ``_SOURCE_HEALTH``，阈值与时长仍然只有一处（D3 不放宽）。
    """
    open_until = source_health(name).open_until
    return open_until is None or now >= open_until


def record_source_failure(name: str, now: float) -> None:
    """记一次源级失败：连续 ``FAIL_THRESHOLD`` 次 → 熔断 ``OPEN_SECONDS`` 秒（半开失败会重新上锁）。"""
    health = source_health(name)
    failures = health.failures + 1
    open_until = now + OPEN_SECONDS if failures >= FAIL_THRESHOLD else health.open_until
    _SOURCE_HEALTH[name] = replace(health, failures=failures, open_until=open_until)


def record_source_success(name: str) -> None:
    """成功即清零（半开探测成功 → 恢复；健康源的连续计数也归零）。"""
    _SOURCE_HEALTH[name] = SourceHealth()


def _known_order(names: Sequence[str]) -> tuple[str, ...]:
    """只留已知源名并去重（保持原顺序）。"""
    return tuple(dict.fromkeys(name for name in names if name in SOURCE_ORDER))


def resolve_source_order(env: Mapping[str, str] | None = None) -> tuple[str, ...]:
    """主源顺序（D5）：默认 ``SOURCE_ORDER``；``SENTINEL_EXCHANGE_SOURCE_ORDER`` 可切主源。

    形如 ``sina,push2his,push2``（逗号分隔，大小写/空白不敏感）；未知源名告警后忽略，
    一个有效名字都没有 → 回落默认（绝不因为写错 env 让行情源链凭空消失）。
    """
    raw = (os.environ if env is None else env).get(SOURCE_ORDER_ENV)
    if raw is None:
        return SOURCE_ORDER
    names = [part.strip().lower() for part in raw.split(SOURCE_ORDER_SEPARATOR)]
    known = _known_order(names)
    if not known:
        _LOGGER.warning("%s 没有有效源名（%r），回落默认顺序", SOURCE_ORDER_ENV, raw)
        return SOURCE_ORDER
    unknown = [name for name in names if name and name not in SOURCE_ORDER]
    if unknown:
        _LOGGER.warning("%s 含未知源名 %s，已忽略", SOURCE_ORDER_ENV, "/".join(unknown))
    return known


def pauses(tries: int) -> tuple[float, ...]:
    """总尝试 ``tries`` 次时，每次重试前的等待（刻度取 ``BACKOFF_S``，超出沿用末档）。

    卡 9-47：由 ``_pauses`` 提为公开 helper —— 金属报价源复用同一套退避刻度。
    """
    if tries <= SINGLE_ATTEMPT:
        return ()
    last = BACKOFF_S[-1]
    return tuple(
        BACKOFF_S[index] if index < len(BACKOFF_S) else last
        for index in range(tries - SINGLE_ATTEMPT)
    )


class _RetryableError(DataSourceError):
    """传输层失败（限流/断连/SSL）：可退避重试；解析类错误保持纯 ``DataSourceError``（D2）。"""


class _TextFetch:
    """把「取文本」阶段的失败标成可重试（新浪日线把抓取与解析放在同一个调用里）。"""

    def __init__(self, inner: HttpTextTransport) -> None:
        self._inner = inner

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        try:
            return self._inner.get_text(url, params=params, headers=headers)
        except DataSourceError as exc:
            raise _RetryableError(str(exc)) from exc


def exchange_secid(exchange: str, symbol: str) -> str:
    """交易所 + 品种代码 → 东财 ``secid``：``("SHFE", "HC") → "113.hcm"``（主连）。"""
    market = EXCHANGE_MARKETS.get(exchange.strip().upper())
    if market is None:
        raise DataSourceError(f"{WHERE}.exchange 不支持的交易所：{exchange}")
    return f"{market}.{symbol.strip().lower()}{MAIN_CONTRACT_SUFFIX}"


class ExchangeClient(DataSourceBase):
    """商品期货日线行情（东财主连）数据源。

    卡 9-46：三级源带**健康记忆**（连续 ``FAIL_THRESHOLD`` 次失败 → 熔断 ``OPEN_SECONDS`` 秒，
    本轮其余品种直接跳过；到点自动半开）与**分类重试**（限流/断连退避 ``BACKOFF_S``，
    结构错立刻降级）。重试与等待都收在本类：基类只负责「一次传输」，时钟/睡眠可注入（D3）。
    """

    def __init__(  # noqa: PLR0913  # reason: 公开构造器：4 个既有参数 + 3 个卡 9-46 注入点（顺序/时钟/睡眠）
        self,
        transport: HttpTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        snapshot_base_url: str = SNAPSHOT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = DEFAULT_CACHE_TTL_S,
        source_order: tuple[str, ...] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        # 基类只给「一次传输」：重试/退避归本类（否则 attempts 会与 BACKOFF_S 叠加成 9 次请求）
        super().__init__(
            transport,
            attempts=SINGLE_ATTEMPT,
            cache_ttl_s=cache_ttl_s,
            monotonic=clock,
        )
        self._base_url = base_url
        self._snapshot_base_url = snapshot_base_url
        self._tries = attempts
        self._order = (
            None if source_order is None else _known_order(source_order) or SOURCE_ORDER
        )
        self._sleeper = DEFAULT_SLEEPER if sleeper is None else sleeper

    def fetch(
        self, symbol: str, *, exchange: str = DEFAULT_EXCHANGE
    ) -> Mapping[str, Any]:
        """取回某品种主连的**最近一根日线**（``trade_date/open/last/high/low/volume/name``）。

        三级源，**逐级降级**（实测 2026-12-23：东财对本机 IP 限流时 ``push2his`` 与 ``push2`` 都会
        ``Server disconnected``）：① ``push2his`` 日线；② ``push2`` 快照（按 ``f59`` 小数位缩放）；
        ③ **新浪期货日线**（另一家，复用 `SinaFuturesClient` 的 JSONP 解析）。全部失败 → 抛出（不编造价格）。

        卡 9-46：返回的报价多带一个 ``source``（本轮真正用了哪一级源，D4）；被熔断的源直接跳过。
        """
        failures: list[str] = []
        for name in self._sources():
            quote, failure = self._attempt(name, symbol, exchange)
            if quote is not None:
                return {**quote, "source": name}
            failures.append(f"{name}: {failure}")
        raise DataSourceError(f"{WHERE} 全部行情源失败（{' / '.join(failures)}）")

    def _sources(self) -> tuple[str, ...]:
        """本轮按什么顺序试源（D5）：构造参数 > 环境变量 > 默认 ``SOURCE_ORDER``。"""
        return resolve_source_order() if self._order is None else self._order

    def _attempt(
        self, name: str, symbol: str, exchange: str
    ) -> tuple[Mapping[str, Any] | None, str | None]:
        """跑一级源：熔断中 → 跳过；成功 → 记健康；失败 → 记失败并给出原因（D1：绝不猜数据）。"""
        if not self._available(name):
            return None, BREAKER_SKIPPED
        quote, error = self._with_retries(name, symbol, exchange)
        if error is None:
            self._record_success(name)
            return quote, None
        self._record_failure(name)
        return None, str(error)

    def _with_retries(
        self, name: str, symbol: str, exchange: str
    ) -> tuple[Mapping[str, Any] | None, DataSourceError | None]:
        """限流/断连 → 退避重试；响应结构错 → 立刻收手去降级（D2：源变了，重试只是浪费）。"""
        source = self._source(name)
        quote, error = self._try_once(source, symbol, exchange)
        for wait in pauses(self._tries):
            if not isinstance(error, _RetryableError):
                return quote, error
            self._sleeper(wait)
            quote, error = self._try_once(source, symbol, exchange)
        return quote, error

    def _try_once(
        self,
        source: Callable[[str, str], Mapping[str, Any]],
        symbol: str,
        exchange: str,
    ) -> tuple[Mapping[str, Any] | None, DataSourceError | None]:
        try:
            return source(symbol, exchange), None
        except DataSourceError as exc:
            return None, exc

    def _source(self, name: str) -> Callable[[str, str], Mapping[str, Any]]:
        """源名 → 抓取函数（名字集合由 ``SOURCE_ORDER`` 钉死，查表不会缺）。"""
        return {
            KLINE_SOURCE: self._from_kline,
            SNAPSHOT_SOURCE: self._from_snapshot,
            SINA_SOURCE: self._from_sina,
        }[name]

    def _available(self, name: str) -> bool:
        """该源现在能不能试：熔断中（未到半开时刻）→ False；到点自动半开（只试一次）。"""
        return breaker_available(name, self._monotonic())

    def _record_failure(self, name: str) -> None:
        """记一次源级失败（委托模块级 helper ⇒ 熔断记忆全进程只有一份，卡 9-47）。"""
        record_source_failure(name, self._monotonic())

    def _record_success(self, name: str) -> None:
        """成功即清零（委托模块级 helper）。"""
        record_source_success(name)

    def _get_json(self, url: str, *, params: Mapping[str, str]) -> Mapping[str, Any]:
        """打传输层：失败（限流/断连/SSL）标成可重试；结构错不经过这里（D2）。"""
        try:
            return self.get_json(url, params=params, headers=dict(ACCEPT_JSON))
        except DataSourceError as exc:
            raise _RetryableError(str(exc)) from exc

    def _from_kline(self, symbol: str, exchange: str) -> Mapping[str, Any]:
        payload = self._get_json(
            f"{self._base_url}{KLINE_PATH}",
            params=_kline_params(exchange, symbol),
        )
        return quote_from_payload(payload)

    def _from_snapshot(self, symbol: str, exchange: str) -> Mapping[str, Any]:
        payload = self._get_json(
            f"{self._snapshot_base_url}{SNAPSHOT_PATH}",
            params=_snapshot_params(exchange, symbol),
        )
        return quote_from_snapshot(payload)

    def _from_sina(self, symbol: str, _exchange: str) -> Mapping[str, Any]:
        """第三级：新浪期货日线（JSONP）。传输没有 ``get_text`` → 直接失败，交给上层汇总。"""
        if not hasattr(self._transport, "get_text"):
            raise DataSourceError(f"{WHERE}.sina 传输不支持 get_text")
        rows = SinaFuturesClient(
            _TextFetch(cast(HttpTextTransport, self._transport)),
            attempts=SINGLE_ATTEMPT,
        ).fetch_daily_bars(symbol, SINA_LAST_ROWS)
        if not rows:
            raise DataSourceError(f"{WHERE}.sina 日线为空：{symbol}")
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
    "BACKOFF_S",
    "BREAKER_SKIPPED",
    "DEFAULT_BASE_URL",
    "EXCHANGE_MARKETS",
    "FAIL_THRESHOLD",
    "KLINE_PATH",
    "OPEN_SECONDS",
    "SNAPSHOT_BASE_URL",
    "SNAPSHOT_PATH",
    "SOURCE_ORDER",
    "SOURCE_ORDER_ENV",
    "ExchangeClient",
    "SourceHealth",
    "breaker_available",
    "exchange_secid",
    "pauses",
    "quote_from_payload",
    "quote_from_snapshot",
    "record_source_failure",
    "record_source_success",
    "reset_source_health",
    "resolve_source_order",
    "source_health",
]
