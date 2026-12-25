"""卡 9-54：`services.sources.binance_forceorder` —— 清算流帧解析 + 断线重连（注入式，不真连网）。"""

from __future__ import annotations

import json
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources import binance_forceorder as mod
from structure_sentinel.services.sources.binance_forceorder import (
    DEFAULT_WS_URL,
    RECONNECT_BACKOFF_S,
    SIDE_BUY,
    SIDE_SELL,
    ForceOrderStream,
    LiquidationEvent,
    _backoff,
    parse_force_order,
)

SYMBOL = "BTCUSDT"
PRICE = "9910"
QTY = "0.014"
EVENT_MS = 1_568_014_460_893
# 断线后再连一次 → 至少两次连接
REUSED_CONNECTS = 2


def _frame(**overrides: Any) -> dict[str, Any]:
    """一条 forceOrder 帧（默认合法）。"""
    order: dict[str, Any] = {
        "s": SYMBOL,
        "S": SIDE_SELL,
        "p": PRICE,
        "q": QTY,
        "T": EVENT_MS,
    }
    order.update(overrides.pop("o", {}))
    frame: dict[str, Any] = {"e": "forceOrder", "E": EVENT_MS, "o": order}
    frame.update(overrides)
    return frame


def test_parse_single_frame_maps_every_field() -> None:
    """一帧对象 → 事件；字符串数值转 float；``side`` 是强平单自身方向。"""
    events = parse_force_order(_frame())

    assert events == (
        LiquidationEvent(
            symbol=SYMBOL,
            side=SIDE_SELL,
            price=9910.0,
            quantity=0.014,
            event_ms=EVENT_MS,
        ),
    )
    assert events[0].notional_usd == pytest.approx(9910.0 * 0.014)
    assert events[0].as_row() == {
        "ts": EVENT_MS,
        "symbol": SYMBOL,
        "side": SIDE_SELL,
        "price": 9910.0,
        "qty": 0.014,
    }


def test_parse_accepts_array_frame_and_ignores_other_events() -> None:
    """``!forceOrder@arr`` 的数组形状也收；非 ``forceOrder`` 事件忽略（不报错）。"""
    payload = [_frame(), {"e": "markPriceUpdate", "s": SYMBOL}]

    events = parse_force_order(payload)

    assert len(events) == 1
    assert events[0].side == SIDE_SELL


def test_parse_rejects_bad_frames_with_exact_paths() -> None:
    """坏帧必须报出精确路径（不填 0）；``S`` 只认 BUY/SELL，``T`` 只认非负整数。"""
    with pytest.raises(DataSourceError, match=r"force_order\[0\] 必须是 JSON 对象"):
        parse_force_order(["not-an-object"])
    with pytest.raises(DataSourceError, match=r"force_order\[0\]\.o 必须是 JSON 对象"):
        parse_force_order([{"e": "forceOrder", "o": None}])
    with pytest.raises(DataSourceError, match=r"\.s 必须是非空字符串"):
        parse_force_order([_frame(o={"s": ""})])
    with pytest.raises(DataSourceError, match=r"\.S 必须是 BUY/SELL：'HOLD'"):
        parse_force_order([_frame(o={"S": "HOLD"})])
    with pytest.raises(DataSourceError, match=r"\.p 缺失或非数值：None"):
        parse_force_order([_frame(o={"p": None})])
    with pytest.raises(DataSourceError, match=r"\.q 非数值：'x'"):
        parse_force_order([_frame(o={"q": "x"})])
    with pytest.raises(DataSourceError, match=r"\.T 必须是非负整数毫秒"):
        parse_force_order([_frame(o={"T": -1})])


def test_parse_accepts_buy_side_and_numeric_types() -> None:
    """``S=BUY`` 与数值型（非字符串）价格/数量都合法。"""
    events = parse_force_order([_frame(o={"S": SIDE_BUY, "p": 100.0, "q": 2})])

    assert (events[0].side, events[0].price, events[0].quantity) == (
        SIDE_BUY,
        100.0,
        2.0,
    )


class _Clock:
    """可拨动的单调时钟（配合假 socket 推进，避免真等）。"""

    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class _FakeSocket:
    """假连接：依次吐出脚本里的事件（帧或异常），每次 ``recv`` 把时钟推 1 秒。"""

    def __init__(self, clock: _Clock, script: list[str | Exception]) -> None:
        self._clock = clock
        self._script = script

    def recv(self, timeout: float | None = None) -> str:
        self._clock.advance(timeout or 1.0)
        outcome = self._script.pop(0) if self._script else TimeoutError("idle")
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def __enter__(self) -> _FakeSocket:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _frame_text(**overrides: Any) -> str:
    return json.dumps([_frame(**overrides)])


def test_stream_reads_frames_until_deadline() -> None:
    """正常路径：一帧成一批，到时限即停；只连一次。"""
    clock = _Clock()
    connects: list[str] = []

    def factory(url: str) -> _FakeSocket:
        connects.append(url)
        return _FakeSocket(clock, [_frame_text(), _frame_text(o={"S": SIDE_BUY})])

    stream = ForceOrderStream(
        connect_factory=factory, monotonic=clock, sleeper=lambda _wait: None
    )

    batches = list(stream.events(max_seconds=3.0))

    assert [len(batch) for batch in batches] == [1, 1]
    assert batches[1][0].side == SIDE_BUY
    assert connects == [DEFAULT_WS_URL]


def test_stream_reconnects_with_backoff_after_drop() -> None:
    """断线 → 按 ``RECONNECT_BACKOFF_S`` 退避 → 重连；重连后收到帧会清零失败计数。"""
    clock = _Clock()
    waits: list[float] = []
    sockets = [
        _FakeSocket(clock, [_frame_text(), OSError("drop")]),
        _FakeSocket(clock, [_frame_text(o={"p": "123.5"})]),
    ]
    connects: list[str] = []

    def factory(url: str) -> _FakeSocket:
        connects.append(url)
        return sockets[min(len(connects) - 1, len(sockets) - 1)]

    stream = ForceOrderStream(
        connect_factory=factory, monotonic=clock, sleeper=waits.append
    )

    batches = list(stream.events(max_seconds=6.0))

    assert [batch[0].price for batch in batches][:2] == [9910.0, 123.5]
    assert waits[0] == RECONNECT_BACKOFF_S[0]
    assert len(connects) >= REUSED_CONNECTS


def test_stream_skips_bad_frames_and_keeps_going(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """坏 JSON / 坏字段 → 告警并跳过（不静默吞、不炸整条流）。"""
    clock = _Clock()
    socket = _FakeSocket(
        clock, ["not json", json.dumps([_frame(o={"S": "HOLD"})]), _frame_text()]
    )
    stream = ForceOrderStream(
        connect_factory=lambda url: socket, monotonic=clock, sleeper=lambda _w: None
    )

    with caplog.at_level("WARNING"):
        batches = list(stream.events(max_seconds=4.0))

    assert [len(batch) for batch in batches] == [1]
    assert "坏帧已跳过" in caplog.text


@pytest.mark.parametrize(
    ("failures", "expected"),
    [
        (0, RECONNECT_BACKOFF_S[0]),
        (1, RECONNECT_BACKOFF_S[1]),
        (2, RECONNECT_BACKOFF_S[2]),
        (9, RECONNECT_BACKOFF_S[-1]),
    ],
)
def test_backoff_uses_last_step_beyond_table(failures: int, expected: float) -> None:
    """退避取第 ``failures`` 档，超出沿用末档（不退化成 0 秒狂连）。"""
    assert _backoff(failures) == expected


def test_default_url_is_binance_futures_force_order_stream() -> None:
    """默认地址就是 USDⓈ-M 全市场强平流（写错就收不到任何东西）。"""
    assert DEFAULT_WS_URL == "wss://fstream.binance.com/ws/!forceOrder@arr"


def test_default_connect_passes_url_and_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """默认连接把 URL 与超时/体积上限都传下去（不真连：把 ``connect`` 打成桩）。"""
    captured: dict[str, Any] = {}

    def fake_connect(url: str, **kwargs: Any) -> object:
        captured["url"] = url
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(mod, "connect", fake_connect)

    mod._default_connect("wss://example.test/ws")

    assert captured == {
        "url": "wss://example.test/ws",
        "open_timeout": mod.CONNECT_TIMEOUT_S,
        "close_timeout": mod.CLOSE_TIMEOUT_S,
        "max_size": mod.MAX_MESSAGE_BYTES,
    }
