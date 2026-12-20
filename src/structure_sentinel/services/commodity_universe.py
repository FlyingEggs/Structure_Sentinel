"""商品期货品种池筛选的纯函数层（卡 9-19）：滚动均值 + 门槛 + 排序 + 渲染。

职责边界（本模块**零 I/O**、不取当前时间、不发请求）：

- ``DailyPoint`` = 一根日线里与筛选有关的字段（date / close / volume / open_interest）；
  新浪 ``FuturesDailyRow`` 由脚本翻译过来（``open_interest`` 是可选，缺 → ``None``，**不填 0**）；
- ``summarize`` = 近 ``window`` 根的均持仓量（主）/ 均成交量（次）+ 最新收盘 + 末根日期；
- ``rank`` = 门槛过滤（``min_oi`` / ``min_volume``）→ 排序（oi / volume）→ 取 Top-N；
- ``render_markdown`` / ``render_json`` = 入选 / 淘汰 / 取数失败 三张表 + 口径。
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from structure_sentinel.models.errors import SnapshotValidationError

WHERE = "commodity_universe"
DASH = "-"
DAY_LENGTH = 10

# 主流连续合约根代码（新浪连续合约 = 根代码 + "0"；如 RB → RB0）
CANDIDATE_CODES: tuple[str, ...] = (
    "RB",
    "M",
    "I",
    "J",
    "JM",
    "RU",
    "HC",
    "SS",
    "CU",
    "AL",
    "ZN",
    "NI",
    "PB",
    "SN",
    "AU",
    "AG",
    "SC",
    "TA",
    "MA",
    "PP",
    "V",
    "EG",
    "CF",
    "SR",
    "OI",
    "FG",
    "SA",
    "UR",
    "AP",
    "JD",
    "LH",
)

DEFAULT_WINDOW = 20
DEFAULT_TOP = 15
DEFAULT_MIN_OI = 100000.0
DEFAULT_MIN_VOLUME = 100000.0
SORT_OI = "oi"
SORT_VOLUME = "volume"
SORT_KEYS: tuple[str, ...] = (SORT_OI, SORT_VOLUME)

STATUS_SELECTED = "selected"
STATUS_REJECTED = "rejected"
STATUS_ERROR = "ERROR"
REJECTED_BY_MIN_OI = "min_oi"
REJECTED_BY_MIN_VOLUME = "min_volume"
REJECTED_BY_TOP = "top"
OI_DIGITS = 0
VOLUME_DIGITS = 0
PRICE_DIGITS = 6

UNIVERSE_NOTES: tuple[str, ...] = (
    "口径：均 OI / 均量 = 最近 N 个交易日的算术平均；缺 open_interest 的品种不填 0，按「未过 OI 门槛」处理。",
    "品种池只做筛选，不改注册表；商品十层仍需真价源（卡 9-21 探测）。",
    "不构成任何买卖建议。",
)

SELECTED_HEADER = (
    "| # | 代码 | 均OI（手） | 均量（手） | 最新收盘 | 末根日期 | 样本 | 备注 |"
)
SELECTED_RULE = "|---|---|---|---|---|---|---|---|"
REJECTED_HEADER = "| 代码 | 均OI（手） | 均量（手） | 最新收盘 | 末根日期 | 淘汰原因 |"
REJECTED_RULE = "|---|---|---|---|---|---|"
ERROR_HEADER = "| 代码 | 错误 |"
ERROR_RULE = "|---|---|"
EMPTY = "（无）"


@dataclass(frozen=True, slots=True)
class DailyPoint:
    """一根日线（筛选所需字段；``open_interest`` 可缺 → ``None``）。"""

    date: str
    close: float
    volume: float
    open_interest: float | None = None


@dataclass(frozen=True, slots=True)
class UniverseRow:
    """一个候选品种的筛选结论。"""

    code: str
    bars: int = 0
    avg_oi: float | None = None
    avg_volume: float | None = None
    last_close: float | None = None
    last_date: str | None = None
    oi_missing: bool = False
    status: str = DASH
    rejected_by: str | None = None
    rank: int | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class UniverseReport:
    """一份品种池报表：参数 + 候选行（入选 → 淘汰 → 失败）+ 口径。"""

    generated_at: str
    window: int
    min_oi: float
    min_volume: float
    sort_by: str
    rows: tuple[UniverseRow, ...]
    notes: tuple[str, ...] = UNIVERSE_NOTES


def summarize(code: str, points: Sequence[DailyPoint], window: int) -> UniverseRow:
    """把某品种最近 ``window`` 根日线折成一行（样本不足 / 非正价量 → 报错）。"""
    if window < 1:
        raise SnapshotValidationError(f"{WHERE}.window", "window 必须 ≥ 1")
    if len(points) < window:
        raise SnapshotValidationError(
            f"{WHERE}.bars", f"{code} 只有 {len(points)} 根日线（需要 {window}）"
        )
    recent = points[-window:]
    for index, point in enumerate(recent):
        if point.close <= 0.0:
            raise SnapshotValidationError(
                f"{WHERE}.bars[{index}].close", "收盘价必须为正"
            )
        if point.volume <= 0.0:
            raise SnapshotValidationError(
                f"{WHERE}.bars[{index}].volume", "成交量必须为正"
            )
    ois = [point.open_interest for point in recent if point.open_interest is not None]
    avg_oi = statistics.fmean(ois) if ois else None
    return UniverseRow(
        code=code,
        bars=len(recent),
        avg_oi=avg_oi,
        avg_volume=statistics.fmean(point.volume for point in recent),
        last_close=recent[-1].close,
        last_date=recent[-1].date,
        oi_missing=avg_oi is None,
    )


def rank(
    rows: Sequence[UniverseRow],
    *,
    top: int,
    sort_by: str = SORT_OI,
    min_oi: float = DEFAULT_MIN_OI,
    min_volume: float = DEFAULT_MIN_VOLUME,
) -> tuple[UniverseRow, ...]:
    """门槛过滤 → 排序 → 取 Top-N；返回「入选（带 rank）→ 淘汰 → 失败」顺序的行。"""
    if top < 1:
        raise SnapshotValidationError(f"{WHERE}.top", "top 必须 ≥ 1")
    if sort_by not in SORT_KEYS:
        raise SnapshotValidationError(
            f"{WHERE}.sort_by", f"sort_by 必须是 {SORT_KEYS} 之一：{sort_by}"
        )
    failed = [row for row in rows if row.error is not None]
    live = [row for row in rows if row.error is None]
    passing: list[UniverseRow] = []
    rejected: list[UniverseRow] = []
    for row in live:
        verdict = _rejection(row, min_oi=min_oi, min_volume=min_volume)
        if verdict is None:
            passing.append(row)
        else:
            rejected.append(replace(row, status=STATUS_REJECTED, rejected_by=verdict))
    passing.sort(key=_sort_key(sort_by))
    selected = [
        replace(row, status=STATUS_SELECTED, rank=index)
        for index, row in enumerate(passing[:top], start=1)
    ]
    overflow = [
        replace(row, status=STATUS_REJECTED, rejected_by=REJECTED_BY_TOP)
        for row in passing[top:]
    ]
    rest = sorted(rejected + overflow, key=_sort_key(sort_by))
    return (*selected, *rest, *sorted(failed, key=lambda row: row.code))


def render_markdown(report: UniverseReport) -> str:
    """渲染 Markdown：入选 / 淘汰 / 取数失败 三张表 + 口径。"""
    lines = [
        f"# 商品期货品种池 · {_day(report.generated_at)}",
        "",
        f"- 生成时间（UTC）：{report.generated_at}",
        f"- 窗口：{report.window} 个交易日 · 门槛：均OI ≥ {_num(report.min_oi, 0)} 手、"
        f"均量 ≥ {_num(report.min_volume, 0)} 手 · 排序：{report.sort_by}",
        "",
    ]
    lines.extend(_selected_table(report.rows))
    lines.extend(["", *_rejected_block(report.rows)])
    lines.extend(["", *_error_block(report.rows)])
    lines.extend(["", "## 四、口径与免责", ""])
    lines.extend(f"- {_cell(note)}" for note in report.notes)
    return "\n".join(lines)


def render_json(report: UniverseReport) -> str:
    """机读 JSON（``generated_at`` / ``window`` / ``filters`` / ``candidates`` / ``selected`` / ``notes``）。"""
    payload = {
        "generated_at": report.generated_at,
        "window": report.window,
        "filters": {
            "min_oi": report.min_oi,
            "min_volume": report.min_volume,
            "sort_by": report.sort_by,
        },
        "candidates": [_payload(row) for row in report.rows],
        "selected": [
            _payload(row) for row in report.rows if row.status == STATUS_SELECTED
        ],
        "notes": list(report.notes),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _rejection(row: UniverseRow, *, min_oi: float, min_volume: float) -> str | None:
    """门槛判定：先 OI 后量；缺 OI 视为未过 OI 门槛（不猜）。"""
    if row.avg_oi is None or row.avg_oi < min_oi:
        return REJECTED_BY_MIN_OI
    if row.avg_volume is None or row.avg_volume < min_volume:
        return REJECTED_BY_MIN_VOLUME
    return None


SortKey = Callable[[UniverseRow], tuple[float, float, str]]


def _sort_key(sort_by: str) -> SortKey:
    """排序键：主键降序、次键（均OI）降序、code 升序（稳定）。"""
    if sort_by == SORT_VOLUME:
        return lambda row: (-(row.avg_volume or 0.0), -(row.avg_oi or 0.0), row.code)
    return lambda row: (-(row.avg_oi or 0.0), -(row.avg_volume or 0.0), row.code)


def _selected_table(rows: Sequence[UniverseRow]) -> list[str]:
    selected = [row for row in rows if row.status == STATUS_SELECTED]
    lines = [f"## 一、入选（{len(selected)}）", ""]
    if not selected:
        return [*lines, EMPTY]
    lines.extend([SELECTED_HEADER, SELECTED_RULE])
    lines.extend(
        f"| {row.rank} | {_cell(row.code)} | {_num(row.avg_oi, OI_DIGITS)} "
        f"| {_num(row.avg_volume, VOLUME_DIGITS)} | {_price(row.last_close)} "
        f"| {_cell(row.last_date)} | {row.bars} | {_note(row)} |"
        for row in selected
    )
    return lines


def _rejected_block(rows: Sequence[UniverseRow]) -> list[str]:
    rejected = [row for row in rows if row.status == STATUS_REJECTED]
    lines = [f"## 二、淘汰（{len(rejected)}）", ""]
    if not rejected:
        return [*lines, EMPTY]
    lines.extend([REJECTED_HEADER, REJECTED_RULE])
    lines.extend(
        f"| {_cell(row.code)} | {_num(row.avg_oi, OI_DIGITS)} "
        f"| {_num(row.avg_volume, VOLUME_DIGITS)} | {_price(row.last_close)} "
        f"| {_cell(row.last_date)} | {_reason(row)} |"
        for row in rejected
    )
    return lines


def _error_block(rows: Sequence[UniverseRow]) -> list[str]:
    failed = [row for row in rows if row.status == STATUS_ERROR]
    lines = [f"## 三、取数失败（{len(failed)}）", ""]
    if not failed:
        return [*lines, EMPTY]
    lines.extend([ERROR_HEADER, ERROR_RULE])
    lines.extend(f"| {_cell(row.code)} | {_cell(row.error)} |" for row in failed)
    return lines


def _payload(row: UniverseRow) -> dict[str, object]:
    return {
        "code": row.code,
        "bars": row.bars,
        "avg_oi": row.avg_oi,
        "avg_volume": row.avg_volume,
        "last_close": row.last_close,
        "last_date": row.last_date,
        "oi_missing": row.oi_missing,
        "status": row.status,
        "rejected_by": row.rejected_by,
        "rank": row.rank,
        "error": row.error,
    }


def _note(row: UniverseRow) -> str:
    return "OI 缺失" if row.oi_missing else DASH


def _reason(row: UniverseRow) -> str:
    base = row.rejected_by or DASH
    return f"{base}（OI 缺失）" if row.oi_missing else base


def _day(stamp: str) -> str:
    """章节标题里的日期：取前 10 个字符（短串切片即原样返回，不需要再分支）。"""
    return stamp[:DAY_LENGTH]


def _cell(value: object) -> str:
    text = DASH if value is None else str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _num(value: float | None, digits: int) -> str:
    return DASH if value is None else f"{value:.{digits}f}"


def _price(value: float | None) -> str:
    return DASH if value is None else f"{value:.{PRICE_DIGITS}g}"


__all__ = [
    "CANDIDATE_CODES",
    "DEFAULT_MIN_OI",
    "DEFAULT_MIN_VOLUME",
    "DEFAULT_TOP",
    "DEFAULT_WINDOW",
    "SORT_KEYS",
    "DailyPoint",
    "UniverseReport",
    "UniverseRow",
    "rank",
    "render_json",
    "render_markdown",
    "summarize",
]
