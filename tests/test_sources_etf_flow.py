"""ETF 流向客户端（卡 9-48 D6）：真源 = 9-10 的 `etf_flows.csv`（全 ticker 一张表）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import cast

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import etf_flow as etf_flow_module
from structure_sentinel.services.sources.etf_flow import (
    DEFAULT_BASE_URL,
    SOURCE_LABEL,
    EtfFlowClient,
)
from structure_sentinel.services.sources.http import HttpTextTransport

CSV_URL = f"{DEFAULT_BASE_URL}/etf_flows.csv"
EXPECTED_FLOW = -2.0
EXPECTED_GLD_FLOW = -40_800_000.0
TWO_CALLS = 2
TWO_TICKERS = (
    "date,ticker,flow_usd\n"
    "2026-01-05,GLD,-40800000\n"
    "2026-01-04,GLD,-11000000\n"
    "2026-01-05,SLV,-9500000\n"
)


class _TextTransport:
    """记录请求并返回固定 CSV 文本（真实表是文本 → `get_text`）。"""

    def __init__(self, text: str = TWO_TICKERS) -> None:
        self._text = text
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.calls.append((url, dict(params), dict(headers)))
        return self._text


class _JsonOnlyTransport:
    """只有 `get_json` 的窄替身。"""

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, object]:
        return {}


class _Monotonic:
    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value


def test_etf_flow_fetches_csv_and_picks_latest_row() -> None:
    """取整张 CSV、按 ticker 取**最新一行** → `net_flow_usd`（形状与 4-6 一致）。"""
    transport = _TextTransport()

    data = EtfFlowClient(transport).fetch("GLD")

    url, params, _ = transport.calls[0]
    assert url == CSV_URL
    assert params == {}
    assert data == {
        "symbol": "GLD",
        "date": "2026-01-05",
        "net_flow_usd": -40_800_000.0,
        "source": SOURCE_LABEL,
    }


def test_etf_flow_picks_latest_date_not_first_row() -> None:
    """表不是按日期排的：必须按日期取最新（不能直接拿第一行）。"""
    text = "date,ticker,flow_usd\n2026-01-02,GLD,-1.0\n2026-01-05,GLD,-2.0\n"

    data = EtfFlowClient(_TextTransport(text)).fetch("GLD")

    assert data["date"] == "2026-01-05"
    assert data["net_flow_usd"] == EXPECTED_FLOW


def test_etf_flow_drops_blank_flow_rows() -> None:
    """真网表里有 ``2026-01-13,AGG,`` 空值行（卡 9-48 实测）：丢掉空值行，取最近一条有值的。"""
    text = "date,ticker,flow_usd\n2026-01-05,GLD,-40800000.0\n2026-01-06,GLD,\n"

    data = EtfFlowClient(_TextTransport(text)).fetch("GLD")

    assert data["date"] == "2026-01-05"
    assert data["net_flow_usd"] == EXPECTED_GLD_FLOW


def test_etf_flow_all_blank_rows_is_an_error() -> None:
    """整张表都是空值 → 9-10 报「CSV 没有数据行」（不当成 0，也不静默）。"""
    text = "date,ticker,flow_usd\n2026-01-05,GLD,\n"

    with pytest.raises(DataSourceError, match=r"etf_flows_data: CSV 没有数据行"):
        EtfFlowClient(_TextTransport(text)).fetch("GLD")


def test_etf_flow_bad_arity_row_still_raises() -> None:
    """列数不对的行**不**被静默丢掉：仍由 9-10 的解析器报错。"""
    text = "date,ticker,flow_usd\n2026-01-05,GLD,-1.0\n2026-01-06,GLD\n"

    with pytest.raises(DataSourceError, match=r"etf_flows_data: 第 3 行列数不是 3：2"):
        EtfFlowClient(_TextTransport(text)).fetch("GLD")


def test_etf_flow_missing_ticker_is_an_error() -> None:
    with pytest.raises(
        DataSourceError, match=r"etf_flow\.USO 在 etf_flows_data 里没有记录"
    ):
        EtfFlowClient(_TextTransport()).fetch("USO")


def test_etf_flow_default_base_url_is_the_real_dataset() -> None:
    """占位域名 `etf.example.test` 退役（卡 9-48 D6）：默认打 9-10 的 CSV 地址。"""
    assert CSV_URL == (
        "https://raw.githubusercontent.com/isaergun/etf-flows-data/main"
        "/data/etf_flows.csv"
    )
    transport = _TextTransport()

    EtfFlowClient(transport).fetch("GLD")

    assert transport.calls[0][0] != "etf.example.test"


def test_etf_flow_custom_base_url_is_honoured() -> None:
    transport = _TextTransport()

    EtfFlowClient(transport, base_url="https://local.test").fetch("GLD")

    assert transport.calls[0][0] == "https://local.test/etf_flows.csv"


def test_etf_flow_requires_get_text() -> None:
    with pytest.raises(DataSourceError, match=r"etf_flow\.transport 不支持 get_text"):
        EtfFlowClient(cast(HttpTextTransport, _JsonOnlyTransport())).fetch("GLD")


def test_etf_flow_shared_cache_single_download_per_pass() -> None:
    """全 ticker 一张表 ⇒ 两个 ticker 只拉一次 CSV（9-49 同款进程内共享缓存）。"""
    etf_flow_module.reset_cache()
    transport = _TextTransport()
    client = EtfFlowClient(transport, cache_ttl_s=60.0, monotonic=_Monotonic())

    client.fetch("GLD")
    client.fetch("SLV")

    assert len(transport.calls) == 1


def test_etf_flow_cache_expires_after_ttl() -> None:
    etf_flow_module.reset_cache()
    transport = _TextTransport()
    clock = _Monotonic()
    client = EtfFlowClient(transport, cache_ttl_s=60.0, monotonic=clock)

    client.fetch("GLD")
    clock.value += 61.0
    client.fetch("GLD")

    assert len(transport.calls) == TWO_CALLS


def test_etf_flow_cache_off_by_default_ttl_is_positive() -> None:
    """默认 TTL 是正的（300 s）：同一趟里不会为每只票重下一遍整表。"""
    assert etf_flow_module.DEFAULT_CACHE_TTL_S > 0.0


def test_etf_flow_ttl_zero_disables_cache() -> None:
    etf_flow_module.reset_cache()
    transport = _TextTransport()
    client = EtfFlowClient(transport, cache_ttl_s=0.0)

    client.fetch("GLD")
    client.fetch("GLD")

    assert len(transport.calls) == TWO_CALLS
