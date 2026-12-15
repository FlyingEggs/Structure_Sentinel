"""成交导出：JSONL 写读（给卡 4-12、人工核对与外部工具消费）。

为什么是 JSONL 而不是 CSV：一行一个对象、追加安全、字段缺失可逐行报错；
读取时严格校验字段集合（多字段/少字段都报错），避免"少一列悄悄变 0"。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

from structure_sentinel.models.contracts import TradeOutcome
from structure_sentinel.models.errors import SnapshotValidationError

WHERE = "backtest.trades"
ENCODING = "utf-8"
JSON_OPTIONS: dict[str, Any] = {"ensure_ascii": False}


def write_trades_jsonl(outcomes: Sequence[TradeOutcome], path: Path) -> Path:
    """写入 JSONL；父目录不存在会自动创建。返回写入路径。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(asdict(item), **JSON_OPTIONS) for item in outcomes]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding=ENCODING)
    return path


def read_trades_jsonl(path: Path) -> tuple[TradeOutcome, ...]:
    """读回 JSONL；空文件返回空元组，坏行报错并指出行号。"""
    if not path.is_file():
        raise SnapshotValidationError(f"{WHERE}.path", f"文件不存在：{path}")
    records = []
    for number, line in enumerate(
        path.read_text(encoding=ENCODING).splitlines(), start=1
    ):
        if line.strip():
            records.append(_record(line, number))
    return tuple(records)


def _record(line: str, number: int) -> TradeOutcome:
    try:
        raw: Any = json.loads(line)
    except json.JSONDecodeError as exc:
        raise SnapshotValidationError(
            WHERE, f"第 {number} 行 JSON 解析失败：{exc.msg}"
        ) from exc
    if not isinstance(raw, Mapping):
        raise SnapshotValidationError(WHERE, f"第 {number} 行必须是 JSON 对象")
    allowed = {item.name for item in fields(TradeOutcome)}
    unknown = sorted(key for key in raw if key not in allowed)
    if unknown:
        raise SnapshotValidationError(
            f"{WHERE}.{unknown[0]}", f"第 {number} 行存在未知字段"
        )
    missing = sorted(allowed - set(raw))
    if missing:
        raise SnapshotValidationError(
            WHERE, f"第 {number} 行缺少字段：{', '.join(missing)}"
        )
    return TradeOutcome(**raw)
