"""IV 历史回填纯函数（卡 8-15b）：DoltHub 日行 → 「近 30 天 ATM IV」→ 并入滚动历史 JSONL。

口径（卡 8-15b D1–D4）：

- **近似口径** ``dolthub_atm30_approx``：在到期距当日 ``20–45`` 天、``vol > 0`` 的 call 行里，
  取 ``|delta − 0.5|`` 最小者（并列 → 到期更近 → strike 更小），取其 ``vol × 100``（百分点）；
  与 CBOE ``iv30`` 有系统偏差（实测同日该标的 ≈56.1 vs 50.5）——**只用于冷启动**，不写校正系数；
- **只补缺失日**：已有 ``date`` 的记录一律原样保留（live 值永远优先）；同日重复运行幂等；
- 新增行固定 ``{"date": …, "iv30": …, "src": "dolthub_atm30_approx"}``（与 8-15 的格式兼容：既有读取忽略多余键）；
- 写盘用「临时文件 + ``Path.replace``」原子替换；坏行 / 坏 JSON → ``ValueError``。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from structure_sentinel.services.sources.dolthub import OptionRow

MIN_DAYS_TO_EXPIRY = 20
MAX_DAYS_TO_EXPIRY = 45
TARGET_DELTA = 0.5
PERCENT = 100.0
SRC_TAG = "dolthub_atm30_approx"
DATE_KEY = "date"
VALUE_KEY = "iv30"
SRC_KEY = "src"
TEMP_SUFFIX = ".tmp"


def pick_atm30_iv(rows: Sequence[OptionRow], day: date) -> float | None:
    """从单日 call 行里挑「近 30 天 ATM IV」（百分点）；无合格候选 → ``None``。"""
    candidates = [
        row
        for row in rows
        if MIN_DAYS_TO_EXPIRY <= (row.expiration - day).days <= MAX_DAYS_TO_EXPIRY
        and row.vol > 0.0
    ]
    if not candidates:
        return None
    best = min(
        candidates,
        key=lambda row: (
            abs(row.delta - TARGET_DELTA),
            (row.expiration - day).days,
            row.strike,
        ),
    )
    return best.vol * PERCENT


def samples_from_rows(rows: Sequence[OptionRow], day: date) -> dict[str, float]:
    """单日行 → ``{"YYYY-MM-DD": iv}``（拿不到 → 空字典）。"""
    value = pick_atm30_iv(rows, day)
    return {} if value is None else {day.isoformat(): value}


def merge_history(text: str, samples: Mapping[str, float]) -> str:
    """把缺失日按日期升序追加到历史 JSONL 文本里（已有日期原行保留、不覆盖）。"""
    existing = existing_days(text)
    lines = [line for line in text.splitlines() if line.strip()]
    for day in sorted(samples):
        if day in existing:
            continue
        lines.append(
            json.dumps(
                {DATE_KEY: day, VALUE_KEY: samples[day], SRC_KEY: SRC_TAG},
                ensure_ascii=False,
            )
        )
    return "".join(f"{line}\n" for line in lines)


def record_samples(path: Path, samples: Mapping[str, float]) -> tuple[int, int]:
    """读现有文件 → 合并缺失日 → 原子写回；返回 ``(新增数, 已存在跳过的日数)``。"""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    existing = existing_days(text)
    added = sum(1 for day in samples if day not in existing)
    skipped = len(samples) - added
    merged = merge_history(text, samples)
    if merged != text:
        _write_atomic(path, merged)
    return added, skipped


def existing_days(text: str) -> frozenset[str]:
    """解析已有 JSONL 的 ``date`` 集合（坏行 → ``ValueError``）。"""
    days: set[str] = set()
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        days.add(_day_of(line, number))
    return frozenset(days)


def _day_of(line: str, number: int) -> str:
    try:
        payload: Any = json.loads(line)
    except json.JSONDecodeError as error:
        raise ValueError(f"第 {number} 行不是合法 JSON") from error
    if not isinstance(payload, dict):
        raise ValueError(f"第 {number} 行必须是 JSON 对象")
    day = payload.get(DATE_KEY)
    if not isinstance(day, str) or not day:
        raise ValueError(f"第 {number} 行缺 {DATE_KEY}（非空字符串）")
    return day


def _write_atomic(path: Path, text: str) -> None:
    """原子写回：同目录临时文件 → ``Path.replace``（避免半截文件）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + TEMP_SUFFIX)
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)
