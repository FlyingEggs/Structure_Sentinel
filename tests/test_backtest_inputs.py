"""回测逐 bar 输入装配（卡 7-5）：定长尾随窗口 + 禁止前视。"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from structure_sentinel.engine.layers.market_state import ADX_PERIOD
from structure_sentinel.models.contracts import Bar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.backtest_inputs import (
    DEFAULT_WINDOW_BARS,
    MIN_WINDOW_BARS,
    build_engine_inputs,
)
from structure_sentinel.services.sources.volume_profile import build_zones

BASE = datetime(2024, 1, 1, tzinfo=timezone.utc)
BAR_COUNT = 40
WINDOW = 28
WINDOW_LONG = 40
BINS = 4
MUTATE_FROM = 36
FULL_WINDOW_LEN = 28
# D3 的文档口径：默认窗口 200 根（冻结快照，见 test_default_window_is_the_documented_baseline）
EXPECTED_DEFAULT_WINDOW_BARS = 200


def _bars(count: int = BAR_COUNT) -> tuple[Bar, ...]:
    """确定性阶梯 K 线（价格与成交量都随时间递增 → 分桶不退化）。"""
    return tuple(
        Bar(
            timestamp=(BASE + timedelta(hours=index)).isoformat(),
            open=100.0 + index,
            high=101.0 + index,
            low=99.0 + index,
            close=100.5 + index,
            volume=10.0 + index,
        )
        for index in range(count)
    )


def test_window_caps_bars_length() -> None:
    """第 i 根只带「最多 window 根」的尾随 K 线（O(n·w) 的关键）。"""
    bars = _bars()

    inputs = build_engine_inputs(bars, window=WINDOW)

    assert len(inputs) == BAR_COUNT
    assert len(inputs[0].bars) == 1
    assert len(inputs[WINDOW - 1].bars) == FULL_WINDOW_LEN
    assert len(inputs[-1].bars) == FULL_WINDOW_LEN
    assert [item.close for item in inputs[-1].bars] == [
        bar.close for bar in bars[-WINDOW:]
    ]


def test_window_below_adx_requirement_is_rejected() -> None:
    """窗口 < 2×ADX(14) 会让 L0.5 静默降级 → 直接拒绝，并指明出错字段。"""
    with pytest.raises(SnapshotValidationError, match="窗口必须 ≥") as excinfo:
        build_engine_inputs(_bars(), window=MIN_WINDOW_BARS - 1)

    assert excinfo.value.field == "backtest_inputs.window"


def test_default_window_is_the_documented_baseline() -> None:
    """默认窗口 = 200 根（D3 的文档口径）：改了它 L6 的成交量基线就悄悄变了。"""
    bars = _bars(DEFAULT_WINDOW_BARS + 5)

    inputs = build_engine_inputs(bars)

    assert DEFAULT_WINDOW_BARS == EXPECTED_DEFAULT_WINDOW_BARS
    assert len(inputs[-1].bars) == DEFAULT_WINDOW_BARS
    assert len(inputs[0].bars) == 1


def test_min_window_matches_engine_adx_requirement() -> None:
    """常量必须与引擎的最小样本要求保持同源（改引擎就会在这里红）。"""
    assert MIN_WINDOW_BARS >= 2 * ADX_PERIOD
    assert DEFAULT_WINDOW_BARS >= MIN_WINDOW_BARS


def test_counterfactual_no_lookahead() -> None:
    """反事实：改动第 i 根之后的 K 线，``EngineInput[i]`` 必须逐字段不变。"""
    bars = _bars()
    original = build_engine_inputs(bars, window=WINDOW, zones_from_bars=True)
    mutated = list(bars)
    for index in range(MUTATE_FROM, len(bars)):
        mutated[index] = replace(bars[index], close=bars[index].close + 500.0)
    changed = build_engine_inputs(tuple(mutated), window=WINDOW, zones_from_bars=True)

    assert original[:MUTATE_FROM] == changed[:MUTATE_FROM]
    assert original[MUTATE_FROM] != changed[MUTATE_FROM]


def test_market_snapshot_mirrors_the_bar() -> None:
    """``as_of``/``price`` 必须取当前 bar（不是窗口里的其它根）。"""
    bars = _bars()

    inputs = build_engine_inputs(bars, window=WINDOW)

    assert inputs[-1].market.as_of == bars[-1].timestamp
    assert inputs[-1].market.price == pytest.approx(bars[-1].close)
    assert inputs[-1].market.zones == ()


def test_price_bars_carry_high_low() -> None:
    """``PriceBar`` 必须带上 high/low（L0.5 要用）。"""
    bars = _bars()

    inputs = build_engine_inputs(bars, window=WINDOW)

    last = inputs[-1].bars[-1]
    assert last.high == pytest.approx(bars[-1].high)
    assert last.low == pytest.approx(bars[-1].low)
    assert last.volume == pytest.approx(bars[-1].volume)


def test_zones_from_bars_use_the_same_trailing_window() -> None:
    """清算区必须等于「同一段尾随窗口」按**给定 lookback** 现算的结果。

    窗口 (40) 刻意大于 lookback (28)：若实现漏传 ``lookback_bars``（落回默认 168），
    分桶样本就变成整个窗口，结果必然不同 —— 这条断言因此能抓住「参数没传下去」。
    """
    bars = _bars()

    inputs = build_engine_inputs(
        bars,
        window=WINDOW_LONG,
        zones_from_bars=True,
        bins=BINS,
        zones_lookback=WINDOW,
    )

    expected = build_zones(
        inputs[-1].bars, bars[-1].close, bins=BINS, lookback_bars=WINDOW
    )
    whole_window = build_zones(inputs[-1].bars, bars[-1].close, bins=BINS)
    assert inputs[-1].market.zones == expected
    assert inputs[-1].market.zones != ()
    assert expected != whole_window


def test_short_prefix_has_no_zones() -> None:
    """窗口内 K 线不足以分桶时不硬造清算区（返回空元组）。"""
    bars = _bars()

    inputs = build_engine_inputs(bars, window=WINDOW, zones_from_bars=True, bins=BINS)

    assert all(item.market.zones == () for item in inputs[: BINS - 1])
