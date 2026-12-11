"""交易状态落盘：``data/state/<instrument>.json`` 的唯一读写边界。

约定：
- 文件缺失 = 新的一天（返回 ``EMPTY_STATE``），不阻断启动；
- 损坏文件 / 未知字段 / 缺字段 / 负数一律结构化报错——纪律状态失真比报错更危险；
- 原子写（临时文件 + ``os.replace``），字节 I/O 以避免编码相关的等价变异。
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

from structure_sentinel.models.contracts import TradeState
from structure_sentinel.models.errors import SnapshotValidationError

WHERE = "state"
TMP_SUFFIX = ".tmp"
EMPTY_STATE = TradeState()
_INT_FIELDS = ("trades_today", "consecutive_losses")


def state_path(data_dir: Path, instrument: str) -> Path:
    """每个品种一个状态文件，避免串账。"""
    return data_dir / f"{instrument}.json"


def load_state(path: Path) -> TradeState:
    """读取状态；文件不存在时返回空态。"""
    if not path.is_file():
        return EMPTY_STATE
    try:
        raw: Any = json.loads(path.read_bytes())
    except json.JSONDecodeError as exc:
        raise SnapshotValidationError(
            WHERE, f"JSON 解析失败：{exc.msg}（第 {exc.lineno} 行）"
        ) from exc
    return _state(raw)


def save_state(path: Path, state: TradeState) -> None:
    """原子写入状态（先写临时文件，再整体替换）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + TMP_SUFFIX)
    tmp.write_bytes(json.dumps(asdict(state)).encode())
    os.replace(tmp, path)


def _state(raw: Any) -> TradeState:
    if not isinstance(raw, Mapping):
        raise SnapshotValidationError(WHERE, "顶层必须是 JSON 对象")
    allowed = {item.name for item in fields(TradeState)}
    unknown = sorted(key for key in raw if key not in allowed)
    if unknown:
        raise SnapshotValidationError(f"{WHERE}.{unknown[0]}", "未知字段")
    missing = sorted(allowed - set(raw))
    if missing:
        raise SnapshotValidationError(WHERE, f"缺少字段：{', '.join(missing)}")
    for name in _INT_FIELDS:
        value = raw[name]
        if isinstance(value, bool) or not isinstance(value, int):
            raise SnapshotValidationError(f"{WHERE}.{name}", "必须是整数")
        if value < 0:
            raise SnapshotValidationError(f"{WHERE}.{name}", "不能为负数")
    return TradeState(
        trades_today=raw["trades_today"],
        consecutive_losses=raw["consecutive_losses"],
        cooldown_until=_optional_str(raw["cooldown_until"], "cooldown_until"),
        updated_at=_optional_str(raw["updated_at"], "updated_at"),
    )


def _optional_str(value: Any, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise SnapshotValidationError(f"{WHERE}.{name}", "必须是非空字符串或 null")
    return value
