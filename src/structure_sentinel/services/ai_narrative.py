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
import re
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
PROMPT_VERSION = 2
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
# 卡 9-59：方向倾斜与建议档位（**只观察/并列展示，不改程序判定**）、外部证据必须带 URL
BIAS_LONG = "LONG"
BIAS_SHORT = "SHORT"
BIAS_NEUTRAL = "NEUTRAL"
BIAS_UNKNOWN = "UNKNOWN"
BIASES: tuple[str, ...] = (BIAS_LONG, BIAS_SHORT, BIAS_NEUTRAL, BIAS_UNKNOWN)
SUGGESTED_TIERS: tuple[str, ...] = ("TRADE", "NEED_CONFIRM", "WAIT", "NO_TRADE")
MAX_BIAS_BASIS = 3
MAX_EVIDENCE = 5
EVIDENCE_TOP_N = 3
EVIDENCE_PREFIXES: tuple[str, ...] = ("http://", "https://")
# 卡 9-61：外证数字与程序事实对账（启发式；解析不到一律 unverified，不猜）
CHECK_MATCH = "match"
CHECK_CONFLICT = "conflict"
CHECK_UNVERIFIED = "unverified"
MAX_EVIDENCE_CHECKS = 5
# 卡 9-62：bias 与触发结构的方向一致性（启发式；**单向**反向词才判冲突，双向出现不判）
UP_WORDS: tuple[str, ...] = ("上破", "突破", "站上", "站稳", "收复", "上看")
DOWN_WORDS: tuple[str, ...] = ("跌破", "失守", "下破", "下看", "转弱", "回落")
DIRECTION_UP = "up"
DIRECTION_DOWN = "down"
DIRECTION_BOTH = "both"
DIRECTION_NONE = "none"
BIAS_CONFLICT_LINE = "- ⚠ 方向与触发结构矛盾（仅提示，不下结论）"
RATIO_TOLERANCE = 0.10
SHARE_TOLERANCE_PP = 10.0
PRICE_BAND_DEVIATION = 0.40
CLAIM_TEXT_LIMIT = 60
PERCENT = 100.0
FUNDING_RE = re.compile(r"资金费率[^0-9+\-]{0,6}([+-]?\d+(?:\.\d+)?)\s*%")
RATIO_RE = re.compile(r"多空比[^0-9]{0,4}(\d+(?:\.\d+)?)")
LIQ_SHARE_RE = re.compile(r"(空单|多单)(?:爆仓|清算|强平)占?\s*(\d+(?:\.\d+)?)\s*%")
PRICE_BAND_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*[–\-~—至]\s*(\d[\d,]*(?:\.\d+)?)")
# 卡 9-64：商品 / 金属口径的数字断言（席位净多 / CFTC 净多 / 仓单）
SEAT_RE = re.compile(r"席位净多(?:变化)?[^0-9+\-]{0,4}([+-]?\d+(?:\.\d+)?)")
CFTC_RE = re.compile(r"CFTC[^0-9]{0,10}净多[^0-9+\-]{0,4}([+-]?\d+(?:\.\d+)?)")
WARRANT_RE = re.compile(r"仓单[^0-9]{0,6}(\d+(?:\.\d+)?)\s*(万)?")
ASSET_CAPITAL_ASSETS: tuple[str, ...] = ("commodity", "metal")
WAN = 10_000.0
# 卡 9-67：无显式 +/- 时按数字前的方向词定号（**正向是默认**，只列负向词表）
CLAIM_NEGATIVE_WORDS: tuple[str, ...] = ("减", "降", "下降", "减少")
CLAIM_SIGN_WINDOW = 4
# 卡 9-67：日期片段不是价位带（`2026-12` / `12-14`）
YEAR_MIN = 1900
YEAR_MAX = 2100
MONTH_MAX = 12
DAY_MAX = 31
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
    "flow",
    "fragility",
    "liquidations",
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
    "你是纪律执行的分析助手：以用户给出的 JSON 事实为基线输出结论，不编造任何事实里没有的价格或数据。"
    "需要时可用联网搜索补充实时数据（清算热图、资金费率、持仓、新闻等），但外部事实必须在 evidence 里给出 http(s) 来源 URL，"
    "正文引用外部数字须能追溯到该 URL；程序数据的数值以 JSON 为准。"
    "不改变程序结论（decision / gate_status / tier 只可引用，不可改写），suggested_tier 只是建议档位。"
    "缺失字段必须原样声明为 MISSING。只输出一个 JSON 对象（可用 json 代码块包裹），不要输出其它文字。"
)

NARRATIVE_NOTES: tuple[str, ...] = (
    "AI 在 packet 数据与联网证据内叙事，不构成买卖建议；程序判定（decision / gate_status / tier）未被改写。",
    "AI 可联网补充实时数据：外部事实必须带 http(s) 来源 URL（无来源的外部数字被丢弃）；suggested_tier 只是建议档位。",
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


# 卡 9-64：联网核对口径按资产类分流（crypto 文案逐字不变 —— 9-59 金标保绿）
NETWORK_REQUIREMENT_CRYPTO = (
    "联网要求：对每个重点品种**先用联网搜索**核对上面没有的三件事——① 当前清算集群/热图（强平密集价位）、"
    "② 资金费率方向与拥挤度、③ 最近 24h 重大消息；**查不到就把该条 evidence 留空、不要编数字**；"
)
NETWORK_REQUIREMENT_COMMODITY = (
    "联网要求：对每个重点品种**先用联网搜索**核对上面没有的三件事——① 交易所仓单 / 库存（含增减）、"
    "② 现货基差 / 月差 / 期限结构（contango / backwardation）、③ 最近 24h 政策 / 供需 / 开工消息；"
    "**查不到就把该条 evidence 留空、不要编数字**；"
)
NETWORK_REQUIREMENT_METAL = (
    "联网要求：对每个重点品种**先用联网搜索**核对上面没有的三件事——① CFTC 持仓与 ETF 流向、"
    "② 库存 / 基差、③ 最近 24h 重大消息；**查不到就把该条 evidence 留空、不要编数字**；"
)
NETWORK_REQUIREMENT_US = (
    "联网要求：对每个重点品种**先用联网搜索**核对上面没有的三件事——① 财报 / 评级 / 指引、"
    "② 期权隐含波动与 Put-Call、③ 最近 24h 重大消息；**查不到就把该条 evidence 留空、不要编数字**；"
)
NETWORK_REQUIREMENT_MIXED = (
    "联网要求：对每个重点品种**先用联网搜索**核对上面没有的三件事（按该品种的 asset 选口径："
    "crypto→清算集群/资金费率/24h 消息；commodity→仓单库存/基差月差/政策；"
    "metal→CFTC 净多/ETF 流向/库存；us→财报评级/期权波动/24h 消息）；"
    "**查不到就把该条 evidence 留空、不要编数字**；"
)
NETWORK_REQUIREMENTS: dict[str, str] = {
    "crypto": NETWORK_REQUIREMENT_CRYPTO,
    "commodity": NETWORK_REQUIREMENT_COMMODITY,
    "metal": NETWORK_REQUIREMENT_METAL,
    "us": NETWORK_REQUIREMENT_US,
}


def network_requirement(asset: str) -> str:
    """卡 9-64：按资产类给联网核对口径（未知资产类 → 混合口径，不猜）。"""
    return NETWORK_REQUIREMENTS.get(_text(asset).lower(), NETWORK_REQUIREMENT_MIXED)


def build_focus_prompt(
    asset: str, packets: Sequence[Mapping[str, object]]
) -> list[dict[str, str]]:
    """重点层 prompt（一个资产类一组）：详细事实 → 逐条 thesis / 触发 / 失效 / 价位 / 方向倾斜。"""
    payload = [_focus_payload(packet) for packet in packets]
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    user = "\n".join(
        [
            f"资产类：{asset}。下面是候选品种的详细事实"
            f"（stats、末 {TAIL_ROWS} 根日线、ten_layer 要点、data_gaps）：",
            body,
            "",
            *_focus_ask_lines(network_requirement(asset)),
        ]
    )
    return _messages(user)


def _focus_ask_lines(network: str) -> list[str]:
    """重点层要 AI 输出的字段（卡 9-59 加方向倾斜 / 触发结构 / 建议档位 / 外部证据）。

    卡 9-64：联网核对口径由调用方按资产类传入（`network_requirement(...)`）。
    """
    return [
        "逐条输出：verdict（" + _verdict_hint() + "）、thesis（≤120 字）、"
        "trigger（≤60 字）、invalidation（≤60 字）、",
        "levels：{entry, stop, target}——只能填上面事实里出现过的价位，否则留空字符串；禁止新造数字；",
        "confidence（0–1）；missing_ack（数组：该品种 data_gaps 原样列出）。",
        "另加：bias（LONG / SHORT / NEUTRAL / UNKNOWN；方向倾斜，仅观察）、"
        "bias_basis（数组 ≤3 条：引用上面字段或层标签，如 layer_3_fuel=down_side_heavy）、",
        "trigger_structure（≤60 字：结构确认，如「放量跌破 X 后回抽不过 Y」；没有给空字符串）、"
        "suggested_tier（TRADE / NEED_CONFIRM / WAIT / NO_TRADE 或空字符串；建议档位，不是程序判定）、",
        network,
        'evidence（数组：[{"url":"https://…","title":"…"}]：只放你实际检索到的 http(s) 来源；没有给空数组）。',
        '只输出 JSON：{"items":[{"symbol":"…","verdict":"…","thesis":"…","trigger":"…",'
        '"invalidation":"…","levels":{"entry":"","stop":"","target":""},'
        '"confidence":0.5,"missing_ack":[],"bias":"UNKNOWN","bias_basis":[],'
        '"trigger_structure":"","suggested_tier":"","evidence":[]}]}',
    ]


def build_focus_batch_prompt(
    packets: Sequence[Mapping[str, object]],
) -> list[dict[str, str]]:
    """重点层**合并** prompt（卡 9-34：多个资产类合成 1 次调用；每条自带 asset）。"""
    payload = [_focus_payload(packet) for packet in packets]
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    assets = {_text(packet.get("asset")).lower() for packet in packets}
    network = (
        network_requirement(next(iter(assets)))
        if len(assets) == 1
        else NETWORK_REQUIREMENT_MIXED
    )
    user = "\n".join(
        [
            "下面是**重点候选**品种的详细事实（可跨多个资产类；每条自带 asset；"
            f"stats、末 {TAIL_ROWS} 根日线、ten_layer 要点、data_gaps）：",
            body,
            "",
            *_focus_ask_lines(network),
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


def _bias(value: object, *, symbol: str, problems: list[str]) -> str:
    """方向倾斜：只收 ``BIASES``；空 → ``UNKNOWN``（不记问题）；非法 → ``UNKNOWN`` + 记问题。"""
    text = value.strip() if isinstance(value, str) else ""
    if text in BIASES:
        return text
    if text:
        problems.append(f"focus: {symbol} bias 非法 {text!r}（置 UNKNOWN）")
    return BIAS_UNKNOWN


def _bias_basis(value: object) -> list[str]:
    """依据：只收非空字符串、最多 ``MAX_BIAS_BASIS`` 条。"""
    items = [
        item.strip()
        for item in _sequence(value)
        if isinstance(item, str) and item.strip()
    ]
    return items[:MAX_BIAS_BASIS]


def _trigger_structure(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _suggested_tier(value: object, *, symbol: str, problems: list[str]) -> str | None:
    """建议档位：只收 ``SUGGESTED_TIERS``（**不是程序判定**）；空 → ``None``；非法 → ``None`` + 记问题。"""
    text = value.strip() if isinstance(value, str) else ""
    if not text:
        return None
    if text in SUGGESTED_TIERS:
        return text
    problems.append(f"focus: {symbol} suggested_tier 非法 {text!r}（置空）")
    return None


def direction_of(text: str) -> str:
    """文本的方向（卡 9-62）：只出现上行词 / 只出现下行词 / 两边都有 / 都没有。"""
    up = any(word in text for word in UP_WORDS)
    down = any(word in text for word in DOWN_WORDS)
    if up and down:
        return DIRECTION_BOTH
    if up:
        return DIRECTION_UP
    if down:
        return DIRECTION_DOWN
    return DIRECTION_NONE


def bias_conflict(*, bias: str, trigger: str, trigger_structure: str) -> bool:
    """`bias` 与触发结构方向矛盾？（卡 9-62 D1：**单向**反向词才判，双向 / 无方向词不判）。

    只看 ``bias ∈ {LONG, SHORT}``；``NEUTRAL`` / ``UNKNOWN`` 一律不判。
    """
    if bias not in (BIAS_LONG, BIAS_SHORT):
        return False
    direction = direction_of(f"{trigger} {trigger_structure}")
    if direction == DIRECTION_UP:
        return bias == BIAS_SHORT
    if direction == DIRECTION_DOWN:
        return bias == BIAS_LONG
    return False


def _evidence(value: object) -> list[dict[str, str]]:
    """外部证据：只收 http(s) url、同 url 去重、最多 ``MAX_EVIDENCE`` 条（缺 title → 空串）。"""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in _sequence(value):
        if not isinstance(item, Mapping):
            continue
        url = item.get("url")
        if not isinstance(url, str):
            continue
        text = url.strip()
        if not text.startswith(EVIDENCE_PREFIXES) or text in seen:
            continue
        seen.add(text)
        title = item.get("title")
        out.append(
            {"url": text, "title": title.strip() if isinstance(title, str) else ""}
        )
        if len(out) >= MAX_EVIDENCE:
            break
    return out


@dataclass(frozen=True, slots=True)
class _CrossFacts:
    """交叉校验用到的**程序事实**（取不到就是 ``None``，不猜）。"""

    funding_rate: float | None = None
    long_short_ratio: float | None = None
    short_share: float | None = None
    last_close: float | None = None
    # 卡 9-64：商品 / 金属口径（席位净多 / CFTC 净多 / 仓单）
    seat_net_long_change: float | None = None
    cftc_net_long: float | None = None
    warrant: float | None = None


def _cross_facts(packet: Mapping[str, object]) -> _CrossFacts:
    ten = _mapping(packet.get("ten_layer"))
    flow = _mapping(ten.get("flow"))
    liq = _mapping(ten.get("liquidations"))
    stock = _mapping(ten.get("inventory"))
    stats = _mapping(_mapping(packet.get("bars")).get("stats"))
    return _CrossFacts(
        funding_rate=_number(flow.get("funding_rate")),
        long_short_ratio=_number(flow.get("long_short_ratio")),
        short_share=_number(liq.get("short_share")),
        last_close=_number(stats.get("last_close")),
        seat_net_long_change=_number(flow.get("seat_net_long_change")),
        cftc_net_long=_number(flow.get("cftc_net_long")),
        warrant=_number(stock.get("warrant")),
    )


def _claim_texts(item: Mapping[str, object]) -> tuple[str, ...]:
    """参与对账的文本：**外部证据标题 + thesis**（别的不猜）。"""
    texts: list[str] = []
    for entry in _sequence(item.get("evidence")):
        if not isinstance(entry, Mapping):
            continue
        title = entry.get("title")
        if isinstance(title, str) and title.strip():
            texts.append(title.strip())
    thesis = item.get("thesis")
    if isinstance(thesis, str) and thesis.strip():
        texts.append(thesis.strip())
    return tuple(texts)


def _check(claim: str, status: str, detail: str) -> dict[str, str]:
    return {
        "claim": claim.strip()[:CLAIM_TEXT_LIMIT],
        "status": status,
        "detail": detail,
    }


def _plain_number(raw: str) -> float | None:
    """带千分位的数字文本 → float（解析不了 → ``None``）。"""
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None


def _funding_checks(text: str, facts: _CrossFacts) -> list[dict[str, str]]:
    """资金费率：**只比符号**（外部常给 8h、我们的口径不同，幅度不可比）。"""
    out: list[dict[str, str]] = []
    for raw in FUNDING_RE.findall(text):
        claim = f"资金费率 {raw}%"
        if facts.funding_rate is None:
            out.append(_check(claim, CHECK_UNVERIFIED, "程序无 funding_rate"))
            continue
        program = facts.funding_rate * PERCENT
        same_sign = (float(raw) >= 0.0) == (program >= 0.0)
        out.append(
            _check(
                claim,
                CHECK_MATCH if same_sign else CHECK_CONFLICT,
                f"程序 {program:+.4f}%（只比符号）",
            )
        )
    return out


def _ratio_checks(text: str, facts: _CrossFacts) -> list[dict[str, str]]:
    """多空比：相对差 ≤10% 算一致。"""
    out: list[dict[str, str]] = []
    for raw in RATIO_RE.findall(text):
        claim = f"多空比 {raw}"
        program = facts.long_short_ratio
        if program is None or program <= 0.0:
            out.append(_check(claim, CHECK_UNVERIFIED, "程序无 long_short_ratio"))
            continue
        gap = abs(float(raw) - program) / program
        out.append(
            _check(
                claim,
                CHECK_MATCH if gap <= RATIO_TOLERANCE else CHECK_CONFLICT,
                f"程序 {program:.2f}（差 {gap:.0%}）",
            )
        )
    return out


def _share_checks(text: str, facts: _CrossFacts) -> list[dict[str, str]]:
    """爆仓占比：±10pp 内算一致；程序无本地清算统计 → ``unverified``。"""
    out: list[dict[str, str]] = []
    for side, raw in LIQ_SHARE_RE.findall(text):
        claim = f"{side}爆仓占 {raw}%"
        share = facts.short_share
        if share is None:
            out.append(_check(claim, CHECK_UNVERIFIED, "程序无本地清算统计"))
            continue
        program = share * PERCENT if side == "空单" else (1.0 - share) * PERCENT
        gap = abs(float(raw) - program)
        out.append(
            _check(
                claim,
                CHECK_MATCH if gap <= SHARE_TOLERANCE_PP else CHECK_CONFLICT,
                f"程序 {program:.0f}%（差 {gap:.0f}pp）",
            )
        )
    return out


def _date_like(low: float, high: float, low_raw: str, high_raw: str) -> bool:
    """卡 9-67：`2026-12` / `12-14` 这类**日期片段**不是价位带（真跑：LLY 被误报 conflict）。"""
    if not (low_raw.isdigit() and high_raw.isdigit()):
        return False
    year_month = YEAR_MIN <= low <= YEAR_MAX and 1 <= high <= MONTH_MAX
    month_day = 1 <= low <= MONTH_MAX and 1 <= high <= DAY_MAX
    return year_month or month_day


def _band_checks(text: str, facts: _CrossFacts) -> list[dict[str, str]]:
    """价位带：离 ``last_close`` >40% → ``conflict``（可疑），否则 ``unverified``；日期片段跳过。"""
    out: list[dict[str, str]] = []
    for low_raw, high_raw in PRICE_BAND_RE.findall(text):
        low = _plain_number(low_raw)
        high = _plain_number(high_raw)
        if low is None or high is None or _date_like(low, high, low_raw, high_raw):
            continue
        claim = f"价位带 {low_raw}–{high_raw}"
        last = facts.last_close
        if last is None or last <= 0.0:
            out.append(_check(claim, CHECK_UNVERIFIED, "程序无 last_close"))
            continue
        deviation = max(abs(low - last) / last, abs(high - last) / last)
        status = (
            CHECK_CONFLICT if deviation > PRICE_BAND_DEVIATION else CHECK_UNVERIFIED
        )
        out.append(
            _check(claim, status, f"程序 last_close {last:g}（偏离 {deviation:.0%}）")
        )
    return out


def _relative_check(
    claim: str, value: float, program: float | None, *, detail: str
) -> dict[str, str]:
    """数值断言 vs 程序值：相对差 ≤10% 算一致；程序没值 → ``unverified``。"""
    if program is None:
        return _check(claim, CHECK_UNVERIFIED, detail)
    scale = abs(program)
    gap = (
        abs(value - program) / scale if scale > 0.0 else (0.0 if value == 0.0 else 1.0)
    )
    return _check(
        claim,
        CHECK_MATCH if gap <= RATIO_TOLERANCE else CHECK_CONFLICT,
        f"程序 {program:g}（差 {gap:.0%}）",
    )


def _claim_value(raw: str, *, before: str) -> float:
    """卡 9-67：无显式 `+/-` 时按数字前的方向词定号（真跑：AI 写「席位净多**减**2625」）。"""
    text = raw.strip()
    if text.startswith(("-", "+")):
        return float(text)
    window = before[-CLAIM_SIGN_WINDOW:]
    if any(word in window for word in CLAIM_NEGATIVE_WORDS):
        return -abs(float(text))
    return abs(float(text))


def _seat_checks(text: str, facts: _CrossFacts) -> list[dict[str, str]]:
    """商品口径：`席位净多 X 手`（含 增 / 减 方向词）vs `flow.seat_net_long_change`。"""
    checks: list[dict[str, str]] = []
    for match in SEAT_RE.finditer(text):
        raw = match.group(1)
        checks.append(
            _relative_check(
                f"席位净多 {raw}",
                _claim_value(raw, before=text[: match.start(1)]),
                facts.seat_net_long_change,
                detail="程序无 seat_net_long_change",
            )
        )
    return checks


def _cftc_checks(text: str, facts: _CrossFacts) -> list[dict[str, str]]:
    """金属口径：`CFTC 净多 X 手`（含 增 / 减 方向词）vs `flow.cftc_net_long`。"""
    checks: list[dict[str, str]] = []
    for match in CFTC_RE.finditer(text):
        raw = match.group(1)
        checks.append(
            _relative_check(
                f"CFTC 净多 {raw}",
                _claim_value(raw, before=text[: match.start(1)]),
                facts.cftc_net_long,
                detail="程序无 cftc_net_long",
            )
        )
    return checks


def _warrant_checks(text: str, facts: _CrossFacts) -> list[dict[str, str]]:
    """商品口径：`仓单 X（万）吨` vs `inventory.warrant`（万 → ×10000；方向词同样定号）。"""
    checks: list[dict[str, str]] = []
    for match in WARRANT_RE.finditer(text):
        raw = match.group(1)
        wan = match.group(2)
        value = _claim_value(raw, before=text[: match.start(1)]) * (WAN if wan else 1.0)
        checks.append(
            _relative_check(
                f"仓单 {raw}{wan or ''}",
                value,
                facts.warrant,
                detail="程序无 inventory.warrant",
            )
        )
    return checks


def cross_check_evidence(
    item: Mapping[str, object], packet: Mapping[str, object]
) -> list[dict[str, str]]:
    """卡 9-61：AI 外证里的数字断言 vs packet 事实 → ``match`` / ``conflict`` / ``unverified``。

    启发式（D2）：只比能解析的断言（资金费率 / 多空比 / 爆仓占比 / 价位带），
    解析不到就不出条目；最多 ``MAX_EVIDENCE_CHECKS`` 条。**不改 AI 结论、不改判定**。
    卡 9-64：`asset ∈ {commodity, metal}` 时再加商品 / 金属口径（席位净多 / CFTC 净多 / 仓单）。
    """
    facts = _cross_facts(packet)
    asset = _text(packet.get("asset")).lower()
    checks: list[dict[str, str]] = []
    for text in _claim_texts(item):
        checks.extend(_funding_checks(text, facts))
        checks.extend(_ratio_checks(text, facts))
        checks.extend(_share_checks(text, facts))
        checks.extend(_band_checks(text, facts))
        if asset in ASSET_CAPITAL_ASSETS:
            checks.extend(_seat_checks(text, facts))
            checks.extend(_cftc_checks(text, facts))
            checks.extend(_warrant_checks(text, facts))
        if len(checks) >= MAX_EVIDENCE_CHECKS:
            break
    return checks[:MAX_EVIDENCE_CHECKS]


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
            _focus_item_payload(
                raw,
                symbol=symbol,
                verdict=verdict,
                degraded=degraded,
                levels=levels,
                confidence=confidence,
                packet=packet,
                problems=problems,
            )
        )
    return {"items": items}, tuple(problems)


def _focus_item_payload(  # noqa: PLR0913  # reason: 逐字段校验结果打包传入，避免在校验循环里重复取参
    raw: Mapping[str, object],
    *,
    symbol: str,
    verdict: str,
    degraded: bool,
    levels: dict[str, float | None],
    confidence: float | None,
    packet: Mapping[str, object],
    problems: list[str],
) -> dict[str, object]:
    """一条 focus 条目（卡 9-59 新字段 + 卡 9-61 外证对账 + 卡 9-62 方向一致性）。"""
    bias = _bias(raw.get("bias"), symbol=symbol, problems=problems)
    trigger_structure = _trigger_structure(raw.get("trigger_structure"))
    item: dict[str, object] = {
        "symbol": symbol,
        "verdict": VERDICT_UNKNOWN if degraded else verdict,
        "thesis": _text(raw.get("thesis")),
        "trigger": _text(raw.get("trigger")),
        "invalidation": _text(raw.get("invalidation")),
        "levels": ({key: None for key in PRICE_KEYS} if degraded else levels),
        "confidence": None if degraded else confidence,
        "missing_ack": sorted(_accepted_ack(raw.get("missing_ack"))),
        # 卡 9-59：方向倾斜 / 触发结构 / 建议档位（仅展示） / 外部证据（必须 http(s)）
        "bias": bias,
        "bias_basis": _bias_basis(raw.get("bias_basis")),
        "trigger_structure": trigger_structure,
        "suggested_tier": _suggested_tier(
            raw.get("suggested_tier"), symbol=symbol, problems=problems
        ),
        "evidence": _evidence(raw.get("evidence")),
    }
    # 卡 9-62：bias 与触发结构方向一致性（只提示；矛盾记 problem，不改结论/判定）
    conflict = bias_conflict(
        bias=bias,
        trigger=_focus_text(raw.get("trigger")),
        trigger_structure=trigger_structure,
    )
    item["bias_conflict"] = conflict
    if conflict:
        problems.append(f"focus: {symbol} 方向与触发结构矛盾（bias={bias}）")
    # 卡 9-61：外证数字 vs 程序事实对账（只提示；冲突记 problem，不改结论/判定）
    checks = cross_check_evidence(item, packet)
    item["evidence_checks"] = checks
    problems.extend(
        f"focus: {symbol} 外证与程序数字冲突（{check['claim']}）"
        for check in checks
        if check["status"] == CHECK_CONFLICT
    )
    return item


def _focus_text(value: object) -> str:
    """触发文案的裸文本（缺 / 非字符串 → 空串，供方向判定拼接用）。"""
    return value.strip() if isinstance(value, str) else ""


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


def build_result(  # noqa: PLR0913  # reason: 结果 = 元信息(3) + 三层(3) + 问题 + 联网读数(3)，逐项传参便于单测与审计
    *,
    generated_at: str,
    model: str,
    packets: int,
    overview: Mapping[str, object],
    focus: Mapping[str, object],
    summary: Mapping[str, object],
    problems: Sequence[str],
    web_search: bool = False,
    searches: int = 0,
    citations: Sequence[Mapping[str, object]] = (),
) -> dict[str, object]:
    """汇总成落盘 JSON（卡 9-31 D6；卡 9-59 加 ``web_search``/``searches``/``citations``）。"""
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
        "web_search": web_search,
        "searches": searches,
        "citations": [dict(item) for item in citations],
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


def build_focus_result(  # noqa: PLR0913  # reason: 与 build_result 同构：元信息 + 规则表 + 两层 + 预算 + 联网读数，逐项传参便于审计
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
    web_search: bool = False,
    searches: int = 0,
    citations: Sequence[Mapping[str, object]] = (),
) -> dict[str, object]:
    """汇总「按需模式（卡 9-34）」产物：规则概览表 + 重点 + 跨品种 + 预算读数（卡 9-59 加联网读数）。"""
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
        "web_search": web_search,
        "searches": searches,
        "citations": [dict(item) for item in citations],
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
        "- 说明：AI 在 packet 数据与联网证据内叙事；程序判定（decision / gate / tier）未被改写。",
    ]
    if result.get("web_search"):
        lines.append(
            f"- 联网：开启 · 搜索 {_text(result.get('searches'))} 次 · "
            f"引用 {len(_sequence(result.get('citations')))} 条"
        )
    lines.append("")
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
        *focus_item_extra_lines(item),
    ]


def focus_item_extra_lines(item: Mapping[str, object]) -> list[str]:
    """卡 9-59：方向倾斜 / 触发结构 / 建议档位 / 外部证据（**缺省不打印** → 旧产物逐字不变）。

    卡 9-61：外证对账有结果时，外部证据行加「已核 / 冲突 / 未核」，冲突行单列 ``⚠``。

    email_digest 的 AI 段也调这一份，避免两处文案分叉。
    """
    out: list[str] = []
    bias = item.get("bias")
    if isinstance(bias, str) and bias.strip():
        out.append(
            f"- 方向倾斜：{bias.strip()}（依据：{_join(item.get('bias_basis'))}）"
        )
    trigger = item.get("trigger_structure")
    if isinstance(trigger, str) and trigger.strip():
        out.append(f"- 触发结构：{trigger.strip()}")
    tier = item.get("suggested_tier")
    if isinstance(tier, str) and tier.strip():
        out.append(f"- 建议档位：{tier.strip()}（AI 建议，程序 tier 未被改写）")
    urls = [
        str(entry.get("url"))
        for entry in _sequence(item.get("evidence"))
        if isinstance(entry, Mapping)
    ]
    checks = _evidence_check_rows(item)
    if urls:
        out.append(
            f"- 外部证据：{len(urls)} 条{_check_counts(checks)}"
            f"（{', '.join(urls[:EVIDENCE_TOP_N])}）"
        )
    out.extend(
        f"- ⚠ 外证冲突：{_check_field(check, 'claim')}"
        f"（{_check_field(check, 'detail')}）"
        for check in checks
        if check.get("status") == CHECK_CONFLICT
    )
    if item.get("bias_conflict") is True:
        out.append(BIAS_CONFLICT_LINE)
    return out


def _evidence_check_rows(item: Mapping[str, object]) -> list[Mapping[str, object]]:
    """``evidence_checks`` 里的对象条目（旧产物无此键 → 空）。"""
    return [
        entry
        for entry in _sequence(item.get("evidence_checks"))
        if isinstance(entry, Mapping)
    ]


def _check_field(check: Mapping[str, object], key: str) -> str:
    value = check.get(key)
    return value.strip() if isinstance(value, str) and value.strip() else DASH


def _check_counts(checks: Sequence[Mapping[str, object]]) -> str:
    """``（已核 X / 冲突 Y / 未核 Z）``；没有对账结果 → 空串（保持 9-59 文案）。"""
    if not checks:
        return ""
    counted = {
        status: sum(1 for check in checks if check.get("status") == status)
        for status in (CHECK_MATCH, CHECK_CONFLICT, CHECK_UNVERIFIED)
    }
    return (
        f"（已核 {counted[CHECK_MATCH]} / 冲突 {counted[CHECK_CONFLICT]}"
        f" / 未核 {counted[CHECK_UNVERIFIED]}）"
    )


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
    "BIASES",
    "BIAS_CONFLICT_LINE",
    "BIAS_UNKNOWN",
    "BUDGET_STATE_VERSION",
    "CHECK_CONFLICT",
    "CHECK_MATCH",
    "CHECK_UNVERIFIED",
    "DAILY_CALL_BUDGET",
    "DIRECTION_BOTH",
    "DIRECTION_DOWN",
    "DIRECTION_NONE",
    "DIRECTION_UP",
    "DOWN_WORDS",
    "EMPTY",
    "FOCUS_LIMIT",
    "FOCUS_TIERS",
    "MAX_BIAS_BASIS",
    "MAX_EVIDENCE",
    "MAX_EVIDENCE_CHECKS",
    "MISSING",
    "MODE_FOCUS",
    "MODE_FULL",
    "NARRATIVE_NOTES",
    "NETWORK_REQUIREMENTS",
    "NETWORK_REQUIREMENT_COMMODITY",
    "NETWORK_REQUIREMENT_CRYPTO",
    "NETWORK_REQUIREMENT_METAL",
    "NETWORK_REQUIREMENT_MIXED",
    "NETWORK_REQUIREMENT_US",
    "OVERVIEW_BATCH_SIZE",
    "PRICE_KEYS",
    "PROMPT_VERSION",
    "RESULT_VERSION",
    "SUGGESTED_TIERS",
    "SUMMARY_MIN_FOCUS_ITEMS",
    "SYSTEM_PROMPT",
    "TABLE_HEADER",
    "TABLE_RULE",
    "UP_WORDS",
    "VERDICTS",
    "VERDICT_UNKNOWN",
    "CallBudget",
    "bias_conflict",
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
    "cross_check_evidence",
    "direction_of",
    "dump_call_budget",
    "focus_item_extra_lines",
    "local_day",
    "merge_overview",
    "network_requirement",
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
