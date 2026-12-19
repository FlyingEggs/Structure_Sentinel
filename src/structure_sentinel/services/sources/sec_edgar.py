"""美国证监会（SEC EDGAR）官方主数据源：代码/交易所清单 + 发行股本（卡 8-5，零 API key）。

为什么要它：东财 ``clist`` 的「总市值 Top-N」是**交易代码**口径——它把银行发行的
ETN（实测 UBS AG 的 ``MLPR``/``IFED``、Deutsche Bank 的 ``DGP``）与双重股权
（``GOOGL``+``GOOG``、``BRK_A``+``BRK_B``）各列一行。SEC 的官方代码表给出
``cik → ticker`` 映射，可用「同一 CIK 下的 ticker 数」与 CIK 去重来识别这些行
（**不**据此自动剔除，见卡 8-5 §7：Alphabet 实测 4 个 ticker、Public Storage 17 个
（优先股）、Bank of Montreal 45 个（ETN），ticker 数无法区分「多类别普通股」与「ETN」）。

口径（本机实测 2026-12-18）：
- ``https://www.sec.gov/files/company_tickers_exchange.json``：
  ``{"fields": ["cik","name","ticker","exchange"], "data": [[cik, name, ticker, exchange], …]}``；
  实测 10,344 行 / 7,941 个 CIK。``exchange`` 是**发行人主上市地**（不是该 ticker 的
  实际交易场所），因此只用于身份校验，**禁止**用它改写东财的 105/106/107 市场码。
- ``https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/<period>.json``：
  股本周值（``period`` 形如 ``CY2026Q3I``，instantaneous）；实测 4,226 家。
  多类别公司（GOOGL/GOOG、BRK_A/BRK_B）与部分报告期不落在帧窗口内的公司
  （实测 META/V/MA/TSM/ASML 为空）**没有**单值 ⇒ 覆盖不全，只能做抽查。
- 访问规则（SEC Developer FAQ）：``User-Agent`` 必须写明「项目名 + 联系邮箱」，
  全站 ≤10 请求/秒；本客户端一轮只打 1–2 次请求，天然满足。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
DEFAULT_FRAMES_BASE = (
    "https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares"
)
# SEC 要求 UA 写成「项目名 + 联系邮箱」；正式使用前把邮箱换成维护者真实地址
SEC_USER_AGENT = "Structure Sentinel research contact@example.com"
DEFAULT_ATTEMPTS = 3
WHERE = "sec_edgar"
TICKER_FIELDS: tuple[str, ...] = ("cik", "name", "ticker", "exchange")
PERIOD_PATTERN = re.compile(r"^CY\d{4}Q[1-4]I$")
HEADERS: dict[str, str] = {
    "User-Agent": SEC_USER_AGENT,
    "Accept": "application/json",
}


@dataclass(frozen=True, slots=True)
class SecTickerRow:
    """SEC 官方代码表的一行：``cik`` + 名称 + 代码 + 发行人主上市地。"""

    cik: int
    name: str
    ticker: str
    exchange: str


@dataclass(frozen=True, slots=True)
class SecSharesRow:
    """XBRL 股本周值的一行：``cik`` + 实体名 + 期末日 + 股本数。"""

    cik: int
    entity_name: str
    end: str
    val: float


class SecEdgarClient(DataSourceBase):
    """SEC EDGAR 客户端：官方代码表 + XBRL 股本周值。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        tickers_url: str = DEFAULT_TICKERS_URL,
        frames_base: str = DEFAULT_FRAMES_BASE,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = 0.0,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._tickers_url = tickers_url
        self._frames_base = frames_base

    def fetch_ticker_exchanges(self) -> tuple[SecTickerRow, ...]:
        """官方代码表（``fields`` + ``data``）；坏行跳过，空表/坏 payload 报错。"""
        payload = self.get_json(self._tickers_url, params={}, headers=dict(HEADERS))
        return _ticker_rows(payload)

    def fetch_shares_outstanding(self, period: str) -> tuple[SecSharesRow, ...]:
        """XBRL 股本周值（``period`` 必须形如 ``CY2026Q3I``）。"""
        if not PERIOD_PATTERN.match(period):
            raise SnapshotValidationError(
                "sec_edgar.period", f"period 必须形如 CY2026Q3I：{period}"
            )
        payload = self.get_json(
            f"{self._frames_base}/{period}.json",
            params={},
            headers=dict(HEADERS),
        )
        return _shares_rows(payload)


def _ticker_rows(payload: Mapping[str, Any]) -> tuple[SecTickerRow, ...]:
    fields = payload.get("fields")
    if not isinstance(fields, list) or tuple(fields) != TICKER_FIELDS:
        raise DataSourceError(f"{WHERE}.tickers.fields 必须等于 {list(TICKER_FIELDS)}")
    data = payload.get("data")
    if not isinstance(data, list):
        raise DataSourceError(f"{WHERE}.tickers.data 必须是数组")
    rows = tuple(row for row in map(_ticker_row, data) if row is not None)
    if not rows:
        raise DataSourceError(f"{WHERE}.tickers 为空：没有可用行")
    return rows


def _ticker_row(item: Any) -> SecTickerRow | None:
    """解析一行；结构不符 / cik 非正整数 / ticker 空 / exchange 非字符串 → ``None``。"""
    if not isinstance(item, list) or len(item) != len(TICKER_FIELDS):
        return None
    cik, name, ticker, exchange = item
    if isinstance(cik, bool) or not isinstance(cik, int) or cik <= 0:
        return None
    if not isinstance(ticker, str) or not ticker.strip():
        return None
    if not isinstance(exchange, str) or not exchange.strip():
        return None
    code = ticker.strip().upper()
    label = name.strip() if isinstance(name, str) else ""
    return SecTickerRow(
        cik=cik, name=label or code, ticker=code, exchange=exchange.strip()
    )


def _shares_rows(payload: Mapping[str, Any]) -> tuple[SecSharesRow, ...]:
    data = payload.get("data")
    if not isinstance(data, list):
        raise DataSourceError(f"{WHERE}.shares.data 必须是数组")
    rows = tuple(row for row in map(_shares_row, data) if row is not None)
    if not rows:
        raise DataSourceError(f"{WHERE}.shares 为空：没有可用股本行")
    return rows


def _shares_row(item: Any) -> SecSharesRow | None:
    """解析一行；非对象 / cik 非正整数 / val 非正或布尔 / end 空 → ``None``。"""
    if not isinstance(item, Mapping):
        return None
    cik = item.get("cik")
    val = item.get("val")
    end = item.get("end")
    if isinstance(cik, bool) or not isinstance(cik, int) or cik <= 0:
        return None
    if isinstance(val, bool) or not isinstance(val, (int, float)) or val <= 0.0:
        return None
    if not isinstance(end, str) or not end.strip():
        return None
    name = item.get("entityName")
    label = name.strip() if isinstance(name, str) else ""
    return SecSharesRow(cik=cik, entity_name=label, end=end.strip(), val=float(val))
