"""IV 分位与滚动历史（卡 8-15）：CBOE ``iv30`` 的本地历史 + 严格小于分位（纯 stdlib）。

口径（卡 8-15 D3 / D5）：

- 历史文件为 JSONL：每行 ``{"date": "YYYY-MM-DD", "iv30": 50.497}``（目录与文件名由调用方决定）；
- **分位** = ``100 × #{历史值 < 当前值} / len(历史值)``（**严格小于**，与卡 7-4
  ``fragility_metrics.percentile_rank`` 同口径）；分母**不含当日**（当日值不参与自己的分位）；
- 样本不足 ``MIN_SAMPLES`` → ``None``（禁止用 0 / 50 冒充"低位 / 中性"）；
- **同日重跑覆盖**旧值（去重键 = ``date``）；落盘用「临时文件 + ``Path.replace``」原子替换；
- 坏行 / 坏 JSON / 非数 ``iv30`` → ``ValueError``（由调用方降级成 ``None``，不猜）。
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MIN_SAMPLES = 20
PERCENT = 100.0
DATE_KEY = "date"
VALUE_KEY = "iv30"
TEMP_SUFFIX = ".tmp"


@dataclass(frozen=True, slots=True)
class IvSample:
    """历史里的一条记录（交易日 + 当日 ``iv30``）。"""

    day: str
    iv30: float


def percentile_of(
    values: Sequence[float], current: float, *, minimum: int = MIN_SAMPLES
) -> float | None:
    """当前值在历史值中的分位（0–100，严格小于口径）；样本不足回 ``None``。"""
    if len(values) < minimum:
        return None
    below = sum(1 for value in values if value < current)
    return PERCENT * below / len(values)


def record_and_percentile(
    path: Path, *, day: str, iv30: float, minimum: int = MIN_SAMPLES
) -> float | None:
    """把当日 ``iv30`` 写入滚动历史并返回它的分位（分母 = 当日之前的历史值）。

    样本不足 ``minimum`` 时仍记事（``None`` 只表示"分位还不够算"，不阻止积累）。
    """
    history = _read_history(path)
    previous = tuple(sample.iv30 for sample in history if sample.day != day)
    percentile = percentile_of(previous, iv30, minimum=minimum)
    _write_history(path, _upsert(history, IvSample(day=day, iv30=iv30)))
    return percentile


def _upsert(history: tuple[IvSample, ...], sample: IvSample) -> tuple[IvSample, ...]:
    """同日覆盖、其余原序保留（分位与顺序无关，重排只会制造无谓变异）。"""
    if any(existing.day == sample.day for existing in history):
        return tuple(
            sample if existing.day == sample.day else existing for existing in history
        )
    return (*history, sample)


def _read_history(path: Path) -> tuple[IvSample, ...]:
    """读 JSONL；文件不存在 = 空历史；空行忽略；其余坏行抛 ``ValueError``。"""
    if not path.exists():
        return ()
    text = path.read_text(encoding="utf-8")
    return tuple(
        _parse_line(line, path, number)
        for number, line in enumerate(text.splitlines(), start=1)
        if line.strip()
    )


def _parse_line(line: str, path: Path, number: int) -> IvSample:
    where = f"{path.name}:{number}"
    try:
        payload: Any = json.loads(line)
    except json.JSONDecodeError as error:
        raise ValueError(f"{where} 不是合法 JSON") from error
    if not isinstance(payload, dict):
        raise ValueError(f"{where} 必须是 JSON 对象")
    day = payload.get(DATE_KEY)
    value = payload.get(VALUE_KEY)
    if not isinstance(day, str) or not day:
        raise ValueError(f"{where} 缺 {DATE_KEY}（非空字符串）")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{where} 的 {VALUE_KEY} 必须是数字")
    return IvSample(day=day, iv30=float(value))


def _write_history(path: Path, history: tuple[IvSample, ...]) -> None:
    """原子写回：先写同目录临时文件，再 ``Path.replace`` 顶替（避免半截文件）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps({DATE_KEY: sample.day, VALUE_KEY: sample.iv30}, ensure_ascii=False)
        for sample in history
    ]
    temp = path.with_name(path.name + TEMP_SUFFIX)
    temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temp.replace(path)
