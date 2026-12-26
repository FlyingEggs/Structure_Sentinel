"""十层分析定时邮件（卡 9-26；卡 9-33 重排：总结 → 逐品种详情 → AI 叙事段）：解析 / 渲染 / 时段调度（纯函数层）。

口径（卡 9-26 D1..D7 + 卡 9-33 D1..D3）：

- 输入是 9-17 ``scripts/watchlist_report.py --out-json`` 的 JSON（``instruments[]``），
  逐行折成 9-17 的 ``InstrumentRow``（**不重算任何指标**）；坏形状一律 ``SnapshotValidationError``；
  **tier 不信 JSON 里的字段**，一律用 9-17 ``tier_of`` 重算（唯一事实来源）；
- 时段（UTC+8；中国无夏令时，不用 ``zoneinfo`` —— Windows 缺 tzdata 会炸）：**周一至周五**，
  **08:50 起每小时**（08:50 / 09:50 / … / 23:50，共 16 个 slot）；00:00–08:49 与周末不发；
- 渲染（9-33）：标题带北京时间 + 五档计数；正文 = **一、总结**（入场 / 待观察点名）→ **二、逐品种详情**
  （按 tier 顺序，块间 ``DIGEST_SEPARATOR`` 虚线）→ **三、AI 叙事**（只读 9-34 产物）→ 四、口径与免责；纯文本单封；
- 去重：``should_fire(now, last_slot)`` —— 落在 slot 且该 slot 还没发过；
- 零 I/O、不取当前时间、不连 SMTP（发送在 ``scripts/monitor.py --digest``）。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.ai_narrative import (
    SKIPPED_PREFIX,
    SUGGESTED_TIERS,
    focus_item_extra_lines,
)
from structure_sentinel.services.expectancy import MODEL_DISCLAIMER, SetupModel
from structure_sentinel.services.layer_notes import describe_layers, early_exit_note
from structure_sentinel.services.watchlist_report import (
    RATING_HIGH,
    TIER_ERROR,
    TIER_NEED_CONFIRM,
    TIER_NO_TRADE,
    TIER_TRADE,
    TIER_WAIT,
    WATCHLIST_NOTES,
    InstrumentRow,
    credibility_tag,
    signal_credibility,
    tier_of,
)

WHERE = "email_digest"
DASH = "-"
EMPTY = "（无）"
PERCENT = 100.0
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
LOCAL_FORMAT = "%Y-%m-%d %H:%M"
UTC = timezone.utc
CST_OFFSET = timedelta(hours=8)
CST = timezone(CST_OFFSET)
ONE_HOUR = timedelta(hours=1)
# 卡 9-33：先总结（入场 / 待观察点名）→ 逐品种详情（块间虚线）→ AI 叙事段（读 9-34 产物）
DIGEST_SEPARATOR = " ".join(["-"] * 20)
# 卡 9-55：观察段只在「本轮有候选卡」时插入；不传 observe 时后面的编号与今天一致（旧金标零改动）
AI_TITLE = "三、AI 叙事（DeepSeek）"
NOTES_TITLE = "四、口径与免责"
OBSERVE_HEADING = "三、观察（扫荡候选，只观察，不是入场信号）"
AI_TITLE_AFTER_OBSERVE = "四、AI 叙事（DeepSeek）"
NOTES_TITLE_AFTER_OBSERVE = "五、口径与免责"
ENTRY_TIER = TIER_TRADE
WATCH_TIERS: tuple[str, ...] = (TIER_NEED_CONFIRM, TIER_WAIT)
DETAIL_TIERS: tuple[str, ...] = (
    TIER_TRADE,
    TIER_NEED_CONFIRM,
    TIER_WAIT,
    TIER_NO_TRADE,
    TIER_ERROR,
)
# 卡 9-36 阶段 D：详情段只展开重点档（TRADE / NEED_CONFIRM / WAIT），其余档收成一行摘要
EXPAND_TIERS: tuple[str, ...] = (ENTRY_TIER, *WATCH_TIERS)
AI_NOTES: tuple[str, ...] = (
    "AI 只在 packet 数据内叙事，不构成买卖建议；程序判定（decision / gate / tier）未被改写。",
    "AI 可联网补充实时数据（外部事实必须带 http(s) 来源 URL）；方向倾斜 / 建议档位只是 AI 参考，不是程序判定。",
)
AI_TOP_N = 3
# 卡 9-62：AI 建议档位分组与段首汇总（**只是 AI 建议，不改程序 tier**）
TIER_SUMMARY_PREFIX = "AI 建议档位"
TIER_GROUP_TEMPLATE = "【建议档位 {tier}】（AI 建议，非程序判定）"
AI_CONF_DIGITS = 2
SLOT_MINUTE = 50
FIRST_SLOT_HOUR = 8
LAST_SLOT_HOUR = 23
ACTIVE_WEEKDAYS: frozenset[int] = frozenset({0, 1, 2, 3, 4})
STATE_VERSION = 1
PERCENT = 100.0
PRICE_DIGITS = 6
RR_DIGITS = 2
PCT_DIGITS = 2
CONF_DIGITS = 2
TIERS: tuple[str, ...] = (
    TIER_TRADE,
    TIER_NEED_CONFIRM,
    TIER_WAIT,
    TIER_NO_TRADE,
    TIER_ERROR,
)
TEXT_KEYS: tuple[str, ...] = (
    "asset_class",
    "symbol",
    "decision",
    "direction",
    "gate_status",
    "gate_reason",
)
NUMBER_KEYS: tuple[str, ...] = (
    "entry",
    "stop_loss",
    "take_profit",
    "reward_risk",
    "risk_pct",
    "reward_pct",
    "position_size_pct",
    "leverage",
    "confidence",
)
LIST_KEYS: tuple[str, ...] = ("data_gaps", "swing_hits", "notes")


def parse_report(payload: object) -> tuple[InstrumentRow, ...]:
    """9-17 ``--out-json`` 的 JSON 对象 → ``InstrumentRow`` 元组（坏形状报错）。"""
    if not isinstance(payload, Mapping):
        raise SnapshotValidationError(f"{WHERE}.payload", "十层日报必须是 JSON 对象")
    items = payload.get("instruments")
    if not isinstance(items, list):
        raise SnapshotValidationError(f"{WHERE}.instruments", "instruments 必须是数组")
    return tuple(_row(item, index) for index, item in enumerate(items))


def _row(item: object, index: int) -> InstrumentRow:
    where = f"{WHERE}.instruments[{index}]"
    if not isinstance(item, Mapping):
        raise SnapshotValidationError(where, "每一行必须是 JSON 对象")
    instrument = item.get("instrument")
    if not isinstance(instrument, str) or not instrument.strip():
        raise SnapshotValidationError(
            f"{where}.instrument", "instrument 必须是非空字符串"
        )
    texts = {key: _text(item.get(key), f"{where}.{key}") for key in TEXT_KEYS}
    numbers = {key: _number(item.get(key), f"{where}.{key}") for key in NUMBER_KEYS}
    lists = {key: _texts(item.get(key), f"{where}.{key}") for key in LIST_KEYS}
    return InstrumentRow(
        instrument=instrument,
        asset_class=texts["asset_class"],
        symbol=texts["symbol"],
        decision=texts["decision"],
        direction=texts["direction"],
        no_trade_reason=_optional_text(
            item.get("no_trade_reason"), f"{where}.no_trade_reason"
        ),
        entry=numbers["entry"],
        stop_loss=numbers["stop_loss"],
        take_profit=numbers["take_profit"],
        reward_risk=numbers["reward_risk"],
        risk_pct=numbers["risk_pct"],
        reward_pct=numbers["reward_pct"],
        position_size_pct=numbers["position_size_pct"],
        leverage=numbers["leverage"],
        confidence=numbers["confidence"],
        gate_status=texts["gate_status"],
        gate_reason=texts["gate_reason"],
        data_gaps=lists["data_gaps"],
        swing_hits=lists["swing_hits"],
        notes=lists["notes"],
        error=_optional_text(item.get("error"), f"{where}.error"),
        reasoning=_reasoning(item.get("reasoning"), f"{where}.reasoning"),
        model=_model(item.get("model"), f"{where}.model"),
    )


def _text(value: object, where: str) -> str:
    if value is None:
        return DASH
    if not isinstance(value, str):
        raise SnapshotValidationError(where, "必须是字符串或 null")
    return value or DASH


def _optional_text(value: object, where: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise SnapshotValidationError(where, "必须是字符串或 null")
    return value


def _number(value: object, where: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SnapshotValidationError(where, "必须是数字或 null")
    return float(value)


def _texts(value: object, where: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or any(not isinstance(part, str) for part in value):
        raise SnapshotValidationError(where, "必须是字符串数组")
    return tuple(value)


def _reasoning(value: object, where: str) -> tuple[tuple[str, str], ...]:
    """逐层留痕：``{layer_*: 标签}`` → 有序对；缺 → ``()``，坏形状报错。"""
    if value is None:
        return ()
    if not isinstance(value, Mapping):
        raise SnapshotValidationError(where, "必须是 JSON 对象或 null")
    pairs: list[tuple[str, str]] = []
    for key, item in value.items():
        if not isinstance(key, str) or not isinstance(item, str):
            raise SnapshotValidationError(where, "键和值都必须是字符串")
        pairs.append((key, item))
    return tuple(pairs)


def _model(value: object, where: str) -> SetupModel | None:
    """参考模型：``{字段: 数字|null}`` → ``SetupModel``；缺 → ``None``，坏形状报错。"""
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise SnapshotValidationError(where, "必须是 JSON 对象或 null")
    return SetupModel(
        reward_risk=_number(value.get("reward_risk"), f"{where}.reward_risk"),
        breakeven_win_rate=_number(
            value.get("breakeven_win_rate"), f"{where}.breakeven_win_rate"
        ),
        win_rate=_number(value.get("win_rate"), f"{where}.win_rate"),
        risk_probability=_number(
            value.get("risk_probability"), f"{where}.risk_probability"
        ),
        expectancy_r=_number(value.get("expectancy_r"), f"{where}.expectancy_r"),
        expectancy_pct=_number(value.get("expectancy_pct"), f"{where}.expectancy_pct"),
        kelly_fraction=_number(value.get("kelly_fraction"), f"{where}.kelly_fraction"),
    )


def _beijing(now: datetime) -> datetime:
    """任意带时区时间 → 北京时间（固定 +8 偏移；**不依赖机器本地时区**）。"""
    return (now.astimezone(UTC) + CST_OFFSET).replace(tzinfo=CST)


def tier_counts(rows: Sequence[InstrumentRow]) -> tuple[tuple[str, int], ...]:
    """五档有序计数（``TIERS`` 顺序；缺失档记 0）。"""
    counts = {tier: 0 for tier in TIERS}
    for row in rows:
        counts[tier_of(row)] += 1
    return tuple((tier, counts[tier]) for tier in TIERS)


def local_day(now: datetime) -> str:
    """北京时间日期（``YYYY-MM-DD``；缓存键，卡 9-33 D4）。"""
    return _beijing(now).date().isoformat()


def parse_ai_result(payload: object) -> Mapping[str, object] | None:
    """9-31/9-34 的 ``data/ai/<day>.json`` → 映射；非对象 → ``None``（不崩、不猜）。"""
    return payload if isinstance(payload, Mapping) else None


def render_digest(
    rows: Sequence[InstrumentRow],
    *,
    now: datetime,
    ai: Mapping[str, object] | None = None,
    ai_status: str | None = None,
    observe: Sequence[str] | None = None,
) -> tuple[str, str]:
    """十层分析邮件 ``(subject, body)``（卡 9-26 + 卡 9-33 重排：总结 → 逐品种 → AI 段）。

    卡 9-55：``observe`` 传了（且非空）才插入「三、观察」段（后续两段顺延为 四 / 五）；
    不传 / 空时正文与今天**逐字相同**（旧金标零改动）。
    """
    local = _beijing(now)
    subject = f"[Structure_Sentinel] 十层分析 {local.strftime(LOCAL_FORMAT)}（北京）· {_tier_summary(rows)}"
    lines = [
        "Structure_Sentinel 十层分析",
        f"生成时间（UTC）：{now.astimezone(UTC).strftime(STAMP_FORMAT)}",
        f"生成时间（北京）：{local.strftime(LOCAL_FORMAT)}",
        "",
    ]
    lines.extend(render_summary_block(rows))
    lines.extend(["", "二、逐品种详情", ""])
    lines.extend(_detail_blocks(rows))
    lines.append("")
    ai_title, notes_title = _tail_titles(bool(observe))
    if observe:
        lines.extend([OBSERVE_HEADING, *observe, ""])
    lines.extend(render_ai_block(ai, status=ai_status, heading=ai_title))
    lines.extend([notes_title, ""])
    lines.extend(
        f"- {note}" for note in (*WATCHLIST_NOTES, MODEL_DISCLAIMER, *AI_NOTES)
    )
    return subject, "\n".join(lines)


def _tail_titles(has_observe: bool) -> tuple[str, str]:
    """AI 段 / 口径段的标题：带观察段时顺延一位（三、观察 → 四、AI → 五、口径）。"""
    if has_observe:
        return AI_TITLE_AFTER_OBSERVE, NOTES_TITLE_AFTER_OBSERVE
    return AI_TITLE, NOTES_TITLE


def _tier_summary(rows: Sequence[InstrumentRow]) -> str:
    return " / ".join(f"{tier} {count}" for tier, count in tier_counts(rows))


def render_summary_block(rows: Sequence[InstrumentRow]) -> list[str]:
    """一、总结（卡 9-33 D1 + 卡 9-39 D3）：**先**数据完整性提示，**再**点名（带 ``[评级]``）。"""
    entry = [row for row in rows if tier_of(row) == ENTRY_TIER]
    watch = [row for row in rows if tier_of(row) in WATCH_TIERS]
    counts = dict(tier_counts(rows))
    lines = ["一、总结", f"概览：{_tier_summary(rows)}"]
    weak = [row for row in entry if signal_credibility(row).rating != RATING_HIGH]
    if weak:
        ratings = " / ".join(sorted({signal_credibility(row).rating for row in weak}))
        lines.append(
            f"- 数据完整性提示：入场信号评级 {ratings}"
            "（缺层导致可信度折扣；SPECULATIVE = 仅候选、不建议直接执行）"
        )
    lines.extend(
        [
            f"- 入场候选（{ENTRY_TIER}）{len(entry)} 个：{_name_list(entry, tagged=True)}",
            f"- 待观察（{' / '.join(WATCH_TIERS)}）{len(watch)} 个："
            f"{_name_list(watch, tagged=True)}",
            f"- 不满足（{TIER_NO_TRADE}）{counts[TIER_NO_TRADE]} 个",
            f"- 异常（{TIER_ERROR}）{counts[TIER_ERROR]} 个",
        ]
    )
    return lines


def _name_list(rows: Sequence[InstrumentRow], *, tagged: bool = False) -> str:
    if not rows:
        return EMPTY
    return "、".join(
        f"{row.instrument}（{row.asset_class} · {row.symbol}）"
        + (credibility_tag(row) if tagged else "")
        for row in rows
    )


def _detail_blocks(rows: Sequence[InstrumentRow]) -> list[str]:
    """二、逐品种详情：重点档逐块展开（块间虚线，卡 9-33 D2），其余档一行摘要（卡 9-36 D-D3）。"""
    if not rows:
        return [f"- {EMPTY}"]
    ordered = sorted(rows, key=_detail_key)
    expanded = [row for row in ordered if tier_of(row) in EXPAND_TIERS]
    compact = [row for row in ordered if tier_of(row) not in EXPAND_TIERS]
    lines: list[str] = []
    for index, row in enumerate(expanded):
        if index:
            lines.extend([DIGEST_SEPARATOR, ""])
        lines.extend(_card(row))
    if compact:
        # 卡 9-45：NO_TRADE / ERROR **不进总结正文**，只留一行计数（D4：不能静默少行）
        counts: dict[str, int] = {}
        for row in compact:
            tier = tier_of(row)
            counts[tier] = counts.get(tier, 0) + 1
        parts = " / ".join(f"{tier} {counts[tier]}" for tier in sorted(counts))
        lines.append(f"- {SKIPPED_PREFIX} {len(compact)} 个不适做品种（{parts}）")
    if lines and not lines[-1]:
        lines.pop()
    return lines


def _detail_key(row: InstrumentRow) -> int:
    """tier 排序键（``tier_of`` 必返回 ``DETAIL_TIERS`` 五档之一，无「未知档」分支）。"""
    return DETAIL_TIERS.index(tier_of(row))


def render_ai_block(
    ai: Mapping[str, object] | None,
    *,
    status: str | None = None,
    heading: str = AI_TITLE,
) -> list[str]:
    """三、AI 叙事（DeepSeek）（卡 9-33 D3）：只读 9-34 产物，缺失/关闭只写一行。

    ``heading`` 默认不变（卡 9-55：有观察段时由 ``render_digest`` 传顺延后的标题）。
    """
    lines = [heading, ""]
    if status is not None:
        return [*lines, f"- {status}", ""]
    if ai is None:
        return [*lines, f"- {EMPTY}", ""]
    lines.extend(_ai_reading(ai))
    lines.extend(_ai_table(ai))
    lines.extend(_ai_suggested_tier_summary(ai))
    lines.extend(_ai_focus(ai))
    lines.extend(_ai_observations(ai))
    lines.extend(_ai_problems(ai))
    lines.append("")
    return lines


def _ai_text(value: object) -> str:
    return _or_dash(value if isinstance(value, str) else None)


def _ai_seq(value: object) -> list[object]:
    return list(value) if isinstance(value, list) else []


def _ai_map(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def _ai_reading(ai: Mapping[str, object]) -> list[str]:
    called = ai.get("called")
    skipped = _ai_seq(ai.get("skipped"))
    label = str(called) if called is not None else None
    lines = [
        f"- AI 调用：{_ai_text(label)} 次 · 未送 AI（数据缺失）：{len(skipped)} 个"
    ]
    if ai.get("reason") is not None:
        lines.append(f"- 未调用原因：{_ai_text(ai.get('reason'))}")
    budget = [str(item) for item in _ai_seq(ai.get("skipped_budget"))]
    if budget:
        lines.append(f"- 预算已用尽、本轮未送：{_join(budget)}")
    return lines


def _ai_table(ai: Mapping[str, object]) -> list[str]:
    table = [str(item) for item in _ai_seq(ai.get("table"))]
    if not table:
        return []
    return ["", "规则概览（0 token，确定性）：", *table]


def _ai_focus(ai: Mapping[str, object]) -> list[str]:
    focus = _ai_map(ai.get("focus"))
    items = _focus_items(ai)
    lines: list[str] = []
    error = focus.get("error")
    if error:
        lines.append(f"- 重点层错误：{_ai_text(error)}")
    if not items:
        return [*lines, f"- 重点：{EMPTY}"] if lines else []
    lines.extend(["", "重点（AI 叙事）："])
    for tier, group in _focus_groups(items):
        if tier is not None:
            lines.append(TIER_GROUP_TEMPLATE.format(tier=tier))
        for item in group:
            lines.extend(_focus_item_lines(item))
    return lines


def _focus_item_lines(item: Mapping[str, object]) -> list[str]:
    levels = _ai_map(item.get("levels"))
    return [
        f"- {_ai_text(item.get('symbol'))} · {_ai_text(item.get('verdict'))}"
        f" · 置信度 {_num(_as_number(item.get('confidence')), CONF_DIGITS)}",
        f"  - thesis：{_ai_text(item.get('thesis'))}",
        f"  - trigger：{_ai_text(item.get('trigger'))}",
        f"  - invalidation：{_ai_text(item.get('invalidation'))}",
        f"  - levels：入场 {_as_price(levels.get('entry'))}"
        f" / 止损 {_as_price(levels.get('stop'))}"
        f" / 目标 {_as_price(levels.get('target'))}",
        *(f"  {line}" for line in focus_item_extra_lines(item)),
    ]


def _focus_items(ai: Mapping[str, object]) -> list[Mapping[str, object]]:
    focus = _ai_map(ai.get("focus"))
    return [item for item in _ai_seq(focus.get("items")) if isinstance(item, Mapping)]


def _focus_groups(
    items: Sequence[Mapping[str, object]],
) -> list[tuple[str | None, list[Mapping[str, object]]]]:
    """卡 9-62：按 `suggested_tier` 分组（固定档位序 → 未知档 → 未给）；只有一组时不分组（旧文案不变）。"""
    buckets: dict[str | None, list[Mapping[str, object]]] = {}
    for item in items:
        tier = item.get("suggested_tier")
        key = tier.strip() if isinstance(tier, str) and tier.strip() else None
        buckets.setdefault(key, []).append(item)
    if len(buckets) <= 1:
        return [(None, list(items))]
    order: list[str | None] = [tier for tier in SUGGESTED_TIERS if tier in buckets]
    order.extend(
        sorted(key for key in buckets if key is not None and key not in SUGGESTED_TIERS)
    )
    if None in buckets:
        order.append(None)
    return [(key, buckets[key]) for key in order]


def _ai_suggested_tier_summary(ai: Mapping[str, object]) -> list[str]:
    """卡 9-62：段首一行「AI 建议档位：NEED_CONFIRM 2 / WAIT 1」；没有任何建议档位 → 不打印。"""
    tally: dict[str, int] = {}
    for item in _focus_items(ai):
        tier = item.get("suggested_tier")
        if isinstance(tier, str) and tier.strip():
            key = tier.strip()
            tally[key] = tally.get(key, 0) + 1
    if not tally:
        return []
    order = [tier for tier in SUGGESTED_TIERS if tier in tally]
    order.extend(sorted(tier for tier in tally if tier not in SUGGESTED_TIERS))
    parts = " / ".join(f"{tier} {tally[tier]}" for tier in order)
    return [f"- {TIER_SUMMARY_PREFIX}：{parts}"]


def _as_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _as_price(value: object) -> str:
    number = _as_number(value)
    return DASH if number is None else f"{number:.{PRICE_DIGITS}g}"


def _ai_observations(ai: Mapping[str, object]) -> list[str]:
    summary = _ai_map(ai.get("summary"))
    error = summary.get("error")
    observations = [str(item) for item in _ai_seq(summary.get("observations"))]
    lines: list[str] = []
    if error:
        lines.append(f"- 跨品种错误：{_ai_text(error)}")
    if observations:
        lines.extend(["", "跨品种观察：", *(f"- {item}" for item in observations)])
    return lines


def _ai_problems(ai: Mapping[str, object]) -> list[str]:
    problems = [str(item) for item in _ai_seq(ai.get("problems"))]
    if not problems:
        return ["", "校验问题：0 条"]
    lines = ["", f"校验问题：{len(problems)} 条（前 {AI_TOP_N} 条）"]
    lines.extend(f"- {item}" for item in problems[:AI_TOP_N])
    return lines


def _credibility_lines(row: InstrumentRow) -> list[str]:
    """卡 9-39：信号可信度 + 证据完整度（紧跟仓位行，TRADE 一眼可见）。"""
    cred = signal_credibility(row)
    return [
        f"- 信号可信度 {cred.rating}（折扣 ×{cred.factor:.2f} · 建议 {cred.action_hint}）"
        f" · 参考置信度 {_num(cred.discounted_confidence, CONF_DIGITS)}",
        f"- 证据完整度 {cred.coverage}/{cred.coverage_total}（缺：{_join(cred.missing)}）",
    ]


def _card(row: InstrumentRow) -> list[str]:
    """单品种一块：理由 / 价位 / R:R / 仓位 / 参考模型 / 闸门 / 逐层 / 波段 / 备注（+ 错误）。"""
    lines = [
        f"### {row.instrument}（{row.asset_class} · {row.symbol}）· {tier_of(row)} · "
        f"{row.decision} / {row.direction}",
        f"- 理由：{early_exit_note(row.no_trade_reason)}",
        f"- 入场 {_price(row.entry)} / 止损 {_price(row.stop_loss)} / 目标 {_price(row.take_profit)}",
        f"- R:R {_num(row.reward_risk, RR_DIGITS)}"
        f"（风险 {_pct(row.risk_pct)} · 目标 {_pct(row.reward_pct)}）",
        f"- 仓位 {_fraction_pct(row.position_size_pct)} / 杠杆 {_leverage(row.leverage)}"
        f" / 置信度 {_num(row.confidence, CONF_DIGITS)}（赔率口径 min(1, 赔率/3)）",
        *_credibility_lines(row),
        f"- 参考模型：{_model_text(row.model)}",
        f"- 闸门 {row.gate_status}：{row.gate_reason}",
        f"- 缺失层：{_join(row.data_gaps)}",
        f"- 波段命中：{_join(row.swing_hits)}",
        "- 逐层：",
        *(
            f"  - {note.line}"
            for note in describe_layers(
                dict(row.reasoning), early_exit=row.no_trade_reason
            )
        ),
        f"- 备注：{_join(row.notes)}",
    ]
    if row.error:
        lines.append(f"- 错误：{row.error}")
    lines.append("")
    return lines


def _model_text(model: SetupModel | None) -> str:
    """参考模型一行（缺哪项就少哪项；盈亏比算不出 → 明说算不出）。"""
    if model is None or model.reward_risk is None:
        return f"{DASH}（缺价位，算不出）"
    parts: list[str] = [f"盈亏比 {model.reward_risk:.2f}"]
    if model.breakeven_win_rate is not None:
        parts.append(f"保本胜率 {model.breakeven_win_rate * PERCENT:.1f}%")
    if model.win_rate is not None:
        parts.append(f"几何参考胜率 {model.win_rate * PERCENT:.1f}%")
    if model.risk_probability is not None:
        parts.append(f"止损概率 {model.risk_probability * PERCENT:.1f}%")
    if model.expectancy_r is not None:
        parts.append(f"期望 {model.expectancy_r:+.2f}R")
    if model.expectancy_pct is not None:
        parts.append(f"期望幅度 {model.expectancy_pct:+.2f}%")
    if model.kelly_fraction is not None:
        half = model.kelly_fraction * PERCENT / 2.0
        parts.append(
            f"满 Kelly {model.kelly_fraction * PERCENT:.1f}%（半 Kelly {half:.1f}%）"
        )
    return " ｜ ".join(parts)


def _or_dash(value: str | None) -> str:
    if value is None or not value.strip():
        return DASH
    return value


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


def slot_of(now: datetime) -> datetime | None:
    """``now`` 所在的发送时段起点（UTC+8，秒归零）；不在时段（或周末 / 0 点后）→ ``None``。"""
    start = _beijing(now).replace(second=0, microsecond=0)
    return start if _is_slot_start(start) else None


def next_slot(now: datetime) -> datetime:
    """严格晚于 ``now`` 的下一个发送时段起点（UTC+8；周五 23:50 之后 = 下周一 08:50）。"""
    local = _beijing(now)
    probe = local.replace(minute=SLOT_MINUTE, second=0, microsecond=0)
    if probe <= local:
        probe += ONE_HOUR
    while not _is_slot_start(probe):
        probe += ONE_HOUR
    return probe


def _is_slot_start(candidate: datetime) -> bool:
    return (
        candidate.weekday() in ACTIVE_WEEKDAYS
        and FIRST_SLOT_HOUR <= candidate.hour <= LAST_SLOT_HOUR
        and candidate.minute == SLOT_MINUTE
    )


def should_fire(now: datetime, last_slot: str | None) -> bool:
    """落在发送时段且该时段还没发过 → ``True``。"""
    slot = slot_of(now)
    return slot is not None and slot.isoformat() != last_slot


def parse_digest_state(text: str) -> str | None:
    """解析 ``digest_state.json``：坏 JSON / 缺 ``last_slot`` → ``None``（不崩、不猜历史）。"""
    try:
        payload = json.loads(text)
    except ValueError:
        return None
    if not isinstance(payload, Mapping):
        return None
    value = payload.get("last_slot")
    if not isinstance(value, str) or not value.strip():
        return None
    return value


def dump_digest_state(last_slot: str) -> str:
    """序列化 digest 状态（键稳定 ``sort_keys=True``、缩进 2：逐字可 diff）。

    状态里只有 ISO 时间戳（纯 ASCII），所以**不设** ``ensure_ascii``
    （设成 ``False`` 会多出三个永远等价的变异体，见卡 9-26 §8.4）。
    """
    payload = {"version": STATE_VERSION, "last_slot": last_slot}
    return json.dumps(payload, indent=2, sort_keys=True)


__all__ = [
    "ACTIVE_WEEKDAYS",
    "AI_NOTES",
    "AI_TITLE",
    "AI_TOP_N",
    "CST",
    "DETAIL_TIERS",
    "DIGEST_SEPARATOR",
    "ENTRY_TIER",
    "EXPAND_TIERS",
    "FIRST_SLOT_HOUR",
    "LAST_SLOT_HOUR",
    "NOTES_TITLE",
    "OBSERVE_HEADING",
    "SLOT_MINUTE",
    "TIERS",
    "WATCH_TIERS",
    "dump_digest_state",
    "local_day",
    "next_slot",
    "parse_ai_result",
    "parse_digest_state",
    "parse_report",
    "render_ai_block",
    "render_digest",
    "render_summary_block",
    "should_fire",
    "slot_of",
    "tier_counts",
]
