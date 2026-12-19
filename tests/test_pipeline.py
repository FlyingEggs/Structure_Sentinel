"""采集编排：file 回放与 live 覆盖两种模式。"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.models.contracts import EngineInput
from structure_sentinel.models.market import MarketSnapshot
from structure_sentinel.services import SnapshotValidationError
from structure_sentinel.services.adapters import get_params
from structure_sentinel.services.pipeline import _fetch_live, collect_snapshot
from structure_sentinel.services.snapshot_io import load_snapshot
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.http import HttpxTransport


def test_file_mode_matches_loader(sample_snapshot_path: Path) -> None:
    """file 模式必须与直接读文件完全等价。"""
    collected = collect_snapshot(snapshot_path=sample_snapshot_path, source="file")

    assert collected == load_snapshot(sample_snapshot_path)


def test_default_source_is_file(sample_snapshot_path: Path) -> None:
    """不显式指定 source 时必须按文件回放处理，默认值不能被改坏。"""
    collected = collect_snapshot(snapshot_path=sample_snapshot_path)

    assert collected == load_snapshot(sample_snapshot_path)


def test_live_mode_overrides_market_data(
    sample_snapshot_path: Path, coinglass_transport: Any, fixed_now: datetime
) -> None:
    """live 模式用实时结构覆盖行情，同时保留人工维护的事件与情景。"""
    base = load_snapshot(sample_snapshot_path)

    live = collect_snapshot(
        snapshot_path=sample_snapshot_path,
        source="live",
        api_key="key",
        transport=coinglass_transport,
        clock=lambda: fixed_now,
    )

    assert live.price == pytest.approx(48_400.0)
    assert live.as_of == fixed_now.isoformat()
    assert live.event == base.event
    assert live.scenarios == base.scenarios


def test_live_mode_without_key_raises(sample_snapshot_path: Path) -> None:
    """缺少 API key 时必须报错，不允许悄悄退回离线数据。"""
    with pytest.raises(DataSourceError):
        collect_snapshot(
            snapshot_path=sample_snapshot_path, source="live", api_key=None
        )


class _RecordingSource:
    """记录接线参数的假数据源，用来钉住默认值逻辑。"""

    def __init__(self, api_key: str, transport: object, *, clock: object) -> None:
        self.api_key = api_key
        self.transport = transport
        self.clock = clock

    def fetch(self) -> MarketSnapshot:
        return MarketSnapshot(as_of="stub", price=1.0)


def test_fetch_live_falls_back_to_defaults() -> None:
    """未提供 key/传输/时钟时也必须能组装出数据源并返回快照。"""
    snapshot = _fetch_live(None, None, None, factory=_RecordingSource)

    assert snapshot.as_of == "stub"
    assert snapshot.price == pytest.approx(1.0)


def test_fetch_live_defaults_are_exact() -> None:
    """默认值必须是空串 + HttpxTransport + utc_now，而不是别的兜底值。"""
    recorded: dict[str, Any] = {}

    def factory(api_key: str, transport: Any, *, clock: Any) -> Any:
        recorded.update(api_key=api_key, transport=transport, clock=clock)
        return _RecordingSource(api_key, transport, clock=clock)

    _fetch_live(None, None, None, factory=factory)

    assert recorded["api_key"] == ""
    assert isinstance(recorded["transport"], HttpxTransport)
    assert recorded["clock"] is utc_now


def test_fetch_live_passes_provided_values(
    coinglass_transport: Any, fixed_now: datetime
) -> None:
    """显式传入的三个依赖必须原样透传，不能被默认值覆盖。"""
    recorded: dict[str, Any] = {}
    now: Callable[[], datetime] = lambda: fixed_now  # noqa: E731

    def factory(api_key: str, transport: Any, *, clock: Any) -> Any:
        recorded.update(api_key=api_key, transport=transport, clock=clock)
        return _RecordingSource(api_key, transport, clock=clock)

    _fetch_live("secret", coinglass_transport, now, factory=factory)

    assert recorded["api_key"] == "secret"
    assert recorded["transport"] is coinglass_transport
    assert recorded["clock"] is now


def test_instrument_btc_matches_default_live_path(
    sample_snapshot_path: Path, coinglass_transport: Any, fixed_now: datetime
) -> None:
    """显式 instrument="btc" 与省略参数必须完全等价。"""
    default = collect_snapshot(
        snapshot_path=sample_snapshot_path,
        source="live",
        api_key="key",
        transport=coinglass_transport,
        clock=lambda: fixed_now,
    )

    explicit = collect_snapshot(
        snapshot_path=sample_snapshot_path,
        source="live",
        api_key="key",
        transport=coinglass_transport,
        clock=lambda: fixed_now,
        instrument="btc",
    )

    assert explicit == default


def test_unknown_instrument_raises_even_in_file_mode(
    sample_snapshot_path: Path,
) -> None:
    """未知品种必须在入口报错，file 模式也不能静默当成 BTC。"""
    with pytest.raises(SnapshotValidationError) as error:
        collect_snapshot(snapshot_path=sample_snapshot_path, instrument="xau")

    assert error.value.field == "instrument"


class _StockLiveAdapter:
    """非加密（US_STOCK）live 桩：只暴露 params 与 live.market。"""

    params = get_params("nvda")

    def __init__(self, live: MarketSnapshot) -> None:
        self._live = live

    def fetch_engine_input(self) -> EngineInput:
        return EngineInput(market=self._live)


def test_non_crypto_live_returns_adapter_market_without_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """卡 8-12：非加密 live 直接返回适配器 market，不读/不 merge 基准快照。"""
    live = MarketSnapshot(as_of="2026-12-18T13:50:48+00:00", price=135.79)
    monkeypatch.setattr(
        "structure_sentinel.services.pipeline.adapter_for",
        lambda *args, **kwargs: _StockLiveAdapter(live),
    )

    collected = collect_snapshot(
        snapshot_path=tmp_path / "missing-snapshot.json",
        source="live",
        instrument="nvda",
    )

    assert collected == live
    assert collected.event is None
    assert collected.scenarios == ()
