"""卡 7-1：适配器的数据供电（K 线 / 宏观 / 事件）—— 全部用桩，不触网。"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from structure_sentinel.engine.layers.fragility import HIGH_FRAGILE, evaluate_fragility
from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import FragilityInput, MarketSnapshot
from structure_sentinel.services.adapters import btc as btc_module
from structure_sentinel.services.adapters import get_params
from structure_sentinel.services.adapters.btc import BtcAdapter
from structure_sentinel.services.decision import data_gaps
from structure_sentinel.services.snapshot_io import load_snapshot
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.binance import BinanceClient
from structure_sentinel.services.sources.binance_metrics import BinanceMetricsClient
from structure_sentinel.services.sources.fred import FredClient
from structure_sentinel.services.sources.http import HttpxTransport
from structure_sentinel.services.sources.volume_profile import build_zones
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
BAR_COUNT = 100
EXPECTED_LIMIT = 100
CONFIRMATION_LIMIT = 2 * DEFAULT_THRESHOLDS.bars_confirmation
CPI_RELEASE_ID = 10


class _Source:
    """假数据源：`fetch()` 返回给定快照。"""

    def __init__(self, snapshot: MarketSnapshot) -> None:
        self._snapshot = snapshot

    def fetch(self) -> MarketSnapshot:
        return self._snapshot


class _Binance:
    def __init__(self, *, boom: bool = False) -> None:
        self.limits: list[int] = []
        self.symbols: list[str] = []
        self._boom = boom

    def fetch_klines(
        self, symbol: str, *, limit: int = 0, **_: object
    ) -> tuple[Any, ...]:
        self.symbols.append(symbol)
        self.limits.append(limit)
        if self._boom:
            raise DataSourceError("boom.klines")
        return tuple(PriceBar(close=100.0, volume=1.0) for _ in range(BAR_COUNT))


class _Fred:
    def __init__(
        self, *, series: Mapping[str, tuple[float, ...]], boom: str | None = None
    ) -> None:
        self._series = series
        self._boom = boom

    def fetch_series(self, series_id: str, **_: object) -> tuple[float, ...]:
        if series_id == self._boom:
            raise DataSourceError(f"boom.{series_id}")
        return self._series.get(series_id, ())

    def fetch_release_dates(self, release_id: int, **_: object) -> tuple[str, ...]:
        return ("2026-12-15",) if release_id == CPI_RELEASE_ID else ()


def _adapter(snapshot_path: Path, **kwargs: Any) -> BtcAdapter:
    snapshot = load_snapshot(snapshot_path)
    return BtcAdapter(
        source_factory=lambda *a, **k: _Source(snapshot),
        clock=lambda: NOW,
        **kwargs,
    )


def test_bars_supplied(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """适配器必须填入 K 线，且条数 = max(bars_required, 2×确认根数)。"""
    binance = _Binance()
    monkeypatch.setattr(btc_module, "_binance_client", lambda: binance)

    engine_input = _adapter(sample_snapshot_path).fetch_engine_input()

    assert len(engine_input.bars) == BAR_COUNT
    assert binance.limits == [EXPECTED_LIMIT]
    assert binance.symbols == ["BTCUSDT"]


def test_bars_failure_degrades(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """K 线失败 → 空元组，不抛错（缺口由 data_gaps 上报）。"""
    monkeypatch.setattr(btc_module, "_binance_client", lambda: _Binance(boom=True))

    assert _adapter(sample_snapshot_path).fetch_engine_input().bars == ()


def test_macro_from_fred(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """三序列 → macro 三字段 + DXY 两点变化率。"""
    fred = _Fred(
        series={
            "DTWEXBGS": (100.0, 110.0),
            "DGS10": (4.2,),
            "DFII10": (1.8,),
        }
    )
    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(btc_module, "_fred_client", lambda transport: fred)

    macro = _adapter(sample_snapshot_path).fetch_engine_input().macro

    assert macro is not None
    assert macro.dxy == pytest.approx(110.0)
    assert macro.us10y_yield == pytest.approx(4.2)
    assert macro.real_yield == pytest.approx(1.8)
    assert macro.dxy_change_pct == pytest.approx(10.0)


def test_macro_partial(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """单序列失败只让该字段为 None，其余照常。"""
    fred = _Fred(series={"DTWEXBGS": (100.0, 110.0)}, boom="DGS10")
    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(btc_module, "_fred_client", lambda transport: fred)

    macro = _adapter(sample_snapshot_path).fetch_engine_input().macro

    assert macro is not None
    assert macro.us10y_yield is None
    assert macro.dxy == pytest.approx(110.0)


def test_macro_without_key_is_none(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """没有 FRED key → macro 为 None（不伪造宏观）。"""
    monkeypatch.setattr(btc_module, "_fred_key", lambda: None)

    assert _adapter(sample_snapshot_path).fetch_engine_input().macro is None


def test_macro_all_series_failing_is_none(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """三条序列全失败 → macro 为 None（不是三个 None 的 MacroState）。"""

    class AllBoom(_Fred):
        def fetch_series(self, series_id: str, **_: object) -> tuple[float, ...]:
            raise DataSourceError(f"boom.{series_id}")

    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(
        btc_module, "_fred_client", lambda transport: AllBoom(series={})
    )

    assert _adapter(sample_snapshot_path).fetch_engine_input().macro is None


def test_events_from_calendar(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """事件窗口来自日历（CPI 日期 → 13:30Z 窗口）。"""
    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(btc_module, "_fred_client", lambda transport: _Fred(series={}))

    windows = _adapter(sample_snapshot_path).event_windows()

    assert [window.name for window in windows if window.name == "CPI"] == ["CPI"]


def test_events_failure_is_empty(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """日历失败 → 空元组（L10 回退，不阻断）。"""

    class BoomFred(_Fred):
        def fetch_release_dates(self, release_id: int, **_: object) -> tuple[str, ...]:
            raise DataSourceError("boom.calendar")

    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(
        btc_module, "_fred_client", lambda transport: BoomFred(series={})
    )

    assert _adapter(sample_snapshot_path).event_windows() == ()


# —— 工厂与边界（覆盖率：这些函数是真实运行路径，测试期被替换，需要单独点名）——
# 模块导入时抓住原函数引用：conftest 的离线 fixture 只替换模块属性，不影响这里的引用。
REAL_FRED_KEY = btc_module._fred_key
REAL_FRED_CLIENT = btc_module._fred_client
REAL_BINANCE_CLIENT = btc_module._binance_client
REAL_TRANSPORT = btc_module._default_transport


def test_fred_key_reads_env_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """key 只来自环境变量；空串等同没有（不许当成 key）。"""
    monkeypatch.setenv("FRED_API_KEY", "abc")
    assert REAL_FRED_KEY() == "abc"

    monkeypatch.setenv("FRED_API_KEY", "")
    assert REAL_FRED_KEY() is None

    monkeypatch.delenv("FRED_API_KEY")
    assert REAL_FRED_KEY() is None


def test_fred_client_carries_env_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """工厂必须把环境里的 key 交给客户端（否则宏观永远拿不到）。"""
    monkeypatch.setenv("FRED_API_KEY", "abc")
    # conftest 把 _fred_key 打桩成"永远没有 key"，这里还原成真实实现再验证传递
    monkeypatch.setattr(btc_module, "_fred_key", REAL_FRED_KEY)
    transport = object()

    client = REAL_FRED_CLIENT(transport)  # type: ignore[arg-type]  # reason: 本用例只验证 key 传递

    assert isinstance(client, FredClient)
    # 私有属性是这里唯一的观测点（客户端没有公开的 key 读取口）
    assert client._api_key == "abc"  # reason: 只验证 key 传递


def test_series_forwards_limit_and_desc_order() -> None:
    """单序列取数必须显式要求 desc + limit（否则会拉全量历史）。"""
    seen: list[tuple[str, int | None, str | None]] = []

    class Recorder:
        def fetch_series(
            self,
            series_id: str,
            *,
            limit: int | None = None,
            sort_order: str | None = None,
        ) -> tuple[float, ...]:
            seen.append((series_id, limit, sort_order))
            return (1.0,)

    client = cast("FredClient", Recorder())
    btc_module._series(client, "DGS10", limit=1)  # reason: 纯接线单元测试

    assert seen == [("DGS10", 1, "desc")]


def test_bars_limit_covers_confirmation_window(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """K 线条数取 max(参数要求, 2×确认根数)：参数更小时也要够确认用。"""
    binance = _Binance()
    monkeypatch.setattr(btc_module, "_binance_client", lambda: binance)
    params = replace(get_params("btc"), bars_required=1)
    snapshot = load_snapshot(sample_snapshot_path)

    adapter = BtcAdapter(
        params,
        source_factory=lambda *a, **k: _Source(snapshot),
        clock=lambda: NOW,
    )
    adapter.fetch_engine_input()

    assert binance.limits == [CONFIRMATION_LIMIT]


def test_binance_client_is_real_client() -> None:
    """默认工厂必须产出真实客户端（否则接线会静默失效）。"""
    assert isinstance(REAL_BINANCE_CLIENT(), BinanceClient)


def test_default_transport_is_httpx() -> None:
    """未注入传输时默认是 httpx 实现。"""
    assert isinstance(REAL_TRANSPORT(), HttpxTransport)


def test_injected_transport_is_reused(sample_snapshot_path: Path) -> None:
    """注入了传输就必须复用（否者测试会真的连网）。"""
    injected = object()

    adapter = _adapter(sample_snapshot_path, transport=injected)

    assert adapter._market_transport() is injected  # reason: 只验证注入点


@pytest.mark.parametrize(
    ("values", "expected"),
    [((100.0, 110.0), 10.0), ((100.0, 90.0), -10.0)],
)
def test_change_pct_uses_ratio_of_two_points(
    values: tuple[float, ...], expected: float
) -> None:
    """两点变化率 = (新/旧 − 1) × 100。"""
    assert btc_module._change_pct(values) == pytest.approx(
        expected
    )  # reason: 纯函数单元测试


@pytest.mark.parametrize("values", [(100.0,), (0.0, 110.0)])
def test_change_pct_is_none_without_valid_base(values: tuple[float, ...]) -> None:
    """不足两点或基期为 0 时返回 None（绝不编造 0%）。"""
    assert btc_module._change_pct(values) is None  # reason: 纯函数单元测试


def test_change_pct_uses_first_and_last() -> None:
    """变化率必须用「最新 / 最早」；用中间点会低估趋势。"""
    assert btc_module._change_pct(
        (90.0, 100.0, 110.0)
    ) == pytest.approx(  # reason: 纯函数
        110.0 / 90.0 * 100.0 - 100.0
    )


def test_market_transport_defaults_to_httpx(sample_snapshot_path: Path) -> None:
    """未注入传输时必须回落到 httpx 实现（否则 K 线/宏观永远拿不到数）。"""
    adapter = _adapter(sample_snapshot_path)

    assert isinstance(adapter._market_transport(), HttpxTransport)  # reason: 注入点


def test_bars_failure_is_logged(
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """K 线失败必须留下可读告警（否则"L6 不生效"无从排查）。"""
    monkeypatch.setattr(btc_module, "_binance_client", lambda: _Binance(boom=True))

    with caplog.at_level(logging.WARNING, logger=btc_module.__name__):
        _adapter(sample_snapshot_path).fetch_engine_input()

    record = _single_warning(caplog, "K 线不可用，L6/L0.5 本轮不生效：%s")
    assert str(_args_of(record)[0]) == "boom.klines"


def _single_warning(
    caplog: pytest.LogCaptureFixture, message: str
) -> logging.LogRecord:
    """按消息模板抓唯一一条 WARNING（同时有 K 线/宏观/日历三类告警时也能定位）。"""
    matched = [
        item
        for item in caplog.records
        if item.levelno == logging.WARNING and item.msg == message
    ]
    assert len(matched) == 1
    return matched[0]


def _args_of(record: logging.LogRecord) -> tuple[object, ...]:
    """``record.args`` 在类型上可能是 Mapping，这里统一成位置参数元组。"""
    return tuple(cast("tuple[object, ...]", record.args))


def test_fred_client_factory_passes_transport() -> None:
    """工厂必须把传输交给客户端（传成 None 会变成真网络）。"""
    transport = object()

    client = REAL_FRED_CLIENT(transport)  # type: ignore[arg-type]  # reason: 只验证传递

    assert client._transport is transport  # reason: 唯一可观测点


def test_event_windows_reuses_injected_transport(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """事件日历必须复用手头的传输（不许自己 new 一个真网络客户端）。"""
    seen: list[object] = []
    injected = object()

    def _factory(transport: object) -> _Fred:
        seen.append(transport)
        return _Fred(series={})

    monkeypatch.setattr(btc_module, "_fred_client", _factory)
    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")

    _adapter(sample_snapshot_path, transport=injected).event_windows()

    assert seen == [injected]


def test_macro_reuses_injected_transport(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """宏观取数同样必须复用注入的传输（一次都不许回落到真网络）。"""
    seen: list[object] = []
    injected = object()

    def _factory(transport: object) -> _Fred:
        seen.append(transport)
        return _Fred(series={"DTWEXBGS": (100.0, 110.0)})

    monkeypatch.setattr(btc_module, "_fred_client", _factory)
    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")

    _adapter(sample_snapshot_path, transport=injected).fetch_engine_input()

    assert seen
    assert all(item is injected for item in seen)


def test_macro_limits_are_two_one_one(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DXY 只要 2 点算变化率，收益率系列各 1 点（多拉历史纯浪费）。"""

    class Recorder(_Fred):
        def __init__(self) -> None:
            super().__init__(series={})
            self.limits: dict[str, object] = {}

        def fetch_series(self, series_id: str, **kwargs: object) -> tuple[float, ...]:
            self.limits[series_id] = kwargs.get("limit")
            return (1.0,)

    recorder = Recorder()
    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(btc_module, "_fred_client", lambda transport: recorder)

    _adapter(sample_snapshot_path).fetch_engine_input()

    assert recorder.limits == {
        "DTWEXBGS": btc_module.BARS_BUFFER,
        "DGS10": 1,
        "DFII10": 1,
    }


def test_macro_missing_dxy_is_none_but_others_kept(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DXY 缺、收益率在：dxy 为 None，其余照常（不能因一个空序列整体降级）。"""
    fred = _Fred(series={"DGS10": (4.2,), "DFII10": (1.8,)})
    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(btc_module, "_fred_client", lambda transport: fred)

    macro = _adapter(sample_snapshot_path).fetch_engine_input().macro

    assert macro is not None
    assert macro.dxy is None
    assert macro.dxy_change_pct is None
    assert macro.us10y_yield == pytest.approx(4.2)


def test_macro_uses_latest_dxy_point(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """dxy 取序列末值（最早的点是基期，不是当前值）。"""
    fred = _Fred(series={"DTWEXBGS": (90.0, 100.0, 110.0)})
    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(btc_module, "_fred_client", lambda transport: fred)

    macro = _adapter(sample_snapshot_path).fetch_engine_input().macro

    assert macro is not None
    assert macro.dxy == pytest.approx(110.0)


def test_series_failure_is_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """单序列失败必须告警且带序列名（否则宏观静默缺项）。"""

    class Boom:
        def fetch_series(self, series_id: str, **_: object) -> tuple[float, ...]:
            raise DataSourceError("boom.series")

    with caplog.at_level(logging.WARNING, logger=btc_module.__name__):
        result = btc_module._series(  # reason: 纯接线单元测试
            cast("FredClient", Boom()), "DGS10", limit=1
        )

    assert result == ()
    record = _single_warning(caplog, "宏观序列 %s 不可用：%s")
    args = _args_of(record)
    assert args[0] == "DGS10"
    assert str(args[1]) == "boom.series"


def test_missing_key_is_logged(
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """缺 FRED key 必须告警且指出变量名（否则用户不知道要配什么）。"""
    monkeypatch.setattr(btc_module, "_fred_key", lambda: None)

    with caplog.at_level(logging.WARNING, logger=btc_module.__name__):
        _adapter(sample_snapshot_path).fetch_engine_input()

    record = _single_warning(caplog, "缺少 %s，L0 宏观本轮不生效")
    assert _args_of(record) == (btc_module.FRED_API_KEY_ENV,)


def test_calendar_failure_is_logged(
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """日历失败必须告警且带原因（否则 L10 回退无人知晓）。"""

    class BoomFred(_Fred):
        def fetch_release_dates(self, release_id: int, **_: object) -> tuple[str, ...]:
            raise DataSourceError("boom.calendar")

    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(
        btc_module, "_fred_client", lambda transport: BoomFred(series={})
    )

    with caplog.at_level(logging.WARNING, logger=btc_module.__name__):
        assert _adapter(sample_snapshot_path).event_windows() == ()

    record = _single_warning(caplog, "事件日历不可用，L10 本轮回退为空窗口：%s")
    assert str(_args_of(record)[0]) == "boom.calendar"


def test_events_are_part_of_engine_input(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """事件窗口必须真的进 EngineInput.events（漏填等于 L10 永不生效）。"""
    monkeypatch.setattr(btc_module, "_fred_key", lambda: "test-key")
    monkeypatch.setattr(btc_module, "_fred_client", lambda transport: _Fred(series={}))

    events = _adapter(sample_snapshot_path).fetch_engine_input().events

    assert "CPI" in [window.name for window in events]


def test_translate_order_reports_incomplete_plan(
    sample_snapshot_path: Path, make_trade_plan: Any
) -> None:
    """计划不完整时字段名与说明都要准确（脚本依赖它们判断原因）。"""
    adapter = _adapter(sample_snapshot_path)

    with pytest.raises(SnapshotValidationError) as error:
        adapter.translate_order(make_trade_plan(entry_price=None))

    assert error.value.field == "trade_plan"
    assert error.value.detail == "适配器收到不完整计划：缺少入场价或仓位"


# —— 卡 7-2：L4 资金面接线（免费合约源 → market.funding）——
class _Futures:
    """离线合约替身：默认全部成功，可指定一项或多项抛错。"""

    def __init__(self, *, boom: str | tuple[str, ...] | None = None) -> None:
        self._boom = {boom} if isinstance(boom, str) else set(boom or ())
        self.calls: list[str] = []
        self.symbols: list[str] = []
        self.history_symbols: list[str] = []

    def _maybe_boom(self, name: str, symbol: str) -> None:
        self.calls.append(name)
        self.symbols.append(symbol)
        if name in self._boom:
            raise DataSourceError(f"boom.{name}")

    def funding_rate(self, symbol: str, **_: object) -> float:
        self._maybe_boom("funding_rate", symbol)
        return -0.0035

    def open_interest_usd(self, symbol: str, **_: object) -> tuple[float, ...]:
        """三个点：让 ``oi[-1]`` 与 ``oi[1]``（中间点）区分得开。"""
        self._maybe_boom("open_interest_usd", symbol)
        return (5_000_000_000.0, 5_050_000_000.0, 5_100_000_000.0)

    def taker_delta(self, symbol: str, **_: object) -> float:
        self._maybe_boom("taker_delta", symbol)
        return -12_000_000.0

    def taker_ratio(self, symbol: str, **_: object) -> float:
        self._maybe_boom("taker_ratio", symbol)
        return 0.92

    def long_short_ratio(self, symbol: str, **_: object) -> float:
        self._maybe_boom("long_short_ratio", symbol)
        return 2.18

    def long_short_history(self, symbol: str, **_: object) -> tuple[float, ...]:
        """24 期递增序列（1..24）→ 最新多空比分位恒为 100，便于断言（卡 7-4）。"""
        self.history_symbols.append(symbol)
        if "long_short_history" in self._boom:
            raise DataSourceError("boom.long_short_history")
        return tuple(float(index) for index in range(1, LONG_SHORT_COUNT + 1))


LONG_SHORT_COUNT = 24


class _FailingFutures(_Futures):
    """五项全失败：验证「退回快照」而不是整段 funding 变 None。"""

    def funding_rate(self, symbol: str, **_: object) -> float:
        raise DataSourceError("boom.funding_rate")

    def open_interest_usd(self, symbol: str, **_: object) -> tuple[float, ...]:
        raise DataSourceError("boom.open_interest_usd")

    def taker_delta(self, symbol: str, **_: object) -> float:
        raise DataSourceError("boom.taker_delta")

    def taker_ratio(self, symbol: str, **_: object) -> float:
        raise DataSourceError("boom.taker_ratio")

    def long_short_ratio(self, symbol: str, **_: object) -> float:
        raise DataSourceError("boom.long_short_ratio")

    def long_short_history(self, symbol: str, **_: object) -> tuple[float, ...]:
        raise DataSourceError("boom.long_short_history")


def test_capital_filled_from_free_futures(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """免费合约源填出 funding：费率/买卖差(代理)/OI 变化/多空比都要对上。"""
    futures = _Futures()
    monkeypatch.setattr(btc_module, "_futures_client", lambda: futures)

    funding = _adapter(sample_snapshot_path).fetch_engine_input().market.funding

    assert funding is not None
    assert funding.funding_rate == pytest.approx(-0.0035)
    assert funding.cvd == pytest.approx(-12_000_000.0)
    assert funding.cvd_proxy is True
    assert funding.open_interest_usd == pytest.approx(5_100_000_000.0)
    assert funding.open_interest_change_pct == pytest.approx(2.0)
    assert funding.long_short_ratio == pytest.approx(2.18)
    assert funding.taker_buy_sell_ratio == pytest.approx(0.92)
    # 免费源拿不到的两项必须留 None（不许填 0）
    assert funding.short_liquidation_share is None
    assert funding.etf_net_flow_usd is None
    assert funding.etf_net_flow_positive_days is None
    # 五个端点都必须带上品种参数里的 symbol（写错 symbol 就是查了别的币）
    assert futures.symbols == ["BTCUSDT"] * len(FUTURES_SOURCES)


def test_capital_partial_failure_keeps_others(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """单源失败只让该字段为 None（费率挂了，OI 与买卖差照常）。"""
    monkeypatch.setattr(
        btc_module, "_futures_client", lambda: _Futures(boom="funding_rate")
    )

    funding = _adapter(sample_snapshot_path).fetch_engine_input().market.funding

    assert funding is not None
    assert funding.funding_rate is None
    assert funding.open_interest_usd == pytest.approx(5_100_000_000.0)
    assert funding.cvd == pytest.approx(-12_000_000.0)


def test_capital_total_failure_falls_back_to_snapshot(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """合约源全线失败 → 退回快照里的 funding（付费源可能已提供）。"""
    monkeypatch.setattr(btc_module, "_futures_client", _FailingFutures)

    funding = _adapter(sample_snapshot_path).fetch_engine_input().market.funding

    assert funding is not None
    assert funding.short_liquidation_share == pytest.approx(0.67)


def test_capital_gap_disappears_when_funding_present(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """funding 有数据 → ``data_gaps`` 不再报 capital（加密的 L4 走 market.funding）。"""
    monkeypatch.setattr(btc_module, "_futures_client", _Futures)

    engine_input = _adapter(sample_snapshot_path).fetch_engine_input()

    assert "capital" not in data_gaps(engine_input, asset_class="CRYPTO")


# —— 卡 5：`_funding` 的"单源失败/单源存活"矩阵（逐个源、逐字段钉死）——

FUTURES_SOURCES = (
    "funding_rate",
    "open_interest_usd",
    "taker_delta",
    "taker_ratio",
    "long_short_ratio",
)
# 失败源 → 因此变 None 的字段（其余字段仍必须有值）
BLANKED_BY_FAILURE: dict[str, tuple[str, ...]] = {
    "funding_rate": ("funding_rate",),
    "open_interest_usd": ("open_interest_usd", "open_interest_change_pct"),
    "taker_delta": ("cvd",),
    "taker_ratio": ("taker_buy_sell_ratio",),
    "long_short_ratio": ("long_short_ratio",),
}
# 免费源能填出的字段 → 期望值（与 `_Futures` 的返回值一一对应）
EXPECTED_FIELDS: dict[str, float] = {
    "funding_rate": -0.0035,
    "cvd": -12_000_000.0,
    "open_interest_usd": 5_100_000_000.0,
    "open_interest_change_pct": 2.0,
    "long_short_ratio": 2.18,
    "taker_buy_sell_ratio": 0.92,
}
# 每个源在告警里的中文标签（`_attempt` 的 `label`；改错就等于审计线索对不上号）
LABEL_BY_SOURCE: dict[str, str] = {
    "funding_rate": "资金费率",
    "open_interest_usd": "持仓量",
    "taker_delta": "主动买卖差",
    "taker_ratio": "taker 买卖比",
    "long_short_ratio": "多空比",
}


@pytest.mark.parametrize("boom", FUTURES_SOURCES)
def test_each_single_source_failure_blanks_only_that_field(
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    boom: str,
) -> None:
    """任一项挂掉只让**它**变 None，其余五项照常（并留下带标签的告警）。"""
    monkeypatch.setattr(btc_module, "_futures_client", lambda: _Futures(boom=boom))

    with caplog.at_level(
        logging.WARNING, logger="structure_sentinel.services.adapters.btc"
    ):
        funding = _adapter(sample_snapshot_path).fetch_engine_input().market.funding

    assert funding is not None
    blanked = BLANKED_BY_FAILURE[boom]
    for field, expected in EXPECTED_FIELDS.items():
        value = getattr(funding, field)
        if field in blanked:
            assert value is None, f"{field} 应当在 {boom} 挂掉时为 None"
        else:
            assert value == pytest.approx(expected), f"{field} 不应受 {boom} 影响"
    messages = [record.getMessage() for record in caplog.records]
    assert f"合约{LABEL_BY_SOURCE[boom]}不可用，L4 该项留空：boom.{boom}" in messages


@pytest.mark.parametrize("keep", FUTURES_SOURCES)
def test_only_one_source_alive_still_builds_funding(
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    keep: str,
) -> None:
    """只剩一项能用也要如实建对象（不能因为"大部分挂了"就退回快照）。"""
    boom = tuple(source for source in FUTURES_SOURCES if source != keep)
    monkeypatch.setattr(btc_module, "_futures_client", lambda: _Futures(boom=boom))

    funding = _adapter(sample_snapshot_path).fetch_engine_input().market.funding

    assert funding is not None
    blanked = set(BLANKED_BY_FAILURE[keep])
    for field, expected in EXPECTED_FIELDS.items():
        value = getattr(funding, field)
        if field in blanked:
            assert value == pytest.approx(expected)
        else:
            assert value is None


# —— 卡 7-4：L3.6 输入（bars → compression 分位；多空比历史 → crowding 分位）——

FRAGILITY_SPLIT = 20


def _fragility_bars() -> tuple[PriceBar, ...]:
    """40 根 K 线：前 20 根振幅 5、后 20 根振幅 0.5 → 最新 BBW 严格最小（分位 0）。"""
    return tuple(
        PriceBar(
            close=48_000.0
            + (5.0 if index < FRAGILITY_SPLIT else 0.5)
            * (1.0 if index % 2 == 0 else -1.0),
            volume=1.0,
        )
        for index in range(40)
    )


def test_fragility_filled_from_bars_and_long_short_history(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """两个源都可用：compression=0（最压缩）、crowding=100（多空比历史新高）→ HIGH_FRAGILE。"""
    futures = _Futures()
    monkeypatch.setattr(
        btc_module, "_binance_client", lambda: _BarBinance(_fragility_bars())
    )
    monkeypatch.setattr(btc_module, "_futures_client", lambda: futures)

    engine_input = _adapter(sample_snapshot_path).fetch_engine_input()

    assert engine_input.fragility == FragilityInput(
        compression_percentile=0.0,
        crowding_percentile=100.0,
        deviation_percentile=95.0,
        data_source="bars:bbw+bars:deviation+futures:long_short",
    )
    assert futures.history_symbols == ["BTCUSDT"]
    assert evaluate_fragility(engine_input.fragility).label == HIGH_FRAGILE


def test_fragility_is_none_when_both_sources_missing(
    sample_snapshot_path: Path,
) -> None:
    """离线默认（K 线与多空比历史都取不到）→ fragility 必须是 None，不编造分位。"""
    engine_input = _adapter(sample_snapshot_path).fetch_engine_input()

    assert engine_input.fragility is None


def test_fragility_keeps_only_available_source(
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """多空比历史挂了只影响 crowding：compression 照常、data_source 只写真正填上的源。"""
    monkeypatch.setattr(
        btc_module, "_binance_client", lambda: _BarBinance(_fragility_bars())
    )
    monkeypatch.setattr(
        btc_module, "_futures_client", lambda: _Futures(boom="long_short_history")
    )

    with caplog.at_level(
        logging.WARNING, logger="structure_sentinel.services.adapters.btc"
    ):
        engine_input = _adapter(sample_snapshot_path).fetch_engine_input()

    assert engine_input.fragility == FragilityInput(
        compression_percentile=0.0,
        crowding_percentile=None,
        deviation_percentile=95.0,
        data_source="bars:bbw+bars:deviation",
    )
    assert "多空比历史不可用，L3.6 crowding 留空：boom.long_short_history" in [
        record.getMessage() for record in caplog.records
    ]


def test_fragility_crowding_only_when_bars_unavailable(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """K 线拿不到（离线）但多空比历史可用 → 只填 crowding（不把 None 写成 0）。"""
    monkeypatch.setattr(btc_module, "_futures_client", _Futures)

    engine_input = _adapter(sample_snapshot_path).fetch_engine_input()

    assert engine_input.fragility == FragilityInput(
        compression_percentile=None,
        crowding_percentile=100.0,
        data_source="futures:long_short",
    )


# —— 卡 9-9：decay 来自 data.binance.vision futures metrics 归档 ——


class _Metrics:
    """metrics 客户端替身：按日期返回 top-trader 多空比（一次一点）。"""

    def __init__(
        self, ratios: list[float], *, boom: bool = False, empty: bool = False
    ) -> None:
        self._ratios = list(ratios)
        self._boom = boom
        self._empty = empty
        self.days: list[str] = []
        self.symbols: list[str] = []

    def fetch_day(self, symbol: str, day: Any) -> tuple[Any, ...]:
        self.symbols.append(symbol)
        self.days.append(day.isoformat())
        if self._boom:
            raise DataSourceError("boom.metrics")
        if self._empty:
            return ()
        return (SimpleNamespace(top_trader_long_short_ratio=self._ratios.pop(0)),)


def test_decay_long_when_top_trader_ratio_falls(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """近 3 日 top-trader 多空比逐日下降 → decay=LONG（多头持仓在衰减）。"""
    metrics = _Metrics([2.5, 2.0, 1.5])
    monkeypatch.setattr(btc_module, "_metrics_client", lambda: metrics)
    monkeypatch.setattr(btc_module, "_binance_client", _Binance)

    fragility = _adapter(sample_snapshot_path).fetch_engine_input().fragility

    assert fragility is not None
    assert fragility.decay == "LONG"
    assert metrics.days == ["2026-12-07", "2026-12-08", "2026-12-09"]
    assert metrics.symbols == ["BTCUSDT"] * 3


def test_decay_short_when_top_trader_ratio_rises(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """逐日上升 → decay=SHORT（空头持仓在衰减）。"""
    metrics = _Metrics([1.0, 1.5, 2.0])
    monkeypatch.setattr(btc_module, "_metrics_client", lambda: metrics)
    monkeypatch.setattr(btc_module, "_binance_client", _Binance)

    fragility = _adapter(sample_snapshot_path).fetch_engine_input().fragility

    assert fragility is not None
    assert fragility.decay == "SHORT"


def test_decay_none_when_ratio_not_monotonic(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """非单调（1 → 3 → 2）→ decay=NONE（不硬猜方向）。"""
    metrics = _Metrics([1.0, 3.0, 2.0])
    monkeypatch.setattr(btc_module, "_metrics_client", lambda: metrics)
    monkeypatch.setattr(btc_module, "_binance_client", _Binance)

    fragility = _adapter(sample_snapshot_path).fetch_engine_input().fragility

    assert fragility is not None
    assert fragility.decay == "NONE"


def test_decay_none_when_metrics_unavailable(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """归档不可达（网络/404）→ decay=NONE + 告警，不阻断其它字段。"""
    metrics = _Metrics([2.5, 2.0, 1.5], boom=True)
    monkeypatch.setattr(btc_module, "_metrics_client", lambda: metrics)
    monkeypatch.setattr(btc_module, "_binance_client", _Binance)

    fragility = _adapter(sample_snapshot_path).fetch_engine_input().fragility

    assert fragility is not None
    assert fragility.decay == "NONE"


def test_decay_none_when_a_day_is_empty(
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """某一天没有数据点 → 不拿两天硬拼，decay=NONE；告警要写清哪一天缺数据。"""
    metrics = _Metrics([2.5, 2.0, 1.5], empty=True)
    monkeypatch.setattr(btc_module, "_metrics_client", lambda: metrics)
    monkeypatch.setattr(btc_module, "_binance_client", _Binance)

    with caplog.at_level(
        logging.WARNING, logger="structure_sentinel.services.adapters.btc"
    ):
        fragility = _adapter(sample_snapshot_path).fetch_engine_input().fragility

    assert fragility is not None
    assert fragility.decay == "NONE"
    assert "metrics 归档不可用，L3.6 decay 留 NONE：metrics 2026-12-07 没有数据点" in [
        record.getMessage() for record in caplog.records
    ]


def test_metrics_client_default_is_binance_metrics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """默认 metrics 工厂必须造出 ``BinanceMetricsClient``（conftest 全局打桩会盖住真身，先撤销）。"""
    monkeypatch.undo()
    client = btc_module._metrics_client()
    assert isinstance(client, BinanceMetricsClient)
    assert isinstance(client._transport, HttpxTransport)


# —— 卡 7-2 Phase 2：L3 燃料来源开关（默认 snapshot 不变，代理自报来源）——


def _profile_bins() -> int:
    """默认分桶数（参数在 JSON 里，别在测试里写死）。"""
    return get_params("btc").fuel_bins


def _profile_lookback() -> int:
    """代理路径要拿到足够长的回看窗口。"""
    return get_params("btc").fuel_lookback_bars


BIN_WIDTH = 50.0
# 探针分桶数：与默认 24 / 168 都不同，才能看出参数有没有真的传下去
PROBE_BINS = 3


def _profile_bars() -> tuple[PriceBar, ...]:
    """构造与默认 bins 数量匹配的 K 线：每根落在自己的桶里，结果可预测。

    第 i 根：low = 47_800 + 50i，high = low + 50，close 取中值
    → 典型价 = low + 25 → 恰好落在第 i 桶中心。
    """
    bins = _profile_bins()
    return tuple(
        PriceBar(
            close=47_800.0 + BIN_WIDTH * index + BIN_WIDTH / 2,
            volume=1.0,
            high=47_800.0 + BIN_WIDTH * (index + 1),
            low=47_800.0 + BIN_WIDTH * index,
        )
        for index in range(bins)
    )


class _BarBinance:
    """返回真实 ``PriceBar`` 的 K 线替身（成交密集区需要 high/low）。"""

    def __init__(self, bars: tuple[PriceBar, ...]) -> None:
        self._bars = bars
        self.limits: list[int] = []

    def fetch_klines(
        self, symbol: str, *, limit: int = 0, **_: object
    ) -> tuple[PriceBar, ...]:
        self.limits.append(limit)
        return self._bars


def _profile_adapter(sample_snapshot_path: Path, **kwargs: Any) -> BtcAdapter:
    """把 ``fuel_source`` 打开到成交密集区，其余参数沿用仓库默认。"""
    params = replace(get_params("btc"), fuel_source="volume_profile")
    return _adapter(sample_snapshot_path, params=params, **kwargs)


def test_fuel_source_defaults_to_snapshot_liquidation_zones(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """默认 ``fuel_source="snapshot"``：热图原样使用，行为与 Phase 1 完全一致。"""
    monkeypatch.setattr(
        btc_module, "_binance_client", lambda: _BarBinance(_profile_bars())
    )

    engine_input = _adapter(sample_snapshot_path).fetch_engine_input()

    assert get_params("btc").fuel_source == "snapshot"
    assert engine_input.market.zones == load_snapshot(sample_snapshot_path).zones


def test_fuel_source_coinglass_also_keeps_snapshot_zones(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``coinglass`` 与 ``snapshot`` 同源：付费热图仍走快照，不换成代理。"""
    params = replace(get_params("btc"), fuel_source="coinglass")
    monkeypatch.setattr(
        btc_module, "_binance_client", lambda: _BarBinance(_profile_bars())
    )

    engine_input = _adapter(sample_snapshot_path, params=params).fetch_engine_input()

    assert engine_input.market.zones == load_snapshot(sample_snapshot_path).zones


def test_fuel_source_volume_profile_replaces_zones(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """打开代理后，zones 来自成交密集区，且逐条自报 ``source``/``quality``。"""
    binance = _BarBinance(_profile_bars())
    monkeypatch.setattr(btc_module, "_binance_client", lambda: binance)

    engine_input = _profile_adapter(sample_snapshot_path).fetch_engine_input()

    zones = engine_input.market.zones
    assert len(zones) == _profile_bins()
    assert {zone.source for zone in zones} == {"volume_profile"}
    assert {zone.quality for zone in zones} == {"MEDIUM"}
    # 回看窗口要够用：limit 取 max(bars_required, 2×确认根数, fuel_lookback_bars)
    assert binance.limits == [_profile_lookback()]


def test_fuel_source_volume_profile_without_bars_is_empty(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """K 线不可用时代理直接为空：不许留下快照里的热图冒充成交密集区。"""
    monkeypatch.setattr(btc_module, "_binance_client", lambda: _BarBinance(()))

    engine_input = _profile_adapter(sample_snapshot_path).fetch_engine_input()

    assert engine_input.market.zones == ()


def test_fuel_source_volume_profile_too_few_bars_is_empty(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """可用 K 线少于分桶数 → 空（不拿一两条样本硬造燃料）。"""
    monkeypatch.setattr(
        btc_module, "_binance_client", lambda: _BarBinance(_profile_bars()[:1])
    )

    engine_input = _profile_adapter(sample_snapshot_path).fetch_engine_input()

    assert engine_input.market.zones == ()


def _packed_profile_bars() -> tuple[PriceBar, ...]:
    """24 根 K 线只落在 12 个价位上：非空桶数(12) ≠ 分桶数(24)。

    只有两个数不相等，才测得出"日志里写错变量"这类变异。
    """
    bins = _profile_bins()
    return tuple(
        PriceBar(
            close=47_800.0 + BIN_WIDTH * (index // 2) + BIN_WIDTH / 2,
            volume=1.0,
            high=47_800.0 + BIN_WIDTH * (index // 2) + BIN_WIDTH / 2,
            low=47_800.0 + BIN_WIDTH * (index // 2) + BIN_WIDTH / 2,
        )
        for index in range(bins)
    )


def test_fuel_source_volume_profile_logs_proxy_nature(
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """日志必须留痕：用的是代理、不是清算热图，且桶数写的是"非空桶数"。"""
    bars = _packed_profile_bars()
    snapshot = load_snapshot(sample_snapshot_path)
    expected = build_zones(
        bars,
        snapshot.price,
        bins=_profile_bins(),
        lookback_bars=_profile_lookback(),
    )
    # 前提：非空桶数必须与分桶数不同，否则测不出"写错变量"
    assert 0 < len(expected) < _profile_bins()
    monkeypatch.setattr(btc_module, "_binance_client", lambda: _BarBinance(bars))

    with caplog.at_level(
        logging.INFO, logger="structure_sentinel.services.adapters.btc"
    ):
        zones = _profile_adapter(sample_snapshot_path).fetch_engine_input().market.zones

    messages = [record.getMessage() for record in caplog.records]
    assert len(zones) == len(expected)
    assert (
        "L3 燃料改用成交密集区代理（source=volume_profile, quality=MEDIUM）："
        f"{len(expected)} 个价格桶，非清算热图"
    ) in messages
    assert not any("成交密集区不可用" in message for message in messages)


def test_fuel_source_volume_profile_empty_logs_reason(
    sample_snapshot_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """拿不到代理时必须说清原因与期望根数，且**不能**留 INFO 的"代理生效"痕迹。"""
    monkeypatch.setattr(btc_module, "_binance_client", lambda: _BarBinance(()))

    with caplog.at_level(
        logging.INFO, logger="structure_sentinel.services.adapters.btc"
    ):
        _profile_adapter(sample_snapshot_path).fetch_engine_input()

    messages = [record.getMessage() for record in caplog.records]
    assert (
        "成交密集区不可用（K 线不足 "
        f"{_profile_bins()} 根或价格区间退化），L3 本轮燃料为空；不伪造清算区"
    ) in messages
    assert not any("成交密集区代理" in message for message in messages)


def _tail_profile_bars() -> tuple[PriceBar, ...]:
    """9 根"远古"高价 + 3 根近期窄幅：回看窗口一变，桶中心就跟着变。

    用来证明适配器把 ``fuel_bins`` / ``fuel_lookback_bars`` **真的**传给了
    ``build_zones``（丢任意一个都会被默认值悄悄接住）。
    """
    old = tuple(
        PriceBar(close=200.0, volume=1.0, high=200.0, low=200.0) for _ in range(9)
    )
    recent = (
        PriceBar(close=100.0, volume=1.0, high=100.0, low=100.0),
        PriceBar(close=104.0, volume=1.0, high=104.0, low=104.0),
        PriceBar(close=101.0, volume=1.0, high=101.0, low=101.0),
    )
    return old + recent


def test_fuel_source_volume_profile_uses_param_bins_and_lookback(
    sample_snapshot_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``fuel_bins`` / ``fuel_lookback_bars`` 必须原样进分桶（默认值是 24 / 168）。"""
    params = replace(
        get_params("btc"),
        fuel_source="volume_profile",
        fuel_bins=PROBE_BINS,
        fuel_lookback_bars=PROBE_BINS,
    )
    bars = _tail_profile_bars()
    monkeypatch.setattr(btc_module, "_binance_client", lambda: _BarBinance(bars))
    snapshot = load_snapshot(sample_snapshot_path)

    engine_input = _adapter(sample_snapshot_path, params=params).fetch_engine_input()

    assert engine_input.market.zones == build_zones(
        bars, snapshot.price, bins=PROBE_BINS, lookback_bars=PROBE_BINS
    )
