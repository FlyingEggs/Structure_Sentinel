"""卡 9-44 D 段：`anchor_weight_table.json` 的 CI 守卫（零依赖；只在本地读文件，不发网络）。

四条硬约束，任一条违反即退出码 1：

1. **禁品种名**：只允许品类标识 `CRYPTO / US_STOCK / COMMODITY / METAL`；
2. **禁浮点权重**：每层是「锚 key 的有序列表」（index 0 = #1，长度 ≤ 3），`anchors` 下不得出现数值；
3. **阈值可观测**：每条校准规则必须有 `observable`（含 `narrative` / `subjective` 一律判违规）与合法 `op`；
4. **引擎零品种分支**：`src/structure_sentinel/engine/**` 不允许出现 `asset_class ==`。

用法：``uv run python scripts/anchor_table_guard.py``（退出码 0/1，违规明细打到 stdout）。
"""

from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TABLE_PATH = ROOT / "data" / "anchors" / "anchor_weight_table.json"
ENGINE_DIR = ROOT / "src" / "structure_sentinel" / "engine"
ASSET_CLASSES: tuple[str, ...] = ("CRYPTO", "US_STOCK", "COMMODITY", "METAL")
LAYERS: tuple[str, ...] = ("L0", "L3_5", "L4", "L5")
MAX_RANKS = 3
ALLOWED_OPS: frozenset[str] = frozenset({"lt", "gt", "eq", "ge", "le"})
SUBJECTIVE_MARKERS: tuple[str, ...] = ("narrative", "subjective", "feeling")
INSTRUMENT_TOKENS: tuple[str, ...] = (
    "btc",
    "eth",
    "nvda",
    "aapl",
    "rb",
    "hc",
    "ag",
    "xau",
    "xag",
)
ENGINE_BRANCH_MARKER = "asset_class =="
CALIBRATION_RULES: tuple[str, ...] = ("falsification", "momentum_extreme")


def _number_in(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_layer_keys(asset_class: str, layer: str, keys: Any) -> list[str]:
    """单层的秩检查：非空字符串列表、长度 ≤ MAX_RANKS、小写下划线（禁数值权重）。"""
    if not isinstance(keys, list) or not keys:
        return [f"{asset_class}/{layer}: 必须是**有序锚 key 列表**（秩）"]
    problems: list[str] = []
    if len(keys) > MAX_RANKS:
        problems.append(
            f"{asset_class}/{layer}: 秩最多 {MAX_RANKS} 个，实得 {len(keys)}"
        )
    for key in keys:
        if not isinstance(key, str) or _number_in(key):
            problems.append(
                f"{asset_class}/{layer}: 出现非字符串秩（禁浮点权重）：{key!r}"
            )
        elif not key.islower():
            problems.append(f"{asset_class}/{layer}: 锚 key 必须小写下划线：{key!r}")
    return problems


def _check_anchor_block(asset_class: str, block: Any) -> list[str]:
    """单品类块：`anchors` 每层过 `_check_layer_keys`；层名必须在白名单。"""
    if not isinstance(block, Mapping):
        return [f"{asset_class}: 块必须是 JSON 对象"]
    anchors = block.get("anchors")
    if not isinstance(anchors, Mapping):
        return [f"{asset_class}: anchors 必须是 JSON 对象"]
    problems: list[str] = []
    for layer, keys in anchors.items():
        if layer not in LAYERS:
            problems.append(f"{asset_class}: 未登记的层 {layer}")
        problems.extend(_check_layer_keys(asset_class, layer, keys))
    return problems


def check_classes(table: Mapping[str, Any]) -> list[str]:
    """① 品类白名单 + ④ `anchors` 下不得出现数值（= 浮点/整数权重）。"""
    classes = table.get("asset_classes")
    if not isinstance(classes, Mapping):
        return ["asset_classes 必须是 JSON 对象"]
    problems: list[str] = []
    if tuple(classes) != ASSET_CLASSES:
        problems.append(
            f"asset_classes 必须恰为 {ASSET_CLASSES}，实得 {tuple(classes)}"
        )
    for asset_class, block in classes.items():
        problems.extend(_check_anchor_block(asset_class, block))
    return problems


def check_instrument_names(table: Mapping[str, Any]) -> list[str]:
    """② 表里禁品种名/代码（只看 `asset_classes` 段，`evidence_notes` 是事实出处不算）。"""
    text = json.dumps(table.get("asset_classes", {}), ensure_ascii=False).lower()
    return [
        f"表里出现品种名/代码：{token}"
        for token in INSTRUMENT_TOKENS
        if f'"{token}"' in text
    ]


def check_calibration(table: Mapping[str, Any]) -> list[str]:
    """③ 每条校准规则必须有可观测 `observable` 与合法 `op`（禁主观量）。"""
    problems: list[str] = []
    classes = table.get("asset_classes")
    if not isinstance(classes, Mapping):
        return problems
    for asset_class, block in classes.items():
        calibration = block.get("calibration") if isinstance(block, Mapping) else None
        if not isinstance(calibration, Mapping):
            problems.append(f"{asset_class}: 缺 calibration 段")
            continue
        for rule_name in CALIBRATION_RULES:
            rule = calibration.get(rule_name)
            if not isinstance(rule, Mapping):
                problems.append(f"{asset_class}: 缺校准规则 {rule_name}")
                continue
            observable = str(rule.get("observable", "")).lower()
            if not observable:
                problems.append(f"{asset_class}/{rule_name}: 缺 observable")
            if any(marker in observable for marker in SUBJECTIVE_MARKERS):
                problems.append(
                    f"{asset_class}/{rule_name}: 阈值是主观量（{observable}）"
                )
            if str(rule.get("op")) not in ALLOWED_OPS:
                problems.append(
                    f"{asset_class}/{rule_name}: op 不合法：{rule.get('op')!r}"
                )
    return problems


def check_engine_has_no_branch(engine_dir: Path = ENGINE_DIR) -> list[str]:
    """④ 引擎层不许出现 `asset_class ==`（品类差异必须走查表）。"""
    if not engine_dir.is_dir():
        return [f"引擎目录不存在：{engine_dir}"]
    hits: list[str] = []
    for path in sorted(engine_dir.rglob("*.py")):
        try:
            shown = path.relative_to(ROOT)
        except ValueError:
            shown = path
        for number, line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if ENGINE_BRANCH_MARKER in line:
                hits.append(f"{shown}:{number} 出现 `{ENGINE_BRANCH_MARKER}`")
    return hits


def main(argv: list[str] | None = None) -> int:
    """读表并跑四条约束；打印明细，返回 0/1。"""
    del argv  # 无参数：守卫本身不接受开关（避免被 CI 传参绕过）
    try:
        table = json.loads(TABLE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL 无法读取锚点表 {TABLE_PATH}：{exc}")
        return 1
    problems = [
        *check_classes(table),
        *check_instrument_names(table),
        *check_calibration(table),
        *check_engine_has_no_branch(),
    ]
    for problem in problems:
        print(f"FAIL {problem}")
    if problems:
        print(f"anchor_table_guard: {len(problems)} 条违规")
        return 1
    print(
        "anchor_table_guard: OK（禁品种名 / 禁浮点权重 / 阈值可观测 / 引擎零品种分支）"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
