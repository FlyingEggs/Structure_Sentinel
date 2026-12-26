"""共享 fixture：构造五步分析所需的领域对象，以及 CoinGlass 假传输。"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest

from structure_sentinel.models.contracts import TradePlan
from structure_sentinel.models.market import LiquidationZone, ZoneSide
from structure_sentinel.services.adapters import btc as btc_adapter
from structure_sentinel.services.adapters import us_stock as us_stock_adapter
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import etf_flow as etf_flow_source
from structure_sentinel.services.sources import exchange as exchange_source
from structure_sentinel.services.sources import fred as fred_source

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
FIXED_NOW = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc)

# 卡 6f：「环境注入型」变量清单——测试不得依赖宿主环境
DENY_EXACT: frozenset[str] = frozenset(
    {
        "CI",
        "COINGLASS_API_KEY",
        "FRED_API_KEY",
        "GITLAB_CI",
        "BUILDKITE",
        "TRAVIS",
        "CIRCLECI",
        "JENKINS_URL",
        "IV_HISTORY_DIR",
        # 卡 9-46：行情源顺序可由宿主 env 改写 —— 不隔离会让用例看到宿主的主源设置
        "SENTINEL_EXCHANGE_SOURCE_ORDER",
    }
)
DENY_PREFIXES: tuple[str, ...] = ("GITHUB_",)
# 刻意不清 HTTP(S)_PROXY 与 GIT_*：card_check 的 check 会起 git 子进程，
# 清代理/仓库变量会改变网络与仓库行为，属过度隔离（见卡 6f §3、§8）


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """默认清空环境注入型变量：想让用例看到某个变量，必须自己 setenv。

    事故来源（卡 6e §11.1）：PR #4 上 CI 恒有 ``GITHUB_EVENT_PATH``，
    而本地没有 → 用例「缺 --pr 应返回 2」在 CI 假失败，`quality-gate` 与
    `card-evidence` 同时红。默认隔离后，这类差异在本地就能暴露。
    """
    for name in list(os.environ):
        if name in DENY_EXACT or name.startswith(DENY_PREFIXES):
            monkeypatch.delenv(name, raising=False)


def _no_sleep(seconds: float) -> None:
    """退避等待替身：单测不真睡（卡 9-46 D3）。"""


@pytest.fixture(autouse=True)
def isolated_source_health(monkeypatch: pytest.MonkeyPatch) -> None:
    """卡 9-46：熔断记忆是**进程级**的——每个用例前清空，退避等待打成空操作。

    不清空会让上一个用例攒下的「连续失败」把源熔断掉（后面的用例莫名跳过主源）；
    不静音等待则 `attempts=3` 的用例每次失败都真睡 0.5+1.5 秒。

    卡 9-49：FRED 的共享 TTL 缓存也是进程级的——同样逐用例清零（否则用例互相命中缓存）。
    """
    exchange_source.reset_source_health()
    fred_source.reset_cache()
    etf_flow_source.reset_cache()  # 卡 9-48：ETF 流向表也是进程级共享缓存
    monkeypatch.setattr(exchange_source, "DEFAULT_SLEEPER", _no_sleep)


class _OfflineFred:
    """离线 FRED 替身：任何取数都失败（由适配器降级为空/None）。"""

    def fetch_series(self, series_id: str, **_: object) -> tuple[float, ...]:
        raise DataSourceError(f"offline.{series_id}")

    def fetch_release_dates(self, release_id: int, **_: object) -> tuple[str, ...]:
        raise DataSourceError(f"offline.release.{release_id}")


class _OfflineBinance:
    """离线 Binance 替身：K 线一律为空（由适配器降级为空元组）。"""

    def fetch_klines(self, symbol: str, **_: object) -> tuple[object, ...]:
        raise DataSourceError(f"offline.klines.{symbol}")


class _OfflineFutures:
    """离线合约替身：资金面每一项都失败（由适配器留 None 并告警）。"""

    def funding_rate(self, symbol: str, **_: object) -> float:
        raise DataSourceError(f"offline.funding.{symbol}")

    def open_interest_usd(self, symbol: str, **_: object) -> tuple[float, ...]:
        raise DataSourceError(f"offline.oi.{symbol}")

    def taker_delta(self, symbol: str, **_: object) -> float:
        raise DataSourceError(f"offline.taker.{symbol}")

    def taker_ratio(self, symbol: str, **_: object) -> float:
        raise DataSourceError(f"offline.taker_ratio.{symbol}")

    def long_short_ratio(self, symbol: str, **_: object) -> float:
        raise DataSourceError(f"offline.long_short.{symbol}")

    def long_short_history(self, symbol: str, **_: object) -> tuple[float, ...]:
        raise DataSourceError(f"offline.long_short_history.{symbol}")


def _offline_binance() -> _OfflineBinance:
    """离线 Binance 客户端（断言期不触网）。"""
    return _OfflineBinance()


def _offline_futures() -> _OfflineFutures:
    """离线合约客户端（卡 7-2：L4 取数一律失败，测试不触网）。"""
    return _OfflineFutures()


class _OfflineMetrics:
    """离线 futures metrics 归档替身（卡 9-9）：任何一天都失败 → decay 留 NONE。"""

    def fetch_day(self, symbol: str, day: object) -> tuple[object, ...]:
        raise DataSourceError(f"offline.metrics.{symbol}")


def _offline_metrics() -> _OfflineMetrics:
    """离线 metrics 归档客户端（卡 9-9：测试不触 data.binance.vision）。"""
    return _OfflineMetrics()


def _offline_fred(transport: object) -> _OfflineFred:
    """离线 FRED 客户端（断言期不触网）。"""
    return _OfflineFred()


@pytest.fixture(autouse=True)
def offline_market_data(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """卡 7-1：适配器默认会真取 Binance/FRED；测试一律断网。

    需要的用例可以再用 ``monkeypatch.setattr(btc, "_binance_client", ...)`` 覆盖回桩数据。
    """
    monkeypatch.setattr(btc_adapter, "_binance_client", _offline_binance)
    monkeypatch.setattr(btc_adapter, "_futures_client", _offline_futures)
    # 卡 9-9：metrics 归档同样离线（否则 decay 会去 data.binance.vision）
    monkeypatch.setattr(btc_adapter, "_metrics_client", _offline_metrics)
    monkeypatch.setattr(btc_adapter, "_fred_client", _offline_fred)
    monkeypatch.setattr(btc_adapter, "_fred_key", _offline_key)
    # 卡 8-13：us_stock 也接 FRED（macro/events）——同样离线打桩，断言期不触网
    monkeypatch.setattr(us_stock_adapter, "_fred_client", _offline_fred)
    monkeypatch.setattr(us_stock_adapter, "_fred_key", _offline_key)
    # 卡 8-15：IV 滚动历史目录指向临时目录（测试绝不写仓库 data/history/iv；函数本身不打桩，
    # 这样 `_iv_history_path` 的 env 读取分支也被覆盖）
    monkeypatch.setenv("IV_HISTORY_DIR", str(tmp_path_factory.mktemp("iv_history")))


def _offline_key() -> None:
    """离线默认：没有 FRED key（L0 降级为未提供）。"""
    return


def _blocked_network(self: object, request: object) -> None:
    """真实网络层的替身：一律失败（httpx 会把它包成 HTTPError）。"""
    raise RuntimeError(f"测试禁止真实网络请求：{request!r}")


@pytest.fixture(autouse=True)
def no_real_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """卡 7-1：测试一律不许真连网（含 httpx.get / HttpxTransport）。

    打桩点在 ``HTTPTransport.handle_request``（httpx 的真实网络层）：
    用 ``MockTransport`` 的用例不经过它，因此不受影响；
    任何漏掉注入的代码路径会立刻失败，而不是挂起到超时。
    """
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", _blocked_network)


@pytest.fixture
def make_zone() -> Any:
    """返回一个清算区构造器，默认 1 亿名义额、未被消耗。"""

    def _make(
        price: float,
        notional_usd: float = 100_000_000.0,
        side: ZoneSide = "long",
        consumed_ratio: float = 0.0,
        top_address_share: float | None = None,
    ) -> LiquidationZone:
        return LiquidationZone(
            price=price,
            notional_usd=notional_usd,
            side=side,
            consumed_ratio=consumed_ratio,
            top_address_share=top_address_share,
        )

    return _make


@pytest.fixture(scope="session")
def project_root() -> Path:
    """仓库根目录（用于读取 data/ 下的黄金样本）。"""
    return Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def sample_snapshot_path(project_root: Path) -> Path:
    """12/10 事件窗口的黄金样本快照。"""
    return project_root / "data" / "sample_snapshot.json"


class FakeTransport:
    """按 URL 片段返回固定响应，避免任何真实网络调用。"""

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]]) -> None:
        self._payloads = payloads
        self.calls: list[str] = []

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        self.calls.append(url)
        for fragment, payload in self._payloads.items():
            if fragment in url:
                return payload
        raise DataSourceError(f"未预期的地址：{url}")


@pytest.fixture(scope="session")
def coinglass_payloads() -> Callable[[str], Mapping[str, Any]]:
    """读取 tests/fixtures 下录制的 CoinGlass 响应。"""

    def _load(name: str) -> Mapping[str, Any]:
        path = FIXTURES_DIR / name
        payload: Any = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping):
            raise TypeError(f"fixture {name} 必须是 JSON 对象")
        return payload

    return _load


@pytest.fixture
def coinglass_transport(
    coinglass_payloads: Callable[[str], Mapping[str, Any]],
) -> FakeTransport:
    """四个端点的假传输。"""
    return FakeTransport(
        {
            "/price/current": coinglass_payloads("coinglass_price.json"),
            "/liquidation/heatmap/model3": coinglass_payloads("coinglass_heatmap.json"),
            "/funding-rate/aggregated": coinglass_payloads("coinglass_funding.json"),
            "/etf/bitcoin/flow-history": coinglass_payloads("coinglass_etf.json"),
        }
    )


@pytest.fixture(scope="session")
def fred_payloads() -> Callable[[str], Mapping[str, Any]]:
    """读取 tests/fixtures 下录制的 FRED 响应。"""

    def _load(name: str) -> Mapping[str, Any]:
        path = FIXTURES_DIR / name
        payload: Any = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping):
            raise TypeError(f"fixture {name} 必须是 JSON 对象")
        return payload

    return _load


@pytest.fixture(scope="session")
def sample_bars_path(project_root: Path) -> Path:
    """回测用的 34 根合成小时线。"""
    return project_root / "tests" / "fixtures" / "history" / "btc_bars_sample.csv"


@pytest.fixture(scope="session")
def zones_payload() -> list[dict[str, float | str]]:
    """静态清算区样本（与脚本演示共用）。"""
    path = FIXTURES_DIR / "history" / "btc_zones_sample.json"
    payload: Any = json.loads(path.read_text(encoding="utf-8"))
    zones = payload["zones"]
    if not isinstance(zones, list):
        raise TypeError("zones 必须是数组")
    return zones


@pytest.fixture
def write_bars_factory() -> Any:
    """按需写出 CSV（可带 factor/contract 额外列）。"""

    def _write(tmp_path: Path, *, rows: list[str], extra: str | None = None) -> Path:
        header = "timestamp,open,high,low,close,volume"
        if extra:
            header = f"{header},{extra}"
        path = tmp_path / "bars.csv"
        path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
        return path

    return _write


@pytest.fixture(scope="session")
def fixed_now() -> datetime:
    """固定时钟，保证 as_of 可断言。"""
    return FIXED_NOW


@pytest.fixture
def make_trade_plan() -> Any:
    """返回 TradePlan 构造器；默认是一笔合法的小仓位空头计划。"""

    def _make(**overrides: Any) -> TradePlan:
        base = TradePlan(
            symbol="BTCUSDT",
            timestamp="2025-12-10T20:30:00+00:00",
            direction="SHORT",
            decision="TRADE",
            no_trade_reason=None,
            confidence=0.5,
            entry_price=100.0,
            stop_loss=102.0,
            take_profit=90.0,
            max_holding_deadline=None,
            position_size_pct=0.01,
            leverage=1.0,
            order_type="LIMIT",
            reasoning={},
        )
        return replace(base, **overrides)

    return _make
