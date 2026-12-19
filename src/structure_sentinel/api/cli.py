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

from structure_sentinel.app import (
    DecisionRequest,
    run_decision,
)
from structure_sentinel.app import (
    render_json as render_decision_json,
)
from structure_sentinel.app import (
    render_text as render_decision_text,
)
from structure_sentinel.services import DataSourceError, SnapshotValidationError
from structure_sentinel.services.adapters import available_instruments, get_params
from structure_sentinel.services.decision import CRYPTO_ASSET_CLASS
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
EXIT_REJECTED = 5
LIVE_REFUSED = "实盘需卡 4-10 二次批准；请去掉 --live-trading，用纸交易"


def main(argv: Sequence[str] | None = None) -> int:
    """解析参数，按模式渲染面板或决策；返回约定退出码。"""
    args = _build_parser().parse_args(argv)
    api_key = os.environ.get(API_KEY_ENV)
    if (
        args.source == "live"
        and not api_key
        and get_params(args.instrument).asset_class == CRYPTO_ASSET_CLASS
    ):
        _write_error(f"缺少环境变量 {API_KEY_ENV}，无法使用 --source live")
        return EXIT_INPUT_ERROR
    refusal = _preflight(args)
    if refusal is not None:
        _write_error(refusal)
        return EXIT_INPUT_ERROR
    if args.plan:
        return _run_plan(args, api_key)
    return _run_panel(args, api_key)


def _preflight(args: argparse.Namespace) -> str | None:
    """不触网的参数校验：把错误挡在任何 I/O 之前。"""
    if args.live_trading:
        return LIVE_REFUSED
    if args.record and not args.plan:
        return "--record 只能与 --plan 一起使用"
    if args.record and not args.data_dir:
        return "--record 需要 --data-dir（状态与交易日志的落地目录）"
    if args.plan and args.out:
        # 卡 6d：计划模式不写快照，静默忽略会让后续回放找不到文件
        return "--out 仅面板模式支持；计划模式不落盘快照，请去掉 --out"
    return None


def _run_panel(args: argparse.Namespace, api_key: str | None) -> int:
    """既有面板路径：五步结构展示。"""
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


def _run_plan(args: argparse.Namespace, api_key: str | None) -> int:
    """卡 6c：一条命令打通 引擎 → 闸门 →（可选）记账。"""
    request = DecisionRequest(
        snapshot_path=Path(args.snapshot),
        source=args.source,
        instrument=args.instrument,
        api_key=api_key,
        state_dir=Path(args.data_dir) if args.data_dir else None,
        record=args.record,
    )
    try:
        view = run_decision(request)
    except SnapshotValidationError as exc:
        _write_error(f"输入校验失败：{exc}")
        return EXIT_INPUT_ERROR
    except DataSourceError as exc:
        _write_error(f"数据源不可用：{exc}")
        return EXIT_DATA_SOURCE_ERROR

    renderer = render_decision_json if args.format == "json" else render_decision_text
    sys.stdout.write(renderer(view) + "\n")
    if args.fail_on_reject and view.gate_status != "APPROVE":
        _write_error(f"闸门未放行（{view.gate_status}）：{view.gate_reason}")
        return EXIT_REJECTED
    return EXIT_OK


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ss-panel",
        description="Structure_Sentinel：事件窗口五步结构化面板",
    )
    parser.add_argument(
        "--snapshot",
        default=str(DEFAULT_SNAPSHOT),
        help=f"快照 JSON 路径（默认 {DEFAULT_SNAPSHOT}）；file 回放与加密 live 使用",
    )
    parser.add_argument(
        "--source",
        choices=("file", "live"),
        default="file",
        help=(
            "数据来源：file 回放快照文件；live 用适配器实时数据"
            "（加密需 COINGLASS key，非加密不混基准快照）"
        ),
    )
    parser.add_argument(
        "--out",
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
        help="品种标识（对应 data/instruments/<instrument>.json）；当前已注册 18 个",
    )
    parser.add_argument(
        "--threshold",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="覆盖判定阈值，可重复，例如 --threshold zone_window_pct=0.5",
    )
    parser.add_argument(
        "--plan",
        action="store_true",
        help="决策模式：跑十层引擎 + 风控闸门，输出结论（默认只输出，不落盘）",
    )
    parser.add_argument(
        "--record",
        action="store_true",
        help="与 --plan 同用：把成交写入交易日志并更新当日状态（需 --data-dir）",
    )
    parser.add_argument(
        "--data-dir",
        metavar="PATH",
        help="状态与交易日志目录（如 data/state）；给出时启用 L9 纪律层",
    )
    parser.add_argument(
        "--live-trading",
        action="store_true",
        help="显式请求实盘（本仓库未实现，传了直接退出码 2）",
    )
    parser.add_argument(
        "--fail-on-reject",
        action="store_true",
        help="闸门非 APPROVE 时返回退出码 5（便于脚本/告警）",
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
