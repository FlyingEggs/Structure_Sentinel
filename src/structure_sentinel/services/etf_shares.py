"""ETF 份额快照与估算净流入（卡 8-17）：JSONL 同日覆盖 + 原子写。

口径（卡 8-17 D1/D2/D4）：

- 记录字段：``date`` / ``shares_est`` / ``price`` / ``assets_usd`` / ``shares_out_text`` / ``flow_usd_est``；
- **``flow_usd_est = (shares_est − prev_shares_est) × price``**（``prev`` = ``date`` 更早的最后一条；没有 → ``None``）；
- 同日重跑覆盖旧值（去重键 = ``date``）；写盘用「临时文件 + ``Path.replace``」原子替换；
- 坏 JSON / 坏字段 → ``ValueError``（带行号；由调用方降级，不猜）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from structure_sentinel.services.sources.stockanalysis import EtfFacts

TEMP_SUFFIX = ".tmp"
DATE_KEY = "date"
SHARES_KEY = "shares_est"
PRICE_KEY = "price"
ASSETS_KEY = "assets_usd"
SHARES_TEXT_KEY = "shares_out_text"
FLOW_KEY = "flow_usd_est"


@dataclass(frozen=True, slots=True)
class EtfShareSnapshot:
    """一次快照的结论（交易日 / 估算份额 / 估算净流入）。"""

    day: str
    shares_est: float
    flow_usd_est: float | None


def estimate_net_flow(prev_shares: float, shares: float, price: float) -> float:
    """日度净流入估算 = 份额变化 × 价格。"""
    return (shares - prev_shares) * price


def record_snapshot(path: Path, *, day: str, facts: EtfFacts) -> EtfShareSnapshot:
    """写入当日快照（同日覆盖）并返回含估算净流入的 ``EtfShareSnapshot``。"""
    records = _read_records(path)
    prev_shares = _previous_shares(records, day)
    flow = (
        None
        if prev_shares is None
        else estimate_net_flow(prev_shares, facts.shares_est, facts.price)
    )
    entry: dict[str, Any] = {
        DATE_KEY: day,
        SHARES_KEY: facts.shares_est,
        PRICE_KEY: facts.price,
        ASSETS_KEY: facts.assets_usd,
        SHARES_TEXT_KEY: facts.shares_out_text,
        FLOW_KEY: flow,
    }
    _write_atomic(path, _upsert(records, entry))
    return EtfShareSnapshot(day=day, shares_est=facts.shares_est, flow_usd_est=flow)


def _previous_shares(records: list[dict[str, Any]], day: str) -> float | None:
    earlier = [record for record in records if record[DATE_KEY] < day]
    if not earlier:
        return None
    latest = max(earlier, key=lambda record: record[DATE_KEY])
    return float(latest[SHARES_KEY])


def _upsert(
    records: list[dict[str, Any]], entry: dict[str, Any]
) -> list[dict[str, Any]]:
    """同日覆盖、其余原序保留。"""
    if any(record[DATE_KEY] == entry[DATE_KEY] for record in records):
        return [
            entry if record[DATE_KEY] == entry[DATE_KEY] else record
            for record in records
        ]
    return [*records, entry]


def _read_records(path: Path) -> list[dict[str, Any]]:
    """读 JSONL；文件不存在 = 空；空行忽略；坏行 → ``ValueError``。"""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    return [
        _record_of(line, number)
        for number, line in enumerate(text.splitlines(), start=1)
        if line.strip()
    ]


def _record_of(line: str, number: int) -> dict[str, Any]:
    where = f"第 {number} 行"
    try:
        payload: Any = json.loads(line)
    except json.JSONDecodeError as error:
        raise ValueError(f"{where}不是合法 JSON") from error
    if not isinstance(payload, dict):
        raise ValueError(f"{where}必须是 JSON 对象")
    day = payload.get(DATE_KEY)
    if not isinstance(day, str) or not _is_iso_day(day):
        raise ValueError(f"{where} date 必须是 YYYY-MM-DD 字符串")
    for key in (SHARES_KEY, PRICE_KEY, ASSETS_KEY):
        _require_number(payload, key, where)
    if not isinstance(payload.get(SHARES_TEXT_KEY), str):
        raise ValueError(f"{where} {SHARES_TEXT_KEY} 必须是字符串")
    flow = payload.get(FLOW_KEY)
    if flow is not None:
        _require_number(payload, FLOW_KEY, where)
    return payload


def _require_number(payload: dict[str, Any], key: str, where: str) -> None:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{where} {key} 必须是数字")


def _is_iso_day(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _write_atomic(path: Path, records: list[dict[str, Any]]) -> None:
    """原子写回：同目录临时文件 → ``Path.replace``。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(record, ensure_ascii=False, sort_keys=True) for record in records
    ]
    temp = path.with_name(path.name + TEMP_SUFFIX)
    temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    temp.replace(path)
