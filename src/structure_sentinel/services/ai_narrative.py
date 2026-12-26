"""DeepSeek 叙事层的纯函数层（卡 9-31；卡 9-34 增分级触发）：compact 行 / 重点筛选 / prompt / 解析 / 硬校验 / 渲染。

边界：

- **不做 I/O、不发请求**（调 API 在 ``scripts/ai_report.py`` + ``services/sources/deepseek.py``）；
- 输入全部来自 9-30 的 ``packet.json``（缺失一律 ``MISSING``）；**AI 只在这些事实内叙事**；
- **硬校验**（价位幻觉 / 缺失层脑补 / 非法 verdict）→ 该条**降级为「不确定」**并记进 ``problems``，不崩整轮；
- 程序判定（``decision`` / ``gate_status`` / ``tier``）只可引用、不可改写；
- **卡 9-34**：``classify_packets`` 分档（全缺品种不进 prompt）、``render_table`` 规则概览表（0 token）、
  ``build_focus_batch_prompt`` 合并调用、``CallBudget`` 每日预算（默认 ≤2 次/天）；
- **卡 9-37**：概览层分批（``OVERVIEW_BATCH_SIZE=30`` / ``chunk_packets`` / ``merge_overview``）——
  只作用于 ``--mode full``（默认的 ``focus`` 模式零次概览调用）。
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TypedDict

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.market_packet import MISSING


class ItemsPayload(TypedDict):
    """``validate_overview`` / ``validate_focus`` 的返回形状。"""

    items: list[dict[str, object]]


class ObservationsPayload(TypedDict):
    """``validate_summary`` 的返回形状。"""

    observations: list[str]


WHERE = "ai_narrative"
PROMPT_VERSION = 1
RESULT_VERSION = 2
VERDICT_BULL = "偏多"
VERDICT_BEAR = "偏空"
VERDICT_NEUTRAL = "中性"
VERDICT_UNKNOWN = "不确定"
VERDICTS: tuple[str, ...] = (
    VERDICT_BULL,
    VERDICT_BEAR,
    VERDICT_NEUTRAL,
    VERDICT_UNKNOWN,
)
FOCUS_TIERS: tuple[str, ...] = ("TRADE", "NEED_CONFIRM", "WAIT")
# 卡 9-45：不适做档不进「规则概览表」，只在表尾一行计数（前缀固定，便于机读与金标）
TIER_ERROR = "ERROR"
SKIPPED_PREFIX = "已略过"
FOCUS_LIMIT = 12
TAIL_ROWS = 5
MIN_PRIORITY = 1
MAX_PRIORITY = 5
MIN_CONFIDENCE = 0.0
MAX_CONFIDENCE = 1.0
PRICE_TOLERANCE = 1e-6
SUMMARY_MIN_OBSERVATIONS = 3
MAX_OBSERVATIONS = 5
EMPTY = "（无）"
DASH = "-"
JSON_INDENT_SPACES = 2
# 卡 9-34：只对「重点候选」调用 AI；数据缺失（bars 与 ten_layer 全缺）的品种不进 prompt。
MODE_FOCUS = "focus"
MODE_FULL = "full"
DAILY_CALL_BUDGET = 2
SUMMARY_MIN_FOCUS_ITEMS = 2
# 卡 9-37：概览层分批（每批 ≤30 品种 ≈ 1230–1530 token，2048 留余量）；只用于 `--mode full`。
OVERVIEW_BATCH_SIZE = 30
BUDGET_STATE_VERSION = 1
CST_OFFSET_HOURS = 8
TABLE_HEADER = "| symbol | asset | bars | last_close | change_pct | tier | decision | gate | data_gaps |"
TABLE_RULE = "|---|---|---|---|---|---|---|---|---|"

PRICE_KEYS: tuple[str, ...] = ("entry", "stop", "target")
TEN_KEYS: tuple[str, ...] = (
    "tier",
    "decision",
    "direction",
    "entry",
    "stop_loss",
    "take_profit",
    "reward_risk",
    "gate_status",
    "gate_reason",
    "data_gaps",
    "error",
    "reasoning",
)
STATS_KEYS: tuple[str, ...] = (
    "last_close",
    "change_pct",
    "period_high",
    "period_low",
    "avg_volume",
)
BAR_KEYS: tuple[str, ...] = ("date", "open", "high", "low", "close", "volume")

SYSTEM_PROMPT = (
    "你是纪律执行的分析助手：只依据用户给出的 JSON 事实输出结论，不编造任何事实里没有的价格或数据。"
    "不改变程序结论（decision / gate_status / tier 只可引用，不可改写）。"
    "缺失字段必须原样声明为 MISSING。只输出一个 JSON 对象（可用 json 代码块包裹），不要输出其它文字。"
)

NARRATIVE_NOTES: tuple[str, ...] = (
    "AI 只在 packet 数据内叙事，不构成买卖建议；程序判定（decision / gate_status / tier）未被改写。",
    "价位只允许引用 packet 里出现过的数字（硬校验；违规条目已降级为「不确定」）。",
    "缺失层必须原样声明（MISSING / data_gaps），不脑补。",
)


def _mapping(value: object) -> Mapping[str, object]:
    return value if isinstance(value, Mapping) else {}


def _sequence(value: object) -> Sequence[object]:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return value
    return ()


def _text(value: object) -> str:
    if value is None:
        return DASH
    text = str(value).strip()
    return text if text else DASH


def _number(value: object) -> float | None:
    """数值归一：int/float 直接用；**数值字符串按 float 解析**（真实首轮：DeepSeek 会回 `"137.77"`）。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            return float(text)
        except ValueError:
            return None
    return None


def _gap_names(packet: Mapping[str, object]) -> tuple[str, ...]:
    return tuple(str(item) for item in _sequence(packet.get("data_gaps")))


def compact_row(packet: Mapping[str, object]) -> dict[str, object]:
    """一份 packet → 概览层的一行紧凑事实（缺失原样 ``MISSING`` / ``None``，不猜）。"""
    bars = _mapping(packet.get("bars"))
    stats = _mapping(bars.get("stats"))
    ten = packet.get("ten_layer")
    ten_map = _mapping(ten)
    has_ten = isinstance(ten, Mapping)
    return {
        "asset": _text(packet.get("asset")),
        "symbol": _text(packet.get("symbol")),
        "bars_status": _text(bars.get("status", MISSING)),
        "last_close": stats.get("last_close"),
        "change_pct": stats.get("change_pct"),
        "gaps": bars.get("missing_count"),
        "stale": bars.get("stale_days"),
        "tier": ten_map.get("tier") if has_ten else MISSING,
        "decision": ten_map.get("decision") if has_ten else MISSING,
        "gate": ten_map.get("gate_status") if has_ten else MISSING,
        "data_gaps": list(_gap_names(packet)),
    }


def select_focus(
    packets: Sequence[Mapping[str, object]], *, limit: int = FOCUS_LIMIT
) -> tuple[Mapping[str, object], ...]:
    """重点候选（确定性）：有 ten_layer 且 tier 属重点档，或 bars 非 MISSING 且 ten_layer 缺。"""
    if limit < 1:
        raise SnapshotValidationError(f"{WHERE}.limit", "limit 必须 ≥ 1")
    candidates = [packet for packet in packets if _is_focus(packet)]
    ordered = sorted(candidates, key=_focus_key)
    return tuple(ordered[:limit])


def _is_focus(packet: Mapping[str, object]) -> bool:
    ten = packet.get("ten_layer")
    if isinstance(ten, Mapping):
        return ten.get("tier") in FOCUS_TIERS
    bars = _mapping(packet.get("bars"))
    return bars.get("status", MISSING) != MISSING


def _focus_key(packet: Mapping[str, object]) -> tuple[int, float, str]:
    has_ten = 0 if isinstance(packet.get("ten_layer"), Mapping) else 1
    bars = _mapping(packet.get("bars"))
    stats = _mapping(bars.get("stats"))
    change = _number(stats.get("change_pct"))
    magnitude = abs(change) if change is not None else 0.0
    return (has_ten, -magnitude, _text(packet.get("symbol")))


def local_day(now: datetime) -> str:
    """北京时间日期（``YYYY-MM-DD``；中国无夏令时，固定 +8，不依赖机器本地时区）。"""
    return (
        (now.astimezone(timezone.utc) + timedelta(hours=CST_OFFSET_HOURS))
        .date()
        .isoformat()
    )


def classify_packets(
    packets: Sequence[Mapping[str, object]], *, limit: int = FOCUS_LIMIT
) -> tuple[tuple[Mapping[str, object], ...], tuple[Mapping[str, object], ...]]:
    """确定性分档（卡 9-34 D1）：返回 ``(focus, skipped)``。

    ``focus`` = 9-31 的重点候选（``select_focus`` 排序取前 ``limit``）；其余一律进 ``skipped``——
    其中「bars 与 ten_layer 全缺」的品种**永不进 prompt**（只计数/名单）。
    """
    focus = select_focus(packets, limit=limit)
    chosen = {id(packet) for packet in focus}
    skipped = tuple(packet for packet in packets if id(packet) not in chosen)
    return focus, skipped


def render_table(packets: Sequence[Mapping[str, object]]) -> tuple[str, ...]:
    """可做档规则概览表（卡 9-34 / 9-45：0 token、确定性；缺数据照实写 ``MISSING`` / ``-``）。

    卡 9-45：**只渲染可做档**（`_is_focus` 为真 = `tier ∈ FOCUS_TIERS`，或 `ten_layer` 缺但 bars 有数据）；
    `NO_TRADE` / `ERROR` 不进表，只在表尾留**一行计数**（`SKIPPED_PREFIX`）——资源用在需要的地方。
    """
    keep = tuple(packet for packet in packets if _is_focus(packet))
    dropped = tuple(packet for packet in packets if not _is_focus(packet))
    lines = [TABLE_HEADER, TABLE_RULE]
    for packet in keep:
        row = compact_row(packet)
        lines.append(
            f"| {_text(row.get('symbol'))} | {_text(row.get('asset'))} "
            f"| {_text(row.get('bars_status'))} | {_num(row.get('last_close'))} "
            f"| {_num(row.get('change_pct'))} | {_text(row.get('tier'))} "
            f"| {_text(row.get('decision'))} | {_text(row.get('gate'))} "
            f"| {_join(row.get('data_gaps'))} |"
        )
    if dropped:
        lines.append(
            _skipped_note(
                dropped, kept_assets={_text(compact_row(p).get("asset")) for p in keep}
            )
        )
    return tuple(lines)


def _skipped_note(
    dropped: Sequence[Mapping[str, object]], *, kept_assets: set[str]
) -> str:
    """表尾计数行：分档个数 + **整类 ERROR** 的品类（整类不出现明细，只在这里点名）。"""
    tiers: dict[str, int] = {}
    by_asset: dict[str, list[str]] = {}
    for packet in dropped:
        row = compact_row(packet)
        tier = _text(row.get("tier"))
        tiers[tier] = tiers.get(tier, 0) + 1
        by_asset.setdefault(_text(row.get("asset")), []).append(tier)
    parts = " / ".join(f"{tier} {tiers[tier]}" for tier in sorted(tiers))
    notes = [f"{SKIPPED_PREFIX} {len(dropped)} 个不适做品种（{parts}）"]
    whole = sorted(
        f"{asset} {len(tiers_of_asset)}"
        for asset, tiers_of_asset in by_asset.items()
        if asset not in kept_assets
        and tiers_of_asset
        and set(tiers_of_asset) == {TIER_ERROR}
    )
    if whole:
        notes.append(f"整类 ERROR：{'、'.join(whole)}")
    return "> " + "；".join(notes)


def _messages(user: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _verdict_hint() -> str:
    return " / ".join(VERDICTS)


def build_overview_prompt(
    packets: Sequence[Mapping[str, object]],
) -> list[dict[str, str]]:
    """概览层 prompt：全部品种一行事实 → 每品种 verdict / 一句话 / 优先级。"""
    rows = [compact_row(packet) for packet in packets]
    body = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    user = "\n".join(
        [
            "下面是品种池每品种一行的紧凑事实（JSON 数组；缺失是 MISSING）：",
            body,
            "",
            "请对每个 symbol 给出：verdict（只能取 " + _verdict_hint() + "）、"
            "one_liner（≤40 字）、priority（1–5，1 最优先）。",
            "每条必须带 missing_ack（数组）：把该品种 data_gaps 里的名字原样列出；data_gaps 为空给空数组。",
            '只输出 JSON：{"items":[{"symbol":"…","verdict":"…","one_liner":"…",'
            '"priority":1,"missing_ack":[]}]}',
        ]
    )
    return _messages(user)


def _focus_payload(packet: Mapping[str, object]) -> dict[str, object]:
    bars = _mapping(packet.get("bars"))
    stats = _mapping(bars.get("stats"))
    tail = _sequence(bars.get("tail"))
    rows = [
        {key: row.get(key) for key in BAR_KEYS}
        for row in tail
        if isinstance(row, Mapping)
    ]
    ten = packet.get("ten_layer")
    ten_map = _mapping(ten)
    has_ten = isinstance(ten, Mapping)
    return {
        "asset": _text(packet.get("asset")),
        "symbol": _text(packet.get("symbol")),
        "bars_status": _text(bars.get("status", MISSING)),
        "stats": {key: stats.get(key) for key in STATS_KEYS},
        "tail": rows[-TAIL_ROWS:],
        "ten_layer": (
            {key: ten_map.get(key) for key in TEN_KEYS} if has_ten else MISSING
        ),
        "data_gaps": list(_gap_names(packet)),
    }


def build_focus_prompt(
    asset: str, packets: Sequence[Mapping[str, object]]
) -> list[dict[str, str]]:
    """重点层 prompt（一个资产类一组）：详细事实 → 逐条 thesis / 触发 / 失效 / 价位。"""
    payload = [_focus_payload(packet) for packet in packets]
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    user = "\n".join(
        [
            f"资产类：{asset}。下面是候选品种的详细事实"
            f"（stats、末 {TAIL_ROWS} 根日线、ten_layer 要点、data_gaps）：",
            body,
            "",
            "逐条输出：verdict（" + _verdict_hint() + "）、thesis（≤120 字）、"
            "trigger（≤60 字）、invalidation（≤60 字）、",
            "levels：{entry, stop, target}——只能填上面事实里出现过的价位，否则留空字符串；禁止新造数字；",
            "confidence（0–1）；missing_ack（数组：该品种 data_gaps 原样列出）。",
            '只输出 JSON：{"items":[{"symbol":"…","verdict":"…","thesis":"…","trigger":"…",'
            '"invalidation":"…","levels":{"entry":"","stop":"","target":""},'
            '"confidence":0.5,"missing_ack":[]}]}',
        ]
    )
    return _messages(user)


def build_focus_batch_prompt(
    packets: Sequence[Mapping[str, object]],
) -> list[dict[str, str]]:
    """重点层**合并** prompt（卡 9-34：多个资产类合成 1 次调用；每条自带 asset）。"""
    payload = [_focus_payload(packet) for packet in packets]
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    user = "\n".join(
        [
            "下面是**重点候选**品种的详细事实（可跨多个资产类；每条自带 asset；"
            f"stats、末 {TAIL_ROWS} 根日线、ten_layer 要点、data_gaps）：",
            body,
            "",
            "逐条输出：verdict（" + _verdict_hint() + "）、thesis（≤120 字）、"
            "trigger（≤60 字）、invalidation（≤60 字）、",
            "levels：{entry, stop, target}——只能填上面事实里出现过的价位，否则留空字符串；禁止新造数字；",
            "confidence（0–1）；missing_ack（数组：该品种 data_gaps 原样列出）。",
            '只输出 JSON：{"items":[{"symbol":"…","verdict":"…","thesis":"…","trigger":"…",'
            '"invalidation":"…","levels":{"entry":"","stop":"","target":""},'
            '"confidence":0.5,"missing_ack":[]}]}',
        ]
    )
    return _messages(user)


def build_summary_prompt(
    overview_items: Sequence[Mapping[str, object]],
    focus_items: Sequence[Mapping[str, object]],
) -> list[dict[str, str]]:
    """跨品种总结 prompt：只吃概览 + 重点的摘要（不吃原始 bars）。"""
    payload = {
        "overview": [
            {
                key: item.get(key)
                for key in ("symbol", "verdict", "priority", "one_liner")
            }
            for item in overview_items
        ],
        "focus": [
            {key: item.get(key) for key in ("symbol", "verdict", "thesis")}
            for item in focus_items
        ],
    }
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    user = "\n".join(
        [
            "下面是全部品种的概览结论与重点结论的摘要（JSON）：",
            body,
            "",
            f"请给出 {SUMMARY_MIN_OBSERVATIONS}–{MAX_OBSERVATIONS} 条跨品种结构性观察"
            "（每条 ≤80 字），只基于上面摘要，不得引入新数字。",
            '只输出 JSON：{"observations":["…"]}',
        ]
    )
    return _messages(user)


def parse_reply(text: str) -> Mapping[str, object]:
    """把 LLM 回复解析成 JSON 对象（容忍代码块 / 前后杂字；失败 → ``SnapshotValidationError``）。"""
    try:
        value = json.loads(text.strip())
    except ValueError:
        value = _parse_braced(text)
    if not isinstance(value, Mapping):
        raise SnapshotValidationError(f"{WHERE}.reply", "回复 JSON 必须是对象")
    return value


def _parse_braced(text: str) -> object:
    """从「前后有杂字 / 代码块」的回复里截出第一个 ``{`` 到最后一个 ``}`` 再解析。"""
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise SnapshotValidationError(f"{WHERE}.reply", "回复里找不到 JSON 对象")
    try:
        return json.loads(text[start : end + 1])
    except ValueError:
        raise SnapshotValidationError(f"{WHERE}.reply", "回复不是合法 JSON") from None


def _accepted_ack(raw_ack: object) -> set[str]:
    return {str(item) for item in _sequence(raw_ack)}


def _missing_problems(
    symbol: str, packet: Mapping[str, object], ack: set[str]
) -> list[str]:
    return [
        f"{symbol}: missing_ack 未声明缺失块 {name}"
        for name in _gap_names(packet)
        if name not in ack
    ]


def _both_missing(packet: Mapping[str, object]) -> bool:
    bars = _mapping(packet.get("bars"))
    ten = packet.get("ten_layer")
    return bars.get("status", MISSING) == MISSING and not isinstance(ten, Mapping)


def price_set(packet: Mapping[str, object]) -> frozenset[float]:
    """该 packet 允许被引用的价位集合（``tail`` 的 OHLC + ``ten_layer`` 的 entry/stop_loss/take_profit）。"""
    bars = _mapping(packet.get("bars"))
    prices: set[float] = set()
    for row in _sequence(bars.get("tail")):
        if not isinstance(row, Mapping):
            continue
        for key in ("open", "high", "low", "close"):
            value = _number(row.get(key))
            if value is not None:
                prices.add(value)
    ten = _mapping(packet.get("ten_layer"))
    for key in ("entry", "stop_loss", "take_profit"):
        value = _number(ten.get(key))
        if value is not None:
            prices.add(value)
    return frozenset(prices)


def _price_matches(value: float, prices: frozenset[float]) -> bool:
    return any(
        abs(value - price) <= PRICE_TOLERANCE * max(1.0, abs(price)) for price in prices
    )


def _raw_items(
    reply: Mapping[str, object], kind: str
) -> tuple[list[Mapping[str, object]], list[str]]:
    items = reply.get("items")
    if not isinstance(items, Sequence) or isinstance(items, (str, bytes)):
        return [], [f"{kind}.items 缺失或非数组"]
    good: list[Mapping[str, object]] = []
    problems: list[str] = []
    for index, item in enumerate(items):
        if isinstance(item, Mapping):
            good.append(item)
        else:
            problems.append(f"{kind}.items[{index}] 不是对象（丢弃）")
    return good, problems


def validate_overview(
    reply: Mapping[str, object], packets: Sequence[Mapping[str, object]]
) -> tuple[ItemsPayload, tuple[str, ...]]:
    """概览层硬校验：未知 / 重复 symbol 丢弃；非法 verdict / priority / 缺 ack / 全缺乱判 → 降级「不确定」。"""
    by_symbol = {_text(packet.get("symbol")): packet for packet in packets}
    raw_items, problems = _raw_items(reply, "overview")
    items: list[dict[str, object]] = []
    seen: set[str] = set()
    for raw in raw_items:
        symbol = _text(raw.get("symbol"))
        packet = by_symbol.get(symbol)
        if packet is None:
            problems.append(f"overview: 未知 symbol {symbol}（丢弃）")
            continue
        if symbol in seen:
            problems.append(f"overview: {symbol} 重复条目（丢弃后续）")
            continue
        seen.add(symbol)
        verdict = _text(raw.get("verdict"))
        degraded = False
        if verdict not in VERDICTS:
            problems.append(
                f"overview: {symbol} verdict 非法 {verdict!r}（降级「不确定」）"
            )
            degraded = True
        priority = raw.get("priority")
        if (
            isinstance(priority, bool)
            or not isinstance(priority, int)
            or not MIN_PRIORITY <= priority <= MAX_PRIORITY
        ):
            problems.append(
                f"overview: {symbol} priority 非法 {priority!r}（降级「不确定」）"
            )
            priority_out: int | None = None
            degraded = True
        else:
            priority_out = priority
        missing = _missing_problems(
            symbol, packet, _accepted_ack(raw.get("missing_ack"))
        )
        if missing:
            problems.extend(missing)
            degraded = True
        if _both_missing(packet) and verdict != VERDICT_UNKNOWN:
            problems.append(
                f"overview: {symbol} 全缺（bars/ten_layer）却非「不确定」→ 降级"
            )
            degraded = True
        items.append(
            {
                "symbol": symbol,
                "verdict": VERDICT_UNKNOWN if degraded else verdict,
                "one_liner": _text(raw.get("one_liner")),
                "priority": priority_out,
            }
        )
    return {"items": items}, tuple(problems)


def chunk_packets(
    packets: Sequence[Mapping[str, object]], size: int = OVERVIEW_BATCH_SIZE
) -> tuple[tuple[Mapping[str, object], ...], ...]:
    """概览层分批（卡 9-37）：按 ``size`` 顺序切块；不丢不重、批内保序（``size < 1`` → ``ValueError``）。"""
    if size < 1:
        raise ValueError("size 必须 ≥ 1")
    return tuple(
        tuple(packets[index : index + size]) for index in range(0, len(packets), size)
    )


def merge_overview(
    results: Sequence[tuple[Mapping[str, object], Sequence[str]]],
) -> tuple[ItemsPayload, tuple[str, ...]]:
    """合并多批概览校验结果（卡 9-37 D3）：items 按批序拼接、同 symbol 只留第一条；problems 按原序串接。"""
    items: list[dict[str, object]] = []
    problems: list[str] = []
    seen: set[str] = set()
    for payload, layer_problems in results:
        for raw in _sequence(payload.get("items")):
            if not isinstance(raw, Mapping):
                continue
            symbol = _text(raw.get("symbol"))
            if symbol in seen:
                continue
            seen.add(symbol)
            items.append(dict(raw))
        problems.extend(str(problem) for problem in layer_problems)
    return {"items": items}, tuple(problems)


def _levels(
    value: object,
    *,
    symbol: str,
    prices: frozenset[float],
    problems: list[str],
) -> tuple[dict[str, float | None], bool]:
    """`levels` 归一 + 价位幻觉检查：不在事实价位集合里的数字 → 置空并标 hallucinated。"""
    raw = _mapping(value)
    out: dict[str, float | None] = {}
    hallucinated = False
    for key in PRICE_KEYS:
        item = raw.get(key)
        if item is None or (isinstance(item, str) and not item.strip()):
            out[key] = None
            continue
        number = _number(item)
        if number is None or not _price_matches(number, prices):
            problems.append(
                f"focus: {symbol} levels.{key} 不在事实价位集合（{item!r}）→ 降级「不确定」"
            )
            hallucinated = True
            out[key] = None
            continue
        out[key] = number
    return out, hallucinated


def _confidence(value: object, *, symbol: str, problems: list[str]) -> float | None:
    if value is None:
        return None
    number = _number(value)
    if number is None or not MIN_CONFIDENCE <= number <= MAX_CONFIDENCE:
        problems.append(f"focus: {symbol} confidence 非法 {value!r}（置空）")
        return None
    return number


def validate_focus(
    reply: Mapping[str, object], packets: Sequence[Mapping[str, object]]
) -> tuple[ItemsPayload, tuple[str, ...]]:
    """重点层硬校验：价位幻觉 / 缺 ack / 全缺乱判 → 整条降级「不确定」（价位清空、置信度置空）。"""
    by_symbol = {_text(packet.get("symbol")): packet for packet in packets}
    raw_items, problems = _raw_items(reply, "focus")
    items: list[dict[str, object]] = []
    seen: set[str] = set()
    for raw in raw_items:
        symbol = _text(raw.get("symbol"))
        packet = by_symbol.get(symbol)
        if packet is None:
            problems.append(f"focus: 未知 symbol {symbol}（丢弃）")
            continue
        if symbol in seen:
            problems.append(f"focus: {symbol} 重复条目（丢弃后续）")
            continue
        seen.add(symbol)
        verdict = _text(raw.get("verdict"))
        degraded = verdict not in VERDICTS
        if degraded:
            problems.append(
                f"focus: {symbol} verdict 非法 {verdict!r}（降级「不确定」）"
            )
        levels, hallucinated = _levels(
            raw.get("levels"),
            symbol=symbol,
            prices=price_set(packet),
            problems=problems,
        )
        degraded = degraded or hallucinated
        confidence = _confidence(
            raw.get("confidence"), symbol=symbol, problems=problems
        )
        missing = _missing_problems(
            symbol, packet, _accepted_ack(raw.get("missing_ack"))
        )
        if missing:
            problems.extend(missing)
            degraded = True
        if _both_missing(packet) and (
            verdict != VERDICT_UNKNOWN or any(v is not None for v in levels.values())
        ):
            problems.append(
                f"focus: {symbol} 全缺（bars/ten_layer）却给了结论或价位 → 降级"
            )
            degraded = True
        items.append(
            {
                "symbol": symbol,
                "verdict": VERDICT_UNKNOWN if degraded else verdict,
                "thesis": _text(raw.get("thesis")),
                "trigger": _text(raw.get("trigger")),
                "invalidation": _text(raw.get("invalidation")),
                "levels": ({key: None for key in PRICE_KEYS} if degraded else levels),
                "confidence": None if degraded else confidence,
                "missing_ack": sorted(_accepted_ack(raw.get("missing_ack"))),
            }
        )
    return {"items": items}, tuple(problems)


def validate_summary(
    reply: Mapping[str, object],
) -> tuple[ObservationsPayload, tuple[str, ...]]:
    """跨品种层校验：observations 只收非空字符串，最多 ``MAX_OBSERVATIONS`` 条。"""
    raw = reply.get("observations")
    problems: list[str] = []
    observations: list[str] = []
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return {"observations": []}, ("summary.observations 缺失或非数组",)
    for index, item in enumerate(raw):
        text = item.strip() if isinstance(item, str) else ""
        if not text:
            problems.append(f"summary: observations[{index}] 不是非空字符串（丢弃）")
            continue
        observations.append(text)
    if len(observations) > MAX_OBSERVATIONS:
        problems.append(f"summary: observations 超过 {MAX_OBSERVATIONS} 条（截断）")
        observations = observations[:MAX_OBSERVATIONS]
    return {"observations": observations}, tuple(problems)


def build_result(  # noqa: PLR0913  # reason: 结果 = 元信息(3) + 三层(3) + 问题清单，逐项传参便于单测与审计
    *,
    generated_at: str,
    model: str,
    packets: int,
    overview: Mapping[str, object],
    focus: Mapping[str, object],
    summary: Mapping[str, object],
    problems: Sequence[str],
) -> dict[str, object]:
    """汇总成落盘 JSON（卡 9-31 D6）。"""
    return {
        "version": RESULT_VERSION,
        "generated_at": generated_at,
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "packets": packets,
        "overview": dict(overview),
        "focus": dict(focus),
        "summary": dict(summary),
        "problems": list(problems),
    }


@dataclass(frozen=True, slots=True)
class CallBudget:
    """每日 AI 调用预算状态（卡 9-34 D5）：``symbols`` = 「品种 → 首次送 AI 时间戳」。"""

    day: str
    calls: int = 0
    symbols: tuple[tuple[str, str], ...] = ()


def parse_call_budget(text: str, *, day: str) -> CallBudget:
    """解析 ``<day>.state.json``：坏 JSON / 坏形状 / 跨日 → 当日空预算（不崩、不猜历史）。"""
    try:
        payload = json.loads(text)
    except ValueError:
        return CallBudget(day=day)
    if not isinstance(payload, Mapping) or payload.get("day") != day:
        return CallBudget(day=day)
    calls = payload.get("calls")
    if isinstance(calls, bool) or not isinstance(calls, int) or calls < 0:
        return CallBudget(day=day)
    raw_symbols = payload.get("symbols")
    symbols: list[tuple[str, str]] = []
    if isinstance(raw_symbols, Mapping):
        symbols = sorted((str(key), str(value)) for key, value in raw_symbols.items())
    return CallBudget(day=day, calls=calls, symbols=tuple(symbols))


def dump_call_budget(state: CallBudget) -> str:
    """序列化预算状态（键稳定 ``sort_keys=True``；纯 ASCII → 不设 ``ensure_ascii``，免得留等价变异体）。"""
    payload = {
        "version": BUDGET_STATE_VERSION,
        "day": state.day,
        "calls": state.calls,
        "symbols": dict(state.symbols),
    }
    return json.dumps(payload, indent=2, sort_keys=True)


def spend_call(state: CallBudget, *, symbols: Sequence[str], stamp: str) -> CallBudget:
    """记一次调用：``calls + 1``；品种首次送 AI 才写时间戳（每品种每天 ≤1 次，卡 9-34 D2）。"""
    seen = dict(state.symbols)
    for symbol in symbols:
        seen.setdefault(symbol, stamp)
    return CallBudget(
        day=state.day, calls=state.calls + 1, symbols=tuple(sorted(seen.items()))
    )


def budget_allows(state: CallBudget, *, budget: int = DAILY_CALL_BUDGET) -> bool:
    """当日预算是否还有余量（``calls < budget``）。"""
    return state.calls < budget


def build_focus_result(  # noqa: PLR0913  # reason: 与 build_result 同构：元信息 + 规则表 + 两层 + 预算读数，逐项传参便于审计
    *,
    generated_at: str,
    model: str,
    packets: int,
    table: Sequence[str],
    focus: Mapping[str, object],
    summary: Mapping[str, object],
    problems: Sequence[str],
    called: int,
    skipped: Sequence[str],
    skipped_budget: Sequence[str],
    reason: str | None = None,
) -> dict[str, object]:
    """汇总「按需模式（卡 9-34）」产物：规则概览表 + 重点 + 跨品种 + 预算读数。"""
    return {
        "version": RESULT_VERSION,
        "generated_at": generated_at,
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "mode": MODE_FOCUS,
        "packets": packets,
        "called": called,
        "reason": reason,
        "skipped": list(skipped),
        "skipped_budget": list(skipped_budget),
        "table": list(table),
        "focus": dict(focus),
        "summary": dict(summary),
        "problems": list(problems),
    }


def render_markdown(result: Mapping[str, object]) -> str:
    """结果 → 人读 Markdown（概览表 + 重点逐条 + 跨品种 + 校验问题 + 口径）。"""
    generated_at = _text(result.get("generated_at"))
    lines = [
        f"# DeepSeek 叙事 · {generated_at[:10]}",
        "",
        f"- 生成时间（UTC）：{generated_at}",
        f"- 模型：{_text(result.get('model'))} · prompt v{_text(result.get('prompt_version'))}"
        f" · 输入包：{_text(result.get('packets'))}",
        "- 说明：AI 只在 packet 数据内叙事；程序判定（decision / gate / tier）未被改写。",
        "",
    ]
    if result.get("mode") == MODE_FOCUS:
        lines.extend(_focus_mode_blocks(result))
    else:
        lines.extend(_overview_block(_mapping(result.get("overview"))))
        lines.extend(_focus_block(_mapping(result.get("focus"))))
    lines.extend(_summary_block(_mapping(result.get("summary"))))
    problems = [str(item) for item in _sequence(result.get("problems"))]
    lines.extend([f"## 四、校验问题（{len(problems)}）", ""])
    lines.extend([f"- {item}" for item in problems] if problems else [EMPTY])
    lines.append("")
    lines.extend(["## 五、口径与免责", ""])
    lines.extend(f"- {note}" for note in NARRATIVE_NOTES)
    return "\n".join(lines)


def _overview_block(overview: Mapping[str, object]) -> list[str]:
    lines = ["## 一、概览", ""]
    error = overview.get("error")
    if error:
        lines.append(f"- 错误：{_text(error)}")
    items = [
        item for item in _sequence(overview.get("items")) if isinstance(item, Mapping)
    ]
    if not items:
        if not error:
            lines.append(EMPTY)
        lines.append("")
        return lines
    lines.extend(
        [
            "| symbol | verdict | priority | 一句话 |",
            "|---|---|---|---|",
        ]
    )
    lines.extend(
        f"| {_text(item.get('symbol'))} | {_text(item.get('verdict'))} "
        f"| {_text(item.get('priority'))} | {_text(item.get('one_liner'))} |"
        for item in items
    )
    lines.append("")
    return lines


def _focus_block(focus: Mapping[str, object]) -> list[str]:
    lines = ["## 二、重点", ""]
    groups = [
        group for group in _sequence(focus.get("groups")) if isinstance(group, Mapping)
    ]
    if not groups:
        return [*lines, EMPTY, ""]
    for group in groups:
        lines.extend([f"### {_text(group.get('asset'))}", ""])
        error = group.get("error")
        if error:
            lines.append(f"- 错误：{_text(error)}")
        items = [
            item for item in _sequence(group.get("items")) if isinstance(item, Mapping)
        ]
        if not items:
            if not error:
                lines.append(EMPTY)
            lines.append("")
            continue
        for index, item in enumerate(items):
            if index:
                lines.append("")
            lines.extend(_focus_item(item))
        lines.append("")
    return lines


def _focus_item(item: Mapping[str, object]) -> list[str]:
    levels = _mapping(item.get("levels"))
    return [
        f"#### {_text(item.get('symbol'))} · {_text(item.get('verdict'))} "
        f"· 置信度 {_num(item.get('confidence'))}",
        f"- thesis：{_text(item.get('thesis'))}",
        f"- trigger：{_text(item.get('trigger'))}",
        f"- invalidation：{_text(item.get('invalidation'))}",
        f"- levels：入场 {_num(levels.get('entry'))} / 止损 {_num(levels.get('stop'))} "
        f"/ 目标 {_num(levels.get('target'))}",
        f"- missing_ack：{_join(item.get('missing_ack'))}",
    ]


def _focus_mode_blocks(result: Mapping[str, object]) -> list[str]:
    """按需模式（卡 9-34）：规则概览表 + 调用读数（0 token 的那部分）。"""
    table = [str(item) for item in _sequence(result.get("table"))]
    skipped = _sequence(result.get("skipped"))
    lines = [
        "## 一、全品种规则概览（0 token，确定性）",
        "",
        *(table if table else [EMPTY]),
        "",
        f"- AI 调用：{_text(result.get('called'))} 次（预算 ≤{DAILY_CALL_BUDGET} 次/天）"
        f" · 未送 AI（数据缺失）：{len(skipped)} 个",
    ]
    skipped_budget = [str(item) for item in _sequence(result.get("skipped_budget"))]
    if skipped_budget:
        lines.append(f"- 预算已用尽、本轮未送：{_join(skipped_budget)}")
    if result.get("reason") is not None:
        lines.append(f"- 未调用原因：{_text(result.get('reason'))}")
    lines.append("")
    lines.extend(_focus_items_block(_mapping(result.get("focus"))))
    return lines


def _focus_items_block(focus: Mapping[str, object]) -> list[str]:
    lines = ["## 二、重点（AI 叙事）", ""]
    error = focus.get("error")
    if error:
        lines.append(f"- 错误：{_text(error)}")
    items = [
        item for item in _sequence(focus.get("items")) if isinstance(item, Mapping)
    ]
    if not items:
        if not error:
            lines.append(EMPTY)
        lines.append("")
        return lines
    for index, item in enumerate(items):
        if index:
            lines.append("")
        lines.extend(_focus_item(item))
    lines.append("")
    return lines


def _summary_block(summary: Mapping[str, object]) -> list[str]:
    lines = ["## 三、跨品种观察", ""]
    error = summary.get("error")
    if error:
        lines.append(f"- 错误：{_text(error)}")
    observations = [str(item) for item in _sequence(summary.get("observations"))]
    if observations:
        lines.extend(f"- {item}" for item in observations)
    elif not error:
        lines.append(EMPTY)
    lines.append("")
    return lines


def _num(value: object) -> str:
    number = _number(value)
    return DASH if number is None else f"{number:g}"


def _join(value: object) -> str:
    items = [str(item) for item in _sequence(value)]
    return ", ".join(items) if items else DASH


__all__ = [
    "BUDGET_STATE_VERSION",
    "DAILY_CALL_BUDGET",
    "EMPTY",
    "FOCUS_LIMIT",
    "FOCUS_TIERS",
    "MISSING",
    "MODE_FOCUS",
    "MODE_FULL",
    "NARRATIVE_NOTES",
    "OVERVIEW_BATCH_SIZE",
    "PRICE_KEYS",
    "PROMPT_VERSION",
    "RESULT_VERSION",
    "SUMMARY_MIN_FOCUS_ITEMS",
    "SYSTEM_PROMPT",
    "TABLE_HEADER",
    "TABLE_RULE",
    "VERDICTS",
    "VERDICT_UNKNOWN",
    "CallBudget",
    "budget_allows",
    "build_focus_batch_prompt",
    "build_focus_prompt",
    "build_focus_result",
    "build_overview_prompt",
    "build_result",
    "build_summary_prompt",
    "chunk_packets",
    "classify_packets",
    "compact_row",
    "dump_call_budget",
    "local_day",
    "merge_overview",
    "parse_call_budget",
    "parse_reply",
    "price_set",
    "render_markdown",
    "render_table",
    "select_focus",
    "spend_call",
    "validate_focus",
    "validate_overview",
    "validate_summary",
]
