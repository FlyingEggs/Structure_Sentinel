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

from structure_sentinel.models.contracts import (
    PortfolioParams,
    PortfolioState,
    TradeState,
)
from structure_sentinel.models.errors import SnapshotValidationError

WHERE = "state"
TMP_SUFFIX = ".tmp"
EMPTY_STATE = TradeState()
EMPTY_PORTFOLIO_STATE = PortfolioState()
_INT_FIELDS = ("trades_today", "consecutive_losses")
# 卡 6c：后加字段必须可缺省，否则旧 state.json 全部读不出来（向后兼容）
OPTIONAL_STATE_FIELDS = ("last_decision_id",)


def state_path(data_dir: Path, instrument: str) -> Path:
    """每个品种一个状态文件，避免串账。"""
    return data_dir / f"{instrument}.json"


def load_state(path: Path) -> TradeState:
    """读取状态；文件不存在时返回空态。"""
    if not path.is_file():
        return EMPTY_STATE
    try:
        payload = path.read_bytes()
    except OSError as exc:
        # 卡 6d：权限/占用等 I/O 故障必须收敛成结构化错误，不能冒调用栈
        raise SnapshotValidationError(WHERE, f"读取失败：{exc}") from exc
    try:
        raw: Any = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise SnapshotValidationError(
            WHERE, f"JSON 解析失败：{exc.msg}（第 {exc.lineno} 行）"
        ) from exc
    except UnicodeDecodeError as exc:
        # 卡 6d：非法 UTF-8 字节（如 b"\xff"）抛的是 UnicodeDecodeError，不是 JSONDecodeError
        raise SnapshotValidationError(WHERE, f"UTF-8 解码失败：{exc.reason}") from exc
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
    missing = sorted(allowed - set(raw) - set(OPTIONAL_STATE_FIELDS))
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
        last_decision_id=_optional_str(raw.get("last_decision_id"), "last_decision_id"),
    )


def _optional_str(value: Any, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise SnapshotValidationError(f"{WHERE}.{name}", "必须是非空字符串或 null")
    return value


# —— 卡 4-11：组合级风控的参数与状态 ——

PORTFOLIO_STATE_NAME = "portfolio.json"
DEFAULT_PORTFOLIO_PARAMS = (
    Path(__file__).resolve().parents[3] / "data" / "portfolio.json"
)
PORTFOLIO_WHERE = "portfolio"
_PARAM_FLOAT_FIELDS = (
    "max_total_risk_pct",
    "max_single_instrument_pct",
    "max_correlated_pct",
    "correlation_zero_multiplier",
)
RISK_PAIR_LENGTH = 2


def load_portfolio_params(path: Path) -> PortfolioParams:
    """读组合参数（``data/portfolio.json``）；缺字段/未知键/负数一律报错。"""
    if not path.is_file():
        raise SnapshotValidationError(f"{PORTFOLIO_WHERE}.path", f"文件不存在：{path}")
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SnapshotValidationError(
            f"{PORTFOLIO_WHERE}", f"JSON 解析失败：{exc.msg}（第 {exc.lineno} 行）"
        ) from exc
    return _portfolio_params(raw)


def load_portfolio_state(data_dir: Path) -> PortfolioState:
    """读组合快照；文件不存在时返回空态（不阻断启动）。"""
    path = data_dir / PORTFOLIO_STATE_NAME
    if not path.is_file():
        return EMPTY_PORTFOLIO_STATE
    try:
        raw: Any = json.loads(path.read_bytes())
    except json.JSONDecodeError as exc:
        raise SnapshotValidationError(
            f"{PORTFOLIO_WHERE}.state",
            f"JSON 解析失败：{exc.msg}（第 {exc.lineno} 行）",
        ) from exc
    return _portfolio_state(raw)


def save_portfolio_state(data_dir: Path, state: PortfolioState) -> None:
    """原子写组合快照（先写临时文件，再整体替换）。"""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / PORTFOLIO_STATE_NAME
    payload = {
        "open_risks": [list(item) for item in state.open_risks],
        "correlation_group": dict(state.correlation_group),
        "correlation_zero": state.correlation_zero,
    }
    tmp = path.with_name(path.name + TMP_SUFFIX)
    tmp.write_bytes(json.dumps(payload, ensure_ascii=False).encode())
    os.replace(tmp, path)


def _portfolio_params(raw: Any) -> PortfolioParams:
    if not isinstance(raw, Mapping):
        raise SnapshotValidationError(PORTFOLIO_WHERE, "顶层必须是 JSON 对象")
    allowed = {item.name for item in fields(PortfolioParams)}
    unknown = sorted(key for key in raw if key not in allowed)
    if unknown:
        raise SnapshotValidationError(f"{PORTFOLIO_WHERE}.{unknown[0]}", "未知字段")
    missing = sorted(allowed - set(raw))
    if missing:
        raise SnapshotValidationError(
            PORTFOLIO_WHERE, f"缺少字段：{', '.join(missing)}"
        )
    for name in _PARAM_FLOAT_FIELDS:
        value = raw[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SnapshotValidationError(f"{PORTFOLIO_WHERE}.{name}", "必须是数字")
        if value < 0.0:
            raise SnapshotValidationError(f"{PORTFOLIO_WHERE}.{name}", "不能为负数")
    limit = raw["max_open_positions"]
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise SnapshotValidationError(
            f"{PORTFOLIO_WHERE}.max_open_positions", "必须是非负整数"
        )
    return PortfolioParams(
        max_total_risk_pct=float(raw["max_total_risk_pct"]),
        max_single_instrument_pct=float(raw["max_single_instrument_pct"]),
        max_correlated_pct=float(raw["max_correlated_pct"]),
        correlation_zero_multiplier=float(raw["correlation_zero_multiplier"]),
        max_open_positions=limit,
    )


def _portfolio_state(raw: Any) -> PortfolioState:
    if not isinstance(raw, Mapping):
        raise SnapshotValidationError(
            f"{PORTFOLIO_WHERE}.state", "顶层必须是 JSON 对象"
        )
    allowed = {"open_risks", "correlation_group", "correlation_zero"}
    unknown = sorted(key for key in raw if key not in allowed)
    if unknown:
        raise SnapshotValidationError(
            f"{PORTFOLIO_WHERE}.state.{unknown[0]}", "未知字段"
        )
    missing = sorted(allowed - set(raw))
    if missing:
        raise SnapshotValidationError(
            f"{PORTFOLIO_WHERE}.state", f"缺少字段：{', '.join(missing)}"
        )
    return PortfolioState(
        open_risks=_open_risks(raw["open_risks"]),
        correlation_group=_correlation_group(raw["correlation_group"]),
        correlation_zero=_flag(raw["correlation_zero"]),
    )


def _open_risks(raw: Any) -> tuple[tuple[str, float], ...]:
    if not isinstance(raw, list):
        raise SnapshotValidationError(
            f"{PORTFOLIO_WHERE}.state.open_risks", "必须是数组"
        )
    items: list[tuple[str, float]] = []
    for index, item in enumerate(raw):
        where = f"{PORTFOLIO_WHERE}.state.open_risks[{index}]"
        if not isinstance(item, (list, tuple)) or len(item) != RISK_PAIR_LENGTH:
            raise SnapshotValidationError(where, "必须是 [品种, 风险] 二元组")
        name, risk = item
        if not isinstance(name, str) or not name:
            raise SnapshotValidationError(where, "品种必须是非空字符串")
        if isinstance(risk, bool) or not isinstance(risk, (int, float)) or risk < 0.0:
            raise SnapshotValidationError(where, "风险必须是非负数字")
        items.append((name, float(risk)))
    return tuple(items)


def _correlation_group(raw: Any) -> dict[str, str]:
    if not isinstance(raw, Mapping):
        raise SnapshotValidationError(
            f"{PORTFOLIO_WHERE}.state.correlation_group", "必须是 JSON 对象"
        )
    groups: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or not isinstance(value, str) or not value:
            raise SnapshotValidationError(
                f"{PORTFOLIO_WHERE}.state.correlation_group", "键与值都必须是非空字符串"
            )
        groups[key] = value
    return groups


def _flag(value: Any) -> bool:
    if not isinstance(value, bool):
        raise SnapshotValidationError(
            f"{PORTFOLIO_WHERE}.state.correlation_zero", "必须是布尔值"
        )
    return value
