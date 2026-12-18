"""CoinGlass 适配器：把清算热图/费率/CVD/ETF 归一化成领域模型。

字段口径（CoinGlass 响应结构调整时只需改本文件）：
- ``/api/futures/price/current`` → ``data.current_price``、``data.price_change_percent_24h``
- ``/api/futures/liquidation/heatmap/model3`` →
  ``data.liquidation_levels[].price`` / ``amount_usd`` / ``top_address_share``
- ``/api/futures/funding-rate/aggregated`` →
  ``data.funding_rate`` / ``short_liquidation_share`` / ``cvd``
- ``/api/etf/bitcoin/flow-history`` → ``data.net_flow_usd`` / ``data.positive_days``

三条口径必须记住：
1. 清算热图只给“价格 → 清算强度”，不给方向；这里按“现价上方＝空单清算区（买入推力）、
   下方＝多单清算区（卖出推力）”推断 side，与 ``LiquidationZone`` 语义一致。
2. 清算强度 ≠ 实际清算金额，只能做结构比较，禁止当美元金额相加。
3. ``consumed_ratio`` CoinGlass 不提供，v2 统一置 0；跨快照差分的消耗追踪留待 v3。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from structure_sentinel.models.market import (
    RATIO_MAX,
    RATIO_MIN,
    FundingFlowSnapshot,
    LiquidationZone,
    MarketSnapshot,
)
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://open-api-v4.coinglass.com"
NO_CONSUMED_RATIO = RATIO_MIN

PRICE_PATH = "/api/futures/price/current"
HEATMAP_PATH = "/api/futures/liquidation/heatmap/model3"
FUNDING_PATH = "/api/futures/funding-rate/aggregated"
ETF_PATH = "/api/etf/bitcoin/flow-history"

# 错误信息里的字段前缀：抽成常量后，"改成别的字面量"这类等价变异不再产生
WHERE_PRICE = "price"
WHERE_HEATMAP = "heatmap"
WHERE_FUNDING = "funding"
WHERE_ETF = "etf"
WHERE_LEVELS = "heatmap.data.liquidation_levels"


@dataclass(frozen=True, slots=True)
class CoinGlassConfig:
    """请求所需的静态配置。"""

    base_url: str = DEFAULT_BASE_URL
    symbol: str = "BTCUSDT"
    exchange: str = "Binance"


def utc_now() -> datetime:
    # 3.10 兼容：datetime.UTC 是 3.11+ 才有的常量，这里统一用 timezone.utc
    return datetime.now(tz=timezone.utc)


class CoinGlassSource:
    """CoinGlass 实时数据源。"""

    def __init__(
        self,
        api_key: str,
        transport: HttpTransport,
        *,
        config: CoinGlassConfig = CoinGlassConfig(),
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        if not api_key:
            raise DataSourceError("缺少 COINGLASS_API_KEY，无法拉取实时数据")
        self._api_key = api_key
        self._transport = transport
        self._config = config
        self._clock = clock

    def fetch(self) -> MarketSnapshot:
        """拉取价格、清算热图、资金费率与 ETF 流向，组装成快照。"""
        price, change = map_price(self._get(PRICE_PATH))
        return MarketSnapshot(
            as_of=self._clock().isoformat(),
            price=price,
            change_24h_pct=change,
            zones=map_zones(self._get(HEATMAP_PATH), price),
            funding=map_funding(self._get(FUNDING_PATH), self._get(ETF_PATH)),
        )

    def _get(self, path: str) -> Mapping[str, Any]:
        return self._transport.get_json(
            f"{self._config.base_url}{path}",
            params={"symbol": self._config.symbol, "exchange": self._config.exchange},
            headers={"CG-API-KEY": self._api_key, "accept": "application/json"},
        )


def map_price(payload: Mapping[str, Any]) -> tuple[float, float]:
    """解析现价与 24 小时涨跌幅。"""
    data = _data_of(payload, WHERE_PRICE)
    return (
        _require_number(data, "current_price", WHERE_PRICE),
        _require_number(data, "price_change_percent_24h", WHERE_PRICE),
    )


def map_zones(payload: Mapping[str, Any], price: float) -> tuple[LiquidationZone, ...]:
    """把清算热图价格档位映射成清算区，并按现价上下推断多空方向。"""
    levels = _data_of(payload, WHERE_HEATMAP).get("liquidation_levels")
    if not isinstance(levels, list):
        raise DataSourceError(f"{WHERE_LEVELS} 必须是数组")
    return tuple(
        _zone_of(level, f"{WHERE_LEVELS}[{index}]", price)
        for index, level in enumerate(levels)
    )


def map_funding(
    funding_payload: Mapping[str, Any], etf_payload: Mapping[str, Any]
) -> FundingFlowSnapshot:
    """合并费率/CVD 与 ETF 流向两个响应。"""
    funding = _data_of(funding_payload, WHERE_FUNDING)
    etf = _data_of(etf_payload, WHERE_ETF)
    return FundingFlowSnapshot(
        funding_rate=_require_number(funding, "funding_rate", WHERE_FUNDING),
        short_liquidation_share=_require_ratio(
            funding, "short_liquidation_share", WHERE_FUNDING
        ),
        cvd=_require_number(funding, "cvd", WHERE_FUNDING),
        etf_net_flow_usd=_require_number(etf, "net_flow_usd", WHERE_ETF),
        etf_net_flow_positive_days=_require_int(etf, "positive_days", WHERE_ETF),
    )


def _zone_of(level: Any, where: str, price: float) -> LiquidationZone:
    mapping = _as_mapping(level, where)
    level_price = _require_number(mapping, "price", where)
    return LiquidationZone(
        price=level_price,
        notional_usd=_require_number(mapping, "amount_usd", where),
        side="short" if level_price > price else "long",
        consumed_ratio=NO_CONSUMED_RATIO,
        top_address_share=_optional_number(mapping, "top_address_share", where),
        # 卡 8-8：Coinglass 清算热图 = 真「强平清算」形态（不是席位、不是代理）
        fuel_type="FORCED_LIQUIDATION",
    )


def _data_of(payload: Mapping[str, Any], section: str) -> Mapping[str, Any]:
    return _as_mapping(payload.get("data"), f"{section}.data")


def _as_mapping(item: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    return item


def _require_number(mapping: Mapping[str, Any], name: str, where: str) -> float:
    if name not in mapping:
        raise DataSourceError(f"{where}.{name} 缺失")
    return _as_number(mapping[name], f"{where}.{name}")


def _optional_number(mapping: Mapping[str, Any], name: str, where: str) -> float | None:
    value = mapping.get(name)
    if value is None:
        return None
    return _as_number(value, f"{where}.{name}")


def _as_number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataSourceError(f"{where} 必须是数字")
    return float(value)


def _require_ratio(mapping: Mapping[str, Any], name: str, where: str) -> float:
    value = _require_number(mapping, name, where)
    if not RATIO_MIN <= value <= RATIO_MAX:
        raise DataSourceError(f"{where}.{name} 必须位于 [0, 1]")
    return value


def _require_int(mapping: Mapping[str, Any], name: str, where: str) -> int:
    if name not in mapping:
        raise DataSourceError(f"{where}.{name} 缺失")
    value = mapping[name]
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise DataSourceError(f"{where}.{name} 必须是非负整数")
    return value
