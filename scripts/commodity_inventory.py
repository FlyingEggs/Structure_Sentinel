"""商品库存（仓单）读数（卡 9-25）：东财库存报表 → 近 N 日「仓单量 / 增减」表。

用法::

    uv run python scripts/commodity_inventory.py
    uv run python scripts/commodity_inventory.py --products RB,M --days 20
    uv run python scripts/commodity_inventory.py --json
    uv run python scripts/commodity_inventory.py --out data/inventory/latest.json

口径见 `services/sources/eastmoney_inventory.py`。
单品种失败不阻断（error 行）；退出码 ``0`` 产出 / ``1`` 全部品种失败 / ``2`` 参数非法。
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services.sources.eastmoney_inventory import (
    EastmoneyInventoryClient,
    InventoryPoint,
    resolve_product,
)
from structure_sentinel.services.sources.http import HttpxTransport

LOGGER = logging.getLogger(__name__)
EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
DAY_LENGTH = 10
DEFAULT_PRODUCTS = "RB,M"
DEFAULT_DAYS = 20
TIMEOUT_S = 30.0
DASH = "-"
EMPTY = "（无）"

INVENTORY_NOTES: tuple[str, ...] = (
    "库存 / 仓单来自东财数据中心（RPT_FUTU_STOCKDATA）；单位按上游原样（仓单量、增减）。",
    "只读快照；不构成任何买卖建议，不接引擎阈值。",
)

HEADER = "| 日期 | 仓单量（手） | 增减 |"
RULE = "|---|---|---|"

Fetcher = Callable[[str, str], tuple[InventoryPoint, ...]]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _fetch(product: str, since: str) -> tuple[InventoryPoint, ...]:
    """默认取数：东财库存（先拉码表把中文名 / 大小写归一，再取库存历史）。"""
    client = EastmoneyInventoryClient(HttpxTransport(timeout_s=TIMEOUT_S))
    codes = client.fetch_product_codes()
    return client.fetch_inventory(resolve_product(codes, product), since=since)


@dataclass(frozen=True, slots=True)
class ProductInventory:
    """一个品种的结果（取数失败时只有 ``error``）。"""

    product: str
    rows: tuple[InventoryPoint, ...] = ()
    error: str | None = None


@dataclass(frozen=True, slots=True)
class InventoryReport:
    """一份库存报表：生成时间 + 窗口起点 + 逐品种结果 + 口径。"""

    generated_at: str
    since: str
    products: tuple[ProductInventory, ...]
    notes: tuple[str, ...] = INVENTORY_NOTES


def render_markdown(report: InventoryReport) -> str:
    """渲染 Markdown：逐品种表（日期 / 仓单量 / 增减）+ 口径与免责。"""
    lines = [
        f"# 商品库存（仓单） · {report.generated_at[:DAY_LENGTH]}",
        "",
        f"- 生成时间（UTC）：{report.generated_at}",
        f"- 窗口起点：{report.since}",
        "",
    ]
    for item in report.products:
        lines.extend(_block(item))
    lines.extend(["## 口径与免责", ""])
    lines.extend(f"- {note}" for note in report.notes)
    return "\n".join(lines)


def render_json(report: InventoryReport) -> str:
    """机读 JSON（键稳定、``sort_keys=True``、``ensure_ascii=False``）。"""
    payload = {
        "generated_at": report.generated_at,
        "since": report.since,
        "products": [
            {
                "product": item.product,
                "error": item.error,
                "rows": [
                    {"date": row.date, "warrant": row.warrant, "change": row.change}
                    for row in item.rows
                ],
            }
            for item in report.products
        ],
        "notes": list(report.notes),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)


def _block(item: ProductInventory) -> list[str]:
    if item.error is not None:
        return [f"## {item.product}（取数失败）", "", f"- 错误：{item.error}", ""]
    lines = [f"## {item.product}（{len(item.rows)} 条）", ""]
    if not item.rows:
        return [*lines, EMPTY, ""]
    lines.extend([HEADER, RULE])
    lines.extend(
        f"| {row.date} | {_num(row.warrant)} | {_num(row.change)} |"
        for row in item.rows
    )
    lines.append("")
    return lines


def _num(value: float | None) -> str:
    return DASH if value is None else f"{value:.0f}"


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="商品库存（仓单）读数：东财库存报表 → 近 N 日仓单量 / 增减"
    )
    parser.add_argument(
        "--products", default=DEFAULT_PRODUCTS, help="逗号分隔品种（RB,M）"
    )
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    parser.add_argument("--out", type=Path, help="JSON 落盘路径")
    parser.add_argument("--json", action="store_true", help="stdout 输出 JSON")
    return parser.parse_args(argv)


def _products(raw: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def _one(product: str, *, since: str, fetch: Fetcher) -> ProductInventory:
    try:
        rows = fetch(product, since)
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        LOGGER.warning("库存取数失败（%s）：%s", product, exc)
        return ProductInventory(product=product, error=f"{type(exc).__name__}: {exc}")
    return ProductInventory(product=product, rows=tuple(rows))


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def main(
    argv: Sequence[str] | None = None,
    *,
    fetch: Fetcher = _fetch,
    clock: Callable[[], datetime] = _utc_now,
) -> int:
    """跑一遍库存读数并输出；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    if args.days < 1:
        sys.stderr.write("--days 必须 ≥ 1\n")
        return EXIT_INPUT_ERROR
    products = _products(args.products)
    if not products:
        sys.stderr.write("--products 不能为空\n")
        return EXIT_INPUT_ERROR
    now = clock()
    since = (now - timedelta(days=args.days)).strftime("%Y-%m-%d")
    results = tuple(_one(product, since=since, fetch=fetch) for product in products)
    report = InventoryReport(
        generated_at=now.strftime(STAMP_FORMAT), since=since, products=results
    )
    if args.json:
        sys.stdout.write(render_json(report) + "\n")
    elif args.out is None:
        sys.stdout.write(render_markdown(report) + "\n")
    if args.out is not None:
        _write(args.out, render_json(report))
    ok = any(item.error is None for item in results)
    return EXIT_OK if ok else EXIT_ALL_FAILED


if __name__ == "__main__":
    raise SystemExit(main())
