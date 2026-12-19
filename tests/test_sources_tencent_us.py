"""卡 8-4：`services/sources/tencent_us.py` —— 腾讯美股日线备选源（离线替身）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import tencent_us as tq

ROW = ["2026-12-17", "326.050", "328.730", "329.900", "324.960", "62634391.000"]
OPEN, CLOSE, HIGH, LOW, VOLUME = 326.05, 328.73, 329.90, 324.96, 62634391.0
NUM_CLOSE = 2.5
NUM_VOLUME = 10.0


class _Transport:
    """按 URL 返回给定 payload；记录调用；前 N 次抛错（测重试）。"""

    def __init__(self, payload: Mapping[str, Any], *, fail_calls: int = 0) -> None:
        self._payload = payload
        self._fail_calls = fail_calls
        self._count = 0
        self.calls: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self,
        url: str,
        *,
        params: Mapping[str, str],
        headers: Mapping[str, str],
    ) -> Mapping[str, Any]:
        self._count += 1
        self.calls.append((url, dict(params), dict(headers)))
        if self._count <= self._fail_calls:
            raise DataSourceError("fake: 腾讯断连")
        if url != tq.DEFAULT_BASE_URL:
            raise DataSourceError(f"unexpected url: {url}")
        return self._payload


def _payload(code: str, rows: Any, *, key: str = "day") -> dict[str, Any]:
    return {"data": {code: {key: rows}}}


def test_daily_column_order_is_pinned() -> None:
    """腾讯列序 `日期,开盘,收盘,最高,最低,成交量`（6 列、无成交额）必须钉死。"""
    transport = _Transport(_payload("usAAPL.OQ", [ROW]))

    rows = tq.TencentUsClient(transport).fetch_daily_bars("AAPL", 105, 5)

    assert rows[0].date == "2026-12-17"
    assert rows[0].open == OPEN
    assert rows[0].close == CLOSE
    assert rows[0].high == HIGH
    assert rows[0].low == LOW
    assert rows[0].volume == VOLUME
    assert rows[0].timestamp == "2026-12-17T00:00:00+00:00"


def test_request_contract_and_suffix_mapping() -> None:
    """参数 `us<SYMBOL>.<SUFFIX>,day,,,<count>,qfq`：NASDAQ→OQ、NYSE→N；头带 Referer。"""
    transport = _Transport(_payload("usAAPL.OQ", [ROW]))
    tq.TencentUsClient(transport).fetch_daily_bars("AAPL", 105, 250)

    url, params, headers = transport.calls[0]
    assert url == "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get"
    assert params == {"param": "usAAPL.OQ,day,,,250,qfq"}
    assert headers["Referer"] == "https://gu.qq.com/"

    nyse = _Transport(_payload("usJPM.N", [ROW]))
    tq.TencentUsClient(nyse).fetch_daily_bars("JPM", 106, 3)
    assert nyse.calls[0][1] == {"param": "usJPM.N,day,,,3,qfq"}


def test_qfqday_is_preferred_over_day() -> None:
    """有 `qfqday` 用它；`qfqday` 为 null 才退回 `day`。"""
    qfq_row = ["2026-12-16", "1.0", "2.0", "3.0", "0.5", "10.0"]
    payload = {"data": {"usAAPL.OQ": {"qfqday": [qfq_row], "day": [ROW]}}}

    rows = tq.TencentUsClient(_Transport(payload)).fetch_daily_bars("AAPL", 105, 1)

    assert rows[0].date == "2026-12-16"

    null_qfq = {"data": {"usAAPL.OQ": {"qfqday": None, "day": [ROW]}}}
    fallback = tq.TencentUsClient(_Transport(null_qfq)).fetch_daily_bars("AAPL", 105, 1)
    assert fallback[0].date == "2026-12-17"


def test_returns_last_count_rows_and_strips_date() -> None:
    """只返回最后 ``count`` 根；日期两侧空格会被 strip。"""
    rows_in = [
        [" 2026-12-15 ", "1.0", "2.0", "3.0", "0.5", "10.0"],
        ["2026-12-16", "1.0", "2.0", "3.0", "0.5", "10.0"],
        ["2026-12-17", "1.0", "2.0", "3.0", "0.5", "10.0"],
    ]
    rows = tq.TencentUsClient(
        _Transport(_payload("usAAPL.OQ", rows_in))
    ).fetch_daily_bars("AAPL", 105, 2)

    assert [row.date for row in rows] == ["2026-12-16", "2026-12-17"]


def test_empty_day_list_returns_empty() -> None:
    """节点存在但 `day` 为空数组 → 返回空（由扫描脚本按「日线不足」记 ERROR）。"""
    rows = tq.TencentUsClient(_Transport(_payload("usAAPL.OQ", []))).fetch_daily_bars(
        "AAPL", 105, 5
    )

    assert rows == ()


def test_amex_market_is_rejected_without_request() -> None:
    """AMEX(107) 后缀未实测确认 ⇒ 直接拒绝（不请求网络、不猜；field/detail 逐字钉死）。"""
    transport = _Transport(_payload("usMLPR.A", [ROW]))

    with pytest.raises(SnapshotValidationError) as excinfo:
        tq.TencentUsClient(transport).fetch_daily_bars("MLPR", 107, 5)
    assert excinfo.value.field == "tencent_us.market"
    assert excinfo.value.detail == "腾讯源不支持该市场码：107"
    assert transport.calls == []


def test_count_must_be_positive() -> None:
    """count<1 拒绝（不请求网络；field/detail 逐字钉死）。"""
    transport = _Transport(_payload("usAAPL.OQ", [ROW]))

    with pytest.raises(SnapshotValidationError) as excinfo:
        tq.TencentUsClient(transport).fetch_daily_bars("AAPL", 105, 0)
    assert excinfo.value.field == "tencent_us.count"
    assert excinfo.value.detail == "count 必须 ≥ 1"
    assert transport.calls == []


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ({}, "tencent_us.data 必须是 JSON 对象"),
        ({"data": None}, "tencent_us.data 必须是 JSON 对象"),
        ({"data": {"usAAPL.OQ": "oops"}}, "必须是 JSON 对象"),
        (_payload("usAAPL.OQ", "oops"), "day 必须是数组"),
        ({"data": {"usAAPL.OQ": {"day": None}}}, "day 必须是数组"),
    ],
)
def test_bad_payloads_raise(payload: dict[str, Any], match: str) -> None:
    """坏 payload / 缺节点 / 缺 day 数组 → DataSourceError（消息含路径）。"""
    with pytest.raises(DataSourceError, match=match):
        tq.TencentUsClient(_Transport(payload)).fetch_daily_bars("AAPL", 105, 1)


@pytest.mark.parametrize(
    ("row", "match"),
    [
        ("not-a-list", r"tencent_us\.day\[0\] 必须是数组"),
        (["2026-12-17", "1.0", "2.0"], r"列数 < 6"),
        (["", "1.0", "2.0", "3.0", "0.5", "10.0"], "日期为空"),
        ([123, "1.0", "2.0", "3.0", "0.5", "10.0"], "日期为空"),
        (["2026-12-17", "oops", "2.0", "3.0", "0.5", "10.0"], r"open 不是数字"),
        (["2026-12-17", "1.0", "oops", "3.0", "0.5", "10.0"], r"close 不是数字"),
        (["2026-12-17", "1.0", "2.0", "oops", "0.5", "10.0"], r"high 不是数字"),
        (["2026-12-17", "1.0", "2.0", "3.0", "oops", "10.0"], r"low 不是数字"),
        (["2026-12-17", "1.0", "2.0", "3.0", "0.5", "oops"], r"volume 不是数字"),
        (["2026-12-17", "1.0", "2.0", "3.0", "0.5", True], r"volume 不是数字"),
    ],
)
def test_bad_rows_raise(row: Any, match: str) -> None:
    """坏行（非数组/列数不足/空日期/非数字/布尔）→ DataSourceError（带字段路径）。"""
    payload = _payload("usAAPL.OQ", [row])

    with pytest.raises(DataSourceError, match=match):
        tq.TencentUsClient(_Transport(payload)).fetch_daily_bars("AAPL", 105, 1)


def test_numeric_fields_accept_plain_numbers() -> None:
    """数值字段允许 JSON 数字（不只字符串）；布尔仍拒绝。"""
    row = ["2026-12-17", 1, NUM_CLOSE, 3.0, 0.5, NUM_VOLUME]
    payload = _payload("usAAPL.OQ", [row])

    rows = tq.TencentUsClient(_Transport(payload)).fetch_daily_bars("AAPL", 105, 1)

    assert rows[0].open == 1.0
    assert rows[0].close == NUM_CLOSE
    assert rows[0].volume == NUM_VOLUME


def test_client_retries_then_succeeds() -> None:
    """前 2 次断连、第 3 次成功（DataSourceBase 重试）。"""
    transport = _Transport(_payload("usAAPL.OQ", [ROW]), fail_calls=2)

    rows = tq.TencentUsClient(transport, attempts=tq.DEFAULT_ATTEMPTS).fetch_daily_bars(
        "AAPL", 105, 1
    )

    assert [row.date for row in rows] == ["2026-12-17"]
    assert len(transport.calls) == tq.DEFAULT_ATTEMPTS


def test_client_caches_within_ttl() -> None:
    """TTL 内重复调用不打网络（DataSourceBase 缓存）。"""
    transport = _Transport(_payload("usAAPL.OQ", [ROW]))
    client = tq.TencentUsClient(transport, cache_ttl_s=600.0)

    client.fetch_daily_bars("AAPL", 105, 1)
    client.fetch_daily_bars("AAPL", 105, 1)

    assert len(transport.calls) == 1


def test_default_cache_is_off() -> None:
    """默认 `cache_ttl_s=0`：两次相同调用必须各打一次网络。"""
    transport = _Transport(_payload("usAAPL.OQ", [ROW]))

    client = tq.TencentUsClient(transport)
    client.fetch_daily_bars("AAPL", 105, 1)
    client.fetch_daily_bars("AAPL", 105, 1)

    assert [call[0] for call in transport.calls] == [
        tq.DEFAULT_BASE_URL,
        tq.DEFAULT_BASE_URL,
    ]


def test_attempts_override_is_passed_to_base() -> None:
    """显式 `attempts=1` 必须真的传给基类（只打 1 次就放弃）。"""
    transport = _Transport(_payload("usAAPL.OQ", [ROW]), fail_calls=1)

    with pytest.raises(DataSourceError, match="fake: 腾讯断连"):
        tq.TencentUsClient(transport, attempts=1).fetch_daily_bars("AAPL", 105, 1)
    assert len(transport.calls) == 1
