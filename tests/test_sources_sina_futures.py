"""卡 9-13：`services/sources/sina_futures.py` —— 新浪国内商品期货日线（离线替身）。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import sina_futures as sf

ROW: dict[str, Any] = {
    "d": "2026-12-17",
    "o": "3538.000",
    "h": "3556.000",
    "l": "3484.000",
    "c": "3544.000",
    "v": "1578526",
    "p": "2186809",
    "s": "0.000",
}
OPEN, HIGH, LOW, CLOSE, VOLUME, OPEN_INTEREST = (
    3538.0,
    3556.0,
    3484.0,
    3544.0,
    1578526.0,
    2186809.0,
)
NUM_CLOSE = 2.5
NUM_VOLUME = 10.0
JSONP_PREFIX = "/*<script>location.href='//sina.com';</script>*/\nvar _RB0=("
CALLS_TWICE = 2


def _jsonp(rows: list[dict[str, Any]]) -> str:
    """按新浪真实形状把对象数组包成 JSONP 文本。"""
    return f"{JSONP_PREFIX}{json.dumps(rows)});"


class _Transport:
    """文本端口替身：返回固定 JSONP 文本；记录调用；前 N 次抛错（测重试）。"""

    def __init__(self, text: str, *, fail_calls: int = 0) -> None:
        self._text = text
        self._fail_calls = fail_calls
        self._count = 0
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_text(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> str:
        self._count += 1
        self.calls.append((url, dict(params), dict(headers)))
        if self._count <= self._fail_calls:
            raise DataSourceError("fake: 新浪断连")
        return self._text


def test_row_mapping_and_open_interest() -> None:
    """`d/o/h/l/c/v/p` 落到 ``FuturesDailyRow``（`s` 结算价忽略）。"""
    rows = sf.parse_daily_kline(_jsonp([ROW]))

    assert rows[0] == sf.FuturesDailyRow(
        date="2026-12-17",
        open=OPEN,
        high=HIGH,
        low=LOW,
        close=CLOSE,
        volume=VOLUME,
        open_interest=OPEN_INTEREST,
    )


def test_missing_open_interest_stays_none() -> None:
    """`p` 缺失 → ``open_interest=None``（不许填 0 冒充“无持仓”）。"""
    row = {key: value for key, value in ROW.items() if key != "p"}

    rows = sf.parse_daily_kline(_jsonp([row]))

    assert rows[0].open_interest is None


def test_request_contract() -> None:
    """URL 逐字钉死（代码在路径里）、参数 `symbol=RB0`、头带 Referer。"""
    transport = _Transport(_jsonp([ROW]))

    sf.SinaFuturesClient(transport).fetch_daily_bars("RB", 250)

    url, params, headers = transport.calls[0]
    assert url == (
        "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/"
        "var%20_RB0=/InnerFuturesNewService.getDailyKLine"
    )
    assert params == {"symbol": "RB0"}
    assert headers == sf.HEADERS
    assert headers["Referer"] == "https://finance.sina.com.cn/"


def test_symbol_mapping_appends_zero() -> None:
    """品种代码 → 连续合约：去空白转大写补 `0`（`M` → `M0`、` rb ` → `RB0`）。"""
    assert sf.sina_futures_symbol("RB") == "RB0"
    assert sf.sina_futures_symbol(" m ") == "M0"
    assert sf.sina_futures_symbol("") == "0"

    transport = _Transport(_jsonp([ROW]))
    sf.SinaFuturesClient(transport).fetch_daily_bars("rb", 1)

    assert transport.calls[0][1] == {"symbol": "RB0"}


def test_returns_last_count_rows_and_strips_date() -> None:
    """新浪给全历史（升序）⇒ 只返回末 ``count`` 根；日期两侧空格被 strip。"""
    rows_in = [
        {**ROW, "d": " 2026-12-15 "},
        {**ROW, "d": "2026-12-16"},
        {**ROW, "d": "2026-12-17"},
    ]

    rows = sf.SinaFuturesClient(_Transport(_jsonp(rows_in))).fetch_daily_bars("RB", 2)

    assert [row.date for row in rows] == ["2026-12-16", "2026-12-17"]


def test_empty_list_returns_empty() -> None:
    """顶层空数组 → 返回空元组（由适配器按“日线不足”降级，不在这里报错）。"""
    rows = sf.SinaFuturesClient(_Transport(_jsonp([]))).fetch_daily_bars("M", 5)

    assert rows == ()


def test_numeric_fields_accept_plain_numbers() -> None:
    """数值字段允许 JSON 数字（不只字符串）；布尔拒绝。"""
    row = {"d": "2026-12-17", "o": 1, "h": 3.0, "l": 0.5, "c": 2.5, "v": 10.0}

    rows = sf.parse_daily_kline(_jsonp([row]))

    assert rows[0].open == 1.0
    assert rows[0].close == NUM_CLOSE
    assert rows[0].volume == NUM_VOLUME


@pytest.mark.parametrize(
    ("text", "match"),
    [
        ("", r"sina_futures\.kline 不是 JSONP 响应"),
        ('[{"d": "2026-12-17"}]', r"sina_futures\.kline 不是 JSONP 响应"),
        ('var _RB0=([{"d": 1}]', r"sina_futures\.kline JSONP 响应缺少右括号"),
        ("var _RB0=([{])", r"sina_futures\.kline JSON 解析失败"),
        ('var _RB0=({"d": 1})', r"sina_futures\.kline 顶层不是数组"),
        ("var _RB0=(null)", r"sina_futures\.kline 顶层不是数组"),
    ],
    ids=["empty", "not-jsonp", "no-closer", "bad-json", "object", "null"],
)
def test_bad_wrapping_raises(text: str, match: str) -> None:
    """JSONP 外壳/JSON/顶层类型出错 → DataSourceError（文案逐字）。"""
    with pytest.raises(DataSourceError, match=match):
        sf.parse_daily_kline(text)


@pytest.mark.parametrize(
    ("row", "match"),
    [
        ("oops", r"sina_futures\.rows\[0\] 必须是 JSON 对象"),
        ([1, 2, 3], r"sina_futures\.rows\[0\] 必须是 JSON 对象"),
        ({"o": "1"}, "日期为空"),
        ({**ROW, "d": ""}, "日期为空"),
        ({**ROW, "d": "   "}, "日期为空"),
        ({**ROW, "d": 20261217}, "日期为空"),
        ({**ROW, "o": "oops"}, r"sina_futures\.rows\[0\]\.open 不是数字：'oops'"),
        ({**ROW, "h": "oops"}, r"sina_futures\.rows\[0\]\.high 不是数字"),
        ({**ROW, "l": "oops"}, r"sina_futures\.rows\[0\]\.low 不是数字"),
        ({**ROW, "c": "oops"}, r"sina_futures\.rows\[0\]\.close 不是数字"),
        ({**ROW, "v": "oops"}, r"sina_futures\.rows\[0\]\.volume 不是数字"),
        ({**ROW, "p": "oops"}, r"sina_futures\.rows\[0\]\.open_interest 不是数字"),
        ({**ROW, "v": True}, r"sina_futures\.rows\[0\]\.volume 不是数字：True"),
        ({**ROW, "o": None}, r"sina_futures\.rows\[0\]\.open 不是数字：None"),
    ],
)
def test_bad_rows_raise(row: Any, match: str) -> None:
    """坏行（非对象/空日期/非数字/布尔）→ DataSourceError（带字段路径）。"""
    with pytest.raises(DataSourceError, match=match):
        sf.parse_daily_kline(_jsonp([row]))


def test_rows_must_be_array() -> None:
    """内部 ``{"rows": …}`` 包装被破坏时也要报错（不能静默返回空）。"""
    with pytest.raises(DataSourceError, match=r"sina_futures\.rows 必须是数组"):
        sf._rows({"rows": "oops"})


def test_payload_markers_inside_json_strings_are_ignored() -> None:
    """JSON 字符串里出现 ``=(`` 与 ``)`` 时，必须按**最外层**包装剥壳（find 左 / rfind 右）。"""
    row = {**ROW, "note": "a=(b)"}
    text = f"{JSONP_PREFIX}{json.dumps([row])});"

    rows = sf.parse_daily_kline(text)

    assert rows[0].date == "2026-12-17"


def test_text_starting_with_opener_is_accepted() -> None:
    """文本**从** ``=(`` 开头（下标 0）也是合法 JSONP（``< 0`` 写成 ``<= 0`` 会误报）。"""
    rows = sf.parse_daily_kline(f"=({json.dumps([ROW])})")

    assert rows[0].close == CLOSE


def test_empty_payload_reports_json_failure() -> None:
    """``=()``：右括号在下标 0，剥壳后是空串 → 必须报「JSON 解析失败」（不是「缺少右括号」）。"""
    with pytest.raises(DataSourceError, match=r"sina_futures\.kline JSON 解析失败"):
        sf.parse_daily_kline("=()")


def test_count_must_be_positive() -> None:
    """count<1 拒绝（不请求网络；field/detail 逐字钉死）。"""
    transport = _Transport(_jsonp([ROW]))

    with pytest.raises(SnapshotValidationError) as excinfo:
        sf.SinaFuturesClient(transport).fetch_daily_bars("RB", 0)
    assert excinfo.value.field == "sina_futures.count"
    assert excinfo.value.detail == "count 必须 ≥ 1"
    assert transport.calls == []


@pytest.mark.parametrize("symbol", ["", "   "])
def test_blank_symbol_is_rejected(symbol: str) -> None:
    """空白 symbol 拒绝（不请求网络；field/detail 逐字钉死）。"""
    transport = _Transport(_jsonp([ROW]))

    with pytest.raises(SnapshotValidationError) as excinfo:
        sf.SinaFuturesClient(transport).fetch_daily_bars(symbol, 1)
    assert excinfo.value.field == "sina_futures.symbol"
    assert excinfo.value.detail == "symbol 不能为空"
    assert transport.calls == []


def test_client_retries_then_succeeds() -> None:
    """前 2 次断连、第 3 次成功（DataSourceBase 重试包住 JSONP 剥壳）。"""
    transport = _Transport(_jsonp([ROW]), fail_calls=2)

    rows = sf.SinaFuturesClient(
        transport, attempts=sf.DEFAULT_ATTEMPTS
    ).fetch_daily_bars("RB", 1)

    assert [row.date for row in rows] == ["2026-12-17"]
    assert len(transport.calls) == sf.DEFAULT_ATTEMPTS


def test_client_caches_within_ttl() -> None:
    """TTL 内重复调用不打网络（全历史响应 ~1MB，缓存很重要）。"""
    transport = _Transport(_jsonp([ROW]))
    client = sf.SinaFuturesClient(transport, cache_ttl_s=86400.0)

    client.fetch_daily_bars("RB", 1)
    client.fetch_daily_bars("RB", 1)

    assert len(transport.calls) == 1


def test_default_cache_is_off() -> None:
    """默认 `cache_ttl_s=0`：两次相同调用必须各打一次网络。"""
    transport = _Transport(_jsonp([ROW]))

    client = sf.SinaFuturesClient(transport)
    client.fetch_daily_bars("RB", 1)
    client.fetch_daily_bars("RB", 1)

    assert len(transport.calls) == CALLS_TWICE


def test_attempts_override_is_passed_to_base() -> None:
    """显式 `attempts=1` 必须真的传给基类（只打 1 次就放弃）。"""
    transport = _Transport(_jsonp([ROW]), fail_calls=1)

    with pytest.raises(DataSourceError, match="fake: 新浪断连"):
        sf.SinaFuturesClient(transport, attempts=1).fetch_daily_bars("RB", 1)
    assert len(transport.calls) == 1


def test_custom_base_url_is_used() -> None:
    """注入的 `base_url` 必须真的被请求（路径模板拼在它后面）。"""
    transport = _Transport(_jsonp([ROW]))

    sf.SinaFuturesClient(transport, base_url="https://s.test/api").fetch_daily_bars(
        "RB", 1
    )

    assert transport.calls[0][0].startswith("https://s.test/api/futures/api/jsonp.php/")
    assert transport.calls[0][0].endswith(
        "var%20_RB0=/InnerFuturesNewService.getDailyKLine"
    )
