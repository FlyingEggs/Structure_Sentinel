"""FRED 客户端：只负责取序列并把结构错误收敛成 ``DataSourceError``。

口径：
- 返回**按日期升序**的观测值元组（旧 → 新），调用方无需关心 FRED 的默认排序；
- 缺失观测（FRED 用 ``"."`` 表示）**抛错**，绝不填 0 冒充"利率为零"；
- 空序列同样抛错，避免下游把"没数据"当成"零变化"。

卡 9-49 追加（**推翻 7-1「默认不缓存」的旧口径**，理由见下）：**进程内共享 TTL 缓存**。

为什么必须是进程级：每个品种的适配器都会新建一个 ``FredClient``（``_fred_client()``），
单实例缓存完全命中不了 ⇒ 实测一轮 50 只美股 ×（3 序列 + 3 日历）≈ **300 次**请求，
撞 FRED **120 次/分钟** 的上限 → 每轮随机有几只丢 ``macro``。共享后同一轮同一序列只问一次。
旧行为仍可用 ``cache_ttl_s=0.0`` 显式退回。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://api.stlouisfed.org"
OBSERVATIONS_PATH = "/fred/series/observations"
RELEASE_DATES_PATH = "/fred/release/dates"
SORT_ORDER = "asc"
FILE_TYPE = "json"
RELEASE_DATES_LIMIT = 60
# 卡 9-49：共享缓存默认寿命（秒）——一轮日报足够；0 表示「每次都问」（7-1 旧口径）
DEFAULT_CACHE_TTL_S = 300.0

# 进程内共享缓存（键 = URL + 排序后的参数）：与 `exchange._SOURCE_HEALTH` 同款「模块级状态」先例。
# 无锁：条目整体替换，最坏情况是并发下多问一次（宁多问一次，不给 FRED 送重复请求）。
_SHARED_CACHE: dict[
    tuple[str, tuple[tuple[str, str], ...]], tuple[float, Mapping[str, Any]]
] = {}


def reset_cache() -> None:
    """清空 FRED 共享缓存（只给单测用：避免用例之间互相命中）。"""
    _SHARED_CACHE.clear()


class FredClient(DataSourceBase):
    """FRED 序列数据源（DXY / 10Y / 实际利率）。"""

    def __init__(  # noqa: PLR0913  # reason: 公开构造器：既有 4 个参数 + 卡 9-49 的 cache_ttl_s/monotonic 注入点
        self,
        transport: HttpTransport,
        *,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = 3,
        cache_ttl_s: float = DEFAULT_CACHE_TTL_S,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        # 共享缓存自己管（基类那份单实例缓存不叠加：否则同一份 payload 存两遍）
        super().__init__(
            transport, attempts=attempts, cache_ttl_s=0.0, monotonic=monotonic
        )
        self._api_key = api_key
        self._base_url = base_url
        self._ttl_s = cache_ttl_s

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        """先查**进程内共享缓存**（跨品种/跨客户端复用），未命中再走基类（重试 + 单次传输）。

        ``cache_ttl_s=0`` → 每次都问（7-1 旧口径）。失败**不写缓存**：一次抖动不该毒化整轮。
        """
        if self._ttl_s <= 0.0:
            return super().get_json(url, params=params, headers=headers)
        key = (url, tuple(sorted(params.items())))
        cached = _SHARED_CACHE.get(key)
        now = self._monotonic()
        if cached is not None and now - cached[0] < self._ttl_s:
            return cached[1]
        payload = super().get_json(url, params=params, headers=headers)
        _SHARED_CACHE[key] = (now, payload)
        return payload

    def fetch_series(
        self,
        series_id: str,
        *,
        limit: int | None = None,
        sort_order: str | None = None,
    ) -> tuple[float, ...]:
        """取一条序列的观测值（**始终升序返回**）。

        ``sort_order="desc"`` + ``limit=2`` 是推荐用法：只取最近两点算变化率，
        避免把全量历史（如 DGS10 有一万六千多行）拉下来。
        """
        order = sort_order or SORT_ORDER
        params = {
            "series_id": series_id,
            "file_type": FILE_TYPE,
            "sort_order": order,
        }
        if limit is not None:
            params["limit"] = str(limit)
        if self._api_key:
            params["api_key"] = self._api_key
        payload = self.get_json(
            f"{self._base_url}{OBSERVATIONS_PATH}",
            params=params,
            headers={"accept": "application/json"},
        )
        values = _values_of(payload, series_id)
        return values if order == SORT_ORDER else tuple(reversed(values))

    def fetch_release_dates(
        self, release_id: int, *, limit: int = RELEASE_DATES_LIMIT
    ) -> tuple[str, ...]:
        """取某 release 的**已排期日期**（含未来日期），升序返回 ISO 字符串。

        ``include_release_dates_with_no_data=true`` 是关键：没有它拿不到"已排期但尚未发布"的日期。
        """
        params = {
            "release_id": str(release_id),
            "file_type": FILE_TYPE,
            "sort_order": SORT_ORDER,
            "include_release_dates_with_no_data": "true",
            "limit": str(limit),
        }
        if self._api_key:
            params["api_key"] = self._api_key
        payload = self.get_json(
            f"{self._base_url}{RELEASE_DATES_PATH}",
            params=params,
            headers={"accept": "application/json"},
        )
        return _dates_of(payload, release_id)


def _dates_of(payload: Mapping[str, Any], release_id: int) -> tuple[str, ...]:
    dates = payload.get("release_dates")
    if not isinstance(dates, Sequence) or isinstance(dates, str):
        raise DataSourceError(f"fred.release.{release_id}.release_dates 必须是数组")
    values: list[str] = []
    for index, item in enumerate(dates):
        where = f"fred.release.{release_id}.release_dates[{index}].date"
        if not isinstance(item, Mapping):
            raise DataSourceError(f"{where} 所在项必须是 JSON 对象")
        raw = item.get("date")
        if not isinstance(raw, str) or not raw:
            raise DataSourceError(f"{where} 缺失或非字符串：{raw!r}")
        values.append(raw)
    return tuple(values)


def _values_of(payload: Mapping[str, Any], series_id: str) -> tuple[float, ...]:
    observations = payload.get("observations")
    if not isinstance(observations, Sequence) or isinstance(observations, str):
        raise DataSourceError(f"fred.{series_id}.observations 必须是数组")
    if not observations:
        raise DataSourceError(f"fred.{series_id}.observations 为空")
    return tuple(
        _to_float(item, f"fred.{series_id}.observations[{index}].value")
        for index, item in enumerate(observations)
    )


def _to_float(item: Any, where: str) -> float:
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 所在项必须是 JSON 对象")
    raw = item.get("value")
    if not isinstance(raw, (int, float, str)) or isinstance(raw, bool):
        raise DataSourceError(f"{where} 缺失或非数值：{raw!r}")
    try:
        return float(raw)
    except ValueError:
        raise DataSourceError(f"{where} 缺失或非数值：{raw!r}") from None
