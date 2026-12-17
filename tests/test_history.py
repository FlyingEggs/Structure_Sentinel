"""历史 K 线分页抓取与 CSV 落盘（卡 7-5）：离线、传输注入。"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from scripts import fetch_history
from structure_sentinel.backtest.loader import load_bars
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import history
from structure_sentinel.services.sources import DataSourceError

HOUR_MS = 3_600_000
END_MS = 100 * HOUR_MS
BASE_MS = 1_700_000_000_000
PAGE_LIMIT = 2
ONE_ROW = 1
TWO_ROWS = 2
THREE_ROWS = 3
ONE_CALL = 1
TWO_CALLS = 2
PRICE = 100.0
VOLUME = 12.5


def _kline(ms: int, price: float = PRICE) -> list[Any]:
    """一根 Binance 风格 klines 行（官方列序：openTime, open, high, low, close, volume）。"""
    return [
        ms,
        str(price),
        str(price + 1.0),
        str(price - 1.0),
        str(price + 0.5),
        str(VOLUME),
    ]


class _FakeKlines:
    """按页返回 klines 数组；记录每次请求参数（离线替身）。"""

    def __init__(self, pages: list[Any]) -> None:
        self._pages = pages
        self.calls: list[dict[str, str]] = []

    def get_raw(self, url: str, *, params: Any, headers: Any) -> Any:
        self.calls.append({"url": url, **dict(params)})
        if not self._pages:
            raise DataSourceError("fake: 没有更多页")
        return self._pages.pop(0)


def _request(**overrides: Any) -> history.FetchRequest:
    base: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "interval": "1h",
        "start_ms": HOUR_MS,
        "end_ms": END_MS,
        "limit": PAGE_LIMIT,
    }
    base.update(overrides)
    return history.FetchRequest(**base)


def test_parse_klines_maps_columns_and_timestamp() -> None:
    """列序与时间戳口径必须精确（index 0 是 openTime，不是 closeTime）。"""
    rows = history.parse_klines([_kline(HOUR_MS)])

    row = rows[0]
    assert row.open_time_ms == HOUR_MS
    assert row.open == pytest.approx(PRICE)
    assert row.high == pytest.approx(PRICE + 1.0)
    assert row.low == pytest.approx(PRICE - 1.0)
    assert row.close == pytest.approx(PRICE + 0.5)
    assert row.volume == pytest.approx(VOLUME)
    assert row.timestamp == "1970-01-01T01:00:00+00:00"


def test_parse_klines_empty_array_is_allowed() -> None:
    """空数组表示区间已到头（分页收尾信号），不是错误。"""
    assert history.parse_klines([]) == ()


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"not": "array"}, "history.klines 必须是数组"),
        ("abcdef", "history.klines 必须是数组"),
        (b"abcdef", "history.klines 必须是数组"),
        (["abc"], "history.klines[0] 必须是长度 ≥6 的数组"),
        ([1, 2, 3, 4, 5], "history.klines[0] 必须是长度 ≥6 的数组"),
        # 元素是「长度 ≥6 的字符串」：必须因为**它是字符串**被拒，而不是因为长度不够
        (["abcdefgh"], "history.klines[0] 必须是长度 ≥6 的数组"),
    ],
)
def test_parse_klines_rejects_bad_shape(payload: Any, message: str) -> None:
    """非数组 / 短行必须报错（禁止静默跳过），且文案与定位精确。"""
    with pytest.raises(DataSourceError) as excinfo:
        history.parse_klines(payload)

    assert str(excinfo.value) == message


@pytest.mark.parametrize(
    ("row", "fragment", "field"),
    [
        ([True, 1, 2, 3, 4, 5], "openTime 必须是数值", "history.klines[0].openTime"),
        ([HOUR_MS, "x", 1, 2, 3, 4], "无法解析为数值", "history.klines[0].open"),
        ([0, 1, 2, 3, 4, 5], "正整数毫秒", "history.klines[0].openTime"),
        ([1.5, 1, 2, 3, 4, 5], "正整数毫秒", "history.klines[0].openTime"),
    ],
)
def test_parse_klines_rejects_bad_numbers(
    row: list[Any], fragment: str, field: str
) -> None:
    """缺数值/非法时间必须报出**完整字段路径**（禁止填 0 或截断，也禁止丢掉定位）。"""
    with pytest.raises(DataSourceError) as excinfo:
        history.parse_klines([row])

    message = str(excinfo.value)
    assert fragment in message
    assert message.startswith(f"{field} ")


@pytest.mark.parametrize(
    ("column", "field"),
    [
        (1, "history.klines[0].open"),
        (2, "history.klines[0].high"),
        (3, "history.klines[0].low"),
        (4, "history.klines[0].close"),
        (5, "history.klines[0].volume"),
    ],
)
def test_parse_klines_reports_the_failing_column(column: int, field: str) -> None:
    """每一列的非数值都要报出**自己那条路径**（不能都报成 open，也不能丢成 None）。"""
    row = _kline(HOUR_MS)
    row[column] = "oops"

    with pytest.raises(DataSourceError) as excinfo:
        history.parse_klines([row])

    assert str(excinfo.value) == f"{field} 无法解析为数值：'oops'"


def test_open_time_of_one_millisecond_is_accepted() -> None:
    """边界：1ms 是合法开盘时间（只有 ≤0 / 非整数才非法）。"""
    rows = history.parse_klines([_kline(1)])

    assert rows[0].open_time_ms == 1


def test_fetch_range_paginates_with_cursor() -> None:
    """按 startTime 递进分页；末页不足 limit 即止。"""
    transport = _FakeKlines(
        [[_kline(HOUR_MS), _kline(2 * HOUR_MS)], [_kline(3 * HOUR_MS)]]
    )

    rows = history.fetch_range(transport, _request())

    assert len(rows) == THREE_ROWS
    assert [row.open_time_ms for row in rows] == [HOUR_MS, 2 * HOUR_MS, 3 * HOUR_MS]
    assert len(transport.calls) == TWO_CALLS
    # 整个查询串都要对：键名拼错/类型写错会直接让 Binance 忽略参数（静默取错数据）
    assert transport.calls[0] == {
        "url": transport.calls[0]["url"],
        "symbol": "BTCUSDT",
        "interval": "1h",
        "startTime": str(HOUR_MS),
        "endTime": str(END_MS),
        "limit": str(PAGE_LIMIT),
    }
    assert transport.calls[0]["url"].endswith("/api/v3/klines")
    assert transport.calls[1]["startTime"] == str(2 * HOUR_MS + 1)


def test_fetch_range_stops_on_empty_page() -> None:
    """空页 = 数据到头：正常收尾并返回已抓到的部分。"""
    transport = _FakeKlines([[]])

    assert history.fetch_range(transport, _request()) == ()
    assert len(transport.calls) == ONE_CALL


def test_fetch_range_stops_when_cursor_passes_end() -> None:
    """整页但游标已越过 endTime：不再请求下一页。"""
    last_ms = END_MS - 1
    transport = _FakeKlines([[_kline(last_ms)]])

    rows = history.fetch_range(transport, _request(limit=1))

    assert len(rows) == ONE_ROW
    assert len(transport.calls) == ONE_CALL


def test_fetch_range_rejects_repeated_open_time() -> None:
    """同页内重复时间必须报错（数据问题不静默去重）。"""
    transport = _FakeKlines([[_kline(HOUR_MS), _kline(HOUR_MS)]])

    with pytest.raises(DataSourceError, match="未严格递增"):
        history.fetch_range(transport, _request())


def test_fetch_range_rejects_overlap_across_pages() -> None:
    """跨页回退（下一页第一根 ≤ 上一页最后一根）必须报错。"""
    transport = _FakeKlines([[_kline(HOUR_MS)], [_kline(HOUR_MS)]])

    with pytest.raises(DataSourceError, match="未严格递增"):
        history.fetch_range(transport, _request(limit=1))


def test_fetch_range_max_pages_guard() -> None:
    """持续整页且游标未到 endTime：触达分页上限报错（防死循环）。"""
    transport = _FakeKlines([[_kline(HOUR_MS)], [_kline(2 * HOUR_MS)]])

    with pytest.raises(SnapshotValidationError) as excinfo:
        history.fetch_range(transport, _request(limit=1, max_pages=1))

    assert str(excinfo.value) == (
        "history.pages: 超过分页上限 1 页：symbol=BTCUSDT interval=1h"
    )


def test_fetch_range_counts_pages_exactly() -> None:
    """页计数必须**逐页加一**：max_pages=2 时抓满 2 页才收手（不多不少）。"""
    transport = _FakeKlines(
        [
            [_kline(HOUR_MS)],
            [_kline(2 * HOUR_MS)],
            [_kline(3 * HOUR_MS)],
        ]
    )

    with pytest.raises(SnapshotValidationError, match="分页上限"):
        history.fetch_range(transport, _request(limit=1, max_pages=2))

    assert len(transport.calls) == TWO_CALLS


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"symbol": "  "}, "history.symbol: symbol 不能为空"),
        ({"interval": ""}, "history.interval: interval 不能为空"),
        (
            {"start_ms": END_MS, "end_ms": END_MS},
            f"history.start_ms: 起始必须早于结束：{END_MS} >= {END_MS}",
        ),
        ({"limit": 0}, "history.limit: limit 必须在 [1, 1000]：0"),
        (
            {"limit": history.MAX_LIMIT + 1},
            f"history.limit: limit 必须在 [1, 1000]：{history.MAX_LIMIT + 1}",
        ),
        ({"max_pages": 0}, "history.max_pages: max_pages 必须 ≥ 1：0"),
    ],
)
def test_fetch_range_validates_request(overrides: dict[str, Any], message: str) -> None:
    """请求参数非法时立刻报错（不要带着坏参数打网络），文案与字段都要精确。"""
    transport = _FakeKlines([[]])

    with pytest.raises(SnapshotValidationError) as excinfo:
        history.fetch_range(transport, _request(**overrides))

    assert str(excinfo.value) == message
    assert transport.calls == []


def test_fetch_range_accepts_limit_at_maximum() -> None:
    """边界：`limit == MAX_LIMIT` 合法（只有超过才是错）。"""
    transport = _FakeKlines([[]])

    assert history.fetch_range(transport, _request(limit=history.MAX_LIMIT)) == ()
    assert transport.calls[0]["limit"] == str(history.MAX_LIMIT)


def test_write_csv_roundtrips_through_loader(tmp_path: Path) -> None:
    """写出的 CSV 必须能被 ``load_bars`` 原样读回（同一套 schema）。

    路径刻意**三层嵌套**：只有中间目录缺失时 `mkdir(parents=True)` 才是必需的，
    两层路径的父目录本来就存在，测不出 `parents` 参数（变异测试踩过这个坑）。
    """
    rows = history.parse_klines(
        [_kline(BASE_MS, PRICE), _kline(BASE_MS + 86_400_000, PRICE + 5.0)]
    )
    path = tmp_path / "deep" / "nested" / "btc_1h.csv"

    summary = history.write_csv(path, rows)

    bars = load_bars(path)
    assert [bar.timestamp for bar in bars] == [row.timestamp for row in rows]
    assert bars[1].close == pytest.approx(rows[1].close)
    assert path.read_text(encoding="utf-8").splitlines()[0] == (
        "timestamp,open,high,low,close,volume"
    )
    assert summary.rows == TWO_ROWS
    assert summary.span_days == pytest.approx(1.0)
    assert summary.first == rows[0].timestamp
    assert summary.last == rows[-1].timestamp
    # 字节级一致：UTF-8 + LF，且 sha256 就是文件内容的 sha256（跨平台可复算）
    raw = path.read_bytes()
    assert raw == history.to_csv_text(rows).encode("utf-8")
    assert b"\r\n" not in raw
    assert summary.sha256 == hashlib.sha256(raw).hexdigest()


def test_write_csv_overwrites_existing_file_and_directory(tmp_path: Path) -> None:
    """同一路径写两次必须成功（目录已存在不是错误，旧内容被整份替换）。"""
    first = history.parse_klines([_kline(BASE_MS, PRICE), _kline(BASE_MS + HOUR_MS)])
    second = history.parse_klines([_kline(BASE_MS, PRICE)])
    path = tmp_path / "history" / "btc_1h.csv"
    history.write_csv(path, first)

    summary = history.write_csv(path, second)

    assert summary.rows == ONE_ROW
    assert [bar.timestamp for bar in load_bars(path)] == [second[0].timestamp]


def test_summarize_uses_last_row_not_second_row() -> None:
    """指纹的 ``last`` 必须取**最后一根**（三根以上才看得出差别）。"""
    rows = history.parse_klines(
        [
            _kline(BASE_MS),
            _kline(BASE_MS + HOUR_MS),
            _kline(BASE_MS + 2 * HOUR_MS),
        ]
    )

    summary = history.summarize(rows, history.to_csv_text(rows))

    assert summary.rows == THREE_ROWS
    assert summary.first == rows[0].timestamp
    assert summary.last == rows[-1].timestamp
    assert summary.span_days == pytest.approx(2.0 / 24.0, abs=1e-9)


def test_write_csv_rejects_empty_sequence(tmp_path: Path) -> None:
    """空序列不写出「只有表头」的假文件，且报错文案/字段精确（不静默写空壳）。"""
    with pytest.raises(SnapshotValidationError) as excinfo:
        history.write_csv(tmp_path / "empty.csv", ())

    assert str(excinfo.value) == "history.rows: 没有可写出的 K 线（空序列不写文件）"
    assert not (tmp_path / "empty.csv").exists()


def test_to_csv_text_is_golden() -> None:
    """CSV 文本逐字节比对：列顺序、换行符（LF）、数值写法都是**契约**。"""
    rows = history.parse_klines([_kline(HOUR_MS, PRICE)])

    assert history.to_csv_text(rows) == (
        "timestamp,open,high,low,close,volume\n"
        "1970-01-01T01:00:00+00:00,100.0,101.0,99.0,100.5,12.5\n"
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2022-12-01", datetime(2022, 12, 1, tzinfo=timezone.utc)),
        ("2022-12-01T00:00:00+00:00", datetime(2022, 12, 1, tzinfo=timezone.utc)),
        ("2022-12-01T08:00:00+08:00", datetime(2022, 12, 1, tzinfo=timezone.utc)),
        # 前后空白不该让命令行参数解析失败
        ("  2022-12-01  ", datetime(2022, 12, 1, tzinfo=timezone.utc)),
    ],
)
def test_parse_timestamp_normalises_to_utc(text: str, expected: datetime) -> None:
    """ISO8601 一律归一到 UTC 毫秒；无时区按 UTC 处理。"""
    assert history.parse_timestamp(text) == int(expected.timestamp() * 1000.0)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "history.start: 时间不能为空"),
        ("   ", "history.start: 时间不能为空"),
        ("not-a-date", "history.start: 不是 ISO8601：not-a-date"),
    ],
)
def test_parse_timestamp_rejects_bad_input(text: str, message: str) -> None:
    """空串与非 ISO 输入直接报错，且文案精确。"""
    with pytest.raises(SnapshotValidationError) as excinfo:
        history.parse_timestamp(text)

    assert str(excinfo.value) == message


def test_fetch_history_cli_writes_csv(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """脚本只做胶水：抓到 → 落盘 → stdout 打指纹。"""
    rows = history.parse_klines([_kline(BASE_MS, PRICE), _kline(BASE_MS + HOUR_MS)])
    monkeypatch.setattr(fetch_history.history, "fetch_range", lambda *_a, **_k: rows)
    out = tmp_path / "btc_1h.csv"

    code = fetch_history.main(
        [
            "--symbol",
            "BTCUSDT",
            "--start",
            "2022-12-01",
            "--end",
            "2022-12-02",
            "--out",
            str(out),
        ]
    )

    printed = capsys.readouterr().out
    assert code == 0
    assert "rows=2" in printed
    assert "sha256=" in printed
    assert out.is_file()


def test_fetch_history_cli_rejects_bad_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """时间写错 → 退出码 2 + stderr 说明（不能当作成功）。"""
    code = fetch_history.main(
        [
            "--symbol",
            "BTCUSDT",
            "--start",
            "oops",
            "--out",
            str(tmp_path / "x.csv"),
        ]
    )

    assert code == fetch_history.EXIT_INPUT_ERROR
    assert "ISO8601" in capsys.readouterr().err
