"""共享 fixture：构造五步分析所需的领域对象，以及 CoinGlass 假传输。"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.models.market import LiquidationZone, ZoneSide
from structure_sentinel.services.sources import DataSourceError

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
FIXED_NOW = datetime(2025, 12, 10, 20, 30, tzinfo=timezone.utc)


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
def fixed_now() -> datetime:
    """固定时钟，保证 as_of 可断言。"""
    return FIXED_NOW
