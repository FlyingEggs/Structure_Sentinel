"""全品种十层日报 v2 的纯函数层（卡 9-17）：数据结构 + 分档 + R:R + 渲染。

职责边界（本模块**零 I/O**、不取当前时间、不发请求）：

- ``InstrumentRow`` = 一只品种的决策行（十层结论 + 闸门 + 缺口 + 波段命中 + 备注）；
- ``risk_reward`` = R:R 与风险/目标幅度（口径同 ``scan_us_market._reward_risk``，缺失不猜）；
- ``tier_of`` = 五档分类（TRADE / NEED_CONFIRM / WAIT / NO_TRADE / ERROR，唯一事实来源）；
- ``render_markdown`` / ``render_json`` = 富信息渲染（重点候选逐条卡片 + 其余一行摘要表 + 口径免责）。
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from structure_sentinel.models.analysis import (
    FlowEvidence,
    FragilityEvidence,
    InventoryEvidence,
    LiquidationEvidence,
)
from structure_sentinel.services.daily_report import DISCLAIMER_LINES, ReportMeta
from structure_sentinel.services.evidence import (
    CRITICAL_LAYER_TOTAL,
    EVIDENCE_FACTORS,
    EVIDENCE_HIGH,
    EVIDENCE_LOW,
    EVIDENCE_MEDIUM,
    EVIDENCE_RATINGS,
    EVIDENCE_SPECULATIVE,
    grade,
)
from structure_sentinel.services.expectancy import SetupModel

WHERE = "watchlist_report"
DASH = "-"
PERCENT = 100.0

TRADE_DECISION = "TRADE"
WAIT_DECISION = "WAIT_CONFIRMATION"
NO_TRADE_DECISION = "NO_TRADE"
NEED_CONFIRM_GATE = "NEED_CONFIRM"

TIER_TRADE = "TRADE"
TIER_NEED_CONFIRM = "NEED_CONFIRM"
TIER_WAIT = "WAIT"
TIER_NO_TRADE = "NO_TRADE"
TIER_ERROR = "ERROR"
FOCUS_TIERS: tuple[str, ...] = (TIER_TRADE, TIER_NEED_CONFIRM, TIER_WAIT)
FUTURES_NOTE = "商品期货：只认主力连续（RB0 / M0），不考虑换月，合约月份由人工处理。"
WATCHLIST_NOTES: tuple[str, ...] = (*DISCLAIMER_LINES, FUTURES_NOTE)

PRICE_DIGITS = 6
RR_DIGITS = 2
PCT_DIGITS = 2
CONF_DIGITS = 2

REST_HEADER = "| 品种 | 资产类 | 决策 | 方向 | 原因 | 闸门 | 缺失层 | 错误 |"
REST_RULE = "|---|---|---|---|---|---|---|---|"
EMPTY = "（无）"
# 卡 9-39：信号可信度（数据完整性折扣）——只影响呈现，不改引擎 `confidence` / `tier`
# 卡 9-40：折扣表下沉到 `services/evidence.py`（唯一事实源；引擎/闸门/呈现层共用），此处只做别名
RATING_HIGH = EVIDENCE_HIGH
RATING_MEDIUM = EVIDENCE_MEDIUM
RATING_LOW = EVIDENCE_LOW
RATING_SPECULATIVE = EVIDENCE_SPECULATIVE
SIGNAL_RATINGS = EVIDENCE_RATINGS
CREDIBILITY_FACTORS = EVIDENCE_FACTORS
# 卡 9-42：`ERROR` 行（没跑出信号）**没有**可信度可评——不许因为「缺口为空」被判成 HIGH
RATING_NOT_APPLICABLE = "N/A"
ACTION_HINT_ERROR = "无信号（ERROR）"
ACTION_HINTS: dict[str, str] = {
    RATING_HIGH: "可按计划",
    RATING_MEDIUM: "可按计划（注意缺口）",
    RATING_LOW: "降半仓候选",
    RATING_SPECULATIVE: "仅候选（不下单）",
    RATING_NOT_APPLICABLE: ACTION_HINT_ERROR,
}
GAP_L4 = "capital"
GAP_L36 = "fragility"
PROXY_L3_MARKER = "volume_profile(proxy)"
L36_REASONING_KEY = "layer_3_6_fragility"
SKIPPED_MARKER = "SKIPPED"
CREDIBILITY_DIGITS = 2


@dataclass(frozen=True, slots=True)
class RiskReward:
    """R:R 与幅度三元组（任一价缺失 / 非法 → 三个全 ``None``）。"""

    reward_risk: float | None
    risk_pct: float | None
    reward_pct: float | None


NO_RISK_REWARD = RiskReward(None, None, None)


@dataclass(frozen=True, slots=True)
class InstrumentRow:
    """一只品种的决策行（缺失一律 ``None`` / ``-``，不填 0）。"""

    instrument: str
    asset_class: str
    symbol: str
    decision: str = DASH
    direction: str = DASH
    no_trade_reason: str | None = None
    entry: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    reward_risk: float | None = None
    risk_pct: float | None = None
    reward_pct: float | None = None
    position_size_pct: float | None = None
    leverage: float | None = None
    confidence: float | None = None
    gate_status: str = DASH
    gate_reason: str = DASH
    data_gaps: tuple[str, ...] = ()
    swing_hits: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    error: str | None = None
    # 卡 9-27：逐层留痕（`(layer_* 键, 标签)` 有序对）与参考模型（价位几何换算，不是预测）
    reasoning: tuple[tuple[str, str], ...] = ()
    model: SetupModel | None = None
    # 卡 9-59：L4 数值证据（**只有币圈**有 funding 四项）与 L3.6 分位（**全资产类**）→ 喂给 AI
    flow: FlowEvidence | None = None
    fragility: FragilityEvidence | None = None
    # 卡 9-61：本地清算流窗口统计（9-54 落盘；采样；无数据 → None，不造 0）
    liquidations: LiquidationEvidence | None = None
    # 卡 9-66：交易所仓单 / 库存（商品供给端；缺 → None，不造 0）
    inventory: InventoryEvidence | None = None


@dataclass(frozen=True, slots=True)
class WatchlistReport:
    """一份全品种日报：元信息 + 逐品种行 + 口径与免责。"""

    meta: ReportMeta
    rows: tuple[InstrumentRow, ...]
    notes: tuple[str, ...] = WATCHLIST_NOTES


def risk_reward(
    entry: float | None, stop: float | None, take_profit: float | None
) -> RiskReward:
    """R:R = |tp−entry|/|entry−stop|；风险/目标幅度按入场价百分比（不猜缺失值）。"""
    if entry is None or stop is None or take_profit is None:
        return NO_RISK_REWARD
    if entry <= 0.0:
        return NO_RISK_REWARD
    risk = abs(entry - stop)
    if risk == 0.0:
        return NO_RISK_REWARD
    return RiskReward(
        reward_risk=abs(take_profit - entry) / risk,
        risk_pct=risk / entry * PERCENT,
        reward_pct=abs(take_profit - entry) / entry * PERCENT,
    )


def tier_of(row: InstrumentRow) -> str:
    """五档分类（D5）：error → ERROR；TRADE → TRADE；闸门 NEED_CONFIRM → NEED_CONFIRM；…"""
    if row.error is not None:
        return TIER_ERROR
    if row.decision == TRADE_DECISION:
        return TIER_TRADE
    if row.gate_status == NEED_CONFIRM_GATE:
        return TIER_NEED_CONFIRM
    if row.decision == WAIT_DECISION:
        return TIER_WAIT
    if row.decision == NO_TRADE_DECISION:
        return TIER_NO_TRADE
    return TIER_ERROR


@dataclass(frozen=True, slots=True)
class SignalCredibility:
    """卡 9-39：信号可信度（由**数据完整性**推导；与引擎 `confidence`（赔率口径）是两件事）。"""

    rating: str
    factor: float
    missing: tuple[str, ...]
    proxy_l3: bool
    coverage: int
    coverage_total: int
    discounted_confidence: float | None
    action_hint: str


def _l36_skipped(row: InstrumentRow) -> bool:
    """逐层留痕里 L3.6 是否 SKIPPED（没有输入）。"""
    return any(
        key == L36_REASONING_KEY and SKIPPED_MARKER in value
        for key, value in row.reasoning
    )


def _error_credibility() -> SignalCredibility:
    """卡 9-42：`ERROR` 行没有信号 → 评级 `N/A`（`coverage 0/3`、`factor 0.0`、无参考置信度）。"""
    return SignalCredibility(
        rating=RATING_NOT_APPLICABLE,
        factor=0.0,
        missing=(),
        proxy_l3=False,
        coverage=0,
        coverage_total=CRITICAL_LAYER_TOTAL,
        discounted_confidence=None,
        action_hint=ACTION_HINT_ERROR,
    )


def signal_credibility(row: InstrumentRow) -> SignalCredibility:
    """按数据完整性折算信号可信度（卡 9-39 D1 / 9-40 D1）：缺证据 → 降级，**不改 row.confidence**。

    卡 9-42：`ERROR`（取数/判定失败、没跑出信号）先短路成 `N/A`——它的 `data_gaps` / `reasoning`
    都是空的，按缺口口径会被误判成「三层齐全 → HIGH」。
    """
    if tier_of(row) == TIER_ERROR:
        return _error_credibility()
    gaps = set(row.data_gaps)
    graded = grade(
        l4_present=GAP_L4 not in gaps,
        l36_present=GAP_L36 not in gaps and not _l36_skipped(row),
        l3_proxy=any(PROXY_L3_MARKER in note for note in row.notes),
    )
    discounted = (
        None
        if row.confidence is None
        else round(row.confidence * graded.factor, CREDIBILITY_DIGITS)
    )
    return SignalCredibility(
        rating=graded.rating,
        factor=graded.factor,
        missing=graded.missing,
        proxy_l3=graded.proxy_l3,
        coverage=graded.coverage,
        coverage_total=graded.coverage_total,
        discounted_confidence=discounted,
        action_hint=ACTION_HINTS[graded.rating],
    )


def credibility_tag(row: InstrumentRow) -> str:
    """``[SPECULATIVE]`` 形式的后缀（邮件点名用）。"""
    return f"[{signal_credibility(row).rating}]"


def render_markdown(report: WatchlistReport) -> str:
    """渲染 Markdown：重点候选逐条卡片（三档）+ 其余摘要表 + 口径与免责。"""
    lines: list[str] = [
        f"# {report.meta.title}",
        "",
        f"- 生成时间（UTC）：{report.meta.generated_at}",
        "",
        "## 一、重点候选（TRADE / NEED_CONFIRM / WAIT）",
        "",
    ]
    grouped = _grouped(report.rows)
    for tier in FOCUS_TIERS:
        rows = grouped[tier]
        lines.extend([f"### {tier}（{len(rows)}）", ""])
        if not rows:
            lines.extend([EMPTY, ""])
            continue
        for row in rows:
            lines.extend(_card(row))
        lines.append("")
    lines.extend(["## 二、其余（NO_TRADE / ERROR）", ""])
    lines.extend(_rest_table(grouped))
    lines.extend(["", "## 三、口径与免责", ""])
    lines.extend(f"- {_cell(note)}" for note in report.notes)
    return "\n".join(lines)


def render_json(report: WatchlistReport) -> str:
    """机读 JSON（键稳定、``sort_keys=True``、``ensure_ascii=False``）。"""
    payload = {
        "meta": {"title": report.meta.title, "generated_at": report.meta.generated_at},
        "instruments": [_row_payload(row) for row in report.rows],
        "notes": list(report.notes),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _grouped(rows: Sequence[InstrumentRow]) -> dict[str, tuple[InstrumentRow, ...]]:
    """按档位分桶（保持原始顺序；每个档位键一定存在）。"""
    buckets: dict[str, list[InstrumentRow]] = {
        tier: [] for tier in (*FOCUS_TIERS, TIER_NO_TRADE, TIER_ERROR)
    }
    for row in rows:
        buckets[tier_of(row)].append(row)
    return {tier: tuple(items) for tier, items in buckets.items()}


def _card(row: InstrumentRow) -> list[str]:
    """重点候选的富信息卡片（理由 / 价位 / R:R 与幅度 / 仓位杠杆 / 闸门 / 缺口 / 波段）。"""
    return [
        f"#### {row.instrument}（{row.asset_class} · {row.symbol}）· {row.decision} / {row.direction}",
        f"- 理由：{_text(row.no_trade_reason)}",
        f"- 入场 {_price(row.entry)} / 止损 {_price(row.stop_loss)} / 目标 {_price(row.take_profit)}",
        f"- R:R {_num(row.reward_risk, RR_DIGITS)}（风险 {_pct(row.risk_pct)} · 目标 {_pct(row.reward_pct)}）",
        f"- 仓位 {_fraction_pct(row.position_size_pct)} / 杠杆 {_leverage(row.leverage)}"
        f" / 置信度 {_num(row.confidence, CONF_DIGITS)}（赔率口径 min(1, 赔率/3)）",
        *_credibility_lines(row),
        f"- 闸门 {row.gate_status}：{row.gate_reason}",
        f"- 缺失层：{_join(row.data_gaps)}",
        f"- 波段命中：{_join(row.swing_hits)}",
        f"- 备注：{_join(row.notes)}",
    ]


def _credibility_lines(row: InstrumentRow) -> list[str]:
    """卡 9-39：信号可信度 + 证据完整度（紧跟仓位行，一眼可见）。"""
    cred = signal_credibility(row)
    return [
        f"- 信号可信度 {cred.rating}（折扣 ×{cred.factor:.2f} · 建议 {cred.action_hint}）"
        f" · 参考置信度 {_num(cred.discounted_confidence, CREDIBILITY_DIGITS)}",
        f"- 证据完整度 {cred.coverage}/{cred.coverage_total}（缺：{_join(cred.missing)}）",
    ]


def _credibility_payload(row: InstrumentRow) -> dict[str, object]:
    """卡 9-39：机读版信号可信度（追加键，旧消费者忽略）。"""
    cred = signal_credibility(row)
    return {
        "rating": cred.rating,
        "factor": cred.factor,
        "missing": list(cred.missing),
        "proxy_l3": cred.proxy_l3,
        "coverage": cred.coverage,
        "coverage_total": cred.coverage_total,
        "discounted_confidence": cred.discounted_confidence,
        "action_hint": cred.action_hint,
    }


def _rest_table(grouped: dict[str, tuple[InstrumentRow, ...]]) -> list[str]:
    rows = (*grouped[TIER_NO_TRADE], *grouped[TIER_ERROR])
    if not rows:
        return [EMPTY]
    lines = [REST_HEADER, REST_RULE]
    lines.extend(
        f"| {_cell(row.instrument)} | {_cell(row.asset_class)} | {_cell(row.decision)} "
        f"| {_cell(row.direction)} | {_cell(row.no_trade_reason)} | {_cell(row.gate_status)} "
        f"| {_cell(_join(row.data_gaps))} | {_cell(row.error)} |"
        for row in rows
    )
    return lines


def _row_payload(row: InstrumentRow) -> dict[str, object]:
    return {
        "tier": tier_of(row),
        "instrument": row.instrument,
        "asset_class": row.asset_class,
        "symbol": row.symbol,
        "decision": row.decision,
        "direction": row.direction,
        "no_trade_reason": row.no_trade_reason,
        "entry": row.entry,
        "stop_loss": row.stop_loss,
        "take_profit": row.take_profit,
        "reward_risk": row.reward_risk,
        "risk_pct": row.risk_pct,
        "reward_pct": row.reward_pct,
        "position_size_pct": row.position_size_pct,
        "leverage": row.leverage,
        "confidence": row.confidence,
        "gate_status": row.gate_status,
        "gate_reason": row.gate_reason,
        "data_gaps": list(row.data_gaps),
        "swing_hits": list(row.swing_hits),
        "notes": list(row.notes),
        "error": row.error,
        "reasoning": dict(row.reasoning),
        "model": None if row.model is None else asdict(row.model),
        "flow": None if row.flow is None else asdict(row.flow),
        "fragility": None if row.fragility is None else asdict(row.fragility),
        "liquidations": (
            None if row.liquidations is None else asdict(row.liquidations)
        ),
        "inventory": None if row.inventory is None else asdict(row.inventory),
        "signal_credibility": _credibility_payload(row),
    }


def _text(value: str | None) -> str:
    if value is None or not value.strip():
        return DASH
    return value


def _cell(value: object) -> str:
    text = DASH if value is None else str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _price(value: float | None) -> str:
    return DASH if value is None else f"{value:.{PRICE_DIGITS}g}"


def _num(value: float | None, digits: int) -> str:
    return DASH if value is None else f"{value:.{digits}f}"


def _pct(value: float | None) -> str:
    return DASH if value is None else f"{value:.{PCT_DIGITS}f}%"


def _fraction_pct(value: float | None) -> str:
    return DASH if value is None else f"{value * PERCENT:.{PCT_DIGITS}f}%"


def _leverage(value: float | None) -> str:
    return DASH if value is None else f"{value:g}x"


def _join(values: Sequence[str]) -> str:
    return ", ".join(values) if values else DASH


__all__ = [
    "ACTION_HINTS",
    "CREDIBILITY_FACTORS",
    "FOCUS_TIERS",
    "NO_RISK_REWARD",
    "RATING_HIGH",
    "RATING_LOW",
    "RATING_MEDIUM",
    "RATING_SPECULATIVE",
    "SIGNAL_RATINGS",
    "WATCHLIST_NOTES",
    "InstrumentRow",
    "RiskReward",
    "SignalCredibility",
    "WatchlistReport",
    "credibility_tag",
    "render_json",
    "render_markdown",
    "risk_reward",
    "signal_credibility",
    "tier_of",
]
