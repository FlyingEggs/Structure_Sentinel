"""卡 9-10：ETF 流向/份额数据集（isaergun/etf-flows-data CSV）解析 + latest + client。"""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.etf_flows_data import (
    BASE_URL,
    FLOWS_HEADER,
    FLOWS_PATH,
    SHARES_HEADER,
    SHARES_PATH,
    EtfFlowRow,
    EtfFlowsDataClient,
    EtfSharesRow,
    latest_flow,
    latest_shares,
    parse_flows_csv,
    parse_shares_csv,
)

FLOWS_TEXT = "\n".join(
    [
        FLOWS_HEADER,
        "2026-12-17,SPY,123456.5",
        "2026-12-18,SPY,-250000.0",
        "2026-12-18,QQQ,1000000.0",
        "2026-12-18,SPY,42.0",
    ]
)
FLOW_ROW_COUNT = 4
SHARE_ROW_COUNT = 3
SHARES_TEXT = "\n".join(
    [
        SHARES_HEADER,
        "2026-12-17,SPY,1030000000,680.5",
        "2026-12-18,SPY,1035000000,681.0",
        "2026-12-18,QQQ,500000000,520.0",
    ]
)


class _TextTransport:
    """文本传输替身：记录调用并回放固定 CSV（或抛错）。"""

    def __init__(self, payload: str = "", *, boom: str | None = None) -> None:
        self.payload = payload
        self.boom = boom
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_text(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> str:
        self.calls.append((url, dict(params), dict(headers)))
        if self.boom:
            raise DataSourceError(self.boom)
        return self.payload


def test_parse_flows_csv_reads_rows() -> None:
    """三列解析成 EtfFlowRow（数值转 float）。"""
    rows = parse_flows_csv(FLOWS_TEXT)

    assert len(rows) == FLOW_ROW_COUNT
    assert rows[0] == EtfFlowRow(day="2026-12-17", ticker="SPY", flow_usd=123456.5)
    assert rows[3].flow_usd == pytest.approx(42.0)


def test_parse_shares_csv_reads_rows() -> None:
    """四列解析成 EtfSharesRow（shares 与 price 分开取）。"""
    rows = parse_shares_csv(SHARES_TEXT)

    assert rows[1] == EtfSharesRow(
        day="2026-12-18", ticker="SPY", shares=1035000000.0, price=681.0
    )


def test_bad_header_is_reported() -> None:
    """表头不是逐字匹配 → 报错（消息里带**实际**表头，便于排障）。"""
    with pytest.raises(DataSourceError) as error:
        parse_flows_csv("date,ticker,amount\n2026-12-18,SPY,1.0\n")

    assert "表头不符" in str(error.value)
    assert "date,ticker,amount" in str(error.value)


def test_empty_text_is_reported() -> None:
    """空文件 → 报错。"""
    with pytest.raises(DataSourceError) as error:
        parse_flows_csv("   \n\n")

    assert "CSV 为空" in str(error.value)


def test_header_only_is_reported() -> None:
    """只有表头、没有数据行 → 报错。"""
    with pytest.raises(DataSourceError) as error:
        parse_shares_csv(f"{SHARES_HEADER}\n")

    assert "没有数据行" in str(error.value)


def test_flow_row_with_wrong_column_count_is_reported() -> None:
    """列数 ≠ 3 → 报错并带行号。"""
    with pytest.raises(DataSourceError) as error:
        parse_flows_csv(f"{FLOWS_HEADER}\n2026-12-18,SPY\n")

    assert "第 2 行列数不是 3" in str(error.value)


def test_shares_row_with_wrong_column_count_is_reported() -> None:
    """列数 ≠ 4 → 报错并带行号。"""
    with pytest.raises(DataSourceError) as error:
        parse_shares_csv(f"{SHARES_HEADER}\n2026-12-18,SPY,1.0\n")

    assert "第 2 行列数不是 4" in str(error.value)


def test_bad_number_row_reports_line_number() -> None:
    """坏数字 → 报错并带 1 起算的行号（第 2 行 = 第一条数据）。"""
    with pytest.raises(DataSourceError) as error:
        parse_flows_csv(f"{FLOWS_HEADER}\n2026-12-18,SPY,abc\n")

    assert "第 2 行数值非法" in str(error.value)


@pytest.mark.parametrize(
    "row",
    [
        "2026-12-18,SPY,abc,681.0",  # shares 列坏
        "2026-12-18,SPY,1035000000,abc",  # price 列坏
    ],
)
def test_shares_bad_number_reports_line_number(row: str) -> None:
    """shares / price 任一列坏 → 同样要带行号（不能变成「第 None 行」）。"""
    with pytest.raises(DataSourceError) as error:
        parse_shares_csv(f"{SHARES_HEADER}\n{row}\n")

    assert "第 2 行数值非法" in str(error.value)


def test_latest_flow_returns_last_of_three_same_day_rows() -> None:
    """同一天 3 行 → 必须取**最后**一行（用 [1] 之类的下标会取错中间那行）。"""
    text = "\n".join(
        [
            FLOWS_HEADER,
            "2026-12-18,SPY,1.0",
            "2026-12-18,SPY,2.0",
            "2026-12-18,SPY,3.0",
        ]
    )
    rows = parse_flows_csv(text)

    assert latest_flow(rows, "SPY") == EtfFlowRow(
        day="2026-12-18", ticker="SPY", flow_usd=3.0
    )


def test_latest_flow_picks_newest_day_and_last_row() -> None:
    """同日多行取**最后出现**的一行；不是取最大/最小数值。"""
    rows = parse_flows_csv(FLOWS_TEXT)

    latest = latest_flow(rows, "SPY")

    assert latest == EtfFlowRow(day="2026-12-18", ticker="SPY", flow_usd=42.0)


def test_latest_flow_missing_ticker_is_none() -> None:
    """CSV 里没有该 ticker → None（不猜）。"""
    rows = parse_flows_csv(FLOWS_TEXT)

    assert latest_flow(rows, "NVDA") is None


def test_latest_shares_picks_newest_day() -> None:
    """按日期取最新一行（不是按文件顺序的最后一行）。"""
    rows = parse_shares_csv(SHARES_TEXT)

    latest = latest_shares(rows, "SPY")

    assert latest == EtfSharesRow(
        day="2026-12-18", ticker="SPY", shares=1035000000.0, price=681.0
    )


def test_latest_shares_missing_ticker_is_none() -> None:
    """缺 ticker → None。"""
    rows = parse_shares_csv(SHARES_TEXT)

    assert latest_shares(rows, "NVDA") is None


def test_client_fetches_flows_url() -> None:
    """``flows()`` 打 ``BASE_URL + FLOWS_PATH``，带 UA 头、无 query。"""
    transport = _TextTransport(FLOWS_TEXT)

    rows = EtfFlowsDataClient(transport).flows()

    assert len(rows) == FLOW_ROW_COUNT
    url, params, headers = transport.calls[0]
    assert url == f"{BASE_URL}{FLOWS_PATH}"
    assert params == {}
    assert headers["User-Agent"].startswith("StructureSentinel")


def test_client_fetches_shares_url() -> None:
    """``shares()`` 打 ``BASE_URL + SHARES_PATH``。"""
    transport = _TextTransport(SHARES_TEXT)

    rows = EtfFlowsDataClient(transport).shares()

    assert len(rows) == SHARE_ROW_COUNT
    assert transport.calls[0][0] == f"{BASE_URL}{SHARES_PATH}"


def test_client_propagates_transport_errors() -> None:
    """传输层错误（DataSourceError）原样抛出。"""
    client = EtfFlowsDataClient(_TextTransport(boom="boom.network"))

    with pytest.raises(DataSourceError):
        client.flows()
