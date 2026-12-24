"""卡 9-44 C 段：`services.anchor_calibration` —— 只在品类内按**可观测**信号调整秩（R1/R2/R3）。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import anchor_calibration as ac
from structure_sentinel.services import anchor_table as at

ASSET_CLASSES: tuple[str, ...] = ("CRYPTO", "US_STOCK", "COMMODITY", "METAL")


def _calm_observables(asset_class: str) -> dict[str, Any]:
    """两条规则都**不触发**的观测量（按表里的 observable 名构造）。"""
    block = at.calibration_of(asset_class)
    observables: dict[str, Any] = {}
    for rule in block.values():
        threshold = rule["threshold"]
        observables[str(rule["observable"])] = (
            "BACKWARDATION" if isinstance(threshold, str) else 0.0
        )
    return observables


def test_promote_last_rotates_tail_to_front() -> None:
    """「上调」= 把该层**末位**（战术/动量锚）提到最前。"""
    assert ac.promote_last(("a", "b", "c")) == ("c", "a", "b")
    assert ac.promote_last(("a", "b")) == ("b", "a")
    assert ac.promote_last(("a",)) == ("a",)
    assert ac.promote_last(()) == ()


def test_l0_tactical_and_l4_momentum_are_last() -> None:
    """约定钉住：`L0` 末位=战术锚、`L4` 末位=动量锚（否则「上调末位」就不是上调战术/动量）。"""
    expected_tail: dict[str, tuple[str, str]] = {
        "CRYPTO": ("usd_rates_event_transmission", "funding_rate_open_interest"),
        "US_STOCK": ("gex_market_maker_hedging", "gex_and_leveraged_etf"),
        "COMMODITY": ("front_month_carry", "cta_trend_following"),
        "METAL": ("momentum_gram", "gram_momentum"),
    }
    for asset_class in ASSET_CLASSES:
        l0 = at.rank_of(asset_class, at.LAYER_L0)
        l4 = at.rank_of(asset_class, at.LAYER_L4)
        assert (l0[-1], l4[-1]) == expected_tail[asset_class], asset_class


def test_observable_thresholds_drive_calibration() -> None:
    """R1/R2 都由表里的**可观测阈值**驱动：不触发 → 秩不变；触发 → 对应层末位提到最前。"""
    calm = ac.evaluate("CRYPTO", _calm_observables("CRYPTO"))
    assert not calm.triggered
    assert calm.ranks == {
        layer: at.rank_of("CRYPTO", layer) for layer in at.clean_layers()
    }

    fired = ac.evaluate(
        "CRYPTO",
        {"basis_annualized_minus_risk_free": -0.02, "funding_rate_percentile": 97.0},
    )
    assert fired.falsification_triggered and fired.momentum_extreme
    assert fired.ranks[at.LAYER_L0][0] == "usd_rates_event_transmission"
    assert fired.ranks[at.LAYER_L4][0] == "funding_rate_open_interest"


def test_momentum_only_promotes_l4() -> None:
    """只触发 R2（动量极端）：只动 L4，L0/L3.5/L5 秩不变。"""
    result = ac.evaluate(
        "US_STOCK",
        {"passive_net_flow_trailing_12m": 1.0, "gex_percentile": 95.0},
    )

    assert result.momentum_extreme and not result.falsification_triggered
    assert result.ranks[at.LAYER_L4][0] == "gex_and_leveraged_etf"
    assert result.ranks[at.LAYER_L0] == at.rank_of("US_STOCK", at.LAYER_L0)


def test_eq_rule_uses_curve_shape_string() -> None:
    """期货的证伪是**形态比较**（`eq CONTANGO`）：维持 BACKWARDATION 不触发，翻 Contango 触发。"""
    held = ac.evaluate(
        "COMMODITY",
        {"curve_shape": "BACKWARDATION", "cta_positioning_percentile": 10.0},
    )
    flipped = ac.evaluate(
        "COMMODITY", {"curve_shape": "CONTANGO", "cta_positioning_percentile": 10.0}
    )

    assert not held.falsification_triggered
    assert flipped.falsification_triggered
    assert flipped.ranks[at.LAYER_L0][0] == "front_month_carry"


def test_missing_observable_raises() -> None:
    """观测量缺失 → 显式报错（不猜「大概没触发」）。"""
    with pytest.raises(
        SnapshotValidationError, match=r"anchor_calibration\.observable"
    ):
        ac.evaluate("CRYPTO", {"basis_annualized_minus_risk_free": -0.02})


def test_non_numeric_observable_raises() -> None:
    """数值型规则收到非数值 → 显式报错（不静默当 0）。"""
    with pytest.raises(
        SnapshotValidationError, match=r"anchor_calibration\.observable"
    ):
        ac.evaluate(
            "CRYPTO",
            {
                "basis_annualized_minus_risk_free": "n/a",
                "funding_rate_percentile": 10.0,
            },
        )


def test_cross_class_comparison_is_impossible() -> None:
    """R3：`evaluate` 只接一个品类（物理上不能跨品类比秩）；结果里只有该品类自己的层。"""
    result = ac.evaluate("METAL", _calm_observables("METAL"))

    assert result.asset_class == "METAL"
    assert set(result.ranks) == set(at.clean_layers())
    assert all(not isinstance(keys, Mapping) for keys in result.ranks.values())
