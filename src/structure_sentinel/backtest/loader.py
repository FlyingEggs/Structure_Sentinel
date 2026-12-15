"""历史数据加载：CSV → ``Bar``，并支持后复权与主力拼接。

为什么自己写：本项目只允许 ``httpx`` 一个运行时依赖，pandas 一律禁止；
CSV + 严格校验 100 行足够，且能把口径写进测试。

口径（与 ``data/history/README.md`` 一致）：
1. 列：``timestamp,open,high,low,close,volume``，可选的 ``factor``（复权因子）、``contract``（合约）；
2. 时间：UTC ISO8601，解析后必须**严格递增**（重复/回退直接报错）；
3. ``adjustment="back"``：价格 × ``factor``（需要 factor 列，缺列报错，绝不假装复权过）；
4. ``continuous=True``：按 ``contract`` 列做**主力拼接**——换月处用「前一根收盘 / 新合约开盘」
   的比例回撤历史价格，消除跳空；先拼接、再复权。
"""

from __future__ import annotations

import csv
import io
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from structure_sentinel.models.contracts import Bar
from structure_sentinel.models.errors import SnapshotValidationError

REQUIRED_COLUMNS = ("timestamp", "open", "high", "low", "close", "volume")
FACTOR_COLUMN = "factor"
CONTRACT_COLUMN = "contract"
WHERE = "bars"
ADJUSTMENT_NONE = "none"
ADJUSTMENT_BACK = "back"
ADJUSTMENTS = (ADJUSTMENT_NONE, ADJUSTMENT_BACK)
MIN_BARS_FOR_SPLIT = 2
ENCODING = "utf-8"


def load_bars(
    path: Path,
    *,
    adjustment: str = ADJUSTMENT_NONE,
    continuous: bool = False,
) -> tuple[Bar, ...]:
    """读 CSV 并返回严格递增的 ``Bar`` 序列。"""
    if adjustment not in ADJUSTMENTS:
        raise SnapshotValidationError(
            f"{WHERE}.adjustment", f"未知复权口径：{adjustment}（可选 {ADJUSTMENTS}）"
        )
    rows = _read_rows(path)
    bars = tuple(_row_to_bar(row, index) for index, row in enumerate(rows, start=2))
    if not bars:
        raise SnapshotValidationError(f"{WHERE}.timestamp", "没有数据行")
    _require_increasing(bars)
    if continuous:
        bars = _splice_contracts(rows, bars)
    if adjustment == ADJUSTMENT_BACK:
        bars = _apply_back_adjustment(rows, bars)
    return bars


def split_by_time(
    bars: tuple[Bar, ...], out_fraction: float
) -> tuple[tuple[Bar, ...], tuple[Bar, ...]]:
    """按时间切样本内/样本外（``out_fraction`` 为样本外占比，落在 (0,1)）。"""
    if not 0.0 < out_fraction < 1.0:
        raise SnapshotValidationError(
            f"{WHERE}.out_fraction", f"样本外占比必须在 (0,1)：{out_fraction}"
        )
    if len(bars) < MIN_BARS_FOR_SPLIT:
        raise SnapshotValidationError(f"{WHERE}.timestamp", "样本不足以切分样本外")
    cut = round(len(bars) * (1.0 - out_fraction))
    cut = min(max(cut, 1), len(bars) - 1)
    return bars[:cut], bars[cut:]


def _read_rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise SnapshotValidationError(f"{WHERE}.path", f"文件不存在：{path}")
    # 先按 UTF-8 读成文本（统一换行），再交给 csv；StringIO 默认不做换行转换
    text = path.read_text(encoding=ENCODING)
    reader = csv.DictReader(io.StringIO(text))
    columns = tuple(reader.fieldnames or ())
    missing = [name for name in REQUIRED_COLUMNS if name not in columns]
    if missing:
        raise SnapshotValidationError(
            f"{WHERE}.columns", f"缺少列：{', '.join(missing)}"
        )
    return [
        row for row in reader if any(value and value.strip() for value in row.values())
    ]


def _row_to_bar(row: dict[str, str], line: int) -> Bar:
    timestamp = _text(row, "timestamp", line)
    _require_iso(timestamp, line)
    return Bar(
        timestamp=timestamp,
        open=_number(row, "open", line),
        high=_number(row, "high", line),
        low=_number(row, "low", line),
        close=_number(row, "close", line),
        volume=_number(row, "volume", line),
    )


def _text(row: dict[str, str], name: str, line: int) -> str:
    value = (row.get(name) or "").strip()
    if not value:
        raise SnapshotValidationError(f"{WHERE}.{name}", f"第 {line} 行为空")
    return value


def _number(row: dict[str, str], name: str, line: int) -> float:
    raw = _text(row, name, line)
    try:
        return float(raw)
    except ValueError:
        raise SnapshotValidationError(
            f"{WHERE}.{name}", f"第 {line} 行不是数字：{raw}"
        ) from None


def _require_iso(timestamp: str, line: int) -> None:
    try:
        datetime.fromisoformat(timestamp)
    except ValueError:
        raise SnapshotValidationError(
            f"{WHERE}.timestamp", f"第 {line} 行不是 ISO8601：{timestamp}"
        ) from None


def _require_increasing(bars: tuple[Bar, ...]) -> None:
    previous = datetime.fromisoformat(bars[0].timestamp)
    for index, bar in enumerate(bars[1:], start=2):
        current = datetime.fromisoformat(bar.timestamp)
        if current <= previous:
            raise SnapshotValidationError(
                f"{WHERE}.timestamp",
                f"第 {index} 行时间未严格递增：{bar.timestamp}",
            )
        previous = current


def _splice_contracts(
    rows: list[dict[str, str]], bars: tuple[Bar, ...]
) -> tuple[Bar, ...]:
    """换月处回撤历史价格，消除主力合约跳空（先拼接、后复权）。"""
    contracts = [row.get(CONTRACT_COLUMN) for row in rows]
    if any(contract is None for contract in contracts):
        raise SnapshotValidationError(
            f"{WHERE}.{CONTRACT_COLUMN}", "主力拼接需要 contract 列"
        )
    factors = [1.0] * len(bars)
    for index in range(len(bars) - 1, 0, -1):
        if contracts[index] != contracts[index - 1]:
            # 换月处：把历史价格整体抬到新合约价位，消除跳空（不是反过来压低新价）
            gap = bars[index].open / bars[index - 1].close
            for earlier in range(index):
                factors[earlier] *= gap
    # factors 与 bars 同长（同一次 enumerate 构造），无需 strict 校验
    return tuple(_scale(bar, factor) for bar, factor in zip(bars, factors))


def _apply_back_adjustment(
    rows: list[dict[str, str]], bars: tuple[Bar, ...]
) -> tuple[Bar, ...]:
    """后复权：价格 × 因子；缺 factor 列必须报错（绝不假装复权过）。"""
    if rows and FACTOR_COLUMN not in rows[0]:
        raise SnapshotValidationError(
            f"{WHERE}.{FACTOR_COLUMN}", "后复权需要 factor 列"
        )
    factors = tuple(_factor(row, index) for index, row in enumerate(rows, start=2))
    # factors 与 bars 同长（同一次 enumerate 构造），无需 strict 校验
    return tuple(_scale(bar, factor) for bar, factor in zip(bars, factors))


def _factor(row: dict[str, str], line: int) -> float:
    value = _number(row, FACTOR_COLUMN, line)
    if value <= 0.0:
        raise SnapshotValidationError(
            f"{WHERE}.{FACTOR_COLUMN}", f"第 {line} 行因子必须为正：{value}"
        )
    return value


def _scale(bar: Bar, factor: float) -> Bar:
    if factor == 1.0:
        return bar
    return replace(
        bar,
        open=bar.open * factor,
        high=bar.high * factor,
        low=bar.low * factor,
        close=bar.close * factor,
    )
