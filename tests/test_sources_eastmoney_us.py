"""卡 8-4：`services/sources/eastmoney_us.py` —— 东财美股排名/日线（离线替身，不发真实请求）。"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import eastmoney_us as em

AS_OF = date(2026, 12, 18)
ROW_VOLUME = 10.0
NVDA_CAP = 80.0
TINY_CAP = 0.5
RANK_PARAMS: dict[str, str] = {
    "pn": "1",
    "pz": "100",
    "po": "1",
    "np": "1",
    "fltt": "2",
    "invt": "2",
    "fid": "f20",
    "fs": "m:105,m:106,m:107",
    "fields": "f12,f13,f14,f20",
}
KLINE_FIXED_PARAMS: dict[str, str] = {
    "fields1": "f1,f2,f3,f4,f5,f6",
    "fields2": "f51,f52,f53,f54,f55,f56,f57",
    "klt": "101",
    "fqt": "1",
    "end": "20500101",
    "lmt": "5000",
}


class _Transport:
    """按 URL 分发：排名按 pn 取页（可 auto 每页 100 行）；kline 固定一份；前 N 次抛错。"""

    def __init__(
        self,
        *,
        pages: Mapping[int, Mapping[str, Any]] | None = None,
        klines: Mapping[str, Any] | None = None,
        fail_calls: int = 0,
        auto_pages: bool = False,
    ) -> None:
        self._pages: dict[int, Mapping[str, Any]] = (
            {1: _rank_page([_rank("AAPL", 105, "苹果", 100.0)])}
            if pages is None
            else dict(pages)
        )
        self._klines: Mapping[str, Any] = (
            {"data": {"klines": []}} if klines is None else klines
        )
        self._fail_calls = fail_calls
        self.rank_url = em.DEFAULT_RANK_URL
        self.kline_url = em.DEFAULT_KLINE_URL
        self._auto_pages = auto_pages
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
            raise DataSourceError("fake: 东财断连")
        if url == self.rank_url:
            page = int(params["pn"])
            if self._auto_pages:
                return _rank_page(
                    [
                        _rank(
                            f"S{page:02d}{index:02d}",
                            106,
                            "X",
                            float(10_000 - page * 100 - index),
                        )
                        for index in range(100)
                    ]
                )
            payload = self._pages.get(page)
            return payload if payload is not None else _rank_page([])
        if url == self.kline_url:
            return self._klines
        raise DataSourceError(f"unexpected url: {url}")


def _rank(symbol: str, market: int, name: str, cap: float) -> dict[str, Any]:
    return {"f12": symbol, "f13": market, "f14": name, "f20": cap}


def _rank_page(diff: list[Any]) -> dict[str, Any]:
    return {"data": {"total": len(diff), "diff": diff}}


def _row(day: str, price: float) -> str:
    """造一根行情的东财日线字符串（列序 日期,开盘,收盘,最高,最低,成交量,成交额）。"""
    return (
        f"{day},{price:.3f},{price + 0.1:.3f},{price + 0.4:.3f},"
        f"{price - 0.4:.3f},{ROW_VOLUME},0.0"
    )


def test_rank_request_contract_is_exact() -> None:
    """排名请求的参数与请求头逐字钉死（防字段名/值漂移）。"""
    transport = _Transport()

    em.EastmoneyUsClient(transport).fetch_rankings(1)

    url, params, headers = transport.calls[0]
    assert url == "https://push2.eastmoney.com/api/qt/clist/get"
    assert params == RANK_PARAMS
    assert headers == em.HEADERS
    assert headers["Referer"] == "https://quote.eastmoney.com/"


def test_rank_pages_merge_sorted_by_market_cap_desc() -> None:
    """分页合并：第 1 页 2 行 + 第 2 页 1 行，结果按 f20 降序。"""
    transport = _Transport(
        pages={
            1: _rank_page(
                [_rank("AAPL", 105, "苹果", 100.0), _rank("MSFT", 105, "微软", 300.0)]
            ),
            2: _rank_page([_rank("JPM", 106, "摩根大通", 200.0)]),
        }
    )

    rows = em.EastmoneyUsClient(transport).fetch_rankings(3)

    assert [(row.symbol, row.market, row.name, row.market_cap_usd) for row in rows] == [
        ("MSFT", 105, "微软", 300.0),
        ("JPM", 106, "摩根大通", 200.0),
        ("AAPL", 105, "苹果", 100.0),
    ]
    rank_calls = [call for call in transport.calls if call[0] == em.DEFAULT_RANK_URL]
    assert [call[1]["pn"] for call in rank_calls] == ["1", "2"]


def test_rank_skips_bad_rows_and_truncates_top() -> None:
    """坏行跳过（非对象/空代码/坏市场/bool/非正或布尔市值/缺字段）；代码与名称 strip+upper；top 截断。"""
    page = _rank_page(
        [
            "oops",
            {"f12": "", "f13": 105, "f14": "空代码", "f20": 1.0},
            {"f12": "   ", "f13": 105, "f14": "空白代码", "f20": 1.0},
            {"f13": 105, "f14": "缺代码", "f20": 1.0},
            {"f12": "BAD1", "f13": 999, "f14": "坏市场", "f20": 999.0},
            {"f12": "BAD2", "f13": True, "f14": "布尔市场", "f20": 999.0},
            {"f12": "BAD3", "f13": 105.0, "f14": "浮点市场", "f20": 999.0},
            {"f12": "BAD4", "f13": "105", "f14": "字符串市场", "f20": 999.0},
            {"f12": "BAD5", "f13": 105, "f14": "零市值", "f20": 0.0},
            {"f12": "BAD6", "f13": 105, "f14": "负市值", "f20": -1.0},
            {"f12": "BAD7", "f13": 105, "f14": "布尔市值", "f20": True},
            {"f12": "BAD8", "f13": 105, "f14": "缺失市值"},
            {"f12": "  aapl  ", "f13": 105, "f14": "", "f20": 50.0},
            {"f12": "NOF14", "f13": 105, "f20": 5.0},
            {"f12": "TINY", "f13": 105, "f14": "小市值", "f20": TINY_CAP},
            {"f12": "NVDA", "f13": 105, "f14": "  英伟达  ", "f20": NVDA_CAP},
        ]
    )
    transport = _Transport(pages={1: page})
    client = em.EastmoneyUsClient(transport)

    top1 = client.fetch_rankings(1)

    assert [row.symbol for row in top1] == ["NVDA"]
    assert top1[0].name == "英伟达"
    assert top1[0].market_cap_usd == NVDA_CAP
    top5 = client.fetch_rankings(5)
    assert [row.symbol for row in top5] == ["NVDA", "AAPL", "NOF14", "TINY"]
    assert top5[1].name == "AAPL"  # 名称为空时退化成代码
    assert top5[1].market == em.MARKET_NASDAQ
    assert top5[2].name == "NOF14"  # 缺 f14 字段时也退化成代码
    assert (
        top5[3].market_cap_usd == TINY_CAP
    )  # 0 < cap ≤ 1 的小市值仍保留（阈值是 cap ≤ 0）


def test_rank_stops_after_reaching_top() -> None:
    """收集数已够 top 就不再翻页（多一页都不打）。"""
    transport = _Transport(
        pages={
            1: _rank_page(
                [
                    _rank("AAPL", 105, "苹果", 300.0),
                    _rank("MSFT", 105, "微软", 200.0),
                    _rank("JPM", 106, "摩根大通", 100.0),
                ]
            )
        }
    )

    rows = em.EastmoneyUsClient(transport).fetch_rankings(2)

    assert [row.symbol for row in rows] == ["AAPL", "MSFT"]
    assert len(transport.calls) == 1


def test_rank_stops_on_empty_page() -> None:
    """某页无可用行 → 立即停止翻页（不空转到 MAX_PAGES）。"""
    transport = _Transport(
        pages={
            1: _rank_page([_rank("AAPL", 105, "苹果", 300.0)]),
            2: _rank_page([]),
        }
    )

    rows = em.EastmoneyUsClient(transport).fetch_rankings(5)

    assert [row.symbol for row in rows] == ["AAPL"]
    assert [call[1]["pn"] for call in transport.calls] == ["1", "2"]


def test_rank_respects_max_pages() -> None:
    """页数封顶 MAX_PAGES（每页 100 行 → 最多拿 20 页 = 2000 行，不会死循环）。"""
    transport = _Transport(auto_pages=True)

    rows = em.EastmoneyUsClient(transport).fetch_rankings(2001)

    assert len(rows) == em.MAX_PAGES * em.PAGE_SIZE
    assert len(transport.calls) == em.MAX_PAGES
    assert [call[1]["pn"] for call in transport.calls][-1] == str(em.MAX_PAGES)
    assert rows[0].symbol == "S0100"
    assert rows[-1].symbol == "S2099"


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ({}, "rank.data 必须是 JSON 对象"),
        ({"data": None}, "rank.data 必须是 JSON 对象"),
        ({"data": {"diff": "not-a-list"}}, "rank.data.diff 必须是数组"),
        ({"data": {"diff": []}}, "rank 为空：没有可用市值行"),
    ],
)
def test_rank_rejects_bad_payloads(payload: dict[str, Any], match: str) -> None:
    """坏 payload / 空榜必须报错（不能静默扫 0 个）。"""
    client = em.EastmoneyUsClient(_Transport(pages={1: payload}))

    with pytest.raises(DataSourceError, match=match):
        client.fetch_rankings(1)


def test_rank_requires_positive_top() -> None:
    """top<1 拒绝（不请求网络；field/detail 逐字钉死）。"""
    transport = _Transport()

    with pytest.raises(SnapshotValidationError) as excinfo:
        em.EastmoneyUsClient(transport).fetch_rankings(0)
    assert excinfo.value.field == "eastmoney_us.top"
    assert excinfo.value.detail == "top 必须 ≥ 1"
    assert transport.calls == []


def test_custom_endpoints_are_used() -> None:
    """注入的 `rank_url`/`kline_url` 必须真的被请求（防参数接错/丢失）。"""
    transport = _Transport()
    transport.rank_url = "https://r.test/rank"
    transport.kline_url = "https://k.test/kline"
    client = em.EastmoneyUsClient(
        transport, rank_url="https://r.test/rank", kline_url="https://k.test/kline"
    )

    client.fetch_rankings(1)
    client.fetch_daily_bars("AAPL", 105, 1, as_of=AS_OF)

    assert [call[0] for call in transport.calls] == [
        "https://r.test/rank",
        "https://k.test/kline",
    ]


def test_kline_column_order_and_timestamp() -> None:
    """东财列序 `日期,开盘,收盘,最高,最低,成交量`（与 Binance 不同）必须钉死。"""
    transport = _Transport(
        klines={
            "data": {
                "klines": [
                    " 2026-12-17 ,326.050,328.730,329.900,324.960,62619839,20556528384.000",
                    "2026-12-18,1.0,2.0,3.0,0.5,10.0",
                ]
            }
        }
    )

    rows = em.EastmoneyUsClient(transport).fetch_daily_bars("AAPL", 105, 5, as_of=AS_OF)

    assert rows[0] == em.UsDailyRow(
        date="2026-12-17",
        open=326.05,
        high=329.90,
        low=324.96,
        close=328.73,
        volume=62619839.0,
    )
    assert rows[0].timestamp == "2026-12-17T00:00:00+00:00"
    assert rows[1].volume == ROW_VOLUME  # 6 列（无成交额）也合法


def test_kline_request_contract_and_beg_math() -> None:
    """`secid=<market>.<symbol>` + 固定参数逐字钉死；`beg` = ceil(251*1.7)+30 = 457 天（钉 ceil）。"""
    transport = _Transport(klines={"data": {"klines": []}})

    em.EastmoneyUsClient(transport).fetch_daily_bars("BRK_B", 106, 251, as_of=AS_OF)

    url, params, headers = transport.calls[0]
    expected_beg = (AS_OF - timedelta(days=457)).strftime("%Y%m%d")
    assert url == "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    assert params == {
        **KLINE_FIXED_PARAMS,
        "secid": "106.BRK_B",
        "beg": expected_beg,
    }
    assert headers == em.HEADERS


def test_kline_returns_last_count_rows() -> None:
    """只返回最后 ``count`` 根（按返回顺序，升序）。"""
    klines = [_row(f"2026-12-{day:02d}", 1.0 + day) for day in (10, 11, 12, 13, 14)]
    transport = _Transport(klines={"data": {"klines": klines}})

    rows = em.EastmoneyUsClient(transport).fetch_daily_bars("AAPL", 105, 3, as_of=AS_OF)

    assert [row.date for row in rows] == ["2026-12-12", "2026-12-13", "2026-12-14"]


@pytest.mark.parametrize(
    ("klines", "match"),
    [
        ([123], r"klines\[0\] 必须是字符串"),
        (["2026-12-17,1.0,2.0"], r"列数 < 6"),
        (["2026-12-17,oops,2.0,3.0,0.5,10.0"], r"\.open 不是数字"),
        (["2026-12-17,1.0,oops,3.0,0.5,10.0"], r"\.close 不是数字"),
        (["2026-12-17,1.0,2.0,oops,0.5,10.0"], r"\.high 不是数字"),
        (["2026-12-17,1.0,2.0,3.0,oops,10.0"], r"\.low 不是数字"),
        (["2026-12-17,1.0,2.0,3.0,0.5,oops"], r"\.volume 不是数字"),
        ([",1.0,2.0,3.0,0.5,10.0"], "日期为空"),
        (["   ,1.0,2.0,3.0,0.5,10.0"], "日期为空"),
    ],
)
def test_kline_bad_rows_raise(klines: list[Any], match: str) -> None:
    """非字符串 / 列数不足 / 各字段非数字 / 空日期 → DataSourceError（带字段路径）。"""
    transport = _Transport(klines={"data": {"klines": klines}})

    with pytest.raises(DataSourceError, match=match):
        em.EastmoneyUsClient(transport).fetch_daily_bars("AAPL", 105, 1, as_of=AS_OF)


@pytest.mark.parametrize(
    ("payload", "match"),
    [
        ({"data": None}, "kline.data 必须是 JSON 对象"),
        ({}, "kline.data 必须是 JSON 对象"),
        ({"data": {"klines": "not-a-list"}}, "kline.data.klines 必须是数组"),
    ],
)
def test_kline_rejects_bad_payloads(payload: dict[str, Any], match: str) -> None:
    """kline 坏 payload（含未知代码 data=null）→ DataSourceError。"""
    transport = _Transport(klines=payload)

    with pytest.raises(DataSourceError, match=match):
        em.EastmoneyUsClient(transport).fetch_daily_bars("AAPL", 105, 1, as_of=AS_OF)


@pytest.mark.parametrize(
    ("symbol", "market", "count", "field", "detail"),
    [
        ("AAPL", 105, 0, "eastmoney_us.count", "count 必须 ≥ 1"),
        (
            "AAPL",
            999,
            5,
            "eastmoney_us.market",
            f"market 必须是 {em.MARKETS} 之一：999",
        ),
    ],
)
def test_kline_invalid_arguments(
    symbol: str, market: int, count: int, field: str, detail: str
) -> None:
    """count<1 / 未知市场码 → SnapshotValidationError（field/detail 逐字钉死，不请求网络）。"""
    transport = _Transport()

    with pytest.raises(SnapshotValidationError) as excinfo:
        em.EastmoneyUsClient(transport).fetch_daily_bars(
            symbol, market, count, as_of=AS_OF
        )
    assert excinfo.value.field == field
    assert excinfo.value.detail == detail
    assert transport.calls == []


def test_client_retries_then_succeeds_with_default_attempts() -> None:
    """默认 attempts（=DEFAULT_ATTEMPTS）下：前 2 次断连、第 3 次成功。"""
    transport = _Transport(fail_calls=2)

    rows = em.EastmoneyUsClient(transport).fetch_rankings(1)

    assert [row.symbol for row in rows] == ["AAPL"]
    assert len(transport.calls) == em.DEFAULT_ATTEMPTS


def test_attempts_override_is_passed_to_base() -> None:
    """显式 `attempts=1` 必须真的传给基类（只打 1 次就放弃）。"""
    transport = _Transport(fail_calls=1)

    with pytest.raises(DataSourceError, match="fake: 东财断连"):
        em.EastmoneyUsClient(transport, attempts=1).fetch_rankings(1)
    assert len(transport.calls) == 1


def test_client_caches_rankings_within_ttl() -> None:
    """TTL 内重复调用不打网络（DataSourceBase 缓存）。"""
    transport = _Transport()
    client = em.EastmoneyUsClient(transport, cache_ttl_s=600.0)

    client.fetch_rankings(1)
    client.fetch_rankings(1)

    assert len(transport.calls) == 1


def test_default_cache_is_off() -> None:
    """默认 `cache_ttl_s=0`：两次相同调用必须各打一次网络（防默认缓存泄漏）。"""
    transport = _Transport()

    client = em.EastmoneyUsClient(transport)
    client.fetch_rankings(1)
    client.fetch_rankings(1)

    assert [call[0] for call in transport.calls] == [
        em.DEFAULT_RANK_URL,
        em.DEFAULT_RANK_URL,
    ]
