"""接口层：命令行入口，把快照或实时行情渲染成五步面板。

只依赖 ``structure_sentinel.services``，不直接触碰 ``structure_sentinel.models``（由 import-linter 契约强制）。

用法举例::

    uv run python -m structure_sentinel.api --snapshot data/sample_snapshot.json
    uv run python -m structure_sentinel.api --source live --out data/snapshot-1210.json
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from structure_sentinel.services import DataSourceError, SnapshotValidationError
from structure_sentinel.services.adapters import available_instruments
from structure_sentinel.services.panel import build_panel, render_json, render_text
from structure_sentinel.services.pipeline import collect_snapshot
from structure_sentinel.services.snapshot_io import (
    apply_threshold_overrides,
    dump_snapshot,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_SNAPSHOT = Path("data") / "sample_snapshot.json"
API_KEY_ENV = "COINGLASS_API_KEY"
EXIT_OK = 0
EXIT_INPUT_ERROR = 2
EXIT_DATA_SOURCE_ERROR = 3


def main(argv: Sequence[str] | None = None) -> int:
    """解析参数、采集快照、渲染面板；输入错误返回 2、数据源故障返回 3。"""
    args = _build_parser().parse_args(argv)
    api_key = os.environ.get(API_KEY_ENV)
    if args.source == "live" and not api_key:
        _write_error(f"缺少环境变量 {API_KEY_ENV}，无法使用 --source live")
        return EXIT_INPUT_ERROR

    try:
        snapshot = apply_threshold_overrides(
            collect_snapshot(
                snapshot_path=Path(args.snapshot),
                source=args.source,
                api_key=api_key,
                instrument=args.instrument,
            ),
            _parse_threshold_pairs(args.threshold),
        )
        if args.out:
            dump_snapshot(snapshot, Path(args.out))
    except SnapshotValidationError as exc:
        _write_error(f"快照校验失败：{exc}")
        return EXIT_INPUT_ERROR
    except DataSourceError as exc:
        _write_error(f"数据源不可用：{exc}")
        return EXIT_DATA_SOURCE_ERROR

    panel = build_panel(snapshot)
    renderer = render_json if args.format == "json" else render_text
    _LOGGER.debug("渲染面板：as_of=%s price=%s", panel.as_of, panel.price)
    sys.stdout.write(renderer(panel) + "\n")
    return EXIT_OK


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ss-panel",
        description="Structure_Sentinel：事件窗口五步结构化面板",
    )
    parser.add_argument(
        "--snapshot",
        default=str(DEFAULT_SNAPSHOT),
        help=f"快照 JSON 路径（默认 {DEFAULT_SNAPSHOT}）",
    )
    parser.add_argument(
        "--source",
        choices=("file", "live"),
        default="file",
        help="数据来源：file 回放快照文件；live 用 CoinGlass 实时行情覆盖结构数据",
    )
    parser.add_argument(
        "--out",
        default=None,
        metavar="PATH",
        help="把本次使用的快照落盘，便于事后回放与复盘",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="输出格式，默认 text",
    )
    parser.add_argument(
        "--instrument",
        choices=available_instruments(),
        default="btc",
        help="品种标识（当前支持 btc），对应 data/instruments/<instrument>.json",
    )
    parser.add_argument(
        "--threshold",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="覆盖判定阈值，可重复，例如 --threshold zone_window_pct=0.5",
    )
    return parser


def _parse_threshold_pairs(items: Sequence[str]) -> dict[str, float]:
    pairs: dict[str, float] = {}
    for item in items:
        key, separator, raw_value = item.partition("=")
        if not separator or not key or not raw_value:
            raise SnapshotValidationError(
                "--threshold", f"格式必须是 KEY=VALUE，收到：{item}"
            )
        pairs[key] = _to_float(raw_value, key)
    return pairs


def _to_float(raw_value: str, key: str) -> float:
    try:
        return float(raw_value)
    except ValueError as exc:
        raise SnapshotValidationError(
            f"--threshold.{key}", f"值必须是数字，收到：{raw_value}"
        ) from exc


def _write_error(message: str) -> None:
    _LOGGER.error(message)
    sys.stderr.write(message + "\n")
