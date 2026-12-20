"""每日分析与策略日报的纯函数层（卡 9-14）：数据结构 + 解析 + 渲染。

职责边界（本模块**零 I/O**、不取当前时间、不发请求）：

- 解析：把扫描脚本 ``--json`` 的数组折成 ``DecisionRow``（缺必需键就报错，不静默跳过）；
- 组装：波段行 ``SwingRow`` 由 9-15 的 ``swing_metrics`` / ``evaluate_swing_setups`` 产生；
- 渲染：把上面两段折成 Markdown 或 JSON（``{"meta", "sections", "swing", "notes"}``）。

口径（卡 9-14 D1 / D3 / D6 / D7）：

- 标题层级固定 H1 → H2 → H3，表头 + 分隔行是标准 Markdown 表；
- 行解析只认数组；可缺键回落 ``-``，``market_cap_usd`` 只在是 ``float`` 时渲染成 ``mcap=…B``；
- 缺口与免责是常量 ``DISCLAIMER_LINES``，每份报告必带（不许因为「数据齐了」就漏）；
- ``render_json`` 的键稳定、``sort_keys=True``、``ensure_ascii=False``，可被 ``json.loads`` 原样读回。
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass

from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.swing_setups import (
    evaluate_swing_setups,
    swing_metrics,
)

WHERE = "daily_report"
DASH = "-"
ERROR_DECISION = "ERROR"
TRADE_DECISION = "TRADE"
BILLION = 1e9
SMA_DIGITS = 2
RSI_DIGITS = 1
ATR_DIGITS = 2
RATIO_DIGITS = 2
PERCENTILE_DIGITS = 1

# 卡 9-14 D6：缺口与免责是常量，每份日报都带
DISCLAIMER_LINES: tuple[str, ...] = (
    "加密：funding=n/a、macro=n/a；L3 燃料 = volume_profile(proxy)（成交密集区代理，不是清算热图）。",
    "美股：gex=n/a、etf=n/a、macro=n/a、funding=n/a；L3 燃料 = volume_profile(proxy)。",
    "口径：默认阈值在 7-x 回测 FAIL（修正 R 基准后样本外最好 PF≈1.17）→ 本报告是待观察池 / 结构监控，"
    "不构成任何买卖建议。",
)

DECISION_HEADER = "| # | 标的 | 决策 | 方向 | 原因 | odds | rr | 市值 | 错误 |"
DECISION_RULE = "|---|---|---|---|---|---|---|---|---|"
SWING_HEADER = "| 组 | 标的 | n | close | SMA20 | SMA50 | SMA200 | RSI14 | RSI2 | ATR% | 量比 | BBW分位 | 命中 | 错误 |"
SWING_RULE = "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"
EMPTY_TABLE = "（无行）"


@dataclass(frozen=True, slots=True)
class ReportMeta:
    """日报元信息（时间由调用方传入，渲染层不取当前时间）。"""

    title: str
    generated_at: str


@dataclass(frozen=True, slots=True)
class DecisionRow:
    """结构快照的一行（扫描脚本 ``--json`` 的一行翻译而来）。"""

    rank: int
    symbol: str
    decision: str
    direction: str = DASH
    reason: str = DASH
    odds: str = DASH
    reward_risk: str = DASH
    mcap: str = DASH
    error: str = DASH


@dataclass(frozen=True, slots=True)
class DecisionSection:
    """一段结构快照（加密 / 美股）；整段失败时只带 ``error``。"""

    title: str
    rows: tuple[DecisionRow, ...] = ()
    summary: str = DASH
    error: str | None = None


@dataclass(frozen=True, slots=True)
class SwingRow:
    """日线波段的一行：指标 + 命中（样本不足的字段是 ``None``，失败行只带 ``error``）。"""

    group: str
    symbol: str
    bars: int
    close: float | None = None
    sma20: float | None = None
    sma50: float | None = None
    sma200: float | None = None
    rsi14: float | None = None
    rsi2: float | None = None
    atr_pct: float | None = None
    volume_ratio: float | None = None
    compression_percentile: float | None = None
    hits: tuple[str, ...] = ()
    error: str | None = None


@dataclass(frozen=True, slots=True)
class DailyReport:
    """一份日报：结构快照各段 + 波段段 + 缺口与免责。"""

    meta: ReportMeta
    sections: tuple[DecisionSection, ...]
    swing: tuple[SwingRow, ...]
    notes: tuple[str, ...] = DISCLAIMER_LINES


def parse_scan_rows(payload: object) -> tuple[DecisionRow, ...]:
    """把扫描脚本 ``--json`` 的数组折成 ``DecisionRow``（形状严格：坏行直接报错）。"""
    if not isinstance(payload, list):
        raise SnapshotValidationError(f"{WHERE}.payload", "扫描输出必须是 JSON 数组")
    return tuple(_decision_row(item, index) for index, item in enumerate(payload))


def summarize_decisions(rows: Sequence[DecisionRow]) -> str:
    """段内汇总：``scanned=… ok=… error=… trade=…``（与扫描脚本同一口径）。"""
    scanned = len(rows)
    errors = sum(1 for row in rows if row.decision == ERROR_DECISION)
    trades = sum(1 for row in rows if row.decision == TRADE_DECISION)
    return f"scanned={scanned} ok={scanned - errors} error={errors} trade={trades}"


def swing_row(group: str, symbol: str, bars: Sequence[PriceBar]) -> SwingRow:
    """用 9-15 的指标 + 四个 setup 折一行波段结果（不下单、不判仓位）。"""
    metrics = swing_metrics(bars)
    hits = evaluate_swing_setups(bars)
    return SwingRow(
        group=group,
        symbol=symbol,
        bars=len(bars),
        close=metrics.close,
        sma20=metrics.sma20,
        sma50=metrics.sma50,
        sma200=metrics.sma200,
        rsi14=metrics.rsi14,
        rsi2=metrics.rsi2,
        atr_pct=metrics.atr_pct,
        volume_ratio=metrics.volume_ratio,
        compression_percentile=metrics.compression_percentile,
        hits=tuple(f"{hit.name}/{hit.direction}" for hit in hits),
    )


def failure_swing_row(group: str, symbol: str, error: str) -> SwingRow:
    """取数/指标失败时的占位行：只带 ``error``（不拿 0 冒充分位）。"""
    return SwingRow(group=group, symbol=symbol, bars=0, error=error)


def render_markdown(report: DailyReport) -> str:
    """渲染 Markdown：标题层级 H1 → H2 → H3，表格为标准 Markdown 表。"""
    lines: list[str] = [
        f"# {report.meta.title}",
        "",
        f"- 生成时间（UTC）：{report.meta.generated_at}",
        "",
        "## 一、结构快照（引擎十层）",
        "",
    ]
    for index, section in enumerate(report.sections, start=1):
        lines.extend(_markdown_section(index, section))
    lines.extend(["## 二、日线波段 setup（卡 9-15）", ""])
    lines.extend(_swing_table(report.swing))
    lines.extend(["", "## 三、缺口与免责", ""])
    lines.extend(f"- {_cell(note)}" for note in report.notes)
    return "\n".join(lines)


def render_json(report: DailyReport) -> str:
    """渲染机读 JSON（键稳定、``sort_keys=True``、``json.loads`` 可原样读回）。"""
    payload = {
        "meta": {
            "title": report.meta.title,
            "generated_at": report.meta.generated_at,
        },
        "sections": [_section_payload(section) for section in report.sections],
        "swing": [_swing_payload(row) for row in report.swing],
        "notes": list(report.notes),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _markdown_section(index: int, section: DecisionSection) -> list[str]:
    """一段结构快照的 Markdown 行（段失败只写失败行，不画空表）。"""
    lines = [f"### {index}) {section.title}", ""]
    if section.error is not None:
        lines.append(f"- 本段失败：{_cell(section.error)}")
        lines.append("")
        return lines
    lines.extend(_decision_table(section.rows))
    lines.append(f"- {_cell(section.summary)}")
    lines.append("")
    return lines


def _decision_table(rows: Sequence[DecisionRow]) -> list[str]:
    if not rows:
        return [EMPTY_TABLE]
    lines = [DECISION_HEADER, DECISION_RULE]
    lines.extend(
        f"| {row.rank} | {_cell(row.symbol)} | {_cell(row.decision)} | {_cell(row.direction)} "
        f"| {_cell(row.reason)} | {_cell(row.odds)} | {_cell(row.reward_risk)} "
        f"| {_cell(row.mcap)} | {_cell(row.error)} |"
        for row in rows
    )
    return lines


def _swing_table(rows: Sequence[SwingRow]) -> list[str]:
    if not rows:
        return [EMPTY_TABLE]
    lines = [SWING_HEADER, SWING_RULE]
    lines.extend(
        f"| {_cell(row.group)} | {_cell(row.symbol)} | {row.bars} | {_price(row.close)} "
        f"| {_num(row.sma20, SMA_DIGITS)} | {_num(row.sma50, SMA_DIGITS)} "
        f"| {_num(row.sma200, SMA_DIGITS)} | {_num(row.rsi14, RSI_DIGITS)} "
        f"| {_num(row.rsi2, RSI_DIGITS)} | {_num(row.atr_pct, ATR_DIGITS)} "
        f"| {_num(row.volume_ratio, RATIO_DIGITS)} "
        f"| {_num(row.compression_percentile, PERCENTILE_DIGITS)} "
        f"| {_hits(row.hits)} | {_cell(row.error)} |"
        for row in rows
    )
    return lines


def _decision_row(item: object, index: int) -> DecisionRow:
    """解析一行扫描结果；缺必需键 / 类型不对 → ``SnapshotValidationError``。"""
    where = f"{WHERE}.rows[{index}]"
    if not isinstance(item, dict):
        raise SnapshotValidationError(where, "每一行必须是 JSON 对象")
    rank = item.get("rank")
    symbol = item.get("symbol")
    decision = item.get("decision")
    if not isinstance(rank, int) or isinstance(rank, bool):
        raise SnapshotValidationError(f"{where}.rank", "rank 必须是整数")
    if not isinstance(symbol, str) or not symbol.strip():
        raise SnapshotValidationError(f"{where}.symbol", "symbol 必须是非空字符串")
    if not isinstance(decision, str) or not decision.strip():
        raise SnapshotValidationError(f"{where}.decision", "decision 必须是非空字符串")
    return DecisionRow(
        rank=rank,
        symbol=symbol,
        decision=decision,
        direction=_text(item.get("direction")),
        reason=_text(item.get("no_trade_reason")),
        odds=_text(item.get("odds")),
        reward_risk=_text(item.get("reward_risk")),
        mcap=_mcap(item.get("market_cap_usd")),
        error=_text(item.get("error")),
    )


def _text(value: object) -> str:
    """可选字段的文本化：缺失 / 空白串 → ``-``。"""
    if value is None:
        return DASH
    if isinstance(value, str) and not value.strip():
        return DASH
    return str(value)


def _mcap(value: object) -> str:
    """市值只在是 ``float`` 时渲染（``int`` / 字符串不猜，回落 ``-``）。"""
    if not isinstance(value, float):
        return DASH
    return f"mcap={value / BILLION:.2f}B"


def _cell(value: object) -> str:
    """表格单元：换行压成空格、``|`` 转义（否则表格会断）。"""
    text = DASH if value is None else str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _num(value: float | None, digits: int) -> str:
    return DASH if value is None else f"{value:.{digits}f}"


def _price(value: float | None) -> str:
    return DASH if value is None else f"{value:.6g}"


def _hits(hits: Sequence[str]) -> str:
    return "; ".join(hits) if hits else DASH


def _section_payload(section: DecisionSection) -> dict[str, object]:
    return {
        "title": section.title,
        "summary": section.summary,
        "error": section.error,
        "rows": [
            {
                "rank": row.rank,
                "symbol": row.symbol,
                "decision": row.decision,
                "direction": row.direction,
                "reason": row.reason,
                "odds": row.odds,
                "reward_risk": row.reward_risk,
                "mcap": row.mcap,
                "error": row.error,
            }
            for row in section.rows
        ],
    }


def _swing_payload(row: SwingRow) -> dict[str, object]:
    return {
        "group": row.group,
        "symbol": row.symbol,
        "bars": row.bars,
        "close": row.close,
        "sma20": row.sma20,
        "sma50": row.sma50,
        "sma200": row.sma200,
        "rsi14": row.rsi14,
        "rsi2": row.rsi2,
        "atr_pct": row.atr_pct,
        "volume_ratio": row.volume_ratio,
        "compression_percentile": row.compression_percentile,
        "hits": list(row.hits),
        "error": row.error,
    }


__all__ = [
    "DISCLAIMER_LINES",
    "DailyReport",
    "DecisionRow",
    "DecisionSection",
    "ReportMeta",
    "SwingRow",
    "failure_swing_row",
    "parse_scan_rows",
    "render_json",
    "render_markdown",
    "summarize_decisions",
    "swing_row",
]
