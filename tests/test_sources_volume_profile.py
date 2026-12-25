"""卡 7-2 Phase 2：成交密集区（volume profile）分桶口径与"拿不到就说拿不到"。

口径盯死三件事：
1. 桶 = 价格区间等宽切分，桶内累加"成交额"（量 × 典型价），不是成交笔数；
2. 桶中心高于现价记为上方（``short``），低于现价记为下方（``long``）；
3. 数据不足（可用 K 线少于 bins、价格区间退化）→ 返回空，**不硬造** zone。
"""

from __future__ import annotations

from typing import Any

import pytest

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import LiquidationZone, ZoneSide
from structure_sentinel.services.sources.volume_profile import (
    _decayed_ratio,
    build_zones,
)

PRICE = 105.0
BINS = 4
LOOKBACK = 10
# 四根 K 线共同定义价格区间 [100, 120]，bins=4 → 每桶宽 5
WIDE_BARS: tuple[PriceBar, ...] = (
    PriceBar(close=102.0, volume=10.0, high=110.0, low=100.0),  # 典型价 104 → 桶 0
    PriceBar(close=103.0, volume=1.0, high=106.0, low=100.0),  # 典型价 103 → 桶 0
    PriceBar(close=103.0, volume=2.0, high=115.0, low=100.0),  # 典型价 106 → 桶 1
    PriceBar(close=116.0, volume=5.0, high=120.0, low=112.0),  # 典型价 116 → 桶 3
)
BIN0_CENTER = 102.5
BIN1_CENTER = 107.5
BIN2_CENTER = 112.5
BIN3_CENTER = 117.5


def _profile(zone_price: float, notional: float, side: ZoneSide) -> LiquidationZone:
    """期望值：自报来源与质量是硬要求，所以直接构造完整对象比对。"""
    return LiquidationZone(
        price=zone_price,
        notional_usd=notional,
        side=side,
        quality="MEDIUM",
        source="volume_profile",
    )


def test_buckets_carry_turnover_and_self_declared_source() -> None:
    """桶内累加成交额（量 × 典型价），且每个 zone 自报代理来源与质量（关掉衰减看纯分桶）。"""
    zones = build_zones(
        WIDE_BARS, PRICE, bins=BINS, lookback_bars=LOOKBACK, decay_half_life_bars=0
    )

    assert zones == (
        _profile(BIN0_CENTER, 1143.0, "long"),
        _profile(BIN1_CENTER, 212.0, "short"),
        _profile(BIN3_CENTER, 580.0, "short"),
    )


def test_zones_are_sorted_by_price() -> None:
    """输出按价格升序：调用方不该依赖桶的遍历顺序。"""
    zones = build_zones(WIDE_BARS, PRICE, bins=BINS, lookback_bars=LOOKBACK)

    assert [zone.price for zone in zones] == sorted(zone.price for zone in zones)


def test_empty_bucket_is_dropped() -> None:
    """没人成交的桶不出现在结果里（零成交额不是燃料）。"""
    zones = build_zones(WIDE_BARS, PRICE, bins=BINS, lookback_bars=LOOKBACK)

    assert BIN2_CENTER not in {zone.price for zone in zones}


def test_high_edge_is_clamped_into_last_bucket() -> None:
    """典型价正好等于最高价时夹进最后一桶，不能越界。"""
    bars = (*WIDE_BARS, PriceBar(close=120.0, volume=1.0, high=120.0, low=120.0))

    zones = build_zones(bars, PRICE, bins=BINS, lookback_bars=LOOKBACK)

    assert zones[-1] == _profile(BIN3_CENTER, 700.0, "short")


def test_bucket_at_price_is_below_side() -> None:
    """桶中心正好等于现价时归为下方（``long``），不出现第三态。"""
    bars = (PriceBar(close=100.0, volume=1.0, high=110.0, low=90.0),)

    zones = build_zones(bars, 100.0, bins=1, lookback_bars=LOOKBACK)

    assert zones == (_profile(100.0, 100.0, "long"),)


@pytest.mark.parametrize(
    ("lookback", "expected"),
    [
        (1, _profile(120.0, 1200.0, "short")),
        (2, _profile(160.0, 201_200.0, "short")),
    ],
)
def test_lookback_window_keeps_only_recent_bars(
    lookback: int, expected: LiquidationZone
) -> None:
    """只统计最近 ``lookback_bars`` 根：窗口外的成交不算燃料。"""
    bars = (
        PriceBar(close=200.0, volume=1000.0, high=210.0, low=190.0),
        PriceBar(close=120.0, volume=10.0, high=130.0, low=110.0),
    )

    zones = build_zones(bars, PRICE, bins=1, lookback_bars=lookback)

    assert zones == (expected,)


def test_too_few_bars_returns_empty() -> None:
    """可用 K 线少于 bins 根 → 空（不拿少量样本硬凑分布）。"""
    assert build_zones(WIDE_BARS[:2], PRICE, bins=3, lookback_bars=LOOKBACK) == ()


def test_empty_bars_returns_empty() -> None:
    """没有 K 线就是没有燃料，不许编。"""
    assert build_zones((), PRICE, bins=1, lookback_bars=LOOKBACK) == ()


def test_flat_range_returns_empty() -> None:
    """高低点相同（区间退化）→ 无法分桶，返回空而不是除零。"""
    bars = tuple(
        PriceBar(close=100.0, volume=1.0, high=100.0, low=100.0) for _ in range(3)
    )

    assert build_zones(bars, PRICE, bins=3, lookback_bars=LOOKBACK) == ()


def test_bars_without_high_low_are_skipped() -> None:
    """缺 high/low 的 K 线不能参与分桶（不猜价格区间）。"""
    bars = tuple(PriceBar(close=100.0, volume=1.0) for _ in range(3))

    assert build_zones(bars, PRICE, bins=1, lookback_bars=LOOKBACK) == ()


def test_non_positive_volume_is_ignored() -> None:
    """零成交量不贡献燃料（避免用 0 成交造出一道假墙）。"""
    bars = (
        PriceBar(close=100.0, volume=0.0, high=100.0, low=100.0),
        PriceBar(close=120.0, volume=2.0, high=125.0, low=115.0),
    )

    zones = build_zones(bars, PRICE, bins=1, lookback_bars=LOOKBACK)

    assert zones == (_profile(112.5, 240.0, "short"),)


@pytest.mark.parametrize("missing", ["high", "low"])
def test_half_missing_bar_is_skipped_but_scan_continues(missing: str) -> None:
    """只有一半字段缺失也要跳过，**且不能中断后续 K 线**（`continue` 不是 `break`）。"""
    broken = (
        PriceBar(close=100.0, volume=9.0, high=None, low=100.0)
        if missing == "high"
        else PriceBar(close=100.0, volume=9.0, high=100.0, low=None)
    )

    zones = build_zones(
        (broken, *WIDE_BARS),
        PRICE,
        bins=BINS,
        lookback_bars=LOOKBACK,
        decay_half_life_bars=0,
    )

    assert zones == (
        _profile(BIN0_CENTER, 1143.0, "long"),
        _profile(BIN1_CENTER, 212.0, "short"),
        _profile(BIN3_CENTER, 580.0, "short"),
    )


def test_negative_volume_is_ignored() -> None:
    """负成交量按 0 处理：它不能从同一桶里"扣掉"别人的成交额。"""
    bars = (
        PriceBar(close=120.0, volume=10.0, high=125.0, low=115.0),
        PriceBar(close=120.0, volume=-4.0, high=125.0, low=115.0),
    )

    zones = build_zones(
        bars, PRICE, bins=1, lookback_bars=LOOKBACK, decay_half_life_bars=0
    )

    assert zones == (_profile(120.0, 1200.0, "short"),)


# ---------------------------------------------- 卡 9-51：时间衰减（D 提醒落地）

# WIDE_BARS 里各桶「最后一次被成交」的下标：桶 0 → 1、桶 1 → 2、桶 3 → 3（共 4 根）
DECAY_AGES = (2, 1, 0)
# 桶 0 的成交额（量 × 典型价）与「刚衰减一点点」的上界（半衰期 48 根时 ≈ 2.8%）
BIN0_TURNOVER = 1143.0
DECAY_TAIL_LIMIT = 0.1


def test_decay_is_on_by_default() -> None:
    """卡 9-52 D4：**代理口径默认打开衰减**（半衰期 48 根）——旧的桶被折价，刚成交的桶不折。"""
    zones = build_zones(WIDE_BARS, PRICE, bins=BINS, lookback_bars=LOOKBACK)

    oldest, middle, newest = (zone.consumed_ratio for zone in zones)
    assert 0.0 < oldest < DECAY_TAIL_LIMIT
    assert 0.0 < middle < oldest
    assert newest == 0.0
    assert zones[0].remaining_usd < BIN0_TURNOVER


def test_decay_can_be_switched_off_explicitly() -> None:
    """``decay_half_life_bars=0`` 回到 9-51 之前的口径（``consumed_ratio`` 恒 0）。"""
    zones = build_zones(
        WIDE_BARS, PRICE, bins=BINS, lookback_bars=LOOKBACK, decay_half_life_bars=0
    )

    assert [zone.consumed_ratio for zone in zones] == [0.0, 0.0, 0.0]


@pytest.mark.parametrize(
    ("age", "expected"),
    [(0, 0.0), (1, 0.5), (2, 0.75)],
    ids=["fresh", "one-half-life", "two-half-lives"],
)
def test_decay_ratio_follows_half_life(age: int, expected: float) -> None:
    """半衰期 1 根时：刚成交 → 0；1 根前 → 0.5；2 根前 → 0.75（＝1−0.5^age）。"""
    assert _decayed_ratio(age, 1) == pytest.approx(expected)


def test_decay_lowers_remaining_usd_by_age() -> None:
    """打开衰减后：越久没成交的桶 ``consumed_ratio`` 越高 → ``remaining_usd`` 越低。"""
    zones = build_zones(
        WIDE_BARS, PRICE, bins=BINS, lookback_bars=LOOKBACK, decay_half_life_bars=1
    )

    assert [zone.consumed_ratio for zone in zones] == [
        pytest.approx(0.75),
        pytest.approx(0.5),
        pytest.approx(0.0),
    ]
    assert zones[0].remaining_usd == pytest.approx(1143.0 * 0.25)
    assert zones[2].remaining_usd == pytest.approx(580.0)


def test_negative_decay_half_life_is_rejected() -> None:
    with pytest.raises(SnapshotValidationError) as error:
        build_zones(
            WIDE_BARS, PRICE, bins=BINS, lookback_bars=LOOKBACK, decay_half_life_bars=-1
        )

    assert error.value.field == "volume_profile.decay_half_life_bars"


def test_volume_profile_zones_stay_unknown_fuel_type() -> None:
    """卡 8-8：成交密集区是代理、不是强平清算 ⇒ 形态必须保持 UNKNOWN（不冒充 FORCED_LIQUIDATION）。"""
    zones = build_zones(WIDE_BARS, PRICE, bins=BINS, lookback_bars=LOOKBACK)

    assert {zone.fuel_type for zone in zones} == {"UNKNOWN"}


@pytest.mark.parametrize(
    ("kwargs", "field"),
    [
        ({"bins": 0}, "volume_profile.bins"),
        ({"bins": -1}, "volume_profile.bins"),
        ({"lookback_bars": 0}, "volume_profile.lookback_bars"),
    ],
)
def test_invalid_shape_params_are_rejected(kwargs: dict[str, Any], field: str) -> None:
    """分桶参数必须为正整数（0 桶会除零）。"""
    with pytest.raises(SnapshotValidationError) as error:
        build_zones(WIDE_BARS, PRICE, **kwargs)

    assert error.value.field == field
    assert error.value.detail == "必须为正整数"


@pytest.mark.parametrize("price", [0.0, -1.0])
def test_non_positive_price_is_rejected(price: float) -> None:
    """现价必须为正：用它判断上下方，0 会让所有桶都"在上方"。"""
    with pytest.raises(SnapshotValidationError) as error:
        build_zones(WIDE_BARS, price, bins=BINS, lookback_bars=LOOKBACK)

    assert error.value.field == "volume_profile.price"
    assert error.value.detail == "必须为正数"


def test_tiny_turnover_still_becomes_a_zone() -> None:
    """成交额再小也是成交：不能被阈值悄悄吃掉（0.33 < 1 也要出现）。"""
    bars = (
        PriceBar(close=1.0, volume=0.5, high=1.0, low=0.0),
        PriceBar(close=1.0, volume=0.5, high=1.0, low=0.0),
    )

    zones = build_zones(bars, 0.5, bins=1, lookback_bars=LOOKBACK)

    assert len(zones) == 1
    assert zones[0].notional_usd == pytest.approx(2.0 / 3.0)


def test_sub_unit_price_is_accepted() -> None:
    """0 < 现价 < 1 必须合法：下界是 0，不是 1（否则低价币全被拒）。"""
    zones = build_zones(WIDE_BARS, 0.5, bins=BINS, lookback_bars=LOOKBACK)

    assert {zone.side for zone in zones} == {"short"}
