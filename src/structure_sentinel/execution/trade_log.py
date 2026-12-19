"""交易日志：唯一允许写 ``data/state/trades.jsonl`` 的地方。

写入用「读旧 + 追加 + 临时文件 + ``Path.replace``」保证原子性；
损坏行必须报错而不是跳过——复盘缺账比报错更危险。
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

from structure_sentinel.models.contracts import TradeRecord
from structure_sentinel.models.errors import SnapshotValidationError

LOG_NAME = "trades.jsonl"
TMP_NAME = "trades.jsonl.tmp"
WHERE = "trade_log"
# 卡 6d：后加字段必须可缺省，否则旧日志行读不出来（卡 9-7 的 TCA 两列同样列入）
OPTIONAL_RECORD_FIELDS = ("decision_id", "expected_price", "slippage_bps")


def append(data_dir: Path, record: TradeRecord) -> None:
    """追加一行交易记录（原子写：先写临时文件，再整体替换）。"""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / LOG_NAME
    existing = path.read_bytes() if path.is_file() else b""
    line = (json.dumps(asdict(record), ensure_ascii=False) + "\n").encode()
    tmp = data_dir / TMP_NAME
    tmp.write_bytes(existing + line)
    tmp.replace(path)


def load_all(data_dir: Path) -> tuple[TradeRecord, ...]:
    """按写入顺序回读全部记录；文件不存在时返回空元组。"""
    path = data_dir / LOG_NAME
    if not path.is_file():
        return ()
    lines = path.read_bytes().splitlines()
    return tuple(
        _record(line, number)
        for number, line in enumerate(lines, start=1)
        if line.strip()
    )


def _record(line: bytes, number: int) -> TradeRecord:
    try:
        raw: Any = json.loads(line)
    except json.JSONDecodeError as exc:
        raise SnapshotValidationError(
            WHERE, f"第 {number} 行 JSON 解析失败：{exc.msg}"
        ) from exc
    if not isinstance(raw, Mapping):
        raise SnapshotValidationError(WHERE, f"第 {number} 行必须是 JSON 对象")
    allowed = {item.name for item in fields(TradeRecord)}
    unknown = sorted(key for key in raw if key not in allowed)
    if unknown:
        raise SnapshotValidationError(
            f"{WHERE}.{unknown[0]}", f"第 {number} 行存在未知字段"
        )
    missing = sorted(allowed - set(raw) - set(OPTIONAL_RECORD_FIELDS))
    if missing:
        raise SnapshotValidationError(
            WHERE, f"第 {number} 行缺少字段：{', '.join(missing)}"
        )
    return TradeRecord(
        recorded_at=raw["recorded_at"],
        symbol=raw["symbol"],
        decision=raw["decision"],
        direction=raw["direction"],
        position_size_pct=raw["position_size_pct"],
        gate_reason=raw["gate_reason"],
        fill_price=raw["fill_price"],
        decision_id=raw.get("decision_id"),
        expected_price=raw.get("expected_price"),
        slippage_bps=raw.get("slippage_bps"),
    )
