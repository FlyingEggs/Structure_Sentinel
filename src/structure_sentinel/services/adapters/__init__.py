"""品种适配层：把品种特有的数据翻译成引擎可读的标准契约。

设计约束（违反即架构腐烂）：
- 只做翻译，不做决策；本包不得 import ``engine`` / ``execution`` / ``api``；
- 品种差异只能由参数与适配器表达，引擎侧不允许出现 ``if symbol == ...``；
- "双来源"冲突在这里收敛为单一实现：杠杆取 min、质量闸门唯一入口。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from structure_sentinel.models.contracts import (
    DataQuality,
    EngineInput,
    EventWindow,
    InstrumentParams,
    OrderInstruction,
    SessionState,
    TradePlan,
    TradingConstraints,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters.btc import BTC_PARAMS, BtcAdapter
from structure_sentinel.services.adapters.commodity import (
    COMMODITY_INSTRUMENTS,
    CommodityAdapter,
)
from structure_sentinel.services.adapters.eth import ETH_PARAMS, EthAdapter
from structure_sentinel.services.adapters.metal import METAL_INSTRUMENTS, MetalAdapter
from structure_sentinel.services.adapters.params_io import load_instrument_params
from structure_sentinel.services.adapters.us_stock import US_INSTRUMENTS, UsStockAdapter
from structure_sentinel.services.gates import (
    effective_leverage_cap as _effective_leverage_cap,
)
from structure_sentinel.services.gates import quality_gate as _quality_gate
from structure_sentinel.services.sources.http import HttpTransport

__all__ = [
    "INSTRUMENTS",
    "InstrumentAdapter",
    "adapter_for",
    "available_instruments",
    "effective_leverage_cap",
    "get_params",
    "quality_gate",
]


class InstrumentAdapter(Protocol):
    """品种适配器端口：引擎只依赖这五个能力。"""

    @property
    def params(self) -> InstrumentParams:
        """本适配器负责的品种参数。"""
        ...

    def fetch_engine_input(self) -> EngineInput:
        """拉取一次数据并翻译成引擎输入。"""
        ...

    def session_state(self, now: datetime) -> SessionState:
        """判断给定时刻是否可交易。"""
        ...

    def event_windows(self) -> tuple[EventWindow, ...]:
        """事件黑名单窗口。"""
        ...

    def anchor_symbols(self) -> tuple[str, ...]:
        """相关性锚定资产。"""
        ...

    def translate_order(self, plan: TradePlan) -> OrderInstruction:
        """把计划翻译成品种特有的下单指令（只有执行层会调用）。"""
        ...


AdapterFactory = Callable[..., InstrumentAdapter]


@dataclass(frozen=True, slots=True)
class _Registration:
    """品种登记：参数与适配器工厂必须成对出现，避免两套清单漂移。"""

    params: InstrumentParams
    factory: AdapterFactory


_REGISTRY: dict[str, _Registration] = {
    "btc": _Registration(params=BTC_PARAMS, factory=BtcAdapter),
    "eth": _Registration(params=ETH_PARAMS, factory=EthAdapter),
    **{
        name: _Registration(params=params, factory=UsStockAdapter)
        for name, params in US_INSTRUMENTS.items()
    },
    **{
        name: _Registration(params=params, factory=MetalAdapter)
        for name, params in METAL_INSTRUMENTS.items()
    },
    **{
        name: _Registration(params=params, factory=CommodityAdapter)
        for name, params in COMMODITY_INSTRUMENTS.items()
    },
}

INSTRUMENTS: dict[str, InstrumentParams] = {
    name: registration.params for name, registration in _REGISTRY.items()
}

# 参数外置目录（仓库根 data/instruments）；mutmut 沙箱会一并复制 data/，行为一致
DEFAULT_PARAMS_DIR = Path(__file__).resolve().parents[4] / "data" / "instruments"


def available_instruments() -> tuple[str, ...]:
    """已注册品种清单（排序后返回，供 CLI choices 使用）。"""
    return tuple(sorted(_REGISTRY))


def _registration(instrument: str) -> _Registration:
    try:
        return _REGISTRY[instrument]
    except KeyError:
        raise SnapshotValidationError("instrument", f"未知品种：{instrument}") from None


def get_params(instrument: str, *, params_dir: Path | None = None) -> InstrumentParams:
    """按品种取参数：代码默认值 + 可选 JSON 覆盖；未知品种显式报错。"""
    base = _registration(instrument).params
    directory = DEFAULT_PARAMS_DIR if params_dir is None else params_dir
    path = directory / f"{instrument}.json"
    if not path.is_file():
        return base
    return load_instrument_params(path, base=base)


def adapter_for(
    instrument: str,
    *,
    api_key: str | None = None,
    transport: HttpTransport | None = None,
    clock: Callable[[], datetime] | None = None,
) -> InstrumentAdapter:
    """按品种装配适配器（数据源与时钟可注入）。"""
    registration = _registration(instrument)
    return registration.factory(
        registration.params,
        api_key=api_key,
        transport=transport,
        clock=clock,
    )


def effective_leverage_cap(
    params: InstrumentParams, constraints: TradingConstraints
) -> float:
    """杠杆唯一裁决点（实现已收敛到 ``services.gates``，此处仅保持调用方 API）。"""
    return _effective_leverage_cap(params, constraints)


def quality_gate(
    quality: DataQuality, *, max_staleness_s: float, min_completeness: float
) -> bool:
    """数据质量闸门（实现已收敛到 ``services.gates``）。"""
    return _quality_gate(
        quality, max_staleness_s=max_staleness_s, min_completeness=min_completeness
    )
