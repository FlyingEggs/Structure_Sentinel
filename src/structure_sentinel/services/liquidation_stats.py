"""卡 9-61：本地清算流（9-54 落盘）→ 每品种窗口统计（**采样**；没有数据 → ``None``）。

口径：

- 源：``data/liquidations/<YYYY-MM-DD>.jsonl``（9-54 采集器，一行一条
  ``{"ts": ms, "symbol": str, "side": "BUY"|"SELL", "price": float, "qty": float}``，gitignore）；
- 窗口：``[now - window_hours, now]``（缺省 24h；窗口外 / 别的品种一律忽略）；
- 多空归因：``side == "SELL"`` = **多头被强平**（多头卖单平仓）、``side == "BUY"`` = **空头被强平**（回补买入）
  —— 与 9-54 ``LiquidationEvent`` 的「side 是强平单自身方向」一致；
- ``short_share = short_usd / (long_usd + short_usd)``；两侧都 0 → ``None``；
- **采样声明**：9-54 只能实时采集（WS 无历史）⇒ 任何统计都带 ``sampled=True``，不是全市场全量；
- 目录不存在 / 无事件 / 全坏行 → ``None``（**不造 0**）；坏行跳过并计数告警（不静默吞）。
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from structure_sentinel.models.analysis import (
    LIQUIDATION_WINDOW_HOURS,
    LiquidationEvidence,
    liquidation_evidence,
)

LOGGER = logging.getLogger(__name__)

DEFAULT_DIR = Path("data/liquidations")
SIDE_BUY = "BUY"
SIDE_SELL = "SELL"
MS_PER_HOUR = 3_600_000.0


@dataclass(frozen=True, slots=True)
class LiquidationRow:
    """一行落盘事件（9-54 D2：``ts/symbol/side/price/qty``）。"""

    ts: int
    symbol: str
    side: str
    price: float
    qty: float

    @property
    def notional_usd(self) -> float:
        """名义额（价 × 量）。"""
        return self.price * self.qty


def parse_jsonl(text: str) -> tuple[LiquidationRow, ...]:
    """JSONL → 行；坏行（非 JSON / 缺字段 / 非数值 / 非正价量）跳过并计数告警。"""
    rows: list[LiquidationRow] = []
    bad = 0
    for line in text.splitlines():
        if not line.strip():
            continue
        row = parse_line(line)
        if row is None:
            bad += 1
            continue
        rows.append(row)
    if bad:
        LOGGER.warning("清算流坏行 %d 条（已跳过，不计入统计）", bad)
    return tuple(rows)


def parse_line(line: str) -> LiquidationRow | None:
    """单行解析：形状不合法 → ``None``（调用方计数，不猜）。"""
    try:
        payload = json.loads(line)
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    ts = payload.get("ts")
    symbol = payload.get("symbol")
    side = payload.get("side")
    price = _positive(payload.get("price"))
    qty = _positive(payload.get("qty"))
    if isinstance(ts, bool) or not isinstance(ts, int | float):
        return None
    if not isinstance(symbol, str) or not symbol.strip():
        return None
    if side not in (SIDE_BUY, SIDE_SELL) or price is None or qty is None:
        return None
    return LiquidationRow(
        ts=int(ts), symbol=symbol.strip(), side=str(side), price=price, qty=qty
    )


def _positive(value: object) -> float | None:
    """正数才收（bool / 非数值 / ≤0 → ``None``）。"""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if number > 0.0 else None


def aggregate(
    rows: Sequence[LiquidationRow],
    *,
    symbol: str,
    now_ms: int,
    window_hours: float = LIQUIDATION_WINDOW_HOURS,
) -> LiquidationEvidence | None:
    """按 symbol + 时间窗聚合；无事件 → ``None``（不造 0）。"""
    start_ms = now_ms - int(window_hours * MS_PER_HOUR)
    long_usd = 0.0
    short_usd = 0.0
    events = 0
    for row in rows:
        if row.symbol != symbol or row.ts < start_ms or row.ts > now_ms:
            continue
        events += 1
        if row.side == SIDE_SELL:
            long_usd += row.notional_usd
        else:
            short_usd += row.notional_usd
    return liquidation_evidence(
        events=events,
        long_usd=long_usd,
        short_usd=short_usd,
        window_hours=window_hours,
    )


def load_window(
    directory: Path,
    *,
    symbol: str,
    now: datetime,
    window_hours: float = LIQUIDATION_WINDOW_HOURS,
) -> LiquidationEvidence | None:
    """读 ``<directory>/*.jsonl``（文件名升序）并聚合；目录缺失 / 读失败 / 无事件 → ``None``。

    ``now`` 无时区时按 UTC 处理（避免用本机时区换算 epoch 毫秒）。
    """
    if not directory.is_dir():
        return None
    aware = now if now.tzinfo is not None else now.replace(tzinfo=timezone.utc)
    rows: list[LiquidationRow] = []
    for path in sorted(directory.glob("*.jsonl")):
        rows.extend(_read_rows(path))
    if not rows:
        return None
    return aggregate(
        rows,
        symbol=symbol,
        now_ms=int(aware.timestamp() * 1000.0),
        window_hours=window_hours,
    )


def _read_rows(path: Path) -> tuple[LiquidationRow, ...]:
    """读一个文件再解析；读失败 → 空（告警，不静默吞）。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        LOGGER.warning("清算流读取失败（%s）：%s", path.name, exc)
        return ()
    return parse_jsonl(text)
