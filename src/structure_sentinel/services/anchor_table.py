"""卡 9-44：四类资产的**定价锚点秩表**（判定层；引擎可依赖，本模块不得反向 import engine）。

口径（用户 2026-12-23 的框架 + 三处核实修正）：

- 共享的是**字段名**（L0 / L3.5 / L4 / L5），差异在**品类内秩**：表里只存「锚 key 的有序列表」，
  `index 0` 即 `#1`（**不存浮点权重** —— 避免伪精确，跨品类秩不可比较）；
- 表在 `data/anchors/anchor_weight_table.json`（**JSON 不是 YAML**：仓里依赖只有 httpx，不引 PyYAML，D1）；
- 引擎只问「本品类该层秩最高的锚是哪个」（`primary_anchor`），**不读品种名、不按 asset_class 分支**（D4）。

不许猜：未知品类 / 未知层 → ``DataSourceError``。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, NoReturn

from structure_sentinel.models.errors import SnapshotValidationError

WHERE = "anchor_table"


def _fail(code: str, detail: str) -> NoReturn:
    """统一报错（`models.errors` 的领域异常 —— **不得** import `services.sources`，否则
    `backtest → engine → anchor_table → sources` 会撞 import-linter「回测不得依赖数据层」）。"""
    raise SnapshotValidationError(f"{WHERE}.{code}", detail)


TABLE_RELATIVE = Path("data/anchors/anchor_weight_table.json")
REPO_ROOT_DEPTH = 3
LAYER_L0 = "L0"
LAYER_L3_5 = "L3_5"
LAYER_L4 = "L4"
LAYER_L5 = "L5"
ANCHOR_KEY_SEPARATOR = "_"
UNKNOWN_ANCHOR = "UNKNOWN"


def clean_layers() -> tuple[str, ...]:
    """四层的固定顺序（`L0 / L3_5 / L4 / L5`）—— 校准与呈现都按这个序走。"""
    return (LAYER_L0, LAYER_L3_5, LAYER_L4, LAYER_L5)


def default_table_path() -> Path:
    """仓库根（`src/structure_sentinel/services/anchor_table.py` 往上 3 层）下的表。"""
    return Path(__file__).resolve().parents[REPO_ROOT_DEPTH] / TABLE_RELATIVE


def load_table(path: Path | None = None) -> Mapping[str, Any]:
    """读表；文件缺失 / 坏 JSON / 顶层不是对象 → ``SnapshotValidationError``。"""
    target = default_table_path() if path is None else path
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except OSError as exc:
        _fail("table", f"无法读取 {target}：{exc}")
    except json.JSONDecodeError as exc:
        _fail("table", f"JSON 解析失败：{exc}")
    if not isinstance(raw, Mapping):
        _fail("table", "顶层必须是 JSON 对象")
    return raw


def _class_block(table: Mapping[str, Any], asset_class: str) -> Mapping[str, Any]:
    classes = table.get("asset_classes")
    if not isinstance(classes, Mapping):
        _fail("asset_classes", "必须是 JSON 对象")
    block = classes.get(asset_class)
    if not isinstance(block, Mapping):
        _fail("asset_class", f"未登记：{asset_class}")
    return block


def rank_of(
    asset_class: str, layer: str, *, table: Mapping[str, Any] | None = None
) -> tuple[str, ...]:
    """该品类该层的锚 key，按秩升序（`[0]` 为 #1）；层未登记 → ``DataSourceError``。"""
    resolved = load_table() if table is None else table
    anchors = _class_block(resolved, asset_class).get("anchors")
    if not isinstance(anchors, Mapping):
        _fail("anchors", "必须是 JSON 对象")
    keys = anchors.get(layer)
    if not isinstance(keys, list) or not keys:
        _fail("layer", f"未登记：{asset_class}/{layer}")
    return tuple(str(key) for key in keys)


def primary_anchor(
    asset_class: str, layer: str, *, table: Mapping[str, Any] | None = None
) -> str:
    """**秩 #1** 的锚 key —— 引擎只读它（不读品种名、不按 asset_class 分支）。"""
    return rank_of(asset_class, layer, table=table)[0]


def primary_anchor_or_unknown(
    asset_class: str, layer: str, *, table: Mapping[str, Any] | None = None
) -> str:
    """引擎用的安全版：表里没有该品类/该层 → ``"UNKNOWN"``（未登记不阻断流水线，也不编锚）。"""
    try:
        return primary_anchor(asset_class, layer, table=table)
    except SnapshotValidationError:
        return UNKNOWN_ANCHOR


def flag_of(
    asset_class: str, key: str, *, table: Mapping[str, Any] | None = None
) -> str | None:
    """锚的状态标记（`decayed` / `triggered` / `not_triggered`）；未登记 → ``None``。"""
    resolved = load_table() if table is None else table
    flags = _class_block(resolved, asset_class).get("flags")
    if not isinstance(flags, Mapping):
        return None
    value = flags.get(key)
    return None if value is None else str(value)


def calibration_of(
    asset_class: str, *, table: Mapping[str, Any] | None = None
) -> Mapping[str, Any]:
    """该品类的动态校准块（`falsification` / `momentum_extreme`），每项都带可观测 `observable`。"""
    resolved = load_table() if table is None else table
    block = _class_block(resolved, asset_class).get("calibration")
    if not isinstance(block, Mapping):
        _fail("calibration", f"未登记：{asset_class}")
    return block


__all__ = [
    "LAYER_L0",
    "LAYER_L3_5",
    "LAYER_L4",
    "LAYER_L5",
    "UNKNOWN_ANCHOR",
    "calibration_of",
    "clean_layers",
    "default_table_path",
    "flag_of",
    "load_table",
    "primary_anchor",
    "primary_anchor_or_unknown",
    "rank_of",
]
