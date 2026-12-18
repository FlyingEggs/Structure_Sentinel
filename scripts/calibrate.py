"""首轮阈值校准：历史 CSV → 网格选优 → 样本外判定 → 报表（卡 7-5）。

用法：
    uv run python scripts/calibrate.py --data data/history/btc_1h.csv \\
        --instrument btc --spread-bps 2 --commission-bps 4 \\
        --report docs/reports/card-7-5-btc-1h-calibration

口径（卡 7-5 的裁决）：
- 清算区**永远**由 ``services.backtest_inputs`` 逐 bar 尾随窗口现算（D2：禁止前视）；
- 成本必须显式声明（D7），否则拒绝跑；
- 选中的阈值只进报表，**不会**回写 ``Thresholds`` 默认值（D5）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from structure_sentinel.backtest.calibration import (
    CalibrationConfig,
    calibrate,
    render_json,
    render_text,
)
from structure_sentinel.backtest.loader import load_bars
from structure_sentinel.models.contracts import Bar, CostModel, InstrumentParams
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.adapters import get_params
from structure_sentinel.services.backtest_inputs import build_engine_inputs

EXIT_OK = 0
EXIT_INPUT_ERROR = 2
SECONDS_PER_DAY = 86_400.0
ENCODING = "utf-8"


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="阈值网格校准（§10.3 判定）")
    parser.add_argument("--data", required=True, type=Path, help="历史 CSV")
    parser.add_argument(
        "--instrument", default="btc", help="品种（决定参数，默认 btc）"
    )
    parser.add_argument("--grid-file", type=Path, help="网格 JSON（缺省用内置小网格）")
    parser.add_argument("--spread-bps", type=float, help="价差（bps，必须显式声明）")
    parser.add_argument(
        "--commission-bps", type=float, help="手续费（bps，必须显式声明）"
    )
    parser.add_argument("--report", type=Path, help="报表路径前缀（写 .md 与 .json）")
    parser.add_argument(
        "--stop-method",
        choices=("TECHNICAL", "FIXED", "ATR"),
        help="覆盖品种 stop_method（只在本次复测生效，不写回 JSON）",
    )
    parser.add_argument(
        "--atr-multiplier",
        type=float,
        help="覆盖 atr_multiplier（仅 ATR 档生效；同样不写回 JSON）",
    )
    parser.add_argument("--json", action="store_true", help="stdout 输出 JSON 报表")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    try:
        model = _cost_model(args.spread_bps, args.commission_bps)
        bars = load_bars(args.data)
        grid = _grid(args.grid_file)
        params = _params(args)
        report = calibrate(
            bars,
            params,
            build_inputs=lambda items: build_engine_inputs(items, zones_from_bars=True),
            config=CalibrationConfig(grid=grid, cost_model=model),
        )
        meta = _meta(
            args.data, bars, instrument=args.instrument, params=params, cost=model
        )
        text = render_text(report, meta=meta)
        payload = render_json(report, meta=meta)
        if args.report is not None:
            _write_report(args.report, text, payload)
    except (OSError, ValueError, SnapshotValidationError) as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    sys.stdout.write((payload if args.json else text) + "\n")
    return EXIT_OK


def _cost_model(spread_bps: float | None, commission_bps: float | None) -> CostModel:
    """成本必须显式声明（D7）：一个都没给就拒绝跑，避免「零成本当成已核验」。"""
    if spread_bps is None and commission_bps is None:
        raise SnapshotValidationError(
            "calibration.cost",
            "必须显式声明成本：--spread-bps 与 --commission-bps（可以为 0）",
        )
    return CostModel(
        spread_bps=spread_bps or 0.0,
        commission_bps=commission_bps or 0.0,
        declared=True,
    )


def _grid(path: Path | None) -> dict[str, tuple[float, ...]] | None:
    if path is None:
        return None
    payload = json.loads(path.read_text(encoding=ENCODING))
    if not isinstance(payload, dict):
        raise SnapshotValidationError("calibration.grid", "网格 JSON 必须是对象")
    return {
        str(key): tuple(float(value) for value in values)
        for key, values in payload.items()
    }


def _params(args: argparse.Namespace) -> InstrumentParams:
    """品种参数 + 本次复测的口径覆盖（**不写回** ``data/instruments/*.json``，D4）。"""
    base = get_params(args.instrument)
    changes: dict[str, Any] = {}
    if args.stop_method is not None:
        changes["stop_method"] = args.stop_method
    if args.atr_multiplier is not None:
        changes["atr_multiplier"] = args.atr_multiplier
    return replace(base, **changes) if changes else base


def _meta(
    path: Path,
    bars: Sequence[Bar],
    *,
    instrument: str,
    params: InstrumentParams,
    cost: CostModel,
) -> dict[str, str]:
    text = path.read_text(encoding=ENCODING)
    first = datetime.fromisoformat(bars[0].timestamp)
    last = datetime.fromisoformat(bars[-1].timestamp)
    return {
        "instrument": instrument,
        "data": path.as_posix(),
        "data_sha256": hashlib.sha256(text.encode(ENCODING)).hexdigest(),
        "rows": str(len(bars)),
        "first": bars[0].timestamp,
        "last": bars[-1].timestamp,
        "span_days": f"{(last - first).total_seconds() / SECONDS_PER_DAY:.2f}",
        # 卡 7-7：报表自证口径（止损方法 / 倍数 / 固定距离），不用去读命令行
        "stop_method": params.stop_method,
        "atr_multiplier": f"{params.atr_multiplier:g}",
        "stop_distance_pct": f"{params.stop_distance_pct:g}",
        # 卡 7-8：成本也必须进报表（成本敏感性 4 组靠它自证），不用去翻命令行
        "spread_bps": f"{cost.spread_bps:g}",
        "commission_bps": f"{cost.commission_bps:g}",
    }


def _write_report(prefix: Path, text: str, payload: str) -> None:
    prefix.parent.mkdir(parents=True, exist_ok=True)
    prefix.with_suffix(".md").write_text(text + "\n", encoding=ENCODING, newline="\n")
    prefix.with_suffix(".json").write_text(
        payload + "\n", encoding=ENCODING, newline="\n"
    )


if __name__ == "__main__":
    raise SystemExit(main())
