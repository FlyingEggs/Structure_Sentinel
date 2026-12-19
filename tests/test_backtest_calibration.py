"""策略验收脚手架（卡 7-5）：网格确定性、样本内选优、样本外三态判定。"""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from scripts import calibrate as calibrate_cli
from structure_sentinel.backtest.audit import audit
from structure_sentinel.backtest.calibration import (
    DEFAULT_GRID,
    FAIL,
    INSUFFICIENT,
    MAX_DRAWDOWN_CEIL,
    MAX_GRID_POINTS,
    MIN_SPAN_DAYS,
    MIN_TRADES,
    OOS_DEGRADATION_FLOOR,
    OUT_FRACTION,
    PASS,
    PROFIT_FACTOR_FLOOR,
    WIN_RATE_FLOOR,
    CalibrationConfig,
    CalibrationReport,
    CalibrationRow,
    SplitResult,
    _audit,
    _audit_input,
    _failures,
    _rank_key,
    _run,
    _split,
    calibrate,
    grade,
    grid_points,
    render_json,
    render_text,
    select_best,
    thresholds_hash,
)
from structure_sentinel.backtest.loader import load_bars, split_by_time
from structure_sentinel.backtest.runner import run_backtest
from structure_sentinel.models.contracts import (
    BacktestResult,
    Bar,
    CostModel,
    EngineInput,
    Metrics,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import LiquidationZone
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.backtest_inputs import build_engine_inputs
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

LONG_DAYS = 1200
LONG_BASE = datetime(2021, 1, 1, tzinfo=timezone.utc)
SPREAD_BPS = 2.0
COMMISSION_BPS = 4.0
GRID_POINTS_OK = 24
GRID_POINTS_TOO_MANY = 25
SHA256_HEX_LEN = 64
# 平铺夹具：每根 K 线间隔 3 天，12 片 → 1224 天（> 1095 天门槛）
TILE_DAYS = 3
TILES = 12
# 夹具是 34 根小时线 → 首尾相差 33 小时
SPAN_OF_SAMPLE_FIXTURE = 33.0 / 24.0
# §10.3 的「样本外不显著劣于」近似系数与网格点上限（冻结快照，见 test_acceptance_thresholds_are_frozen）
EXPECTED_OOS_FLOOR = 0.5
EXPECTED_GRID_POINT_CAP = 24
# 刻意**不等于默认值**（默认 odds_threshold=1.5）：否则「网格值没被应用到阈值上」这类
# 变异体会被默认值掩盖（变异测试踩过：`replace(base, **changes)` 退化成 `replace(base)` 测不出来）
CALIBRATED_ODDS = 1.25
# 把成交量门槛抬到不可能达到 → 用来验证「阈值真的被传进回测了」
IMPOSSIBLE_VOLUME = 1e9

# 卡 7-5 D5 的守门快照：校准**只出证据**，不得顺手改任何阈值默认值
EXPECTED_THRESHOLD_DEFAULTS: dict[str, float] = {
    "adx_trend_threshold": 25.0,
    "anchor_conflict_odds_multiplier": 1.0,
    "anchor_conflict_position_multiplier": 1.0,
    "anchor_valuation_cheap_below": 20.0,
    "anchor_valuation_expensive_above": 80.0,
    "asymmetry_tolerance": 0.05,
    "atr_pct_max": 5.0,
    "atr_pct_min": 1.0,
    "bars_confirmation": 2,
    "base_rate_down": 0.45,
    "base_rate_range": 0.1,
    "base_rate_up": 0.45,
    "baseline_probability": 0.5,
    "blackout_position_multiplier": 0.5,
    "cvd_bearish_below": -100000000.0,
    "etf_flow_consecutive_days": 3,
    "fragility_compression_below": 15.0,
    "fragility_crowding_above": 90.0,
    "fragility_decay_multiplier": 1.0,
    "fragility_deviation_above": 95.0,
    "funding_neutral_band": 5e-05,
    "funding_rate_bearish_below": -0.01,
    "funding_rate_bullish_above": 0.01,
    "gamma_negative_wall_factor": 1.0,
    "gamma_positive_wall_factor": 1.0,
    "max_staleness_s": 60.0,
    "min_completeness": 0.8,
    "min_position_multiplier": 0.25,
    "min_reward_risk": 1.5,
    "min_sustainable_signals": 2,
    "odds_threshold": 1.5,
    "partial_fraction": 0.5,
    "partial_take_profit_r": 0.0,
    "partial_probability": 0.6,
    "priced_probability": 0.9,
    "probability_sum_tolerance": 0.02,
    "retest_tolerance_pct": 0.3,
    "spiral_position_multiplier": 1.0,
    "squeeze_short_liquidation_share": 0.6,
    "top_address_concentration": 0.5,
    "trail_distance_r": 1.0,
    "trail_trigger_r": 0.0,
    "us10y_above": 4.5,
    "volume_multiplier": 1.5,
    "zone_window_pct": 1.0,
}


def _result(**overrides: Any) -> SplitResult:
    base: dict[str, Any] = {
        "trades": MIN_TRADES,
        "win_rate": 0.6,
        "profit_factor": 2.0,
        "expectancy": 0.05,
        "max_drawdown": 0.10,
        "final_equity": 120.0,
    }
    base.update(overrides)
    return SplitResult(**base)


def _row(key: float, **overrides: Any) -> CalibrationRow:
    return CalibrationRow(
        overrides=(("odds_threshold", key),), in_sample=_result(**overrides)
    )


def _zones(payload: list[dict[str, Any]]) -> tuple[LiquidationZone, ...]:
    return tuple(
        LiquidationZone(
            price=float(item["price"]),
            notional_usd=float(item["notional_usd"]),
            side=item["side"],
        )
        for item in payload
    )


def _static_zones_inputs(
    bars: Any, zones: tuple[LiquidationZone, ...]
) -> tuple[EngineInput, ...]:
    return tuple(
        replace(item, market=replace(item.market, zones=zones))
        for item in build_engine_inputs(bars)
    )


def _long_bars(days: int = LONG_DAYS) -> tuple[Bar, ...]:
    """跨 ≥3 年的日线（无清算区 → 引擎不交易，只会得到 INSUFFICIENT）。"""
    return tuple(
        Bar(
            timestamp=(LONG_BASE + timedelta(days=index)).isoformat(),
            open=100.0,
            high=101.0,
            low=99.0,
            close=100.0,
            volume=10.0,
        )
        for index in range(days)
    )


def test_grid_points_are_cartesian_and_sorted() -> None:
    """笛卡尔积：键按字母序、值按给定顺序（确定性，便于复算）。"""
    points = grid_points({"b": (1.0, 2.0), "a": (0.0,)})

    assert points == (
        (("a", 0.0), ("b", 1.0)),
        (("a", 0.0), ("b", 2.0)),
    )


def test_empty_grid_means_baseline_only() -> None:
    """空网格 = 只跑基线（一个「无覆盖」点）。"""
    assert grid_points({}) == ((),)


def test_grid_with_empty_values_is_rejected() -> None:
    """给了键但没有取值 → 直接报错（不是静默跑空），并指明字段路径。"""
    with pytest.raises(SnapshotValidationError) as excinfo:
        grid_points({"odds_threshold": ()})

    assert str(excinfo.value) == "calibration.grid: 网格没有任何取值组合"


def test_grid_point_cap_is_enforced() -> None:
    """网格点数上限（D10）：24 点放行，25 点拒绝，报错要写清「多少 > 上限」。"""
    ok_grid = {"a": tuple(float(i) for i in range(6)), "b": (1.0, 2.0, 3.0, 4.0)}
    assert len(grid_points(ok_grid)) == GRID_POINTS_OK
    too_many = {
        "a": tuple(float(i) for i in range(5)),
        "b": tuple(float(i) for i in range(5)),
    }
    with pytest.raises(SnapshotValidationError) as excinfo:
        grid_points(too_many)

    assert str(excinfo.value) == (
        f"calibration.grid: 网格点过多（{GRID_POINTS_TOO_MANY} > "
        f"{MAX_GRID_POINTS}）：请缩小网格"
    )
    assert GRID_POINTS_TOO_MANY == MAX_GRID_POINTS + 1


def test_default_grid_stays_within_cap() -> None:
    """内置网格本身必须在上限之内。"""
    assert 0 < len(grid_points(DEFAULT_GRID)) <= MAX_GRID_POINTS


def test_thresholds_hash_changes_with_values() -> None:
    """阈值哈希：同值同哈希，改一个值就变（审计据此发现参数漂移）。"""
    stricter = replace(DEFAULT_THRESHOLDS, odds_threshold=2.5)

    assert thresholds_hash(DEFAULT_THRESHOLDS) == thresholds_hash(DEFAULT_THRESHOLDS)
    assert thresholds_hash(DEFAULT_THRESHOLDS) != thresholds_hash(stricter)


def test_select_best_prefers_expectancy_then_trades_then_key() -> None:
    """选优：期望降序 → 成交数降序 → 覆盖键升序。"""
    rows = [
        _row(1.0, expectancy=0.05, trades=30),
        _row(2.0, expectancy=0.05, trades=40),
        _row(3.0, expectancy=0.09, trades=MIN_TRADES),
        _row(4.0, expectancy=0.9, trades=MIN_TRADES - 1),  # 成交太少 → 出局
        _row(5.0, expectancy=None, trades=99),  # 无指标 → 出局
    ]

    chosen = select_best(rows)

    assert chosen is not None
    assert chosen.overrides == (("odds_threshold", 3.0),)
    assert select_best(rows[3:]) is None


def test_select_best_prefers_more_trades_at_equal_expectancy() -> None:
    """期望相同时选**成交更多**的点（样本更大的那个更可信）。"""
    rows = [
        _row(1.0, expectancy=0.05, trades=30),
        _row(2.0, expectancy=0.05, trades=40),
    ]

    chosen = select_best(rows)

    assert chosen is not None
    assert chosen.overrides == (("odds_threshold", 2.0),)


def test_select_best_breaks_ties_by_key() -> None:
    """期望与成交数都一样时，用覆盖键元组决胜（不留随机性）。"""
    rows = [
        _row(2.0, expectancy=0.05, trades=30),
        _row(1.0, expectancy=0.05, trades=30),
    ]

    chosen = select_best(rows)

    assert chosen is not None
    assert chosen.overrides == (("odds_threshold", 1.0),)


@pytest.mark.parametrize(
    ("span_days", "in_sample", "out_sample", "verdict", "reasons"),
    [
        (MIN_SPAN_DAYS, _result(), _result(), PASS, ()),
        (
            MIN_SPAN_DAYS - 1.0,
            _result(),
            _result(),
            INSUFFICIENT,
            ("DATA_SPAN_TOO_SHORT",),
        ),
        (MIN_SPAN_DAYS, None, _result(), INSUFFICIENT, ("NO_CANDIDATE",)),
        (MIN_SPAN_DAYS, _result(), None, INSUFFICIENT, ("NO_CANDIDATE",)),
        (
            MIN_SPAN_DAYS,
            _result(),
            _result(trades=MIN_TRADES - 1),
            INSUFFICIENT,
            ("TOO_FEW_OOS_TRADES",),
        ),
        (
            MIN_SPAN_DAYS,
            _result(),
            _result(profit_factor=None),
            INSUFFICIENT,
            ("MISSING_METRIC",),
        ),
        (
            MIN_SPAN_DAYS,
            _result(),
            _result(win_rate=0.45),
            FAIL,
            ("WIN_RATE_BELOW_45",),
        ),
        # 边界另一侧：恰好「好一点点」就必须放行（否则 `<=` 改成 `<` 也能通过）
        (MIN_SPAN_DAYS, _result(), _result(win_rate=0.4501), PASS, ()),
        (
            MIN_SPAN_DAYS,
            _result(),
            _result(profit_factor=1.5),
            FAIL,
            ("PROFIT_FACTOR_BELOW_1_5",),
        ),
        (MIN_SPAN_DAYS, _result(), _result(profit_factor=1.5001), PASS, ()),
        (
            MIN_SPAN_DAYS,
            _result(),
            _result(max_drawdown=0.20),
            FAIL,
            ("MAX_DRAWDOWN_ABOVE_20",),
        ),
        (MIN_SPAN_DAYS, _result(), _result(max_drawdown=0.1999), PASS, ()),
        # 样本外恰好等于 0.5×样本内：不算「显著劣于」
        (
            MIN_SPAN_DAYS,
            _result(expectancy=0.10),
            _result(expectancy=0.05),
            PASS,
            (),
        ),
        (
            MIN_SPAN_DAYS,
            _result(expectancy=0.10),
            _result(expectancy=0.04),
            FAIL,
            ("OOS_DEGRADED",),
        ),
        (
            MIN_SPAN_DAYS,
            _result(expectancy=0.10),
            _result(
                win_rate=0.40, profit_factor=1.20, max_drawdown=0.35, expectancy=0.01
            ),
            FAIL,
            (
                "WIN_RATE_BELOW_45",
                "PROFIT_FACTOR_BELOW_1_5",
                "MAX_DRAWDOWN_ABOVE_20",
                "OOS_DEGRADED",
            ),
        ),
    ],
)
def test_grade_three_state_matrix(
    span_days: float,
    in_sample: SplitResult | None,
    out_sample: SplitResult | None,
    verdict: str,
    reasons: tuple[str, ...],
) -> None:
    """§10.3 三态判定 + 原因码（边界值按「不优于即不通过」处理）。"""
    assert grade(
        span_days=span_days, in_sample=in_sample, out_of_sample=out_sample
    ) == (
        verdict,
        reasons,
    )


def test_render_text_and_json_carry_meta_and_verdict() -> None:
    """报表必须同时给出指纹（meta）与判定，且空项显示为占位而不是 0。"""
    report = CalibrationReport(
        rows=(_row(1.5),),
        chosen=None,
        in_sample=None,
        out_of_sample=None,
        span_days=10.0,
        verdict=INSUFFICIENT,
        reasons=("DATA_SPAN_TOO_SHORT",),
        thresholds_hash="",
        audit_verdict=None,
    )

    text = render_text(report, meta={"data_sha256": "abc", "rows": "34"})
    payload = json.loads(render_json(report, meta={"rows": "34"}))

    assert payload["meta"] == {"rows": "34"}
    assert payload["report"]["verdict"] == INSUFFICIENT
    assert payload["report"]["reasons"] == ["DATA_SPAN_TOO_SHORT"]
    # 空值必须写占位符，而不是 "0" / "" / "None"
    lines = text.splitlines()
    assert lines[:3] == [
        "== 卡 7-5 · 策略验收（§10.3） ==",
        "data_sha256: abc",
        "rows: 34",
    ]
    assert "chosen: (基线)" in text
    assert "in_sample: (无)" in text
    assert "out_of_sample: (无)" in text
    assert "audit_verdict: -" in text
    assert "thresholds_hash: -" in text


def test_render_text_is_a_golden_contract() -> None:
    """文本报表整段比对：字段顺序 / 小数位 / 分隔符都是契约（改了就得出证据）。"""
    report = CalibrationReport(
        rows=(
            CalibrationRow(
                overrides=(("odds_threshold", 1.5), ("volume_multiplier", 2.0)),
                in_sample=_result(),
            ),
        ),
        chosen=(("odds_threshold", 1.5), ("volume_multiplier", 2.0)),
        in_sample=_result(),
        out_of_sample=_result(profit_factor=None),
        span_days=1200.0,
        verdict=FAIL,
        reasons=("WIN_RATE_BELOW_45", "OOS_DEGRADED"),
        thresholds_hash="abc",
        audit_verdict=PASS,
    )
    sample = _split_line("trades=20 win_rate=0.6000 profit_factor=2.0000")
    overrides = "odds_threshold=1.5, volume_multiplier=2"

    assert render_text(report, meta={"rows": "34"}) == "\n".join(
        [
            "== 卡 7-5 · 策略验收（§10.3） ==",
            "rows: 34",
            "verdict: FAIL",
            "reasons: WIN_RATE_BELOW_45, OOS_DEGRADED",
            "span_days: 1200.00",
            "thresholds_hash: abc",
            "audit_verdict: PASS",
            "",
            "-- 样本内网格（1 点）--",
            f"{overrides} :: {sample}",
            "",
            f"chosen: {overrides}",
            f"in_sample: {sample}",
            "out_of_sample: trades=20 win_rate=0.6000 profit_factor=null "
            "expectancy=0.0500 max_drawdown=0.1000 final_equity=120.0000",
        ]
    )


def _split_line(prefix: str) -> str:
    """``_result()`` 的固定渲染尾巴（三处复用，避免手写三遍看出错别字）。"""
    return f"{prefix} expectancy=0.0500 max_drawdown=0.1000 final_equity=120.0000"


def test_render_json_is_a_golden_contract() -> None:
    """JSON 报表格式钉死：2 空格缩进、键排序、中文不转义。"""
    report = CalibrationReport(
        rows=(),
        chosen=None,
        in_sample=None,
        out_of_sample=None,
        span_days=0.0,
        verdict=INSUFFICIENT,
        reasons=(),
        thresholds_hash="",
        audit_verdict=None,
    )

    text = render_json(report, meta={"rows": "34", "note": "中文"})
    lines = text.splitlines()

    assert lines[0] == "{"
    assert lines[1] == '  "meta": {'
    assert lines[2] == '    "note": "中文",'
    assert '"rows": "34"' in text
    assert "\\u" not in text  # ensure_ascii=False
    assert json.loads(text)["meta"] == {"note": "中文", "rows": "34"}


def test_render_text_prints_null_for_missing_metrics() -> None:
    """指标缺失写 ``null``（不是 0）；有值时按四位小数显示。"""
    report = CalibrationReport(
        rows=(),
        chosen=(("odds_threshold", 1.5),),
        in_sample=_result(profit_factor=None),
        out_of_sample=_result(),
        span_days=MIN_SPAN_DAYS,
        verdict=PASS,
        reasons=(),
        thresholds_hash="hash",
        audit_verdict=PASS,
    )

    text = render_text(report)

    assert "profit_factor=null" in text
    assert "win_rate=0.6000" in text
    assert "chosen: odds_threshold=1.5" in text


def test_calibrate_reports_insufficient_on_short_sample(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> None:
    """真实夹具（34 根、1 笔成交）：能给指标，但跨度不足 → INSUFFICIENT。"""
    bars = load_bars(sample_bars_path)
    zones = _zones(zones_payload)

    report = calibrate(
        bars,
        BTC_PARAMS,
        build_inputs=lambda items: _static_zones_inputs(items, zones),
        config=CalibrationConfig(
            grid={"odds_threshold": (1.5,)},
            min_trades=1,
            cost_model=CostModel(
                spread_bps=SPREAD_BPS, commission_bps=COMMISSION_BPS, declared=True
            ),
        ),
    )

    assert len(report.rows) == 1
    assert report.chosen == (("odds_threshold", 1.5),)
    assert report.in_sample is not None
    assert report.in_sample.trades == 1
    assert report.out_of_sample is not None
    assert report.verdict == INSUFFICIENT
    assert report.reasons == ("DATA_SPAN_TOO_SHORT",)
    assert report.thresholds_hash != ""
    assert report.audit_verdict is not None


def test_calibration_metrics_mirror_the_runner(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> None:
    """报表指标 = 「同输入 + 同阈值 + 声明的成本」跑出来的结果（不许静默降级）。"""
    bars = load_bars(sample_bars_path)
    zones = _zones(zones_payload)
    model = CostModel(
        spread_bps=SPREAD_BPS, commission_bps=COMMISSION_BPS, declared=True
    )

    def build(items: Any) -> tuple[EngineInput, ...]:
        return _static_zones_inputs(items, zones)

    report = calibrate(
        bars,
        BTC_PARAMS,
        build_inputs=build,
        config=CalibrationConfig(
            grid={"odds_threshold": (CALIBRATED_ODDS,)},
            min_trades=1,
            cost_model=model,
        ),
    )

    chosen = replace(DEFAULT_THRESHOLDS, odds_threshold=CALIBRATED_ODDS)
    in_bars, out_bars = split_by_time(bars, OUT_FRACTION)
    expected_in = run_backtest(
        in_bars, build(in_bars), BTC_PARAMS, thresholds=chosen, model=model
    )
    expected_out = run_backtest(
        out_bars, build(out_bars), BTC_PARAMS, thresholds=chosen, model=model
    )

    assert report.thresholds_hash == thresholds_hash(chosen)
    assert report.in_sample == _mirror(expected_in.metrics)
    assert report.out_of_sample == _mirror(expected_out.metrics)
    assert report.span_days == pytest.approx(SPAN_OF_SAMPLE_FIXTURE)


def _mirror(metrics: Metrics) -> SplitResult:
    """把 ``Metrics`` 逐字段抄成报表行（字段映射写全，漏一个就红）。"""
    return SplitResult(
        trades=metrics.trades,
        win_rate=metrics.win_rate,
        profit_factor=metrics.profit_factor,
        expectancy=metrics.expectancy,
        max_drawdown=metrics.max_drawdown,
        final_equity=metrics.final_equity,
    )


@pytest.mark.parametrize(("hash_in", "hash_out"), [("", "hash"), ("hash", "")])
def test_audit_input_requires_parameter_hashes(
    sample_bars_path: Path,
    zones_payload: list[dict[str, Any]],
    hash_in: str,
    hash_out: str,
) -> None:
    """哈希为空 = 审计的「参数冻结」检验失效 → 必须拒绝（不静默降级）。"""
    result = _sample_result(sample_bars_path, zones_payload)

    with pytest.raises(SnapshotValidationError) as excinfo:
        _audit_input(result, result, hash_in, hash_out, CalibrationConfig())

    assert str(excinfo.value) == (
        "calibration.params_hash: 审计必须带样本内外的参数哈希（否则参数冻结检验失效）"
    )


def test_audit_input_flags_parameter_drift(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> None:
    """样本内外哈希不一致 → 审计必须报 `PARAM_PROVENANCE`（隐藏重拟合）；一致则不报。"""
    result = _sample_result(sample_bars_path, zones_payload)
    config = CalibrationConfig(
        cost_model=CostModel(
            spread_bps=SPREAD_BPS, commission_bps=COMMISSION_BPS, declared=True
        )
    )

    drifted = audit(_audit_input(result, result, "hash-in", "hash-out", config))
    steady = audit(_audit_input(result, result, "hash", "hash", config))

    assert "PARAM_PROVENANCE" in [issue.code for issue in drifted.issues]
    assert "PARAM_PROVENANCE" not in [issue.code for issue in steady.issues]


def test_audit_input_feeds_out_of_sample_and_cost_model(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> None:
    """审计必须真的收到样本外结果与声明的成本（否则两项检验会静默变成 NOT VERIFIED）。"""
    result = _sample_result(sample_bars_path, zones_payload)
    config = CalibrationConfig(
        cost_model=CostModel(
            spread_bps=SPREAD_BPS, commission_bps=COMMISSION_BPS, declared=True
        )
    )

    report = audit(_audit_input(result, result, "hash", "hash", config))
    sections = {section.name: section for section in report.sections}

    assert sections["oos"].assessed is True
    assert sections["costs"].assessed is True
    assert sections["costs"].verdict != "NOT_VERIFIED"


def test_calibrate_audits_with_the_out_of_sample_leg(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> None:
    """校准里的审计必须真的收到**样本外**那条腿（否则 OOS 检验静默变 NOT VERIFIED）。"""
    result = _sample_result(sample_bars_path, zones_payload)
    config = CalibrationConfig(
        cost_model=CostModel(
            spread_bps=SPREAD_BPS, commission_bps=COMMISSION_BPS, declared=True
        )
    )

    report = _audit(result, result, "hash", config)
    sections = {section.name: section for section in report.sections}

    assert sections["oos"].assessed is True
    assert sections["costs"].verdict == "DECLARED"
    assert report.verdict == PASS


def test_audit_rejects_missing_out_of_sample_leg(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> None:
    """样本外那条腿缺失必须报错：否则 OOS 检验静默降级、`verdict` 还可能是 PASS。"""
    result = _sample_result(sample_bars_path, zones_payload)

    with pytest.raises(SnapshotValidationError) as excinfo:
        _audit(result, None, "hash", CalibrationConfig())

    assert str(excinfo.value) == (
        "calibration.out_of_sample: 审计必须带样本外结果（否则 OOS 检验失效）"
    )


@pytest.mark.parametrize(
    "field_name", ["win_rate", "profit_factor", "expectancy", "max_drawdown"]
)
def test_failures_rejects_missing_metrics(field_name: str) -> None:
    """指标缺失时 `_failures` 必须报错，且报出**是哪一项**缺失（不许拿 None 比门槛）。"""
    broken = _result(**{field_name: None})

    with pytest.raises(SnapshotValidationError) as excinfo:
        _failures(_result(), broken)

    assert str(excinfo.value) == (
        f"calibration.{field_name}: 指标缺失，无法比对 §10.3 门槛"
    )


def test_failures_rejects_missing_in_sample_expectancy() -> None:
    """样本内期望缺失同样必须报错（OOS 退化判断要用它），并指明是样本内那一项。"""
    with pytest.raises(SnapshotValidationError) as excinfo:
        _failures(_result(expectancy=None), _result())

    assert str(excinfo.value) == (
        "calibration.in_sample_expectancy: 指标缺失，无法比对 §10.3 门槛"
    )


def _sample_result(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> BacktestResult:
    """夹具上的一次真实回测结果（审计入参测试共用）。"""
    bars = load_bars(sample_bars_path)
    return run_backtest(
        bars, _static_zones_inputs(bars, _zones(zones_payload)), BTC_PARAMS
    )


def test_calibrate_reports_too_few_oos_trades(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> None:
    """跨度够 + 样本内有成交，但样本外没有清算区 → `TOO_FEW_OOS_TRADES`。

    重点区别：这不是 `NO_CANDIDATE`（样本内选出了点）也不是 `DATA_SPAN_TOO_SHORT`
    —— 三个原因码必须由不同的事实触发，不能互相顶替。
    """
    bars = _tiled_bars(load_bars(sample_bars_path))
    _, out_bars = split_by_time(bars, OUT_FRACTION)
    split_ts = out_bars[0].timestamp
    zones = _zones(zones_payload)

    def build(items: Any) -> tuple[EngineInput, ...]:
        return tuple(
            replace(item, market=replace(item.market, zones=zones))
            if item.market.as_of < split_ts
            else item
            for item in build_engine_inputs(items)
        )

    report = calibrate(
        bars,
        BTC_PARAMS,
        build_inputs=build,
        config=CalibrationConfig(grid={"odds_threshold": (1.5,)}, min_trades=1),
    )

    assert report.verdict == INSUFFICIENT
    assert report.reasons == ("TOO_FEW_OOS_TRADES",)
    assert report.in_sample is not None
    assert report.in_sample.trades >= 1
    assert report.out_of_sample is not None
    assert report.out_of_sample.trades < MIN_TRADES


def _tiled_bars(sample: tuple[Bar, ...], *, tiles: int = TILES) -> tuple[Bar, ...]:
    """把夹具价格序列按 3 天间隔平铺 → 跨度 > 3 年（价格不变，只拉长时间轴）。"""
    step = timedelta(days=TILE_DAYS)
    return tuple(
        replace(
            sample[index % len(sample)],
            timestamp=(LONG_BASE + index * step).isoformat(),
        )
        for index in range(tiles * len(sample))
    )


def test_calibrate_without_candidate_is_no_candidate() -> None:
    """跨度够但没有任何点达到最少成交数 → NO_CANDIDATE（不宣称通过）。"""
    report = calibrate(
        _long_bars(),
        BTC_PARAMS,
        build_inputs=build_engine_inputs,
        config=CalibrationConfig(
            grid={"odds_threshold": (1.5,)},
            cost_model=CostModel(spread_bps=SPREAD_BPS, declared=True),
        ),
    )

    assert report.chosen is None
    assert report.in_sample is None
    assert report.out_of_sample is None
    assert report.span_days >= MIN_SPAN_DAYS
    assert report.verdict == INSUFFICIENT
    assert report.reasons == ("NO_CANDIDATE",)
    assert report.thresholds_hash == ""
    assert report.audit_verdict is None


def test_calibrate_uses_default_grid_when_none(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> None:
    """不给网格 = 跑内置默认网格（整张网格），不是「不跑」也不是「只跑一点」。"""
    bars = load_bars(sample_bars_path)
    zones = _zones(zones_payload)

    report = calibrate(
        bars,
        BTC_PARAMS,
        build_inputs=lambda items: _static_zones_inputs(items, zones),
        config=CalibrationConfig(min_trades=1),
    )

    assert len(report.rows) == len(grid_points(DEFAULT_GRID))


def test_calibrate_rejects_unknown_threshold_key(sample_bars_path: Path) -> None:
    """网格里写错阈值名必须报错（禁止静默失效），文案要按名字排序列出**所有**写错的键。"""
    with pytest.raises(SnapshotValidationError) as excinfo:
        calibrate(
            load_bars(sample_bars_path),
            BTC_PARAMS,
            build_inputs=build_engine_inputs,
            config=CalibrationConfig(
                grid={"not_a_threshold": (1.0,), "also_bad": (2.0,)}
            ),
        )

    assert str(excinfo.value) == (
        "calibration.grid: 未知阈值键：also_bad, not_a_threshold"
    )


def test_calibrate_cli_requires_explicit_cost(
    sample_bars_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """D7：不给成本 bps 就拒绝跑（零成本 ≠ 成本已核验）。"""
    code = calibrate_cli.main(["--data", str(sample_bars_path)])

    assert code == calibrate_cli.EXIT_INPUT_ERROR
    assert "必须显式声明成本" in capsys.readouterr().err


def test_calibrate_cli_writes_markdown_and_json(
    tmp_path: Path, sample_bars_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """一次真实调用：stdout 给 JSON，``--report`` 同时写 .md 与 .json。"""
    prefix = tmp_path / "card-7-5-test"

    code = calibrate_cli.main(
        [
            "--data",
            str(sample_bars_path),
            "--spread-bps",
            str(SPREAD_BPS),
            "--commission-bps",
            str(COMMISSION_BPS),
            "--report",
            str(prefix),
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["report"]["verdict"] == INSUFFICIENT
    assert payload["meta"]["rows"] == "34"
    assert len(payload["meta"]["data_sha256"]) == SHA256_HEX_LEN
    assert prefix.with_suffix(".md").is_file()
    assert prefix.with_suffix(".json").is_file()


def test_calibrate_cli_reads_grid_file(
    tmp_path: Path, sample_bars_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``--grid-file`` 读自定义网格；对象格式错误直接报错。"""
    grid_path = tmp_path / "grid.json"
    grid_path.write_text(json.dumps({"odds_threshold": [1.5]}), encoding="utf-8")

    code = calibrate_cli.main(
        [
            "--data",
            str(sample_bars_path),
            "--spread-bps",
            "0",
            "--grid-file",
            str(grid_path),
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert len(payload["report"]["rows"]) == 1

    grid_path.write_text("[1, 2]", encoding="utf-8")
    bad_code = calibrate_cli.main(
        [
            "--data",
            str(sample_bars_path),
            "--spread-bps",
            "0",
            "--grid-file",
            str(grid_path),
        ]
    )
    assert bad_code == calibrate_cli.EXIT_INPUT_ERROR
    assert "必须是对象" in capsys.readouterr().err


def test_rank_key_rejects_missing_expectancy() -> None:
    """选优键只接受有期望的点：缺失必须报错（不能把 None 当 0 参与排序）。"""
    with pytest.raises(SnapshotValidationError) as excinfo:
        _rank_key(_row(1.5, expectancy=None))

    assert str(excinfo.value) == (
        "calibration.expectancy: 指标缺失，无法比对 §10.3 门槛"
    )


def test_split_maps_every_metric_field() -> None:
    """`_split` 必须把 6 个指标**逐字段**抄进报表（写死 None/串位都要红）。"""
    metrics = Metrics(
        trades=7,
        win_rate=0.75,
        profit_factor=2.5,
        expectancy=0.02,
        max_drawdown=0.1,
        final_equity=130.0,
    )

    assert _split(metrics) == SplitResult(
        trades=7,
        win_rate=0.75,
        profit_factor=2.5,
        expectancy=0.02,
        max_drawdown=0.1,
        final_equity=130.0,
    )


def test_render_text_prints_placeholder_without_reasons() -> None:
    """没有原因码时写 ``-``（不写空串，也不写别的占位符）。"""
    report = CalibrationReport(
        rows=(),
        chosen=None,
        in_sample=None,
        out_of_sample=None,
        span_days=0.0,
        verdict=PASS,
        reasons=(),
        thresholds_hash="",
        audit_verdict=None,
    )

    assert "reasons: -" in render_text(report)
    assert "thresholds_hash: -" in render_text(report)


def test_run_forwards_the_thresholds_to_the_runner(
    sample_bars_path: Path, zones_payload: list[dict[str, Any]]
) -> None:
    """`_run` 必须把阈值传进去：离谱的阈值要真的改变回测结果（否则是静默用默认值）。"""
    bars = load_bars(sample_bars_path)
    inputs = _static_zones_inputs(bars, _zones(zones_payload))
    config = CalibrationConfig(min_trades=1)
    impossible = replace(DEFAULT_THRESHOLDS, volume_multiplier=IMPOSSIBLE_VOLUME)

    strict = _run(bars, inputs, BTC_PARAMS, impossible, config)
    loose = _run(bars, inputs, BTC_PARAMS, DEFAULT_THRESHOLDS, config)

    assert loose.metrics.trades >= 1
    assert strict.metrics.trades < loose.metrics.trades


def test_acceptance_thresholds_are_frozen() -> None:
    """§10.3 的量化门槛 + 三态词汇是**验收标准**：改它必须走新卡，不许顺手放宽。

    这条不是「复述实现」：`docs/architecture.md` §10.3 写的是胜率 >45% / 盈亏比 >1.5 /
    MDD <20% / 历史 ≥3 年 / 留出最后 20%；把其中任一数字改小，验收就失去意义。
    """
    assert (PASS, FAIL, INSUFFICIENT) == ("PASS", "FAIL", "INSUFFICIENT")
    assert (MIN_SPAN_DAYS, OUT_FRACTION, MIN_TRADES) == (1095.0, 0.20, 20)
    assert (WIN_RATE_FLOOR, PROFIT_FACTOR_FLOOR, MAX_DRAWDOWN_CEIL) == (
        0.45,
        1.5,
        0.20,
    )
    assert OOS_DEGRADATION_FLOOR == EXPECTED_OOS_FLOOR
    assert MAX_GRID_POINTS == EXPECTED_GRID_POINT_CAP
    assert dict(DEFAULT_GRID) == {
        "min_reward_risk": (2.0,),
        "trail_trigger_r": (1.0,),
        "partial_take_profit_r": (0.0, 1.0, 1.5),
        "partial_fraction": (0.5, 0.75),
    }


def test_threshold_defaults_are_untouched() -> None:
    """D5：校准只出证据，不改任何 ``Thresholds`` 默认值（新增字段请同步这份快照）。"""
    assert asdict(DEFAULT_THRESHOLDS) == EXPECTED_THRESHOLD_DEFAULTS
