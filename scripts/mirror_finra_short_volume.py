"""FINRA 每日卖空量镜像（卡 8-16）：在 GitHub Actions 里跑，把当日日文件裁成小 JSON。

用法：
    uv run python scripts/mirror_finra_short_volume.py --out finra/short_volume/latest.json

做什么：
- 从 ``--today``（默认今天 UTC）往前最多 ``--days-back`` 天找 FINRA 日文件
  （``cdn.finra.org/equity/regsho/daily/CNMSshvolYYYYMMDD.txt``，竖线分隔纯文本）；
- 只保留入选 symbol（``--symbols`` 或 ``data/instruments/*.json`` 里 ``asset_class=US_STOCK`` 的 symbol）；
- 写紧凑 JSON（``{"date", "symbols"}``，键排序）到 ``--out``，stdout 打一行摘要（含 sha256）；
- 找不到任何可用日 / 参数错 → 退出码 2。

为什么在 Actions 里跑：本机被 Cloudflare / 重定向环挡（卡 8-14 调研）；GitHub runner 可达。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.finra import (
    FinraShortVolumeClient,
    ShortVolumeRow,
)
from structure_sentinel.services.sources.http import HttpxTransport

EXIT_OK = 0
EXIT_INPUT_ERROR = 2
DEFAULT_OUT = "finra/short_volume/latest.json"
DEFAULT_INSTRUMENTS_DIR = "data/instruments"
DEFAULT_DAYS_BACK = 5
WEEKEND_START = 5
US_STOCK_ASSET_CLASS = "US_STOCK"
TIMEOUT_S = 60.0


def _text_transport() -> HttpxTransport:
    """默认传输（测试在此打桩，避免真网络）。"""
    return HttpxTransport(timeout_s=TIMEOUT_S)


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="FINRA 每日卖空量镜像（裁成小 JSON）")
    parser.add_argument(
        "--out", type=Path, default=Path(DEFAULT_OUT), help="输出 JSON 路径"
    )
    parser.add_argument(
        "--symbols", help="逗号分隔的 symbol 列表（缺省读 instruments 目录）"
    )
    parser.add_argument(
        "--instruments-dir", type=Path, default=Path(DEFAULT_INSTRUMENTS_DIR)
    )
    parser.add_argument("--days-back", type=int, default=DEFAULT_DAYS_BACK)
    parser.add_argument("--today", help="窗口起点 YYYY-MM-DD（默认今天 UTC）")
    parser.add_argument("--base-url", help="覆盖 FINRA 日文件 URL 模板（测试用）")
    return parser.parse_args(argv)


def _instruments_symbols(directory: Path) -> tuple[str, ...]:
    """读 ``data/instruments/*.json`` 的 US_STOCK symbol（排序去重）。"""
    symbols: set[str] = set()
    for path in sorted(directory.glob("*.json")):
        payload: Any = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, Mapping):
            raise ValueError(f"{path.name} 必须是 JSON 对象")
        if payload.get("asset_class") != US_STOCK_ASSET_CLASS:
            continue
        symbol = payload.get("symbol")
        if isinstance(symbol, str) and symbol.strip():
            symbols.add(symbol.strip().upper())
    return tuple(sorted(symbols))


def _resolve_symbols(args: argparse.Namespace) -> tuple[str, ...]:
    if args.symbols:
        return tuple(
            part.strip().upper() for part in args.symbols.split(",") if part.strip()
        )
    return _instruments_symbols(args.instruments_dir)


def _resolve_today(args: argparse.Namespace) -> date:
    if args.today:
        return date.fromisoformat(args.today)
    return datetime.now(timezone.utc).date()


def _candidate_days(today: date, days_back: int) -> tuple[date, ...]:
    """回看窗口内的工作日（周末没有日文件，不发请求）。"""
    return tuple(
        day
        for offset in range(days_back)
        if (day := today - timedelta(days=offset)).weekday() < WEEKEND_START
    )


def _rows_or_none(
    client: FinraShortVolumeClient, day: date
) -> tuple[ShortVolumeRow, ...] | None:
    try:
        return client.fetch_daily(day)
    except DataSourceError:
        return None


def _payload_for(
    rows: tuple[ShortVolumeRow, ...], symbols: Sequence[str]
) -> dict[str, Any]:
    """把当日行裁成镜像 payload（只留入选 symbol，键排序）。"""
    wanted = {row.symbol: row for row in rows if row.symbol in set(symbols)}
    return {
        "date": rows[0].day,
        "symbols": {
            symbol: {
                "short_volume": wanted[symbol].short_volume,
                "short_exempt_volume": wanted[symbol].short_exempt_volume,
                "total_volume": wanted[symbol].total_volume,
                "short_ratio": wanted[symbol].short_ratio,
            }
            for symbol in sorted(wanted)
        },
    }


def _first_payload(
    client: FinraShortVolumeClient, days: Sequence[date], symbols: Sequence[str]
) -> dict[str, Any] | None:
    """从今天往前找第一个可用日；都没有 → None。"""
    for day in days:
        rows = _rows_or_none(client, day)
        if rows:
            return _payload_for(rows, symbols)
    return None


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    try:
        symbols = _resolve_symbols(args)
        today = _resolve_today(args)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    if not symbols:
        sys.stderr.write(
            "没有可镜像的 symbol（--symbols 为空且 instruments 目录无 US_STOCK）\n"
        )
        return EXIT_INPUT_ERROR
    client = FinraShortVolumeClient(
        _text_transport(),
        **({"url_template": args.base_url} if args.base_url else {}),
    )
    payload = _first_payload(client, _candidate_days(today, args.days_back), symbols)
    if payload is None:
        sys.stderr.write(f"窗口内没有可用 FINRA 日文件（days_back={args.days_back}）\n")
        return EXIT_INPUT_ERROR
    body = json.dumps(payload, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(body, encoding="utf-8")
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    sys.stdout.write(
        f"date={payload['date']} symbols={len(payload['symbols'])} sha256={digest}\n"
    )
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
