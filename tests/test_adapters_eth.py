"""ETH 适配器契约：注册表、参数、请求接线、与 BTC 的行为等价（卡 4-9）。"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import (
    adapter_for,
    available_instruments,
    get_params,
)
from structure_sentinel.services.adapters.btc import (
    BTC_CONSTRAINTS,
    BTC_PARAMS,
    CRYPTO_CONSTRAINTS,
    BtcAdapter,
)
from structure_sentinel.services.adapters.eth import ETH_PARAMS, EthAdapter
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.coinglass import CoinGlassSource

ETH_TIME_STOP_DAYS = 5
ETH_MAX_LEVERAGE = 3.0
ETH_STOP_DISTANCE = 0.025


class _RecordingTransport:
    """记录请求参数，按 URL 片段返回录制响应。"""

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]]) -> None:
        self._payloads = payloads
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params), dict(headers)))
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")


def _payloads(load: Callable[[str], Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    return {
        "/price/current": load("coinglass_price.json"),
        "/liquidation/heatmap/model3": load("coinglass_heatmap.json"),
        "/funding-rate/aggregated": load("coinglass_funding.json"),
        "/etf/bitcoin/flow-history": load("coinglass_etf.json"),
    }


def _adapter(
    load: Callable[[str], Mapping[str, Any]], now: datetime
) -> tuple[EthAdapter, _RecordingTransport]:
    transport = _RecordingTransport(_payloads(load))
    adapter = EthAdapter(api_key="key", transport=transport, clock=lambda: now)
    return adapter, transport


def test_registry_lists_eth_alongside_btc() -> None:
    """注册表必须同时暴露加密品种（ETH 与 BTC 并列，其它类别不影响本断言）。"""
    assert {"btc", "eth"} <= set(available_instruments())


def test_eth_params_are_exact() -> None:
    """ETH 参数是风控唯一来源，取值必须精确（止损距离比 BTC 宽 0.5pt）。"""
    assert ETH_PARAMS.instrument == "eth"
    assert ETH_PARAMS.asset_class == "CRYPTO"
    assert ETH_PARAMS.symbol == "ETHUSDT"
    assert ETH_PARAMS.exchange == "Binance"
    assert ETH_PARAMS.timeframe == "SWING"
    assert ETH_PARAMS.max_leverage == pytest.approx(ETH_MAX_LEVERAGE)
    assert ETH_PARAMS.max_risk_per_trade_pct == pytest.approx(0.02)
    assert ETH_PARAMS.max_position_pct == pytest.approx(0.10)
    assert ETH_PARAMS.stop_distance_pct == pytest.approx(ETH_STOP_DISTANCE)
    assert ETH_PARAMS.time_stop_days == ETH_TIME_STOP_DAYS
    assert ETH_PARAMS.anchor_symbols == ("DXY", "NDX", "US10Y")
    assert ETH_PARAMS.blackout_events == ("FOMC", "CPI", "NFP")


def test_eth_json_does_not_drift_from_code_defaults() -> None:
    """`data/instruments/eth.json` 必须与代码默认值一致，避免两套真相。"""
    assert get_params("eth") == ETH_PARAMS


def test_eth_only_differs_from_btc_in_symbol_and_stop_distance() -> None:
    """两个加密品种的差异必须收敛在参数里（防止悄悄漂移）。"""
    differences = {
        field
        for field in ETH_PARAMS.__slots__
        if getattr(ETH_PARAMS, field) != getattr(BTC_PARAMS, field)
    }

    assert differences == {"instrument", "symbol", "stop_distance_pct"}


def test_adapter_for_returns_eth_adapter() -> None:
    """按品种装配必须拿到 ETH 适配器与 ETH 参数。"""
    adapter = adapter_for("eth")

    assert isinstance(adapter, EthAdapter)
    assert adapter.params is ETH_PARAMS


def test_eth_adapter_requests_eth_symbol_and_exchange(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], fixed_now: datetime
) -> None:
    """请求必须带上 ETHUSDT/Binance 与 API key（不能落回 BTC 默认值）。"""
    adapter, transport = _adapter(coinglass_payloads, fixed_now)

    adapter.fetch_engine_input()

    assert len(transport.requests) == len(_payloads(coinglass_payloads))
    assert {params["symbol"] for _, params, _ in transport.requests} == {"ETHUSDT"}
    assert {params["exchange"] for _, params, _ in transport.requests} == {"Binance"}
    assert {headers["CG-API-KEY"] for _, _, headers in transport.requests} == {"key"}


def test_eth_reuses_crypto_constraints(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], fixed_now: datetime
) -> None:
    """ETH 与 BTC 共用同一交易约束对象（7×24、T+0、无涨跌停）。"""
    adapter, _ = _adapter(coinglass_payloads, fixed_now)

    result = adapter.fetch_engine_input()

    assert result.constraints is CRYPTO_CONSTRAINTS
    assert result.constraints is BTC_CONSTRAINTS


def test_eth_session_is_always_open(fixed_now: datetime) -> None:
    """加密市场 7×24：任何时刻都开市。"""
    state = EthAdapter(api_key="key", clock=lambda: fixed_now).session_state(fixed_now)

    assert state.is_open is True
    assert state.label == "24x7"


def test_eth_has_no_event_windows_yet(fixed_now: datetime) -> None:
    """事件日历尚未接入：空元组，不伪造窗口。"""
    assert EthAdapter(api_key="key", clock=lambda: fixed_now).event_windows() == ()


def test_eth_anchor_symbols_come_from_params(fixed_now: datetime) -> None:
    """锚定资产来自参数，不硬编码。"""
    adapter = EthAdapter(api_key="key", clock=lambda: fixed_now)

    assert adapter.anchor_symbols() == ("DXY", "NDX", "US10Y")


def test_eth_translate_order_uses_eth_symbol(make_trade_plan: Any) -> None:
    """下单指令的 symbol 必须是 ETHUSDT（传入 BTC 计划也不能串台）。"""
    plan = make_trade_plan()

    instruction = EthAdapter(api_key="key").translate_order(plan)

    assert instruction.symbol == "ETHUSDT"
    assert instruction.side == plan.direction
    assert instruction.quantity == pytest.approx(plan.position_size_pct)
    assert instruction.price == pytest.approx(plan.entry_price)
    assert instruction.order_type == plan.order_type


@pytest.mark.parametrize(
    "overrides", [{"entry_price": None}, {"position_size_pct": None}]
)
def test_eth_translate_order_rejects_incomplete_plan(
    make_trade_plan: Any, overrides: dict[str, Any]
) -> None:
    """字段不齐必须报错，且错误路径锁定在 trade_plan。"""
    plan = make_trade_plan(**overrides)

    with pytest.raises(SnapshotValidationError) as error:
        EthAdapter(api_key="key").translate_order(plan)

    assert error.value.field == "trade_plan"


def test_eth_adapter_honours_custom_params(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], fixed_now: datetime
) -> None:
    """换 symbol/exchange 后请求必须跟着变（证明差异只来自参数）。"""
    params = replace(ETH_PARAMS, symbol="ETHUSDC", exchange="OKX")
    transport = _RecordingTransport(_payloads(coinglass_payloads))
    adapter = EthAdapter(
        params, api_key="key", transport=transport, clock=lambda: fixed_now
    )

    adapter.fetch_engine_input()

    assert {sent["symbol"] for _, sent, _ in transport.requests} == {"ETHUSDC"}
    assert {sent["exchange"] for _, sent, _ in transport.requests} == {"OKX"}


def test_eth_adapter_forwards_custom_source_factory(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], fixed_now: datetime
) -> None:
    """自定义 ``source_factory`` 必须传到基类并真正用于取数（漏传会静默退回默认源）。"""
    transport = _RecordingTransport(_payloads(coinglass_payloads))
    seen: list[str] = []

    def _factory(*args: Any, **kwargs: Any) -> Any:
        seen.append(kwargs["config"].symbol)
        return CoinGlassSource(*args, **kwargs)

    adapter = EthAdapter(
        api_key="key",
        transport=transport,
        clock=lambda: fixed_now,
        source_factory=_factory,
    )

    adapter.fetch_engine_input()

    assert set(seen) == {"ETHUSDT"}


def test_eth_and_btc_agree_on_shared_payload(
    coinglass_payloads: Callable[[str], Mapping[str, Any]], fixed_now: datetime
) -> None:
    """同一份响应下，ETH 与 BTC 的解析结果必须逐字段相同（只差 symbol）。"""
    eth_adapter, _ = _adapter(coinglass_payloads, fixed_now)
    btc_adapter = BtcAdapter(
        api_key="key",
        transport=_RecordingTransport(_payloads(coinglass_payloads)),
        clock=lambda: fixed_now,
    )

    eth = eth_adapter.fetch_engine_input()
    btc = btc_adapter.fetch_engine_input()

    assert eth.market == btc.market
    assert eth.quality == btc.quality
    assert eth.constraints == btc.constraints
    assert eth_adapter.params.symbol != btc_adapter.params.symbol
