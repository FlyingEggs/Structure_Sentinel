"""Binance 清算流（``!forceOrder@arr``）→ ``LiquidationEvent``（卡 9-54）。

为什么是它：真清算数据（Coinglass）要付费；Binance 公共 WS ``!forceOrder@arr`` 免费、
但**只有实时、无历史** ⇒ 只能长期落盘（用户 2026-12-25 选「先采集 3 个月」）。

口径：

- 源：``wss://fstream.binance.com/ws/!forceOrder@arr``（USDⓈ-M 合约，全市场强平单）；
- 帧：``{"e":"forceOrder","E":…,"o":{"s":"BTCUSDT","S":"SELL","p":"9910","q":"0.014","T":…}}``；
  ``!forceOrder@arr`` 会把它放在**数组**里 —— 两种形状都收；非 ``forceOrder`` 事件忽略；
- 字段映射：``symbol=o.s`` / ``side=o.S`` / ``price=o.p`` / ``quantity=o.q`` / ``event_ms=o.T``；
  数值是字符串 → ``float``/``int``；缺字段/非数值一律 ``DataSourceError``（不猜、不填 0）；
- **只采集**（D4）：本模块不进任何判定链路（不改 adapter / engine / 提醒）。

传输：``websockets`` 同步客户端（用户 2026-12-25 批准加依赖，D1=B）；**连接函数可注入**
（单测用假连接喂帧再断线）、时钟与睡眠也可注入（不真等退避）。
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol

from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from structure_sentinel.services.sources import DataSourceError

WHERE = "force_order"
DEFAULT_WS_URL = "wss://fstream.binance.com/ws/!forceOrder@arr"
FORCE_ORDER_EVENT = "forceOrder"
SIDE_BUY = "BUY"
SIDE_SELL = "SELL"
SIDES: tuple[str, ...] = (SIDE_BUY, SIDE_SELL)
RECV_TIMEOUT_S = 1.0
CONNECT_TIMEOUT_S = 10.0
CLOSE_TIMEOUT_S = 5.0
MAX_MESSAGE_BYTES = 1 << 20
# 断线重连退避（秒）：逐次拉长，到末档后沿用（与 9-46 的 BACKOFF_S 同思路，但跨的是「重连」）
RECONNECT_BACKOFF_S: tuple[float, ...] = (1.0, 3.0, 10.0)
_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LiquidationEvent:
    """一条强平单（``side`` 是**强平单自身的方向**，不是多空方向）。"""

    symbol: str
    side: str
    price: float
    quantity: float
    event_ms: int

    @property
    def notional_usd(self) -> float:
        """名义额 = 价 × 量（美元）。"""
        return self.price * self.quantity

    def as_row(self) -> dict[str, object]:
        """落盘行（D2：最小字段集）。"""
        return {
            "ts": self.event_ms,
            "symbol": self.symbol,
            "side": self.side,
            "price": self.price,
            "qty": self.quantity,
        }


class ForceOrderSocket(Protocol):
    """一条已连上的清算流连接（只要 ``recv``；``websockets`` 同步连接与测试替身都满足）。"""

    def recv(self, timeout: float | None = None) -> str | bytes: ...


# 连接工厂返回**上下文管理器**（进入后拿到 ``ForceOrderSocket``）：
# 这样 `websockets` 的 ``ClientConnection``（``__enter__ -> ClientConnection``）在结构上就能对上。
ConnectFactory = Callable[[str], AbstractContextManager[ForceOrderSocket]]


def parse_force_order(payload: object) -> tuple[LiquidationEvent, ...]:
    """一帧（对象或数组）→ 事件元组；非 ``forceOrder`` 事件忽略；字段坏 → ``DataSourceError``。"""
    frames = payload if isinstance(payload, list) else [payload]
    events: list[LiquidationEvent] = []
    for index, frame in enumerate(frames):
        if not isinstance(frame, dict):
            raise DataSourceError(f"{WHERE}[{index}] 必须是 JSON 对象")
        if frame.get("e") != FORCE_ORDER_EVENT:
            continue
        events.append(_event_of(frame.get("o"), f"{WHERE}[{index}].o"))
    return tuple(events)


def _event_of(order: object, where: str) -> LiquidationEvent:
    if not isinstance(order, dict):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    symbol = order.get("s")
    if not isinstance(symbol, str) or not symbol:
        raise DataSourceError(f"{where}.s 必须是非空字符串")
    side = order.get("S")
    if side not in SIDES:
        raise DataSourceError(f"{where}.S 必须是 {'/'.join(SIDES)}：{side!r}")
    return LiquidationEvent(
        symbol=symbol,
        side=str(side),
        price=_number(order, "p", where),
        quantity=_number(order, "q", where),
        event_ms=_event_ms(order, where),
    )


def _number(order: dict[str, Any], name: str, where: str) -> float:
    raw = order.get(name)
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
        raise DataSourceError(f"{where}.{name} 缺失或非数值：{raw!r}")
    try:
        return float(raw)
    except ValueError:
        raise DataSourceError(f"{where}.{name} 非数值：{raw!r}") from None


def _event_ms(order: dict[str, Any], where: str) -> int:
    raw = order.get("T")
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        raise DataSourceError(f"{where}.T 必须是非负整数毫秒：{raw!r}")
    return raw


@dataclass(slots=True)
class _Attempts:
    """连续断线计数（收到帧即清零）——单独持有，避免「循环里 try」的 lint 冲突。"""

    failures: int = 0


class ForceOrderStream:
    """``!forceOrder@arr`` 的同步读取器：断线自动重连（退避），到时限即停。"""

    def __init__(
        self,
        *,
        url: str = DEFAULT_WS_URL,
        connect_factory: ConnectFactory | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] | None = None,
    ) -> None:
        self._url = url
        self._connect = _default_connect if connect_factory is None else connect_factory
        self._monotonic = monotonic
        self._sleeper = time.sleep if sleeper is None else sleeper

    def events(self, *, max_seconds: float) -> Iterator[tuple[LiquidationEvent, ...]]:
        """在 ``max_seconds`` 内逐帧产出事件批；断线重连并退避；坏帧跳过并告警（不静默吞）。"""
        deadline = self._monotonic() + max_seconds
        attempts = _Attempts()
        while self._monotonic() < deadline:
            yield from self._attempt(deadline, attempts)

    def _attempt(
        self, deadline: float, attempts: _Attempts
    ) -> Iterator[tuple[LiquidationEvent, ...]]:
        """一次连接会话：收到帧就清零失败计数；断线则按档退避（不在循环里 try）。"""
        try:
            with self._connect(self._url) as socket:
                for batch in self._read(socket, deadline):
                    attempts.failures = 0
                    yield batch
        except (ConnectionClosed, OSError) as exc:
            _LOGGER.warning("清算流断开（第 %d 次）：%s", attempts.failures + 1, exc)
            self._sleeper(_backoff(attempts.failures))
            attempts.failures += 1

    def _read(
        self, socket: ForceOrderSocket, deadline: float
    ) -> Iterator[tuple[LiquidationEvent, ...]]:
        while self._monotonic() < deadline:
            try:
                message = socket.recv(timeout=RECV_TIMEOUT_S)
            except TimeoutError:
                continue
            try:
                yield parse_force_order(_decode(message))
            except DataSourceError as exc:
                _LOGGER.warning("清算流坏帧已跳过：%s", exc)


def _decode(message: str | bytes) -> Any:
    """一帧原始消息 → JSON 值（坏 JSON 收敛成 ``DataSourceError``）。"""
    text = message.decode("utf-8") if isinstance(message, bytes) else message
    try:
        return json.loads(text)
    except ValueError as exc:
        raise DataSourceError(f"{WHERE}.json 不是合法 JSON：{exc}") from exc


def _backoff(failures: int) -> float:
    """重连等待：取 ``RECONNECT_BACKOFF_S`` 的第 ``failures`` 档，超出沿用末档。"""
    step = min(failures, len(RECONNECT_BACKOFF_S) - 1)
    return RECONNECT_BACKOFF_S[step]


def _default_connect(url: str) -> AbstractContextManager[ForceOrderSocket]:
    """默认连接：``websockets`` 同步客户端（超时/体积上限写死，避免半开连接卡死）。"""
    return connect(
        url,
        open_timeout=CONNECT_TIMEOUT_S,
        close_timeout=CLOSE_TIMEOUT_S,
        max_size=MAX_MESSAGE_BYTES,
    )
