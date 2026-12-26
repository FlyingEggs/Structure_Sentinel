"""标准化输入包构建器（卡 9-30）：池 + 日线缓存（+ 可选十层日报 JSON）→ 每品种一份 ``packet.json``。

用法::

    uv run python scripts/build_packets.py
    uv run python scripts/build_packets.py --watchlist-json data/packets/watchlist.json
    uv run python scripts/build_packets.py --asset us --symbols NVDA --dry-run --json

口径（卡 9-30 D1..D8，详见 docs/task-cards/card-9-30-market-packet.md）：

- **只读本地产物**（9-29 池 / 9-28 日线缓存 / 可选 9-17 十层日报 JSON），**绝不联网**；
- 逐品种写 ``<out-dir>/<asset>/<SYMBOL>.json``（原子写）+ ``<out-dir>/manifest.json``；
- 没缓存 → ``bars = {"status": "MISSING"}``；没十层行 → ``ten_layer = "MISSING"``；**缺缓存不算失败**；
- 退出码：写出 ≥1 份 → ``0``；0 份 → ``1``；参数 / 池 / 显式 ``--watchlist-json`` 读不了 → ``2``。
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.bars_pool import (
    ASSETS,
    CachedBars,
    PoolEntry,
    cache_relpath,
    parse_bars,
    parse_pool,
)
from structure_sentinel.services.market_packet import (
    DEFAULT_TAIL_BARS,
    TABLE_HEADER,
    ManifestRow,
    build_manifest,
    build_packet,
    manifest_row,
    packet_bars,
    packet_ten_layer,
)

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POOL = ROOT / "data" / "pools" / "watchlist.json"
DEFAULT_BARS_DIR = ROOT / "data" / "bars"
DEFAULT_OUT_DIR = ROOT / "data" / "packets"
DEFAULT_MANIFEST_NAME = "manifest.json"
EXIT_OK = 0
EXIT_EMPTY = 1
EXIT_INPUT_ERROR = 2
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
TMP_SUFFIX = ".tmp"


@dataclass(frozen=True, slots=True)
class Context:
    """一轮出包的不可变配置（传给逐品种处理）。"""

    bars_dir: Path
    out_dir: Path
    index: Mapping[str, Mapping[str, object]]
    as_of: str
    stamp: str
    tail: int
    dry_run: bool


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _write_atomic(path: Path, text: str) -> None:
    """原子写：先写 ``<name>.tmp`` 再 ``replace``（同 9-28/9-29 的写法）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + TMP_SUFFIX)
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def _dumps(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _relpath(entry: PoolEntry) -> str:
    """manifest 里的包路径（posix 风格：``<asset>/<SYMBOL>.json``）。"""
    return cache_relpath(entry).as_posix()


def _read_cache(path: Path, entry: PoolEntry) -> CachedBars | None:
    """读 9-28 日线缓存：文件不存在 / 坏缓存 → ``None``（= MISSING，不崩不猜）。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        return parse_bars(text, asset=entry.asset, symbol=entry.symbol)
    except SnapshotValidationError as exc:
        LOGGER.warning("缓存不可用（%s）：%s", path, exc)
        return None


def _watchlist_index(payload: object) -> dict[str, Mapping[str, object]]:
    """9-17 日报 JSON → ``symbol(大写) → 行``（重复 symbol 保留第一条）。"""
    if not isinstance(payload, Mapping):
        raise SnapshotValidationError(
            "build_packets.watchlist", "十层日报 JSON 必须是对象"
        )
    rows = payload.get("instruments")
    if not isinstance(rows, list):
        raise SnapshotValidationError(
            "build_packets.watchlist.instruments", "instruments 必须是数组"
        )
    index: dict[str, Mapping[str, object]] = {}
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        symbol = str(row.get("symbol", "")).strip().upper()
        if symbol and symbol not in index:
            index[symbol] = row
    return index


def _load_watchlist(path: Path | None) -> dict[str, Mapping[str, object]]:
    """可选十层日报 JSON：没给 → 空索引（ten_layer 全 MISSING）；显式给了读不了 → 报错。"""
    if path is None:
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SnapshotValidationError(
            "build_packets.watchlist", f"读不了 {path}：{type(exc).__name__}"
        ) from None
    return _watchlist_index(payload)


def _entries(args: argparse.Namespace) -> tuple[PoolEntry, ...]:
    """品种池（9-29）→ 过滤后的条目；文件不存在 / 坏池 / 过滤后为空 → 报错。"""
    pool = args.pool if args.pool is not None else DEFAULT_POOL
    if not pool.is_file():
        raise SnapshotValidationError("build_packets.pool", f"品种池文件不存在：{pool}")
    entries = parse_pool(json.loads(pool.read_text(encoding="utf-8")))
    if args.asset is not None:
        entries = tuple(entry for entry in entries if entry.asset == args.asset)
    if args.symbols is not None:
        wanted = {part.strip().upper() for part in args.symbols.split(",")}
        entries = tuple(entry for entry in entries if entry.symbol in wanted)
    if not entries:
        raise SnapshotValidationError("build_packets.pool", "筛选后没有品种")
    return entries


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="标准化输入包构建器（池 + 日线缓存 + 十层行 → packet.json；卡 9-30）"
    )
    parser.add_argument("--pool", type=Path, default=None, help="9-29 品种池 JSON")
    parser.add_argument(
        "--bars-dir", type=Path, default=DEFAULT_BARS_DIR, dest="bars_dir"
    )
    parser.add_argument(
        "--watchlist-json",
        type=Path,
        default=None,
        dest="watchlist_json",
        help="可选：9-17 watchlist_report --out-json 的产物",
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, dest="out_dir")
    parser.add_argument("--out", type=Path, default=None, help="manifest 落盘路径")
    parser.add_argument("--tail", type=int, default=DEFAULT_TAIL_BARS)
    parser.add_argument("--asset", choices=list(ASSETS), default=None)
    parser.add_argument("--symbols", default=None, help="逗号分隔（配合 --asset）")
    parser.add_argument(
        "--dry-run", action="store_true", dest="dry_run", help="不写盘，只打印表/JSON"
    )
    parser.add_argument("--json", action="store_true", help="stdout 输出 manifest JSON")
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    """按表检查参数，返回第一条不满足的约束文案（``None`` = 通过）。"""
    checks: tuple[tuple[bool, str], ...] = (
        (args.tail < 1, "--tail 必须 ≥ 1"),
        (
            args.symbols is not None and args.asset is None,
            "--symbols 需要同时给 --asset",
        ),
    )
    for failed, message in checks:
        if failed:
            return message
    return None


def _process_entry(entry: PoolEntry, ctx: Context) -> ManifestRow | None:
    """一个品种：读缓存 → 组包 →（非 dry-run）原子写 → manifest 行；写盘失败 → warning + None。"""
    cached = _read_cache(ctx.bars_dir / cache_relpath(entry), entry)
    packet = build_packet(
        entry=entry,
        bars=packet_bars(entry.asset, cached, as_of=ctx.as_of, tail=ctx.tail),
        ten_layer=packet_ten_layer(ctx.index.get(entry.symbol)),
        generated_at=ctx.stamp,
    )
    rel = _relpath(entry)
    if not ctx.dry_run:
        try:
            _write_atomic(ctx.out_dir / rel, _dumps(packet))
        except OSError as exc:
            LOGGER.warning("写包失败（%s）：%s", rel, exc)
            return None
    return manifest_row(packet, path=rel)


def _row_text(row: ManifestRow) -> str:
    gaps = ",".join(row.data_gaps) if row.data_gaps else "-"
    return " ".join(
        [
            row.asset,
            row.symbol,
            row.bars_status,
            str(row.bars_count),
            str(row.missing_count),
            str(row.stale_days),
            str(row.ten_layer).lower(),
            gaps,
        ]
    )


def _emit(
    args: argparse.Namespace,
    manifest: Mapping[str, object],
    rows: Sequence[ManifestRow],
) -> None:
    """manifest 落盘（非 dry-run）+ stdout（``--json`` → manifest；否则摘要表）。"""
    if not args.dry_run:
        out = args.out if args.out is not None else args.out_dir / DEFAULT_MANIFEST_NAME
        try:
            _write_atomic(out, _dumps(manifest))
        except OSError as exc:
            sys.stderr.write(f"manifest 写盘失败：{type(exc).__name__}\n")
    if args.json:
        sys.stdout.write(_dumps(manifest))
        return
    sys.stdout.write(TABLE_HEADER + "\n")
    for row in rows:
        sys.stdout.write(_row_text(row) + "\n")


def main(
    argv: Sequence[str] | None = None, *, clock: Callable[[], datetime] = _utc_now
) -> int:
    """跑一遍出包；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    try:
        entries = _entries(args)
        index = _load_watchlist(args.watchlist_json)
    except (SnapshotValidationError, OSError, ValueError) as exc:
        sys.stderr.write(f"{type(exc).__name__}: {exc}\n")
        return EXIT_INPUT_ERROR
    now = clock()
    ctx = Context(
        bars_dir=args.bars_dir,
        out_dir=args.out_dir,
        index=index,
        as_of=now.astimezone(timezone.utc).date().isoformat(),
        stamp=now.strftime(STAMP_FORMAT),
        tail=args.tail,
        dry_run=args.dry_run,
    )
    rows = [row for entry in entries if (row := _process_entry(entry, ctx)) is not None]
    manifest = build_manifest(
        rows, generated_at=ctx.stamp, as_of=ctx.as_of, pool_size=len(entries)
    )
    _emit(args, manifest, rows)
    return EXIT_OK if rows else EXIT_EMPTY


if __name__ == "__main__":
    raise SystemExit(main())
