"""标准化输入包纯函数层（卡 9-30）：每品种一份 ``packet.json`` 的装配（零 I/O、不取当前时间）。

职责边界：

- ``bars`` 块：复用 9-28 ``bars_pool.detect_gaps`` 定 ``status``；``tail`` = 末 N 根；``stats`` 只算
  ``tail`` 窗口内的描述值（末收盘 / 窗口涨跌 / 窗口高低 / 均量）；
- ``ten_layer`` 块：9-17 ``watchlist_report.py --out-json`` 行的**白名单投影**（值原样透传，不改写不重算）；
- **缺失显式 ``MISSING``**：没缓存 → ``bars = {"status": "MISSING"}``；没十层行 → ``ten_layer = "MISSING"``；
  包级 ``data_gaps`` 记录缺的块（``"bars"`` / ``"ten_layer"``），行内缺层留在 ``ten_layer.data_gaps`` 原样；
- 不联网、不做决策、不叙事——9-31 的 LLM 层吃它。
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.bars_pool import (
    BarPoint,
    CachedBars,
    PoolEntry,
    detect_gaps,
)

WHERE = "market_packet"
PACKET_VERSION = 1
MANIFEST_VERSION = 1
MISSING = "MISSING"
DEFAULT_TAIL_BARS = 60
DASH = "-"
PERCENT = 100.0
PREVIEW_BARS = 5
RR_DIGITS = 2
CONF_DIGITS = 2

GAP_BARS = "bars"
GAP_TEN_LAYER = "ten_layer"

# ten_layer 投影白名单（固定顺序；缺键 → None；值原样透传）
TEN_LAYER_KEYS: tuple[str, ...] = (
    "tier",
    "instrument",
    "asset_class",
    "symbol",
    "decision",
    "direction",
    "no_trade_reason",
    "entry",
    "stop_loss",
    "take_profit",
    "reward_risk",
    "risk_pct",
    "reward_pct",
    "position_size_pct",
    "leverage",
    "confidence",
    "gate_status",
    "gate_reason",
    "data_gaps",
    "swing_hits",
    "notes",
    "error",
    "reasoning",
    "model",
    "flow",
    "fragility",
    "liquidations",
    "inventory",
)

PACKET_NOTES: tuple[str, ...] = (
    "包只给「干净、带缺失标记」的输入：缺什么显式写 MISSING，不填 0、不伪造。",
    "ten_layer 是 9-17 十层日报行的原样投影；bars 是 9-28 日线缓存的末 N 根 + 缺失/过期标记。",
    "程序不在包里做叙事或决策——结论留给 9-31 的 LLM 与人工。待观察池，不是已验证策略。",
)

TABLE_HEADER = "asset symbol bars_status count gaps stale ten_layer data_gaps"
EMPTY = "（无）"


@dataclass(frozen=True, slots=True)
class BarStats:
    """``tail`` 窗口内的描述统计（空窗口 → 全 ``None``，不填 0）。"""

    last_close: float | None
    change_pct: float | None
    period_high: float | None
    period_low: float | None
    avg_volume: float | None


EMPTY_STATS = BarStats(None, None, None, None, None)


@dataclass(frozen=True, slots=True)
class ManifestRow:
    """manifest 的一行（一个品种的包摘要）。"""

    asset: str
    symbol: str
    path: str
    bars_status: str
    bars_count: int
    missing_count: int
    stale_days: int
    ten_layer: bool
    data_gaps: tuple[str, ...]


def tail_bars(
    bars: Sequence[BarPoint], *, tail: int = DEFAULT_TAIL_BARS
) -> tuple[BarPoint, ...]:
    """末 ``tail`` 根（``tail < 1`` → 报错；不足 ``tail`` 根就全给，不补）。"""
    if tail < 1:
        raise SnapshotValidationError(f"{WHERE}.tail", "tail 必须 ≥ 1")
    return tuple(bars[-tail:])


def bar_stats(bars: Sequence[BarPoint]) -> BarStats:
    """窗口内描述统计：末收盘 / 涨跌% / 高 / 低 / 均量（空 → 全 None；首根 close ≤ 0 → 涨跌 None）。"""
    if not bars:
        return EMPTY_STATS
    first = bars[0].close
    last = bars[-1].close
    change_pct = (last - first) / first * PERCENT if first > 0.0 else None
    return BarStats(
        last_close=last,
        change_pct=change_pct,
        period_high=max(bar.high for bar in bars),
        period_low=min(bar.low for bar in bars),
        avg_volume=statistics.fmean(bar.volume for bar in bars),
    )


def packet_bars(
    asset: str,
    cached: CachedBars | None,
    *,
    as_of: str,
    tail: int = DEFAULT_TAIL_BARS,
) -> dict[str, object]:
    """一只品种的 bars 块；``cached is None``（没缓存）→ ``{"status": "MISSING"}``。"""
    if cached is None:
        return {"status": MISSING}
    gaps = detect_gaps(cached.bars, asset=asset, as_of=as_of)
    window = tail_bars(cached.bars, tail=tail)
    bars = cached.bars
    return {
        "status": gaps.status,
        "source": cached.source,
        "fetched_at": cached.fetched_at,
        "count": len(bars),
        "first": bars[0].date if bars else None,
        "last": bars[-1].date if bars else None,
        "missing_count": gaps.missing_count,
        "missing_dates": list(gaps.missing_dates),
        "missing_more": gaps.missing_more,
        "stale_days": gaps.stale_days,
        "tail_bars": len(window),
        "tail": [_bar_row(bar) for bar in window],
        "stats": asdict(bar_stats(window)),
    }


def _bar_row(bar: BarPoint) -> dict[str, object]:
    return {
        "date": bar.date,
        "open": bar.open,
        "high": bar.high,
        "low": bar.low,
        "close": bar.close,
        "volume": bar.volume,
    }


def packet_ten_layer(row: Mapping[str, object] | None) -> dict[str, object] | str:
    """9-17 行 → 白名单投影（缺键 → ``None``，值原样透传）；``row is None`` → ``"MISSING"``。"""
    if row is None:
        return MISSING
    return {key: row.get(key) for key in TEN_LAYER_KEYS}


def build_packet(
    *,
    entry: PoolEntry,
    bars: Mapping[str, object],
    ten_layer: Mapping[str, object] | str,
    generated_at: str,
) -> dict[str, object]:
    """组装一份 packet（卡 9-30 D2 形状）；``data_gaps`` 只记包级缺失。"""
    gaps: list[str] = []
    if bars.get("status") == MISSING:
        gaps.append(GAP_BARS)
    if ten_layer == MISSING:
        gaps.append(GAP_TEN_LAYER)
    pool: dict[str, object] = {
        "asset": entry.asset,
        "symbol": entry.symbol,
        "market": entry.market,
    }
    return {
        "version": PACKET_VERSION,
        "generated_at": generated_at,
        "asset": entry.asset,
        "symbol": entry.symbol,
        "pool": pool,
        "bars": dict(bars),
        "ten_layer": dict(ten_layer) if isinstance(ten_layer, Mapping) else ten_layer,
        "data_gaps": gaps,
    }


def manifest_row(packet: Mapping[str, object], *, path: str) -> ManifestRow:
    """把 packet 压成 manifest 一行（缺键 / 坏类型 → MISSING / 0，不猜）。"""
    bars = packet.get("bars")
    bars_map: Mapping[str, object] = bars if isinstance(bars, Mapping) else {}
    gaps = packet.get("data_gaps")
    gap_list = (
        tuple(str(item) for item in gaps)
        if isinstance(gaps, Sequence) and not isinstance(gaps, (str, bytes))
        else ()
    )
    return ManifestRow(
        asset=str(packet.get("asset", DASH)),
        symbol=str(packet.get("symbol", DASH)),
        path=path,
        bars_status=str(bars_map.get("status", MISSING)),
        bars_count=_int(bars_map.get("count")),
        missing_count=_int(bars_map.get("missing_count")),
        stale_days=_int(bars_map.get("stale_days")),
        ten_layer=isinstance(packet.get("ten_layer"), Mapping),
        data_gaps=gap_list,
    )


def _int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        return 0
    return value


def build_manifest(
    rows: Sequence[ManifestRow],
    *,
    generated_at: str,
    as_of: str,
    pool_size: int,
) -> dict[str, object]:
    """manifest（卡 9-30 D6）：计数 + 逐品种行。"""
    return {
        "version": MANIFEST_VERSION,
        "generated_at": generated_at,
        "as_of": as_of,
        "pool_size": pool_size,
        "written": len(rows),
        "with_bars": sum(1 for row in rows if row.bars_status != MISSING),
        "with_ten_layer": sum(1 for row in rows if row.ten_layer),
        "rows": [_manifest_payload(row) for row in rows],
    }


def _manifest_payload(row: ManifestRow) -> dict[str, object]:
    return {
        "asset": row.asset,
        "symbol": row.symbol,
        "path": row.path,
        "bars_status": row.bars_status,
        "bars_count": row.bars_count,
        "missing_count": row.missing_count,
        "stale_days": row.stale_days,
        "ten_layer": row.ten_layer,
        "data_gaps": list(row.data_gaps),
    }


def render_markdown(packet: Mapping[str, object]) -> str:
    """人读摘要（样例报告 / 排障用；固定文案逐字可测）。"""
    asset = _text(packet.get("asset"))
    symbol = _text(packet.get("symbol"))
    lines = [
        f"# 输入包 · {asset} · {symbol}",
        "",
        f"- 生成时间（UTC）：{_text(packet.get('generated_at'))}",
        f"- 池：{_pool_line(packet.get('pool'))}",
        f"- 包级缺失：{_gaps_line(packet.get('data_gaps'))}",
        "",
    ]
    lines.extend(_bars_block(packet.get("bars")))
    lines.extend(_ten_layer_block(packet.get("ten_layer")))
    lines.extend(["", "## 三、口径", ""])
    lines.extend(f"- {_cell(note)}" for note in PACKET_NOTES)
    return "\n".join(lines)


def _pool_line(value: object) -> str:
    if not isinstance(value, Mapping):
        return DASH
    return (
        f"asset={_text(value.get('asset'))} symbol={_text(value.get('symbol'))} "
        f"market={_text(value.get('market'))}"
    )


def _gaps_line(value: object) -> str:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return EMPTY
    gaps = [str(item) for item in value]
    return ", ".join(gaps) if gaps else EMPTY


def _bars_block(value: object) -> list[str]:
    lines = ["## 一、日线（bars）", ""]
    bars: Mapping[str, object] = value if isinstance(value, Mapping) else {}
    status = _text(bars.get("status"))
    lines.append(f"- 状态：{status}")
    if status == MISSING:
        return lines
    lines.extend(
        [
            f"- 来源：{_text(bars.get('source'))}（fetched_at {_text(bars.get('fetched_at'))}）",
            f"- 根数：{_text(bars.get('count'))} · 首 {_text(bars.get('first'))} · "
            f"末 {_text(bars.get('last'))}",
            f"- 缺线：{_text(bars.get('missing_count'))} 条"
            f"（列前 {_len_of(bars.get('missing_dates'))}）· "
            f"更多 {_text(bars.get('missing_more'))} · 过期 {_text(bars.get('stale_days'))} 天",
            f"- 窗口：末 {_text(bars.get('tail_bars'))} 根 · {_stats_line(bars.get('stats'))}",
        ]
    )
    lines.extend(_tail_table(bars.get("tail")))
    return lines


def _stats_line(value: object) -> str:
    if not isinstance(value, Mapping):
        return DASH
    return (
        f"收盘 {_price(value.get('last_close'))} · 涨跌 {_change_pct(value.get('change_pct'))} · "
        f"高 {_price(value.get('period_high'))} · 低 {_price(value.get('period_low'))} · "
        f"均量 {_volume(value.get('avg_volume'))}"
    )


def _tail_table(value: object) -> list[str]:
    rows = (
        [row for row in value if isinstance(row, Mapping)]
        if isinstance(value, Sequence) and not isinstance(value, (str, bytes))
        else []
    )
    lines = ["", f"### 末 {PREVIEW_BARS} 根", ""]
    if not rows:
        return [*lines, EMPTY]
    lines.extend(
        [
            "| 日期 | 开 | 高 | 低 | 收 | 量 |",
            "|---|---|---|---|---|---|",
        ]
    )
    lines.extend(
        f"| {_text(row.get('date'))} | {_price(row.get('open'))} | {_price(row.get('high'))} "
        f"| {_price(row.get('low'))} | {_price(row.get('close'))} "
        f"| {_volume(row.get('volume'))} |"
        for row in rows[-PREVIEW_BARS:]
    )
    return lines


def _ten_layer_block(value: object) -> list[str]:
    lines = ["", "## 二、十层（ten_layer）", ""]
    if value == MISSING or not isinstance(value, Mapping):
        return [*lines, f"- 状态：{MISSING}"]
    lines.extend(
        [
            f"- 档位 {_text(value.get('tier'))} · 决策 {_text(value.get('decision'))} · "
            f"方向 {_text(value.get('direction'))} · 闸门 {_text(value.get('gate_status'))}"
            f"（{_text(value.get('gate_reason'))}）",
            f"- 理由：{_text(value.get('no_trade_reason'))}",
            f"- 入场 {_price(value.get('entry'))} / 止损 {_price(value.get('stop_loss'))} / "
            f"目标 {_price(value.get('take_profit'))}",
            f"- R:R {_num(value.get('reward_risk'), RR_DIGITS)}"
            f"（风险 {_pct(value.get('risk_pct'))} · 目标 {_pct(value.get('reward_pct'))}）",
            f"- 仓位 {_fraction_pct(value.get('position_size_pct'))} / "
            f"杠杆 {_leverage(value.get('leverage'))} / "
            f"置信度 {_num(value.get('confidence'), CONF_DIGITS)}",
            f"- 缺失层：{_join_list(value.get('data_gaps'))} · 波段：{_join_list(value.get('swing_hits'))}",
            f"- 备注：{_join_list(value.get('notes'))} · 错误：{_text(value.get('error'))}",
        ]
    )
    lines.extend(_reasoning_block(value.get("reasoning")))
    lines.extend(_model_block(value.get("model")))
    return lines


def _reasoning_block(value: object) -> list[str]:
    lines = ["", "### 逐层", ""]
    if not isinstance(value, Mapping) or not value:
        return [*lines, EMPTY]
    return [*lines, *(f"- {_cell(key)}：{_cell(text)}" for key, text in value.items())]


def _model_block(value: object) -> list[str]:
    lines = ["", "### 参考模型", ""]
    if not isinstance(value, Mapping) or not value:
        return [*lines, EMPTY]
    return [*lines, *(f"- {_cell(key)}：{_text(item)}" for key, item in value.items())]


def _len_of(value: object) -> int:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return len(value)
    return 0


def _text(value: object) -> str:
    if value is None:
        return DASH
    text = str(value).strip()
    return text if text else DASH


def _cell(value: object) -> str:
    return _text(value).replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _num(value: object, digits: int) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DASH
    return f"{float(value):.{digits}f}"


def _price(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DASH
    return f"{float(value):.6g}"


def _volume(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DASH
    return f"{float(value):.0f}"


def _pct(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DASH
    return f"{float(value):.2f}%"


def _change_pct(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DASH
    return f"{float(value):+.2f}%"


def _fraction_pct(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DASH
    return f"{float(value) * PERCENT:.2f}%"


def _leverage(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return DASH
    return f"{float(value):g}x"


def _join_list(value: object) -> str:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return DASH
    items = [str(item) for item in value]
    return ", ".join(items) if items else DASH


__all__ = [
    "DEFAULT_TAIL_BARS",
    "EMPTY_STATS",
    "GAP_BARS",
    "GAP_TEN_LAYER",
    "MANIFEST_VERSION",
    "MISSING",
    "PACKET_NOTES",
    "PACKET_VERSION",
    "TABLE_HEADER",
    "TEN_LAYER_KEYS",
    "BarStats",
    "ManifestRow",
    "bar_stats",
    "build_manifest",
    "build_packet",
    "manifest_row",
    "packet_bars",
    "packet_ten_layer",
    "render_markdown",
    "tail_bars",
]
