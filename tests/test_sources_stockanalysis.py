"""卡 8-17：stockanalysis ETF 页解析（数值缩放 / 页面字段 / 客户端）。"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.stockanalysis import (
    REQUEST_HEADERS,
    StockAnalysisEtfClient,
    parse_etf_page,
    parse_scale_number,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "stockanalysis_spy.html"
HTML = FIXTURE.read_text(encoding="utf-8")
ASSETS_CELL = "$716.07B"
PRICE_DIV = (
    '<div class="text-4xl font-bold block">727.39</div>'
    '<div class="text-4xl font-bold block">10.59</div>'
)


class _TextTransport:
    """返回固定 HTML 的假文本传输。"""

    def __init__(self, html: str) -> None:
        self._html = html
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.calls.append((url, dict(params), dict(headers)))
        return self._html


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("727.39", 727.39),
        ("$716.07B", 716.07e9),
        ("1,234.5K", 1_234_500.0),
        ("12.3M", 12.3e6),
        ("1.5T", 1.5e12),
        (" 55.0 ", 55.0),
        ("2.5b", 2.5e9),
        ("1 234.5", 1234.5),
    ],
)
def test_parse_scale_number_accepts_scaled_values(text: str, expected: float) -> None:
    """支持 $ / 千分位（逗号或空格）/ K·M·B·T（大小写均可）。"""
    assert parse_scale_number(text) == pytest.approx(expected)


@pytest.mark.parametrize("text", ["", "abc", "12.3X", "$", "1.2.3", "X123"])
def test_parse_scale_number_rejects_garbage(text: str) -> None:
    """非法数值 → 精确错误（不猜 0）；只剥 ``$``，不剥字母前缀。"""
    with pytest.raises(DataSourceError) as error:
        parse_scale_number(text)

    assert str(error.value) == f"无法解析数值：{text!r}"


def test_parse_etf_page_from_fixture() -> None:
    """真页面片段：价格 / Assets / Shares Out / 估算份额。"""
    facts = parse_etf_page(HTML)

    assert facts.price == pytest.approx(727.39)
    assert facts.assets_usd == pytest.approx(716.07e9)
    assert facts.shares_out_text == "1.03B"
    assert facts.shares_est == pytest.approx(716.07e9 / 727.39)


def test_price_uses_first_price_div_only() -> None:
    """价格取 ``text-4xl`` 的第一个 div（后面的涨跌数字不能被取到）。"""
    html = f"<table><tr><td>Assets</td><td>{ASSETS_CELL}</td></tr><tr><td>Shares Out</td><td>1.03B</td></tr></table>{PRICE_DIV}"

    facts = parse_etf_page(html)

    assert facts.price == pytest.approx(727.39)


def test_missing_assets_is_reported() -> None:
    """缺 Assets → 精确错误。"""
    with pytest.raises(DataSourceError) as error:
        parse_etf_page("<html></html>")

    assert str(error.value) == "stockanalysis 页面缺 Assets"


def test_missing_shares_out_is_reported() -> None:
    """有 Assets 但不含 Shares Out → 精确错误（检查顺序：Assets → Shares Out → 价格）。"""
    html = f"<table><tr><td>Assets</td><td>{ASSETS_CELL}</td></tr></table>{PRICE_DIV}"

    with pytest.raises(DataSourceError) as error:
        parse_etf_page(html)

    assert str(error.value) == "stockanalysis 页面缺 Shares Out"


def test_missing_price_is_reported() -> None:
    """有 Assets / Shares Out 但不含价格元素 → 精确错误。"""
    html = f"<table><tr><td>Assets</td><td>{ASSETS_CELL}</td></tr><tr><td>Shares Out</td><td>1.03B</td></tr></table>"

    with pytest.raises(DataSourceError) as error:
        parse_etf_page(html)

    assert str(error.value) == "stockanalysis 页面缺 价格"


def test_zero_price_is_rejected() -> None:
    """价格为 0 → 份额无意义，报错（不做除零）。"""
    html = (
        f"<table><tr><td>Assets</td><td>{ASSETS_CELL}</td></tr>"
        "<tr><td>Shares Out</td><td>1.03B</td></tr></table>"
        '<div class="text-4xl font-bold block">0.00</div>'
    )

    with pytest.raises(DataSourceError) as error:
        parse_etf_page(html)

    assert str(error.value) == "stockanalysis price 必须 > 0"


def test_price_below_one_dollar_is_still_accepted() -> None:
    """只有 0 / 负价格非法：亚 1 美元的价格照算（份额 = 资产 ÷ 价格）。"""
    html = (
        "<table><tr><td>Assets</td><td>$50.00M</td></tr>"
        "<tr><td>Shares Out</td><td>100M</td></tr></table>"
        '<div class="text-4xl font-bold block">0.50</div>'
    )

    facts = parse_etf_page(html)

    assert facts.price == pytest.approx(0.5)
    assert facts.shares_est == pytest.approx(100_000_000.0)


def test_client_builds_url_and_headers() -> None:
    """ticker 转小写进 URL；请求头逐字。"""
    transport = _TextTransport(HTML)

    facts = StockAnalysisEtfClient(transport).fetch("spy")

    assert facts.shares_out_text == "1.03B"
    assert transport.calls == [
        ("https://stockanalysis.com/etf/spy/", {}, dict(REQUEST_HEADERS))
    ]


def test_client_url_template_can_be_overridden() -> None:
    """url_template 可覆盖（测试 / 镜像）。"""
    transport = _TextTransport(HTML)

    StockAnalysisEtfClient(
        transport, url_template="https://sa.local/etf/{ticker}.html"
    ).fetch("SPY")

    assert transport.calls[0][0] == "https://sa.local/etf/spy.html"


@pytest.mark.parametrize("ticker", ["", "S PY", "../x", 123, None])
def test_bad_ticker_is_rejected(ticker: Any) -> None:
    """非法 ticker → ValueError（不拼进 URL），消息带原始输入。"""
    with pytest.raises(ValueError) as error:
        StockAnalysisEtfClient(_TextTransport(HTML)).fetch(ticker)

    assert str(error.value) == f"ticker 不合法：{ticker!r}"
