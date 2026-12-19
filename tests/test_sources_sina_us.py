"""卡 8-5：`services/sources/sina_us.py` —— 新浪美股日线第三源（离线替身）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import sina_us as sn

ROW: dict[str, Any] = {
    "d": "2026-12-17",
    "o": "326.050",
    "h": "329.900",
    "l": "324.960",
    "c": "328.730",
    "v": "62634391.000",
    "a": "20556528384.000",
}
OPEN, HIGH, LOW, CLOSE, VOLUME = 326.05, 329.90, 324.96, 328.73, 62634391.0
NUM_CLOSE = 2.5
NUM_VOLUME = 10.0
CALLS_TWICE = 2


class _Transport:
    """按 URL 返回给定 JSON 值（列表或坏值）；记录调用；前 N 次抛错（测重试）。"""

    def __init__(self, payload: Any, *, fail_calls: int = 0) -> None:
        self._payload = payload
        self._fail_calls = fail_calls
        self._count = 0
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json_value(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Any:
        self._count += 1
        self.calls.append((url, dict(params), dict(headers)))
        if self._count <= self._fail_calls:
            raise DataSourceError("fake: 新浪断连")
        if url != sn.DEFAULT_BASE_URL:
            raise DataSourceError(f"unexpected url: {url}")
        return self._payload


def test_row_mapping_and_timestamp() -> None:
    """新浪对象字段 `d/o/h/l/c/v` 落到 ``UsDailyRow``（`a` 成交额忽略）；时间戳同东财口径。"""
    rows = sn.SinaUsClient(_Transport([ROW])).fetch_daily_bars("AAPL", 5)

    assert rows[0].date == "2026-12-17"
    assert rows[0].open == OPEN
    assert rows[0].high == HIGH
    assert rows[0].low == LOW
    assert rows[0].close == CLOSE
    assert rows[0].volume == VOLUME
    assert rows[0].timestamp == "2026-12-17T00:00:00+00:00"


def test_request_contract() -> None:
    """URL 与参数逐字钉死：`symbol=<点号大写代码>`，头带 Referer。"""
    transport = _Transport([ROW])

    sn.SinaUsClient(transport).fetch_daily_bars("AAPL", 250)

    url, params, headers = transport.calls[0]
    assert url == (
        "https://stock.finance.sina.com.cn/usstock/api/json_v2.php/"
        "US_MinKService.getDailyK"
    )
    assert params == {"symbol": "AAPL"}
    assert headers == sn.HEADERS
    assert headers["Referer"] == "https://finance.sina.com.cn/"


def test_symbol_mapping_uses_dot_for_underscore() -> None:
    """东财 `BRK_A` → 新浪 `BRK.A`（实测 `BRK_A`/`BRK-B` 返回 `[]`）；其余大写原样。"""
    transport = _Transport([ROW])

    sn.SinaUsClient(transport).fetch_daily_bars(" brk_a ", 1)
    sn.SinaUsClient(transport).fetch_daily_bars("jpm", 1)

    assert transport.calls[0][1] == {"symbol": "BRK.A"}
    assert transport.calls[1][1] == {"symbol": "JPM"}


def test_returns_last_count_rows_and_strips_date() -> None:
    """新浪给全历史（升序）⇒ 只返回末 ``count`` 根；日期两侧空格被 strip。"""
    rows_in = [
        {**ROW, "d": " 2026-12-15 "},
        {**ROW, "d": "2026-12-16"},
        {**ROW, "d": "2026-12-17"},
    ]

    rows = sn.SinaUsClient(_Transport(rows_in)).fetch_daily_bars("AAPL", 2)

    assert [row.date for row in rows] == ["2026-12-16", "2026-12-17"]


def test_empty_list_returns_empty() -> None:
    """顶层空数组 → 返回空（由扫描脚本按「日线不足」处理，不在这里报错）。"""
    rows = sn.SinaUsClient(_Transport([])).fetch_daily_bars("BRK_A", 5)

    assert rows == ()


def test_numeric_fields_accept_plain_numbers() -> None:
    """数值字段允许 JSON 数字（不只字符串）；布尔拒绝。"""
    row = {
        "d": "2026-12-17",
        "o": 1,
        "h": 3.0,
        "l": 0.5,
        "c": NUM_CLOSE,
        "v": NUM_VOLUME,
    }

    rows = sn.SinaUsClient(_Transport([row])).fetch_daily_bars("AAPL", 1)

    assert rows[0].open == 1.0
    assert rows[0].close == NUM_CLOSE
    assert rows[0].volume == NUM_VOLUME


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ({"error": "x"}, r"sina_us\.rows 必须是数组"),
        (None, r"sina_us\.rows 必须是数组"),
        ("not-a-list", r"sina_us\.rows 必须是数组"),
        (123, r"sina_us\.rows 必须是数组"),
    ],
)
def test_bad_payloads_raise(payload: Any, match: str) -> None:
    """顶层不是数组 → DataSourceError。"""
    with pytest.raises(DataSourceError, match=match):
        sn.SinaUsClient(_Transport(payload)).fetch_daily_bars("AAPL", 1)


@pytest.mark.parametrize(
    ("row", "match"),
    [
        ("oops", r"sina_us\.rows\[0\] 必须是 JSON 对象"),
        ([1, 2, 3], r"sina_us\.rows\[0\] 必须是 JSON 对象"),
        ({"o": 1}, "日期为空"),
        ({**ROW, "d": ""}, "日期为空"),
        ({**ROW, "d": "   "}, "日期为空"),
        ({**ROW, "d": 20261217}, "日期为空"),
        ({**ROW, "o": "oops"}, r"sina_us\.rows\[0\]\.open 不是数字：'oops'"),
        ({**ROW, "h": "oops"}, r"sina_us\.rows\[0\]\.high 不是数字"),
        ({**ROW, "l": "oops"}, r"sina_us\.rows\[0\]\.low 不是数字"),
        ({**ROW, "c": "oops"}, r"sina_us\.rows\[0\]\.close 不是数字"),
        ({**ROW, "v": "oops"}, r"sina_us\.rows\[0\]\.volume 不是数字"),
        ({**ROW, "v": True}, r"sina_us\.rows\[0\]\.volume 不是数字：True"),
        ({**ROW, "o": None}, r"sina_us\.rows\[0\]\.open 不是数字：None"),
    ],
)
def test_bad_rows_raise(row: Any, match: str) -> None:
    """坏行（非对象/空日期/非数字/布尔）→ DataSourceError（带字段路径）。"""
    with pytest.raises(DataSourceError, match=match):
        sn.SinaUsClient(_Transport([row])).fetch_daily_bars("AAPL", 1)


def test_count_must_be_positive() -> None:
    """count<1 拒绝（不请求网络；field/detail 逐字钉死）。"""
    transport = _Transport([ROW])

    with pytest.raises(SnapshotValidationError) as excinfo:
        sn.SinaUsClient(transport).fetch_daily_bars("AAPL", 0)
    assert excinfo.value.field == "sina_us.count"
    assert excinfo.value.detail == "count 必须 ≥ 1"
    assert transport.calls == []


@pytest.mark.parametrize("symbol", ["", "   "])
def test_blank_symbol_is_rejected(symbol: str) -> None:
    """空白 symbol 拒绝（不请求网络；field/detail 逐字钉死）。"""
    transport = _Transport([ROW])

    with pytest.raises(SnapshotValidationError) as excinfo:
        sn.SinaUsClient(transport).fetch_daily_bars(symbol, 1)
    assert excinfo.value.field == "sina_us.symbol"
    assert excinfo.value.detail == "symbol 不能为空"
    assert transport.calls == []


def test_client_retries_then_succeeds() -> None:
    """前 2 次断连、第 3 次成功（DataSourceBase 重试）。"""
    transport = _Transport([ROW], fail_calls=2)

    rows = sn.SinaUsClient(transport, attempts=sn.DEFAULT_ATTEMPTS).fetch_daily_bars(
        "AAPL", 1
    )

    assert [row.date for row in rows] == ["2026-12-17"]
    assert len(transport.calls) == sn.DEFAULT_ATTEMPTS


def test_client_caches_within_ttl() -> None:
    """TTL 内重复调用不打网络（全历史响应 ~1MB，缓存很重要）。"""
    transport = _Transport([ROW])
    client = sn.SinaUsClient(transport, cache_ttl_s=86400.0)

    client.fetch_daily_bars("AAPL", 1)
    client.fetch_daily_bars("AAPL", 1)

    assert len(transport.calls) == 1


def test_default_cache_is_off() -> None:
    """默认 `cache_ttl_s=0`：两次相同调用必须各打一次网络。"""
    transport = _Transport([ROW])

    client = sn.SinaUsClient(transport)
    client.fetch_daily_bars("AAPL", 1)
    client.fetch_daily_bars("AAPL", 1)

    assert len(transport.calls) == CALLS_TWICE


def test_attempts_override_is_passed_to_base() -> None:
    """显式 `attempts=1` 必须真的传给基类（只打 1 次就放弃）。"""
    transport = _Transport([ROW], fail_calls=1)

    with pytest.raises(DataSourceError, match="fake: 新浪断连"):
        sn.SinaUsClient(transport, attempts=1).fetch_daily_bars("AAPL", 1)
    assert len(transport.calls) == 1


def test_custom_base_url_is_used() -> None:
    """注入的 `base_url` 必须真的被请求；传给替身的 URL 与默认值不同就报错。"""
    transport = _Transport([ROW])

    with pytest.raises(DataSourceError, match="unexpected url"):
        sn.SinaUsClient(transport, base_url="https://s.test/daily").fetch_daily_bars(
            "AAPL", 1
        )
    assert transport.calls[0][0] == "https://s.test/daily"


def test_sina_symbol_helper() -> None:
    """符号映射纯函数：下划线 → 点号、去空格转大写。"""
    assert sn.sina_symbol("BRK_A") == "BRK.A"
    assert sn.sina_symbol(" brk_b ") == "BRK.B"
    assert sn.sina_symbol("aapl") == "AAPL"
    assert sn.sina_symbol("   ") == ""
