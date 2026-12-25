"""ETF 流向客户端（卡 9-48 D6）：真源 = 卡 9-10 的 ``etf_flows_data`` CSV 数据集。

为什么换：这里的占位端点 ``etf.example.test`` 自卡 4-6 起就不可达（金属/美股两路都恒失败）；
卡 9-10 已经把 ``isaergun/etf-flows-data`` 的 ``etf_flows.csv``（``date,ticker,flow_usd``）解析好了，
本模块只做「取整张表 → 按 ticker 取最新一行 → 翻成适配器认的形状 ``net_flow_usd``」。

口径：

- 表是**全 ticker 一张表** ⇒ 进程内共享缓存（同 9-49 的 FRED 做法：键 = 表地址，TTL 可配），
  一趟扫描只拉一次 CSV（53 个品种不会各拉一遍）；``cache_ttl_s=0`` 可关缓存；
- 该 ticker 在表里没有记录 → ``DataSourceError``（不填 0）；表头/列数/数值不符由 9-10 的解析器报错；
- 端口是 ``HttpTextTransport``（CSV 是文本）；内部包一层 ``_TextAsObject`` 复用基类的重试。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.etf_flows_data import (
    BASE_URL,
    FLOWS_PATH,
    REQUEST_HEADERS,
    EtfFlowRow,
    latest_flow,
    parse_flows_csv,
)
from structure_sentinel.services.sources.http import HttpTextTransport

DEFAULT_BASE_URL = BASE_URL
DEFAULT_CACHE_TTL_S = 300.0
DEFAULT_ATTEMPTS = 3
SOURCE_LABEL = "etf_flows_data"
WHERE = "etf_flow"
TEXT_KEY = "text"
FLOW_COLUMNS = 3
# 进程内共享缓存（键 = CSV 地址）：值 = (取回时刻, 行元组)
_SHARED_ROWS: dict[str, tuple[float, tuple[EtfFlowRow, ...]]] = {}


def reset_cache() -> None:
    """清空 ETF 流向表的共享缓存（只给单测用：避免用例之间互相命中）。"""
    _SHARED_ROWS.clear()


class _TextAsObject:
    """把「返回文本」的端口包成 ``HttpTransport``：文本塞进 ``{"text": …}``。"""

    def __init__(self, inner: HttpTextTransport) -> None:
        self._inner = inner

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        return {TEXT_KEY: self._inner.get_text(url, params=params, headers=headers)}


class EtfFlowClient(DataSourceBase):
    """ETF 流向数据源（真源：卡 9-10 的 ``etf_flows_data``）。"""

    def __init__(
        self,
        transport: HttpTextTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = DEFAULT_CACHE_TTL_S,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        if not hasattr(transport, "get_text"):
            raise DataSourceError(f"{WHERE}.transport 不支持 get_text")
        # 共享缓存自己管（基类那份单实例缓存不叠加：整张表只需要一份，且要跨客户端复用）
        super().__init__(
            _TextAsObject(transport),
            attempts=attempts,
            cache_ttl_s=0.0,
            monotonic=monotonic,
        )
        self._base_url = base_url
        self._ttl_s = cache_ttl_s

    def fetch(self, symbol: str) -> Mapping[str, Any]:
        """取回某标的的最新一条 ETF 净流入（``net_flow_usd``）。"""
        row = latest_flow(self._rows(self._base_url), symbol)
        if row is None:
            raise DataSourceError(f"{WHERE}.{symbol} 在 etf_flows_data 里没有记录")
        return {
            "symbol": row.ticker,
            "date": row.day,
            "net_flow_usd": row.flow_usd,
            "source": SOURCE_LABEL,
        }

    def _rows(self, base_url: str) -> tuple[EtfFlowRow, ...]:
        """整张 ``etf_flows.csv``（进程内共享缓存；未命中/过期 → 真取一次）。"""
        cached = _SHARED_ROWS.get(base_url)
        now = self._monotonic()
        if cached is not None and self._ttl_s > 0.0 and now - cached[0] < self._ttl_s:
            return cached[1]
        rows = self._fetch_rows(base_url)
        if self._ttl_s > 0.0:
            _SHARED_ROWS[base_url] = (now, rows)
        return rows

    def _fetch_rows(self, base_url: str) -> tuple[EtfFlowRow, ...]:
        payload = self.get_json(
            f"{base_url}{FLOWS_PATH}", params={}, headers=dict(REQUEST_HEADERS)
        )
        text = payload.get(TEXT_KEY)
        if not isinstance(text, str):
            raise DataSourceError(f"{WHERE}.text 必须是文本")
        return parse_flows_csv(drop_blank_flows(text))


def drop_blank_flows(text: str) -> str:
    """丢掉「流量为空」的数据行（真网表里确实有 ``2026-01-13,AGG,`` 这样的行）。

    为什么在适配层做：9-10 的解析器是**严格**的（空值 → 整表 ``DataSourceError``），
    而真表 6509 行里有几百行空值 ⇒ 整条 ETF 源会恒失败。
    这里**只丢掉流量列为空的行**（绝不把空当 0），表头/列数/数值合法性仍交给 9-10 的解析器。
    """
    lines = text.splitlines()
    if not lines:
        return text
    kept = [lines[0]]
    for line in lines[1:]:
        parts = line.split(",")
        if len(parts) == FLOW_COLUMNS and not parts[-1].strip():
            continue
        kept.append(line)
    return "\n".join(kept)
