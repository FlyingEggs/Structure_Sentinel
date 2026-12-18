"""卡 8-6：燃料形态 / 基本面锚 / 螺旋输入的契约与默认值（零行为变更）。"""

from __future__ import annotations

from structure_sentinel.models.analysis import FuelStructure
from structure_sentinel.models.contracts import EngineInput
from structure_sentinel.models.market import (
    FUEL_TYPE_UNKNOWN,
    FUEL_TYPES,
    FragilityInput,
    FundamentalAnchor,
    LiquidationZone,
    MarketSnapshot,
)

AS_OF = "2025-12-10T20:30:00Z"
PRICE = 100.0
VALUATION_PERCENTILE = 72.0
DISPERSION = 0.35


def _snapshot() -> MarketSnapshot:
    return MarketSnapshot(as_of=AS_OF, price=PRICE)


def test_fuel_type_enum_is_exactly_five_states() -> None:
    """燃料形态恰好五态：UNKNOWN + 四种形态（顺序也钉死，快照/日志会照此输出）。"""
    assert FUEL_TYPES == (
        "UNKNOWN",
        "FORCED_LIQUIDATION",
        "GAMMA_HEDGE",
        "SEAT_SQUEEZE",
        "PASSIVE_FLOW",
    )
    assert FUEL_TYPE_UNKNOWN == "UNKNOWN"


def test_zone_defaults_to_unknown_fuel_type() -> None:
    """缺省 = UNKNOWN（未标注），绝不用任一形态冒充默认。"""
    zone = LiquidationZone(price=PRICE, notional_usd=1.0, side="long")

    assert zone.fuel_type == FUEL_TYPE_UNKNOWN


def test_zone_accepts_each_fuel_type() -> None:
    """五种形态都能落在 zone 上（Literal 可赋值性 + 值原样保留）。"""
    for fuel_type in FUEL_TYPES:
        zone = LiquidationZone(
            price=PRICE, notional_usd=1.0, side="long", fuel_type=fuel_type
        )

        assert zone.fuel_type == fuel_type


def test_fuel_structure_defaults_to_unknown_fuel_type() -> None:
    """FuelStructure 的带默认字段：既有构造方式（不传 fuel_type）保持兼容。"""
    structure = FuelStructure(
        nearest_above=None,
        nearest_below=None,
        zones=(),
        unconsumed_above_usd=0.0,
        unconsumed_below_usd=0.0,
        asymmetry_ratio=None,
        notes=(),
    )

    assert structure.fuel_type == FUEL_TYPE_UNKNOWN


def test_fragility_spiral_trigger_defaults_to_none() -> None:
    """spiral_trigger 缺省 None（没测）；None / True / False 三态都要能表达。"""
    assert FragilityInput().spiral_trigger is None
    assert FragilityInput(spiral_trigger=True).spiral_trigger is True
    assert FragilityInput(spiral_trigger=False).spiral_trigger is False


def test_fundamental_anchor_defaults_are_all_none() -> None:
    """基本面锚缺省全部 None（缺项 = 不判，禁止 0/50 冒充中性）。"""
    anchor = FundamentalAnchor()

    assert anchor == FundamentalAnchor(
        valuation_percentile=None,
        earnings_revision_direction=None,
        analyst_target_dispersion=None,
        cash_flow_visibility=None,
    )


def test_fundamental_anchor_keeps_explicit_values() -> None:
    """显式填写的四个字段必须原样保留（含分位 0–100 口径）。"""
    anchor = FundamentalAnchor(
        valuation_percentile=VALUATION_PERCENTILE,
        earnings_revision_direction="DOWN",
        analyst_target_dispersion=DISPERSION,
        cash_flow_visibility="LOW",
    )

    assert anchor.valuation_percentile == VALUATION_PERCENTILE
    assert anchor.earnings_revision_direction == "DOWN"
    assert anchor.analyst_target_dispersion == DISPERSION
    assert anchor.cash_flow_visibility == "LOW"


def test_engine_input_anchor_defaults_to_none_and_accepts_value() -> None:
    """EngineInput 组合式扩展：不传 = None（向后兼容），传了原样保留。"""
    plain = EngineInput(market=_snapshot())
    anchored = EngineInput(market=_snapshot(), fundamental_anchor=FundamentalAnchor())

    assert plain.fundamental_anchor is None
    assert anchored.fundamental_anchor == FundamentalAnchor()
