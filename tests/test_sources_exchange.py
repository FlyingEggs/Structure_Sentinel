"""卡 9-43：`services.sources.exchange` —— 东财 `push2his` 主连日线 → 报价（secid / 字段序 / 错误路径）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.exchange import (
    BACKOFF_S,
    BREAKER_SKIPPED,
    EXCHANGE_MARKETS,
    FAIL_THRESHOLD,
    KLINE_SOURCE,
    OPEN_SECONDS,
    SINA_SOURCE,
    SNAPSHOT_SOURCE,
    SOURCE_ORDER,
    SOURCE_ORDER_ENV,
    ExchangeClient,
    SourceHealth,
    breaker_available,
    exchange_secid,
    pauses,
    quote_from_payload,
    quote_from_snapshot,
    record_source_failure,
    record_source_success,
    resolve_source_order,
    source_health,
)

# 实测（2026-12-23，`113.hcm`）：日期, 开, 收, 高, 低, 量 —— 与新浪 `o,h,l,c` **不同序**
HC_ROW = "2026-12-23,3108,3120,3129,3106,414560"
HC_OPEN = 3108.0
HC_CLOSE = 3120.0
HC_HIGH = 3129.0
HC_LOW = 3106.0
HC_VOLUME = 414560.0
SHORT_ROW = "2026-12-23,3108,3120,3129,3106"


class _Recorder:
    """记录请求并返回固定载荷的传输替身。"""

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self._payload = payload
        self.requests: list[tuple[str, dict[str, str], dict[str, str]]] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.requests.append((url, dict(params), dict(headers)))
        return self._payload


@pytest.mark.parametrize(
    ("exchange", "symbol", "expected"),
    [
        ("SHFE", "HC", "113.hcm"),
        ("DCE", "I", "114.im"),
        ("CZCE", "MA", "115.mam"),
        ("shfe", " rb ", "113.rbm"),
    ],
    ids=["shfe", "dce", "czce", "lowercase-padded"],
)
def test_exchange_secid_hex(exchange: str, symbol: str, expected: str) -> None:
    """`secid` = `<市场>.<品种小写>m`；大小写与空白不影响。"""
    assert exchange_secid(exchange, symbol) == expected


def test_exchange_secid_rejects_unknown_exchange() -> None:
    """未登记的交易所必须报错（不猜市场号）。"""
    with pytest.raises(
        DataSourceError, match=r"exchange\.exchange 不支持的交易所：INE"
    ):
        exchange_secid("INE", "SC")


def test_kline_field_order_is_date_open_close_high_low_volume() -> None:
    """字段序是「日期, 开, **收**, 高, 低, 量」——把收当高、或把高当收都会错，必须逐字钉住。"""
    quote = quote_from_payload({"data": {"name": "热卷主连", "klines": [HC_ROW]}})

    assert quote["trade_date"] == "2026-12-23"
    assert quote["open"] == HC_OPEN
    assert quote["last"] == HC_CLOSE
    assert quote["high"] == HC_HIGH
    assert quote["low"] == HC_LOW
    assert quote["volume"] == HC_VOLUME
    assert quote["name"] == "热卷主连"
    assert (quote["open"], quote["last"], quote["high"], quote["low"]) == (
        HC_OPEN,
        HC_CLOSE,
        HC_HIGH,
        HC_LOW,
    )


def test_klines_failure_keeps_none() -> None:
    """空数组 / 字段不足 / 非数值：一律 `DataSourceError`（绝不填 0 冒充报价）。"""
    with pytest.raises(DataSourceError, match=r"exchange\.klines 为空：热卷主连"):
        quote_from_payload({"data": {"name": "热卷主连", "klines": []}})
    with pytest.raises(DataSourceError) as short:
        quote_from_payload({"data": {"name": "热卷主连", "klines": [SHORT_ROW]}})
    assert str(short.value) == f"exchange.klines 行字段不足：{SHORT_ROW}"
    bad = "2026-12-23,3108,x,3129,3106,414560"
    with pytest.raises(DataSourceError) as broken:
        quote_from_payload({"data": {"name": "热卷主连", "klines": [bad]}})
    assert str(broken.value) == f"exchange.klines 数值非法：{bad}"


def test_exchange_client_passes_through_extra_sections() -> None:
    """源若附带 `rules` 等段，客户端原样带回（适配器据此覆盖静态规格表）。"""
    payload = {
        "data": {
            "name": "热卷主连",
            "klines": [HC_ROW],
            "rules": {"tick_size": 5.0},
            "taker_buy_ratio": 0.57,
        }
    }

    quote = ExchangeClient(_Recorder(payload)).fetch("HC", exchange="SHFE")

    assert quote["rules"] == {"tick_size": 5.0}
    assert quote["taker_buy_ratio"] == pytest.approx(0.57)


def test_exchange_markets_table_is_frozen() -> None:
    """三个交易所的市场号写死在表里：日后加交易所必须显式改这里。"""
    assert EXCHANGE_MARKETS == {"SHFE": "113", "DCE": "114", "CZCE": "115"}


# ---------------------------------------------------------------- 降级源（push2 快照）

HC_SNAPSHOT = {
    "f43": 3120,
    "f44": 3129,
    "f45": 3106,
    "f46": 3108,
    "f58": "热卷主连",
    "f59": 0,
    "f161": 178929,
}
I_SNAPSHOT = {
    "f43": 6215,
    "f44": 6280,
    "f45": 6160,
    "f46": 6175,
    "f58": "铁矿石主连",
    "f59": 1,
    "f161": 131287,
}
HC_LAST = 3120.0
HC_SNAP_HIGH = 3129.0
HC_SNAP_LOW = 3106.0
HC_SNAP_VOLUME = 178929.0
I_LAST = 621.5
I_HIGH = 628.0
I_LOW = 616.0


def test_snapshot_scales_by_decimals() -> None:
    """快照的价格是整数 + `f59` 小数位：`f59=1` 的铁矿石 6215 → 621.5（不缩放会差 10 倍）。"""
    hot = quote_from_snapshot({"data": HC_SNAPSHOT})
    iron = quote_from_snapshot({"data": I_SNAPSHOT})

    assert (hot["last"], hot["high"], hot["low"]) == (
        HC_LAST,
        HC_SNAP_HIGH,
        HC_SNAP_LOW,
    )
    assert (iron["last"], iron["high"], iron["low"]) == (I_LAST, I_HIGH, I_LOW)
    assert iron["trade_date"] is None


def test_snapshot_rejects_bad_fields() -> None:
    """小数位非法 / 价格不是数 → 报错（不猜价格）。"""
    with pytest.raises(DataSourceError, match=r"exchange\.snapshot\.f59 非法小数位"):
        quote_from_snapshot({"data": {**HC_SNAPSHOT, "f59": "0"}})
    with pytest.raises(DataSourceError, match=r"exchange\.snapshot\.f43 缺失或非数值"):
        quote_from_snapshot({"data": {**HC_SNAPSHOT, "f43": None}})


class _KlineDownTransport:
    """`push2his` 一律断连、`push2` 快照正常 —— 复刻 2026-12-23 实测的限流现象。"""

    def __init__(self, snapshot: Mapping[str, Any]) -> None:
        self._snapshot = snapshot
        self.urls: list[str] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.urls.append(url)
        if "push2his" in url:
            raise DataSourceError(
                "网络请求失败：Server disconnected without sending a response."
            )
        return {"data": self._snapshot}


def test_client_falls_back_to_snapshot_when_kline_is_throttled() -> None:
    """日线源被限流时降级到 `push2` 快照（另一 host），报价仍然可用。"""
    transport = _KlineDownTransport(HC_SNAPSHOT)

    quote = ExchangeClient(transport, attempts=1).fetch("HC", exchange="SHFE")

    assert quote["last"] == HC_LAST
    assert quote["high"] == HC_SNAP_HIGH
    assert quote["low"] == HC_SNAP_LOW
    assert any("push2his" in url for url in transport.urls)
    assert transport.urls[-1].startswith("https://push2.eastmoney.com/api/qt/stock/get")


SINA_JSONP = (
    "/*<script>location.href='//sina.com';</script>*/\n"
    'var _HC0=([{"d":"2026-12-23","o":"3108.000","h":"3129.000","l":"3106.000",'
    '"c":"3120.000","v":"414560","p":"178929"}]);'
)


class _SinaOnlyTransport:
    """东财两源都断连、只有新浪 JSONP 正常（2026-12-23 实测限流场景）。"""

    def __init__(self, text: str) -> None:
        self._text = text
        self.json_urls: list[str] = []
        self.text_urls: list[str] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.json_urls.append(url)
        raise DataSourceError(
            "网络请求失败：Server disconnected without sending a response."
        )

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.text_urls.append(url)
        return self._text


def test_client_falls_back_to_sina_when_eastmoney_is_blocked() -> None:
    """东财两级都失败时用**新浪日线**（第三级）兜底：字段是 `d/o/h/l/c/v`（收在 c）。"""
    transport = _SinaOnlyTransport(SINA_JSONP)

    quote = ExchangeClient(transport, attempts=1).fetch("HC", exchange="SHFE")

    assert quote["last"] == HC_LAST
    assert quote["high"] == HC_SNAP_HIGH
    assert quote["low"] == HC_SNAP_LOW
    assert quote["trade_date"] == "2026-12-23"
    assert any("eastmoney" in url for url in transport.json_urls)
    assert transport.text_urls and "sina" in transport.text_urls[-1]


def test_client_reports_all_three_sources_when_everything_fails() -> None:
    """三级全失败 → 一条汇总错误（含每级源名，便于定位），不编造价格。"""
    with pytest.raises(DataSourceError) as error:
        ExchangeClient(_Recorder({"data": None}), attempts=1).fetch("HC")

    message = str(error.value)
    assert "exchange 全部行情源失败" in message
    assert "push2his:" in message
    assert "push2:" in message
    assert "sina:" in message


# ---------------------------------------------------------------- 卡 9-46：熔断 / 重试 / 标注

KLINE_PAYLOAD = {"data": {"name": "热卷主连", "klines": [HC_ROW]}}
TLS_EOF = "网络请求失败：SSL: UNEXPECTED_EOF_WHILE_READING"
# 东财两级（push2his / push2）；新浪那级在「传输没有 get_text」时直接失败
EASTMONEY_LEVELS = 2
# 总尝试 2 次 = 首试 + 一次重试
SINGLE_RETRY_ATTEMPTS = 2


class _Clock:
    """可拨动的单调时钟（D3：不真等 120 s）。"""

    def __init__(self, now: float = 1_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class _DownTransport:
    """三级源全断连（复刻 2026-12-24：东财限流 + 新浪 TLS EOF）。"""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        self.urls.append(url)
        raise DataSourceError(TLS_EOF)


class _FlakyKlineTransport:
    """`push2his` 前 ``failures`` 次断连、之后正常（其余地址一律给 kline 载荷）。"""

    def __init__(self, failures: int) -> None:
        self._failures = failures
        self.calls = 0

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        if "push2his" in url:
            self.calls += 1
            if self.calls <= self._failures:
                raise DataSourceError(TLS_EOF)
        return KLINE_PAYLOAD


def _breaker_client(transport: object, clock: _Clock, **kwargs: Any) -> ExchangeClient:
    """带注入时钟/睡眠的客户端（`attempts=1`：先只看熔断，不掺重试）。"""
    return ExchangeClient(transport, attempts=1, clock=clock, **kwargs)  # type: ignore[arg-type]  # reason: 结构替身


def test_breaker_opens_after_threshold() -> None:
    """连续 2 次失败 → 该源熔断 120 s：后面的品种**连请求都不再打它**（D1：只影响先试谁）。"""
    clock = _Clock()
    transport = _DownTransport()
    client = _breaker_client(transport, clock)

    for _ in range(FAIL_THRESHOLD):
        with pytest.raises(DataSourceError):
            client.fetch("HC", exchange="SHFE")

    assert source_health(KLINE_SOURCE) == SourceHealth(
        failures=FAIL_THRESHOLD, open_until=clock.now + OPEN_SECONDS
    )
    transport.urls.clear()
    with pytest.raises(DataSourceError) as error:
        client.fetch("HC", exchange="SHFE")
    assert transport.urls == []  # 三个源都熔断：本轮一个请求都不发
    assert f"{KLINE_SOURCE}: {BREAKER_SKIPPED}" in str(error.value)


def test_breaker_half_open_recovers() -> None:
    """熔断到点自动半开：再试一次成功即恢复（计数清零、主源重新可用）。"""
    clock = _Clock()
    client = _breaker_client(_DownTransport(), clock)
    for _ in range(FAIL_THRESHOLD):
        with pytest.raises(DataSourceError):
            client.fetch("HC", exchange="SHFE")

    clock.advance(OPEN_SECONDS)
    quote = _breaker_client(_Recorder(KLINE_PAYLOAD), clock).fetch(
        "HC", exchange="SHFE"
    )

    assert quote["source"] == KLINE_SOURCE
    assert source_health(KLINE_SOURCE) == SourceHealth()


def test_half_open_failure_reopens_breaker() -> None:
    """半开探测再失败 → 立刻重新上锁 120 s（不能因为「到点了」就放行整轮）。"""
    clock = _Clock()
    client = _breaker_client(_DownTransport(), clock)
    for _ in range(FAIL_THRESHOLD):
        with pytest.raises(DataSourceError):
            client.fetch("HC", exchange="SHFE")

    clock.advance(OPEN_SECONDS)
    with pytest.raises(DataSourceError):
        client.fetch("HC", exchange="SHFE")

    assert source_health(KLINE_SOURCE).open_until == clock.now + OPEN_SECONDS


class _SinaDownTransport:
    """东财两源断连、新浪取文本也断连（TLS EOF 同时命中时的那一轮）。"""

    def __init__(self) -> None:
        self.text_calls = 0

    def get_json(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> Mapping[str, Any]:
        raise DataSourceError(TLS_EOF)

    def get_text(
        self, url: str, *, params: Mapping[str, str], headers: Mapping[str, str]
    ) -> str:
        self.text_calls += 1
        raise DataSourceError(TLS_EOF)


def test_transport_error_retries_structure_error_does_not() -> None:
    """限流/断连 → 按 BACKOFF_S 退避重试；`klines 为空`（结构错）→ 不重试、立刻降级（D2）。"""
    waits: list[float] = []
    flaky = _FlakyKlineTransport(failures=2)

    quote = ExchangeClient(
        flaky, attempts=len(BACKOFF_S) + 1, clock=_Clock(), sleeper=waits.append
    ).fetch("HC", exchange="SHFE")

    assert quote["source"] == KLINE_SOURCE
    assert (flaky.calls, waits) == (len(BACKOFF_S) + 1, list(BACKOFF_S))

    broken = _Recorder({"data": {"name": "热卷主连", "klines": []}})
    sleeps: list[float] = []
    with pytest.raises(DataSourceError) as error:
        ExchangeClient(
            broken, attempts=len(BACKOFF_S) + 1, clock=_Clock(), sleeper=sleeps.append
        ).fetch("HC", exchange="SHFE")

    assert sleeps == []  # 结构错一次都不睡（不重试）
    assert (
        len(broken.requests) == EASTMONEY_LEVELS
    )  # 东财两级各一次（新浪无 get_text，不重试）
    assert "exchange.klines 为空" in str(error.value)


def test_backoff_falls_back_to_last_step_beyond_table() -> None:
    """重试次数多于 BACKOFF_S 刻度 → 多出来的几次沿用末档（不退化成 0 秒狂打）。"""
    waits: list[float] = []
    client = ExchangeClient(
        _DownTransport(),
        attempts=len(BACKOFF_S) + 2,
        clock=_Clock(),
        sleeper=waits.append,
    )

    with pytest.raises(DataSourceError):
        client.fetch("HC", exchange="SHFE")

    # 新浪这一级因「传输不支持 get_text」直接失败（结构错，不重试），故只有东财两级在睡
    assert waits == [*BACKOFF_S, BACKOFF_S[-1]] * 2


def test_sina_transport_error_also_retries() -> None:
    """新浪的 TLS 断连属传输层 → 同样退避重试（别被「解析错不重试」一起免掉）。"""
    transport = _SinaDownTransport()
    waits: list[float] = []

    with pytest.raises(DataSourceError) as error:
        ExchangeClient(
            transport,
            attempts=SINGLE_RETRY_ATTEMPTS,
            clock=_Clock(),
            sleeper=waits.append,
        ).fetch("HC", exchange="SHFE")

    assert transport.text_calls == SINGLE_RETRY_ATTEMPTS
    assert waits == [BACKOFF_S[0]] * len(SOURCE_ORDER)
    assert TLS_EOF in str(error.value)


def test_sina_empty_rows_is_a_structure_error() -> None:
    """新浪返回空数组 → 结构错（不吞成 IndexError，也不重试）。"""
    with pytest.raises(DataSourceError) as error:
        ExchangeClient(_SinaOnlyTransport("var _RB0=([]);"), attempts=3).fetch("HC")

    assert "exchange.sina 日线为空：HC" in str(error.value)


def test_source_is_declared_for_every_level() -> None:
    """每份报价都带 `source`，且是**真正**用了的那一级（D4：来源诚实标注）。"""
    kline = ExchangeClient(_Recorder(KLINE_PAYLOAD), attempts=1).fetch(
        "HC", exchange="SHFE"
    )
    snapshot = ExchangeClient(_KlineDownTransport(HC_SNAPSHOT), attempts=1).fetch(
        "HC", exchange="SHFE"
    )
    sina = ExchangeClient(_SinaOnlyTransport(SINA_JSONP), attempts=1).fetch(
        "HC", exchange="SHFE"
    )

    assert (kline["source"], snapshot["source"], sina["source"]) == (
        KLINE_SOURCE,
        SNAPSHOT_SOURCE,
        SINA_SOURCE,
    )


def test_source_order_is_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    """`SENTINEL_EXCHANGE_SOURCE_ORDER` 可切主源（逗号分隔）；默认三级序一字不变（D5）。"""
    assert SOURCE_ORDER == (KLINE_SOURCE, SNAPSHOT_SOURCE, SINA_SOURCE)
    assert resolve_source_order({}) == SOURCE_ORDER
    assert resolve_source_order({SOURCE_ORDER_ENV: " SINA , push2his "}) == (
        SINA_SOURCE,
        KLINE_SOURCE,
    )
    assert resolve_source_order({SOURCE_ORDER_ENV: "sina,sina,push2"}) == (
        SINA_SOURCE,
        SNAPSHOT_SOURCE,
    )
    assert resolve_source_order({SOURCE_ORDER_ENV: "bogus"}) == SOURCE_ORDER
    assert resolve_source_order({SOURCE_ORDER_ENV: "bogus,sina"}) == (SINA_SOURCE,)

    monkeypatch.setenv(SOURCE_ORDER_ENV, "sina,push2his,push2")
    transport = _SinaOnlyTransport(SINA_JSONP)
    quote = ExchangeClient(transport, attempts=1).fetch("HC", exchange="SHFE")

    assert quote["source"] == SINA_SOURCE
    assert transport.json_urls == []  # 切了主源：东财两级一次都没打


def test_constructor_order_overrides_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """构造参数优先于环境变量；未知名字被丢弃、全无效时回落默认（不会把源链弄空）。"""
    monkeypatch.setenv(SOURCE_ORDER_ENV, SINA_SOURCE)
    transport = _KlineDownTransport(HC_SNAPSHOT)
    quote = ExchangeClient(
        transport, attempts=1, source_order=(SNAPSHOT_SOURCE, KLINE_SOURCE)
    ).fetch("HC", exchange="SHFE")

    assert quote["source"] == SNAPSHOT_SOURCE
    assert [url for url in transport.urls if "push2his" in url] == []

    fallback = ExchangeClient(
        _Recorder(KLINE_PAYLOAD), attempts=1, source_order=("bogus",)
    ).fetch("HC", exchange="SHFE")
    assert fallback["source"] == KLINE_SOURCE


# ---------------------------------------------------------------- 卡 9-47：熔断/退避 helper


def test_health_helpers_are_usable_by_other_sources() -> None:
    """卡 9-47：熔断记忆与退避刻度提到模块级 —— 任意源名（如 ``binance:PAXGUSDT``）共用一份。"""
    clock = _Clock()
    name = "binance:PAXGUSDT"

    assert breaker_available(name, clock.now) is True
    record_source_failure(name, clock.now)
    assert breaker_available(name, clock.now) is True  # 未到阈值，仍在试
    record_source_failure(name, clock.now)
    assert breaker_available(name, clock.now) is False  # 连续 2 次 → 熔断
    assert breaker_available(name, clock.now + OPEN_SECONDS) is True  # 到点半开

    record_source_success(name)
    assert source_health(name) == SourceHealth()


@pytest.mark.parametrize(
    ("tries", "expected"),
    [
        (1, ()),
        (2, (BACKOFF_S[0],)),
        (3, BACKOFF_S),
        (4, (*BACKOFF_S, BACKOFF_S[-1])),
    ],
)
def test_pauses_scales_with_tries(tries: int, expected: tuple[float, ...]) -> None:
    """``pauses`` 是公开的退避刻度：超出 ``BACKOFF_S`` 长度沿用末档（不退化成 0 秒狂打）。"""
    assert pauses(tries) == expected
