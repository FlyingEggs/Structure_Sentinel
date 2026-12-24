"""卡 9-44：`services.anchor_table` —— 品类内『秩』权重表（JSON）+ 查询（引擎只读秩 #1）。"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import anchor_table as at

ASSET_CLASSES: tuple[str, ...] = ("CRYPTO", "US_STOCK", "COMMODITY", "METAL")
LAYERS: tuple[str, ...] = (at.LAYER_L0, at.LAYER_L3_5, at.LAYER_L4, at.LAYER_L5)
ORDINAL_RANK = 3  # 表里每层最多 3 个锚（序数 1/2/3，不许浮点权重）
INSTRUMENT_TOKENS: tuple[str, ...] = (
    "btc",
    "eth",
    "nvda",
    "aapl",
    "rb",
    "hc",
    "xau",
    "gold",
)


def _table() -> Mapping[str, Any]:
    return at.load_table()


def test_rank_values_are_ordinal_lists() -> None:
    """每层必须是**有序锚 key 列表**（`[0]` 即 #1、长度 ≤ 3）；**不许出现数值/浮点权重**。"""
    table = _table()
    classes = table["asset_classes"]

    for asset_class in ASSET_CLASSES:
        anchors = classes[asset_class]["anchors"]
        for layer in LAYERS:
            keys = at.rank_of(asset_class, layer, table=table)
            assert 1 <= len(keys) <= ORDINAL_RANK, f"{asset_class}/{layer}"
            for key in keys:
                assert isinstance(key, str), f"{asset_class}/{layer} 出现非字符串秩"
                assert key.islower(), (
                    f"{asset_class}/{layer} 的 key 不是小写下划线：{key}"
                )
            assert anchors[layer] == list(keys)
            assert len(set(keys)) == len(keys), f"{asset_class}/{layer} 秩重复"


def test_table_has_no_instrument_names() -> None:
    """表里只允许品类标识与锚 key —— **不得出现品种名/代码**（Greptile 跨卡视角的守卫）。"""
    table = _table()

    assert tuple(table["asset_classes"]) == ASSET_CLASSES
    text = json.dumps(table["asset_classes"], ensure_ascii=False).lower()
    for token in INSTRUMENT_TOKENS:
        assert f'"{token}"' not in text, f"表里出现品种名：{token}"


def test_three_corrections_are_encoded() -> None:
    """三处外网核实修正必须落进表：CME 份额非垄断 / 央行购金=支撑底 / 币圈基差退出**已发生**。"""
    table = _table()

    # ① CME 与基差套利留存并列在 L0（不是「CME 垄断」的单锚）
    crypto_l0 = at.rank_of("CRYPTO", at.LAYER_L0, table=table)
    assert "cme_share" in crypto_l0
    assert "basis_carry_retention" in crypto_l0
    assert table["evidence_notes"]["cme_information_share"] == pytest.approx(0.539)
    assert table["evidence_notes"]["offshore_information_share"] == pytest.approx(0.46)
    # ③ 基差套利退出是**已发生**（decayed），基差<无风险利率是 **triggered**
    assert at.flag_of("CRYPTO", "basis_carry_retention", table=table) == "decayed"
    assert at.flag_of("CRYPTO", "basis_below_risk_free", table=table) == "triggered"
    # ② 黄金 L0 方向锚 = 期限溢价/财政信用；央行购金只在 L3.5（支撑底）
    metal_l0 = at.rank_of("METAL", at.LAYER_L0, table=table)
    assert metal_l0[0] == "term_premium_fiscal_credit"
    assert "cb_gold_buying" not in metal_l0
    assert "cb_gold_buying" in at.rank_of("METAL", at.LAYER_L3_5, table=table)
    assert table["evidence_notes"]["gold_real_rate_r2_2022_plus"] == pytest.approx(0.16)


def test_primary_anchor_is_rank_one() -> None:
    """`primary_anchor` 就是该层秩 #1；它是引擎唯一要读的锚（不读品种名）。"""
    assert at.primary_anchor("COMMODITY", at.LAYER_L0) == "term_structure_slope"
    assert at.primary_anchor("US_STOCK", at.LAYER_L0) == "structural_liquidity"


def test_missing_class_raises() -> None:
    """未登记品类 / 未登记层 → 显式报错（不猜默认锚）。"""
    with pytest.raises(
        SnapshotValidationError, match=r"anchor_table\.asset_class: 未登记：BOND"
    ):
        at.primary_anchor("BOND", at.LAYER_L0)
    with pytest.raises(
        SnapshotValidationError, match=r"anchor_table\.layer: 未登记：CRYPTO/L9"
    ):
        at.rank_of("CRYPTO", "L9")


def test_calibration_thresholds_are_observables() -> None:
    """每条校准规则都带**可观测** `observable`（禁主观量）与合法比较符。"""
    for asset_class in ASSET_CLASSES:
        block = at.calibration_of(asset_class)
        for name in ("falsification", "momentum_extreme"):
            rule = block[name]
            observable = str(rule["observable"])
            assert "narrative" not in observable and "subjective" not in observable
            assert rule["op"] in {"lt", "gt", "eq", "ge", "le"}
            assert rule["status"] in {"triggered", "not_triggered"}


def test_broken_table_raises(tmp_path: Path) -> None:
    """坏表（缺文件 / 坏 JSON / 顶层不是对象）→ `SnapshotValidationError`（不静默回默认）。"""
    with pytest.raises(SnapshotValidationError, match=r"anchor_table\.table: 无法读取"):
        at.load_table(tmp_path / "nope.json")
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(
        SnapshotValidationError, match=r"anchor_table\.table: JSON 解析失败"
    ):
        at.load_table(broken)
    array = tmp_path / "array.json"
    array.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(
        SnapshotValidationError, match=r"anchor_table\.table: 顶层必须是 JSON 对象"
    ):
        at.load_table(array)
