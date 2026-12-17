"""回测入口：历史 CSV → 逐 bar 回放（复用现有引擎）→ 文本/JSON 报表。

用法：
    uv run python scripts/run_backtest.py --data tests/fixtures/history/btc_bars_sample.csv
    uv run python scripts/run_backtest.py --data ... --zones tests/fixtures/history/btc_zones_sample.json --json
    uv run python scripts/run_backtest.py --data data/history/btc_1h.csv --zones-from-bars

说明：不给 ``--zones`` / ``--zones-from-bars`` 时清算区为空，引擎会在 L3 判定"无方向偏好"，
报表如实输出 ``trades=0`` 与 ``null`` 指标——这是正确行为，不是 bug。

卡 7-5 起：逐 bar 输入改由 ``services.backtest_inputs`` 装配（定长尾随窗口，O(n·w)），
``--zones-from-bars`` 再用同一窗口现算清算区——**禁止前视**；``--zones`` 的静态区只留给
小样本对照，两者互斥。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from structure_sentinel.backtest.audit import AuditInput, audit
from structure_sentinel.backtest.audit.report import render_text as render_audit_text
from structure_sentinel.backtest.loader import load_bars
from structure_sentinel.backtest.report import render_json, render_text
from structure_sentinel.backtest.runner import run_backtest
from structure_sentinel.models.contracts import (
    BacktestResult,
    Bar,
    CostModel,
    EngineInput,
)
from structure_sentinel.models.market import LiquidationZone
from structure_sentinel.services.adapters import get_params
from structure_sentinel.services.backtest_inputs import build_engine_inputs

EXIT_OK = 0
EXIT_INPUT_ERROR = 2


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="回测：复用引擎回放历史 K 线")
    parser.add_argument("--data", required=True, type=Path, help="历史 CSV 路径")
    parser.add_argument(
        "--instrument", default="btc", help="品种（决定参数，默认 btc）"
    )
    parser.add_argument("--zones", type=Path, help="静态清算区 JSON（可选）")
    parser.add_argument(
        "--zones-from-bars",
        action="store_true",
        help="清算区由每根 bar 的尾随窗口现算（禁止前视；与 --zones 互斥）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 报表")
    parser.add_argument(
        "--spread-bps", type=float, default=0.0, help="价差（bps）；显式声明成本"
    )
    parser.add_argument(
        "--commission-bps", type=float, default=0.0, help="手续费（bps，开平各一次）"
    )
    parser.add_argument("--adverse-fill", action="store_true", help="按最坏价成交")
    parser.add_argument("--audit", action="store_true", help="额外产出诚实性审计结论")
    return parser.parse_args(argv)


def _zones(path: Path | None) -> tuple[LiquidationZone, ...]:
    if path is None:
        return ()
    payload = json.loads(path.read_text(encoding="utf-8"))
    return tuple(
        LiquidationZone(
            price=float(item["price"]),
            notional_usd=float(item["notional_usd"]),
            side=item["side"],
        )
        for item in payload["zones"]
    )


def _inputs(
    bars: Sequence[Bar],
    *,
    zones_from_bars: bool,
    zones: tuple[LiquidationZone, ...],
) -> tuple[EngineInput, ...]:
    """逐 bar 输入：定长尾随窗口（卡 7-5）；静态 ``zones`` 只替换清算区，不改变窗口。"""
    if zones_from_bars:
        return build_engine_inputs(bars, zones_from_bars=True)
    return tuple(
        replace(item, market=replace(item.market, zones=zones))
        for item in build_engine_inputs(bars)
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    try:
        if args.zones is not None and args.zones_from_bars:
            raise ValueError(
                "--zones 与 --zones-from-bars 互斥：静态清算区与逐 bar 现算只能选一个"
            )
        bars = load_bars(args.data)
        params = get_params(args.instrument)
        model = CostModel(
            spread_bps=args.spread_bps,
            commission_bps=args.commission_bps,
            adverse_fill=args.adverse_fill,
            declared=True,
        )
        inputs = _inputs(
            bars,
            zones_from_bars=args.zones_from_bars,
            zones=_zones(args.zones),
        )
        result = run_backtest(bars, inputs, params, model=model)
        audit_text = _audit_text(result, model) if args.audit else None
    except (OSError, ValueError, KeyError) as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    body = render_json(result) if args.json else render_text(result)
    sys.stdout.write(body + "\n")
    if audit_text is not None:
        sys.stdout.write(audit_text + "\n")
    return EXIT_OK


def _audit_text(result: BacktestResult, model: CostModel) -> str:
    """只做能做的检验：没有对照回测就如实标 NOT VERIFIED。"""
    report = audit(AuditInput(result=result, cost_model=model))
    return render_audit_text(report)


if __name__ == "__main__":
    raise SystemExit(main())
