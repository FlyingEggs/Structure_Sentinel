"""卡 9-44 D 段：`scripts/anchor_table_guard.py` —— 锚点表四条 CI 约束（离线，只读文件）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from scripts import anchor_table_guard as guard


def _table() -> dict[str, Any]:
    return cast(
        "dict[str, Any]", json.loads(guard.TABLE_PATH.read_text(encoding="utf-8"))
    )


def test_real_table_passes_all_four_checks() -> None:
    """仓库里的表 + 当前引擎必须直接过守卫（退出码 0）。"""
    assert guard.main([]) == 0


def test_float_weight_is_rejected() -> None:
    """把秩写成浮点权重（0.8）必须被抓（D2：只允许序数有序列表）。"""
    table = _table()
    table["asset_classes"]["CRYPTO"]["anchors"]["L0"] = [0.8, "cme_share"]

    problems = guard.check_classes(table)

    assert any("禁浮点权重" in item for item in problems)


def test_instrument_name_is_rejected() -> None:
    """表里出现品种名/代码（`btc`）必须被抓（D3）。"""
    table = _table()
    table["asset_classes"]["CRYPTO"]["anchors"]["L1"] = ["btc"]

    problems = guard.check_instrument_names(table)

    assert any("btc" in item for item in problems)


def test_subjective_threshold_is_rejected() -> None:
    """`observable` 写成主观量（narrative_strength）必须被抓（D5）。"""
    table = _table()
    table["asset_classes"]["METAL"]["calibration"]["falsification"]["observable"] = (
        "narrative_strength"
    )

    problems = guard.check_calibration(table)

    assert any("主观量" in item for item in problems)


def test_engine_branch_is_rejected(tmp_path: Path) -> None:
    """引擎里出现 `asset_class ==` 必须被抓（D4：品类差异只走查表）。"""
    engine = tmp_path / "engine"
    engine.mkdir()
    (engine / "layers.py").write_text(
        "def f(asset_class):\n    return 1 if asset_class == 'CRYPTO' else 2\n",
        encoding="utf-8",
    )

    problems = guard.check_engine_has_no_branch(engine)

    assert len(problems) == 1
    assert "asset_class ==" in problems[0]
