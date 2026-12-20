"""卡 9-15：`services/swing_setups.py` —— 四个经典波段 setup 的纯函数判定。"""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.swing_setups import (
    SetupHit,
    SwingMetrics,
    _donchian_breakout,
    _rsi2_reversion,
    _squeeze_breakout,
    _trend_pullback,
    atr_pct,
    donchian,
    evaluate_swing_setups,
    rsi,
    sma,
    swing_metrics,
    volume_ratio,
)
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

SMALL = [10.0, 11.0, 12.0, 13.0, 14.0]
FLAT = [10.0, 10.0, 10.0]
DOWN = [14.0, 13.0, 12.0]
ATR_PCT_2 = 14.285714285714285
VOL_RATIO_3 = 1.5789473684210527
RSI_MIXED = 44.4444444444448
RSI_MIXED_SHORT = 55.5555555555552
CLOSE_LONG = 141.4000000000001
CLOSE_SHORT = 158.5999999999999
SMA20_LONG = 141.81000000000003
SMA50_LONG = 139.94400000000002
ATR_PCT_LONG = 1.4144271570014135
PULLBACK_TOL = 1.02


def bars(closes: list[float], spread: float = 1.0) -> tuple[PriceBar, ...]:
    """把收盘序列包成带上下影线的 ``PriceBar``（high/low = close ± spread）。"""
    return tuple(
        PriceBar(close=c, volume=100.0, high=c + spread, low=c - spread) for c in closes
    )


def _zigzag_long() -> list[float]:
    """上升趋势 + 末端 7 次 ‑1.0/+0.8 的锯齿回踩（RSI14≈44.4）。"""
    closes: list[float] = [100 + i * 0.2 for i in range(215)]
    for _ in range(7):
        closes.append(closes[-1] - 1.0)
        closes.append(closes[-1] + 0.8)
    return closes


def _zigzag_short() -> list[float]:
    """下降趋势 + 末端 7 次 +1.0/‑0.8 的锯齿反抽（RSI14≈55.6）。"""
    closes: list[float] = [200 - i * 0.2 for i in range(215)]
    for _ in range(7):
        closes.append(closes[-1] + 1.0)
        closes.append(closes[-1] - 0.8)
    return closes


def _breakout() -> list[float]:
    return [100 + i * 0.1 for i in range(60)] + [110.0]


def _rsi2_long() -> list[float]:
    return [100 + i * 0.5 for i in range(210)] + [195.0, 190.0]


def _rsi2_short() -> list[float]:
    return [200 - i * 0.5 for i in range(210)] + [96.5, 97.5]


def _squeeze() -> list[float]:
    return [100 + 10 * math.sin(i / 2) for i in range(100)] + [100.0] * 19 + [108.0]


def _names(hits: tuple[SetupHit, ...]) -> list[str]:
    return [f"{hit.name}:{hit.direction}" for hit in hits]


def test_sma_exact_and_none() -> None:
    """SMA 取末 ``period`` 根收盘均值；样本不足 / 非法周期 → ``None``。"""
    assert sma(bars(SMALL), 3) == pytest.approx(13.0)
    assert sma(bars(SMALL), 5) == pytest.approx(12.0)
    assert sma(bars(SMALL), 6) is None
    assert sma(bars(SMALL), 0) is None
    assert sma(bars(SMALL), 1) == pytest.approx(14.0)


def test_rsi_all_gains_losses_flat() -> None:
    """RSI：全涨 100、全跌 0、全平 50；样本不足 → ``None``。"""
    assert rsi(bars(SMALL), 2) == pytest.approx(100.0)
    assert rsi(bars(DOWN), 2) == pytest.approx(0.0)
    assert rsi(bars(FLAT), 2) == pytest.approx(50.0)
    assert rsi(bars(SMALL), 14) is None
    assert rsi(bars(SMALL), 0) is None
    assert rsi(bars(SMALL), 1) == pytest.approx(100.0)
    assert rsi(bars(DOWN), 1) == pytest.approx(0.0)
    assert rsi(bars([10.0, 11.0, 12.0]), 3) is None


def test_rsi_mixed_is_cutler() -> None:
    """混合涨跌：简单平均口径（涨均值 / 跌均值 → RSI），数值钉死。"""
    assert rsi(bars(_zigzag_long()), 14) == pytest.approx(RSI_MIXED)
    assert rsi(bars(_zigzag_short()), 14) == pytest.approx(RSI_MIXED_SHORT)


def test_atr_pct_exact_and_none() -> None:
    """ATR% = 平均真实波幅 ÷ 收盘 × 100；缺 high/low 或样本不足 → ``None``。"""
    assert atr_pct(bars(SMALL), 2) == pytest.approx(ATR_PCT_2)
    assert atr_pct(bars(SMALL), 14) is None
    assert atr_pct(bars(SMALL), 0) is None
    assert atr_pct(bars(SMALL), 5) is None
    no_high = tuple(
        PriceBar(close=bar.close, volume=bar.volume, high=None, low=bar.low)
        for bar in bars(SMALL)
    )
    assert atr_pct(no_high, 2) is None
    no_low = tuple(
        PriceBar(close=bar.close, volume=bar.volume, high=bar.high, low=None)
        for bar in bars(SMALL)
    )
    assert atr_pct(no_low, 2) is None


def test_atr_pct_rejects_non_positive_close() -> None:
    """收盘价非正 → 结构化报错（不许拿 0 当分母）。"""
    with pytest.raises(SnapshotValidationError) as excinfo:
        atr_pct(bars([10.0, 0.0]), 1)

    assert excinfo.value.field == "swing_setups.bars"
    assert excinfo.value.detail == "收盘价必须为正"


def test_atr_pct_window_and_true_range_terms() -> None:
    """ATR% 窗口只取末 ``period + 1`` 根；真实波幅三项（振幅 / 上跳空 / 下跳空）都要算。"""
    mixed = (
        PriceBar(close=10.0, volume=100.0, high=11.0, low=9.0),
        PriceBar(close=11.0, volume=100.0, high=12.0, low=10.0),
        PriceBar(close=12.0, volume=100.0, high=13.0, low=11.0),
        PriceBar(close=13.0, volume=100.0, high=14.0, low=12.0),
        PriceBar(close=14.0, volume=100.0, high=17.0, low=11.0),
    )
    # 末 3 根的真实波幅 = 2.0 与 6.0 → 均值 4.0 ÷ 14.0 × 100
    assert atr_pct(mixed, 2) == pytest.approx(28.571428571428573)

    gap = (
        PriceBar(close=10.0, volume=1.0, high=10.5, low=9.5),
        PriceBar(close=20.0, volume=1.0, high=20.5, low=19.5),
        PriceBar(close=0.6, volume=1.0, high=1.0, low=0.5),
    )
    # 上跳空（10.5）与下跳空（19.5）都大于振幅 → 均值 15.0 ÷ 0.6 × 100；
    # 同时覆盖「0 < close ≤ 1 仍按正价算」
    assert atr_pct(gap, 2) == pytest.approx(2500.0)


def test_volume_ratio_exact_and_none() -> None:
    """量比 = 当根量 ÷ 近 window 均量；均量为 0 / 样本不足 / 非法窗口 → ``None``。"""
    seq = tuple(
        PriceBar(close=10.0 + i, volume=v, high=11.0 + i, low=9.0 + i)
        for i, v in enumerate([10.0, 20.0, 30.0, 40.0, 50.0, 100.0])
    )

    assert volume_ratio(seq, 3) == pytest.approx(VOL_RATIO_3)
    assert volume_ratio(seq, 7) is None
    assert volume_ratio(seq, 0) is None
    assert volume_ratio(seq, 1) == pytest.approx(1.0)
    assert volume_ratio(seq, 6) == pytest.approx(2.4)
    zeros = tuple(
        PriceBar(close=10.0, volume=0.0, high=11.0, low=9.0) for _ in range(3)
    )
    assert volume_ratio(zeros, 3) is None
    tiny = tuple(PriceBar(close=10.0, volume=0.5, high=11.0, low=9.0) for _ in range(3))
    assert volume_ratio(tiny, 3) == pytest.approx(1.0)


def test_donchian_excludes_last_bar() -> None:
    """唐奇安通道取**不含当根**的前 window 根；样本不足 / 非法窗口 → ``(None, None)``。"""
    assert donchian(bars(SMALL), 2) == (14.0, 11.0)
    assert donchian(bars(SMALL), 5) == (None, None)
    assert donchian(bars(SMALL), 0) == (None, None)
    assert donchian(bars(SMALL), 1) == (14.0, 12.0)
    assert donchian(bars(SMALL), 4) == (14.0, 9.0)


def test_donchian_falls_back_to_close_without_high_low() -> None:
    """缺 high/low 的 bar 用 own close 顶替（不因 None 崩）。"""
    bars_no_range = tuple(PriceBar(close=c, volume=1.0) for c in SMALL)

    assert donchian(bars_no_range, 2) == (13.0, 12.0)


def test_swing_metrics_bundle_is_exact() -> None:
    """``swing_metrics`` 把 bars 折成 11 项指标（数值逐项钉死）。"""
    metrics = swing_metrics(bars(_zigzag_long()))

    assert metrics.close == pytest.approx(CLOSE_LONG)
    assert metrics.sma20 == pytest.approx(SMA20_LONG)
    assert metrics.sma50 == pytest.approx(SMA50_LONG)
    assert metrics.rsi14 == pytest.approx(RSI_MIXED)
    assert metrics.compression_percentile is not None
    assert metrics.donchian_high == pytest.approx(143.8)
    assert metrics.volume_ratio == pytest.approx(1.0)
    assert metrics.atr_pct == pytest.approx(ATR_PCT_LONG)


def test_trend_pullback_long_and_short() -> None:
    """趋势回调：上升趋势回踩 SMA20 → LONG；下降趋势反抽 SMA20 → SHORT。"""
    long_hits = evaluate_swing_setups(bars(_zigzag_long()))
    short_hits = evaluate_swing_setups(bars(_zigzag_short()))

    assert _names(long_hits) == ["TREND_PULLBACK:LONG"]
    assert long_hits[0].reason == "上升趋势回踩 SMA20（RSI14=44.4）"
    assert _names(short_hits) == ["TREND_PULLBACK:SHORT"]
    assert short_hits[0].reason == "下降趋势反抽 SMA20（RSI14=55.6）"


def test_donchian_breakout_long() -> None:
    """收盘突破前 20 日高点 → DONCHIAN_BREAKOUT LONG（reason 带通道价位）。"""
    hits = evaluate_swing_setups(bars(_breakout()))

    assert _names(hits) == ["DONCHIAN_BREAKOUT:LONG"]
    assert hits[0].reason == "收盘突破前 20 日高点 106.90"


def test_rsi2_reversion_long_and_short() -> None:
    """RSI2 均值回归：超卖（价在 SMA200 上方）→ LONG；超买（价在 SMA200 下方）→ SHORT。"""
    long_hits = evaluate_swing_setups(bars(_rsi2_long()))
    short_hits = evaluate_swing_setups(bars(_rsi2_short()))

    assert "RSI2_REVERSION:LONG" in _names(long_hits)
    assert "RSI2_REVERSION:SHORT" in _names(short_hits)
    long_reason = next(hit.reason for hit in long_hits if hit.name == "RSI2_REVERSION")
    short_reason = next(
        hit.reason for hit in short_hits if hit.name == "RSI2_REVERSION"
    )
    assert long_reason == "RSI2=0.0 超卖且价在 SMA200 上方"
    assert short_reason == "RSI2=100.0 超买且价在 SMA200 下方"


def test_rsi2_needs_sma200() -> None:
    """样本不足 200（SMA200 = None）→ 不做 RSI2 均值回归判定（不猜）。"""
    short_series = [100 + i * 0.5 for i in range(60)] + [128.0, 122.0]

    hits = evaluate_swing_setups(bars(short_series))

    assert "RSI2_REVERSION:LONG" not in _names(hits)


def test_squeeze_breakout_and_threshold() -> None:
    """压缩突破：BBW 分位 ≤ 阈值且上破通道 → SQUEEZE_BREAKOUT；阈值收紧后不命中。"""
    hits = evaluate_swing_setups(bars(_squeeze()))

    assert "SQUEEZE_BREAKOUT:LONG" in _names(hits)
    assert "DONCHIAN_BREAKOUT:LONG" in _names(hits)
    reason = next(hit.reason for hit in hits if hit.name == "SQUEEZE_BREAKOUT")
    assert reason == "BBW 分位 1.0 且上破 101.00"

    tight = replace(DEFAULT_THRESHOLDS, fragility_compression_below=0.5)
    strict_hits = evaluate_swing_setups(bars(_squeeze()), thresholds=tight)

    assert "SQUEEZE_BREAKOUT:LONG" not in _names(strict_hits)


def test_empty_bars_are_rejected() -> None:
    """空序列：两处入口都报 ``swing_setups.bars``（不许静默返回空指标）。"""
    with pytest.raises(SnapshotValidationError) as excinfo:
        swing_metrics(())

    assert excinfo.value.field == "swing_setups.bars"
    assert excinfo.value.detail == "bars 不能为空"


@pytest.mark.parametrize("close", [0.0, -1.0])
def test_non_positive_close_is_rejected(close: float) -> None:
    """收盘价非正 → ``evaluate_swing_setups`` 在所有指标之前就报错。"""
    bad = (*bars([10.0, 11.0]), PriceBar(close=close, volume=1.0, high=1.0, low=1.0))

    with pytest.raises(SnapshotValidationError) as excinfo:
        evaluate_swing_setups(bad)

    assert excinfo.value.field == "swing_setups.bars"
    assert excinfo.value.detail == "收盘价必须为正"


# —— 边界：直接给 ``SwingMetrics`` 逐个条件（杀比较符变异） ——

LONG_BASE = SwingMetrics(close=101.0, sma20=101.0, sma50=100.0, rsi14=40.0)
SHORT_BASE = SwingMetrics(close=99.0, sma20=99.0, sma50=100.0, rsi14=60.0)


def test_trend_pullback_long_boundaries() -> None:
    """LONG 的四个条件逐一边界：相等 / 贴边 / 越界都要按 ``>``、``<=``、闭区间判定。"""
    assert _trend_pullback(LONG_BASE) is not None
    assert _trend_pullback(replace(LONG_BASE, sma20=100.0)) is None
    assert _trend_pullback(replace(LONG_BASE, close=100.0)) is None
    assert _trend_pullback(replace(LONG_BASE, close=101.0 * PULLBACK_TOL)) is not None
    over = 101.0 * PULLBACK_TOL + 0.01
    assert _trend_pullback(replace(LONG_BASE, close=over)) is None
    assert _trend_pullback(replace(LONG_BASE, rsi14=30.0)) is not None
    assert _trend_pullback(replace(LONG_BASE, rsi14=55.0)) is not None
    assert _trend_pullback(replace(LONG_BASE, rsi14=29.9)) is None
    assert _trend_pullback(replace(LONG_BASE, rsi14=55.1)) is None
    # 三个指标只缺一个也必须提前返回（缺 sma50 / 缺 sma20）
    assert _trend_pullback(SwingMetrics(close=101.0, sma20=101.0, rsi14=40.0)) is None
    assert _trend_pullback(SwingMetrics(close=101.0, sma50=100.0, rsi14=40.0)) is None
    # 条件链是 and：价格贴边但 RSI 越界 → 不命中（`and` 写成 `or` 会命中）
    assert _trend_pullback(replace(LONG_BASE, rsi14=60.0)) is None


def test_trend_pullback_short_boundaries() -> None:
    """SHORT 镜像的四条件边界（含 ``sma20 / 1.02`` 下沿）。"""
    assert _trend_pullback(SHORT_BASE) is not None
    equal_mas = SwingMetrics(close=99.0, sma20=100.0, sma50=100.0, rsi14=60.0)
    assert _trend_pullback(equal_mas) is None
    at_sma50 = SwingMetrics(close=100.0, sma20=98.0, sma50=100.0, rsi14=60.0)
    assert _trend_pullback(at_sma50) is None
    boundary = 102.0 / PULLBACK_TOL
    at_edge = SwingMetrics(close=boundary, sma20=102.0, sma50=110.0, rsi14=60.0)
    assert _trend_pullback(at_edge) is not None
    assert _trend_pullback(replace(SHORT_BASE, rsi14=45.0)) is not None
    assert _trend_pullback(replace(SHORT_BASE, rsi14=70.0)) is not None
    assert _trend_pullback(replace(SHORT_BASE, rsi14=44.9)) is None
    assert _trend_pullback(replace(SHORT_BASE, rsi14=70.1)) is None
    # SHORT 条件链是 and：单个条件不成立时不能被 `or` 放过
    too_deep = SwingMetrics(close=96.0, sma20=99.0, sma50=100.0, rsi14=60.0)
    assert _trend_pullback(too_deep) is None
    above_sma50 = SwingMetrics(close=101.0, sma20=99.0, sma50=100.0, rsi14=60.0)
    assert _trend_pullback(above_sma50) is None


def test_donchian_breakout_exact_and_boundaries() -> None:
    """唐奇安突破：整对象（名字/方向/文案）+ 贴边不算破 + 缺通道不判。"""
    assert _donchian_breakout(
        SwingMetrics(close=101.0, donchian_high=100.0, donchian_low=95.0)
    ) == SetupHit("DONCHIAN_BREAKOUT", "LONG", "收盘突破前 20 日高点 100.00")
    assert _donchian_breakout(
        SwingMetrics(close=90.0, donchian_high=100.0, donchian_low=95.0)
    ) == SetupHit("DONCHIAN_BREAKOUT", "SHORT", "收盘跌破前 20 日低点 95.00")
    assert (
        _donchian_breakout(
            SwingMetrics(close=100.0, donchian_high=100.0, donchian_low=95.0)
        )
        is None
    )
    assert (
        _donchian_breakout(
            SwingMetrics(close=95.0, donchian_high=100.0, donchian_low=95.0)
        )
        is None
    )
    assert _donchian_breakout(SwingMetrics(close=90.0)) is None
    assert _donchian_breakout(SwingMetrics(close=99.0, donchian_high=100.0)) is None


def test_rsi2_reversion_boundaries() -> None:
    """RSI2 均值回归：边界（10 / 90 / close == SMA200）与缺项。"""
    assert (
        _rsi2_reversion(SwingMetrics(close=101.0, rsi2=5.0, sma200=100.0)) is not None
    )
    assert (
        _rsi2_reversion(SwingMetrics(close=99.0, rsi2=95.0, sma200=100.0)) is not None
    )
    assert _rsi2_reversion(SwingMetrics(close=101.0, rsi2=10.0, sma200=100.0)) is None
    assert _rsi2_reversion(SwingMetrics(close=100.0, rsi2=5.0, sma200=100.0)) is None
    assert _rsi2_reversion(SwingMetrics(close=99.0, rsi2=90.0, sma200=100.0)) is None
    assert _rsi2_reversion(SwingMetrics(close=100.0, rsi2=95.0, sma200=100.0)) is None
    assert _rsi2_reversion(SwingMetrics(close=101.0, rsi2=5.0)) is None
    assert _rsi2_reversion(SwingMetrics(close=101.0, sma200=100.0)) is None


def test_squeeze_breakout_exact_and_boundaries() -> None:
    """压缩突破：整对象（多/空）+ 分位贴阈值 + 贴通道 + 三缺一。"""
    thresholds = DEFAULT_THRESHOLDS
    long_hit = SetupHit("SQUEEZE_BREAKOUT", "LONG", "BBW 分位 1.0 且上破 100.00")
    short_hit = SetupHit("SQUEEZE_BREAKOUT", "SHORT", "BBW 分位 1.0 且跌破 95.00")
    base = {"donchian_high": 100.0, "donchian_low": 95.0, "compression_percentile": 1.0}
    assert _squeeze_breakout(SwingMetrics(close=101.0, **base), thresholds) == long_hit
    assert _squeeze_breakout(SwingMetrics(close=90.0, **base), thresholds) == short_hit
    at_threshold = replace(
        SwingMetrics(close=101.0, **base),
        compression_percentile=thresholds.fragility_compression_below,
    )
    assert _squeeze_breakout(at_threshold, thresholds) is not None
    assert (
        _squeeze_breakout(replace(SwingMetrics(close=100.0, **base)), thresholds)
        is None
    )
    assert (
        _squeeze_breakout(replace(SwingMetrics(close=95.0, **base)), thresholds) is None
    )
    no_high = SwingMetrics(close=101.0, donchian_low=95.0, compression_percentile=1.0)
    assert _squeeze_breakout(no_high, thresholds) is None
    no_low = SwingMetrics(close=101.0, donchian_high=100.0, compression_percentile=1.0)
    assert _squeeze_breakout(no_low, thresholds) is None
    no_percentile = SwingMetrics(close=101.0, donchian_high=100.0, donchian_low=95.0)
    assert _squeeze_breakout(no_percentile, thresholds) is None


def test_small_positive_prices_are_accepted() -> None:
    """0 < close ≤ 1 也算正价（``<= 0`` 写成 ``<= 1`` 会误报）。"""
    metrics = swing_metrics(bars([0.5, 0.6]))

    assert metrics.close == pytest.approx(0.6)
