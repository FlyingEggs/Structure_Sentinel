"""stockanalysis.com ETF 页面客户端（卡 8-17）：抓 ETF 页并解析份额/资产/价格。

用途：免费源拿不到「ETF 日度份额」精确接口（etf.com / etfdb / ICI 403、iShares ajax 返回 HTML 壳、
Invesco 406、SSGA holdings xlsx 不含 Shares Outstanding）—— 但 ``stockanalysis.com/etf/<ticker>/`` 可达：
- 页面里有 ``Assets`` 行（如 ``$716.07B``）与 ``Shares Out`` 行（两位有效数字，仅作 sanity 留痕）；
- 价格元素 ``text-4xl font-bold``（如 ``727.39``）；
- **份额估算**：``shares_est = assets_usd ÷ price``（Assets ±$5M ⇒ 份额 ±~7k ≈ 0.0007%，够算日度变化）。

口径（卡 8-17 D1/D3）：任一字段缺失 / 数字非法 / 价格非正 → ``DataSourceError``（绝不猜）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpTextTransport

ETF_URL_TEMPLATE = "https://stockanalysis.com/etf/{ticker}/"
REQUEST_HEADERS: dict[str, str] = {
    "Accept": "text/html",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
}
SCALE: dict[str, float] = {"": 1.0, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
TICKER_PATTERN = re.compile(r"^[A-Z][A-Z0-9.-]*$")
PRICE_PATTERN = re.compile(r"<div[^>]*text-4xl[^>]*>\s*([0-9][0-9,]*\.[0-9]+)\s*</div>")
ASSETS_LABEL = "Assets"
SHARES_LABEL = "Shares Out"
PRICE_LABEL = "价格"


@dataclass(frozen=True, slots=True)
class EtfFacts:
    """ETF 页面解析结果（含估算份额）。"""

    price: float
    assets_usd: float
    shares_out_text: str
    shares_est: float


def parse_scale_number(text: str) -> float:
    """解析 ``$716.07B`` / ``1,234.5K`` / ``727.39`` 形式的数值（支持 K/M/B/T）。"""
    cleaned = text.strip().lstrip("$").replace(",", "").replace(" ", "")
    if not cleaned:
        raise DataSourceError(f"无法解析数值：{text!r}")
    suffix = cleaned[-1].upper() if cleaned[-1].isalpha() else ""
    digits = cleaned[:-1] if suffix else cleaned
    if suffix not in SCALE:
        raise DataSourceError(f"无法解析数值：{text!r}")
    try:
        value = float(digits)
    except ValueError as error:
        raise DataSourceError(f"无法解析数值：{text!r}") from error
    return value * SCALE[suffix]


def parse_etf_page(html: str) -> EtfFacts:
    """解析 ETF 页面：价格 / Assets / Shares Out → ``EtfFacts``（含 ``shares_est``）。"""
    assets_text = _cell_of(html, ASSETS_LABEL)
    shares_text = _cell_of(html, SHARES_LABEL)
    price = parse_scale_number(_price_of(html))
    if price <= 0.0:
        raise DataSourceError("stockanalysis price 必须 > 0")
    assets_usd = parse_scale_number(assets_text)
    return EtfFacts(
        price=price,
        assets_usd=assets_usd,
        shares_out_text=shares_text.strip(),
        shares_est=assets_usd / price,
    )


class StockAnalysisEtfClient:
    """stockanalysis ETF 页面客户端（文本端口）。"""

    def __init__(
        self, transport: HttpTextTransport, *, url_template: str = ETF_URL_TEMPLATE
    ) -> None:
        self._transport = transport
        self._url_template = url_template

    def fetch(self, ticker: str) -> EtfFacts:
        """抓某 ETF 的页面并解析（取不到 / 坏页面 → ``DataSourceError``）。"""
        symbol = _ticker_of(ticker)
        url = self._url_template.format(ticker=symbol.lower())
        html = self._transport.get_text(url, params={}, headers=REQUEST_HEADERS)
        return parse_etf_page(html)


def _ticker_of(ticker: str) -> str:
    if not isinstance(ticker, str):
        raise ValueError(f"ticker 不合法：{ticker!r}")
    symbol = ticker.strip().upper()
    if TICKER_PATTERN.match(symbol) is None:
        raise ValueError(f"ticker 不合法：{ticker!r}")
    return symbol


def _cell_of(html: str, label: str) -> str:
    pattern = re.compile(
        rf"<td[^>]*>\s*{re.escape(label)}\s*</td>\s*<td[^>]*>\s*([^<]+?)\s*</td>"
    )
    match = pattern.search(html)
    if match is None:
        raise DataSourceError(f"stockanalysis 页面缺 {label}")
    return match.group(1)


def _price_of(html: str) -> str:
    match = PRICE_PATTERN.search(html)
    if match is None:
        raise DataSourceError(f"stockanalysis 页面缺 {PRICE_LABEL}")
    return match.group(1)
