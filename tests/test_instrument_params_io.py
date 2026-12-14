"""参数外置：JSON 加载、缺省合并、结构与范围校验。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from structure_sentinel.models.contracts import DisciplineParams
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import FUEL_SOURCES
from structure_sentinel.services.adapters import get_params
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.adapters.params_io import load_instrument_params

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTRUMENTS_DIR = REPO_ROOT / "data" / "instruments"
BTC_JSON = INSTRUMENTS_DIR / "btc.json"
OVERRIDDEN_MAX_TRADES = 2

FULL_PAYLOAD: dict[str, Any] = {
    "instrument": "btc",
    "asset_class": "CRYPTO",
    "symbol": "BTCUSDT",
    "exchange": "Binance",
    "timeframe": "SWING",
    "max_leverage": 3.0,
    "max_risk_per_trade_pct": 0.02,
    "max_position_pct": 0.10,
    "stop_distance_pct": 0.02,
    "time_stop_days": 5,
    "anchor_symbols": ["DXY", "NDX", "US10Y"],
    "blackout_events": ["FOMC", "CPI", "NFP"],
    "discipline": {
        "max_trades_per_day": 3,
        "cooldown_after_loss_minutes": 60,
        "no_trade_after_consecutive_losses": 3,
    },
}


def _write(tmp_path: Path, payload: Any) -> Path:
    path = tmp_path / "btc.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_repo_json_matches_code_defaults() -> None:
    """仓库里的 btc.json 必须与代码默认值一致，否则就是双份真相。"""
    assert load_instrument_params(BTC_JSON, base=BTC_PARAMS) == BTC_PARAMS


def test_json_overrides_only_given_keys(tmp_path: Path) -> None:
    """只覆盖给出的键，其余沿用代码默认值（缺省即继承）。"""
    path = _write(tmp_path, {"max_leverage": 2.0})

    params = load_instrument_params(path, base=BTC_PARAMS)

    assert params.max_leverage == pytest.approx(2.0)
    assert params.symbol == BTC_PARAMS.symbol
    assert params.discipline == BTC_PARAMS.discipline


def test_discipline_is_parsed_and_merged(tmp_path: Path) -> None:
    """discipline 子结构支持部分覆盖，未给出的键继承默认。"""
    path = _write(tmp_path, {"discipline": {"max_trades_per_day": 2}})

    params = load_instrument_params(path, base=BTC_PARAMS)

    assert params.discipline == replace(DisciplineParams(), max_trades_per_day=2)


def test_full_payload_round_trips(tmp_path: Path) -> None:
    """完整文件必须能原样构建出参数对象。"""
    params = load_instrument_params(_write(tmp_path, FULL_PAYLOAD), base=BTC_PARAMS)

    assert params == BTC_PARAMS


def test_missing_file_is_reported(tmp_path: Path) -> None:
    """文件不存在属于输入错误，必须结构化报错。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(tmp_path / "absent.json", base=BTC_PARAMS)

    assert error.value.field == "instrument_params"
    assert "absent.json" in error.value.detail


def test_broken_json_reports_line(tmp_path: Path) -> None:
    """非法 JSON 必须报出解析失败与行号，而不是抛裸异常。"""
    path = tmp_path / "broken.json"
    path.write_text("{not-json", encoding="utf-8")

    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(path, base=BTC_PARAMS)

    assert error.value.field == "instrument_params"
    assert "JSON 解析失败" in error.value.detail
    assert "行" in error.value.detail


def test_non_object_top_level_is_rejected(tmp_path: Path) -> None:
    """顶层必须是对象。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, [1, 2, 3]), base=BTC_PARAMS)

    assert error.value.field == "instrument_params"
    assert error.value.detail == "必须是 JSON 对象"


def test_unknown_key_is_rejected(tmp_path: Path) -> None:
    """未知键必须报错（拼写错误不允许静默失效）。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {"nope": 1}), base=BTC_PARAMS)

    assert error.value.field == "instrument_params.nope"
    assert error.value.detail == "未知参数键"


@pytest.mark.parametrize(
    ("key", "value", "detail"),
    [
        ("max_leverage", True, "必须是数字"),
        ("max_leverage", "3.0", "必须是数字"),
        ("time_stop_days", 5.0, "必须是整数"),
        ("symbol", 123, "必须是非空字符串"),
        ("timeframe", 5, "必须是非空字符串"),
        ("anchor_symbols", "DXY", "必须是字符串数组"),
        ("anchor_symbols", ["DXY", 1], "必须是非空字符串"),
        ("timeframe", "WEEKLY", "必须是 ['INTRADAY', 'SWING', 'TREND'] 之一"),
    ],
)
def test_type_mismatch_is_rejected(
    tmp_path: Path, key: str, value: Any, detail: str
) -> None:
    """类型必须严格：布尔不算数字、字符串不算时间框架枚举，诊断信息要精确。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)

    assert error.value.field == f"instrument_params.{key}"
    assert error.value.detail == detail


@pytest.mark.parametrize(
    ("key", "value", "detail"),
    [
        ("max_leverage", 0.0, "必须位于 (0.0, 10.0]"),
        ("max_leverage", 10.5, "必须位于 (0.0, 10.0]"),
        ("max_risk_per_trade_pct", 0.0, "必须位于 (0.0, 0.05]"),
        ("max_risk_per_trade_pct", 0.06, "必须位于 (0.0, 0.05]"),
        ("max_position_pct", 0.0, "必须位于 (0.0, 1.0]"),
        ("max_position_pct", 1.5, "必须位于 (0.0, 1.0]"),
        ("stop_distance_pct", 0.0, "必须位于 (0.0, 1.0]"),
        ("time_stop_days", -1, "不能为负数"),
        ("discipline", {"max_trades_per_day": -1}, "不能为负数"),
    ],
)
def test_out_of_range_is_rejected(
    tmp_path: Path, key: str, value: Any, detail: str
) -> None:
    """数值范围必须校验：杠杆 ≤10、单笔风险 ≤5%、仓位 ≤100%、整数非负。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)

    assert error.value.field.startswith(f"instrument_params.{key}")
    assert error.value.detail == detail


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("max_leverage", 10.0),
        ("max_position_pct", 1.0),
        ("max_risk_per_trade_pct", 0.05),
        ("time_stop_days", 0),
    ],
)
def test_range_upper_and_zero_bounds_are_inclusive(
    tmp_path: Path, key: str, value: Any
) -> None:
    """区间上界闭、整数下界 0 合法（0 表示不做该约束）。"""
    params = load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)

    assert getattr(params, key) == value


def test_discipline_must_be_object(tmp_path: Path) -> None:
    """discipline 必须是对象，诊断字段要指到 discipline。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {"discipline": 5}), base=BTC_PARAMS)

    assert error.value.field == "instrument_params.discipline"
    assert error.value.detail == "必须是 JSON 对象"


def test_keys_after_discipline_are_still_applied(tmp_path: Path) -> None:
    """discipline 之后还有键时不能提前结束循环（顺序无关）。"""
    path = _write(
        tmp_path,
        {"discipline": {"max_trades_per_day": 2}, "max_leverage": 2.0},
    )

    params = load_instrument_params(path, base=BTC_PARAMS)

    assert params.discipline.max_trades_per_day == OVERRIDDEN_MAX_TRADES
    assert params.max_leverage == pytest.approx(2.0)


def test_get_params_falls_back_when_directory_missing(tmp_path: Path) -> None:
    """参数目录不存在时退回代码默认值，不能阻断启动。"""
    assert get_params("btc", params_dir=tmp_path / "absent") == BTC_PARAMS


def test_get_params_applies_json_overlay(tmp_path: Path) -> None:
    """目录里存在 JSON 时，参数必须被覆盖。"""
    (tmp_path / "btc.json").write_text(
        json.dumps({"max_leverage": 2.0}), encoding="utf-8"
    )

    assert get_params("btc", params_dir=tmp_path).max_leverage == pytest.approx(2.0)


def test_get_params_rejects_unknown_instrument(tmp_path: Path) -> None:
    """未知品种仍必须在读取参数前就报错。"""
    with pytest.raises(SnapshotValidationError) as error:
        get_params("xau", params_dir=tmp_path)

    assert error.value.field == "instrument"


def test_unknown_discipline_key_is_rejected(tmp_path: Path) -> None:
    """discipline 子结构同样拒绝未知键。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(
            _write(tmp_path, {"discipline": {"nope": 1}}), base=BTC_PARAMS
        )

    assert error.value.field == "instrument_params.discipline.nope"
    assert error.value.detail == "未知参数键"


def test_get_params_uses_repo_directory_by_default() -> None:
    """不显式给目录时读取 data/instruments/，结果与直接加载一致。"""
    expected = load_instrument_params(BTC_JSON, base=BTC_PARAMS)

    assert get_params("btc") == expected


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("reduce_on_high_surprise", False),
        ("atr_multiplier", 2.5),
        ("bars_required", 120),
        ("stop_method", "ATR"),
    ],
)
def test_v22_fields_are_accepted(tmp_path: Path, key: str, value: Any) -> None:
    """v2.2 新增参数必须能通过 JSON 覆盖（否则外置就是摆设）。"""
    params = load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)

    assert getattr(params, key) == value


def test_bool_field_rejects_int(tmp_path: Path) -> None:
    """布尔字段只收 true/false，不收 1/0。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(
            _write(tmp_path, {"reduce_on_high_surprise": 1}), base=BTC_PARAMS
        )

    assert error.value.field == "instrument_params.reduce_on_high_surprise"
    assert error.value.detail == "必须是布尔值"


# —— 卡 7-2 Phase 2：L3 燃料来源（fuel_source）与分桶参数 ——


def test_fuel_source_defaults_to_snapshot() -> None:
    """默认必须是 snapshot：Phase 2 不许悄悄改变既有行为。"""
    assert BTC_PARAMS.fuel_source == "snapshot"
    assert get_params("btc").fuel_source == "snapshot"


@pytest.mark.parametrize("source", FUEL_SOURCES)
def test_fuel_source_accepts_each_choice(tmp_path: Path, source: str) -> None:
    """三个来源都必须能通过 JSON 覆盖（否则开关就是摆设）。"""
    params = load_instrument_params(
        _write(tmp_path, {"fuel_source": source}), base=BTC_PARAMS
    )

    assert params.fuel_source == source


def test_fuel_source_rejects_unknown_value(tmp_path: Path) -> None:
    """拼错的来源不许静默回退到默认值。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(
            _write(tmp_path, {"fuel_source": "heatmap"}), base=BTC_PARAMS
        )

    assert error.value.field == "instrument_params.fuel_source"
    assert (
        error.value.detail == "必须是 ['coinglass', 'snapshot', 'volume_profile'] 之一"
    )


@pytest.mark.parametrize(
    ("key", "value", "detail"),
    [
        ("fuel_bins", 0, "必须位于 (1, 500]"),
        ("fuel_bins", 501, "必须位于 (1, 500]"),
        ("fuel_bins", -1, "不能为负数"),
        ("fuel_bins", 2.5, "必须是整数"),
        ("fuel_lookback_bars", 0, "必须位于 (1, 1000]"),
        ("fuel_lookback_bars", 1001, "必须位于 (1, 1000]"),
    ],
)
def test_fuel_shape_params_are_checked(
    tmp_path: Path, key: str, value: Any, detail: str
) -> None:
    """分桶数 0 会除零、回看窗口不能超过 Binance 单次上限 —— 一律结构化报错。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)

    assert error.value.field == f"instrument_params.{key}"
    assert error.value.detail == detail


@pytest.mark.parametrize(
    ("key", "value"), [("fuel_bins", 500), ("fuel_lookback_bars", 1000)]
)
def test_fuel_shape_upper_bounds_are_inclusive(
    tmp_path: Path, key: str, value: int
) -> None:
    """上界闭区间：500 桶、1000 根都合法。"""
    params = load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)

    assert getattr(params, key) == value


# —— 卡 5：每个枚举键的**每个**取值都要被接受，且只接受这些取值 ——

CHOICES: dict[str, tuple[str, ...]] = {
    "asset_class": ("CRYPTO", "US_STOCK", "COMMODITY", "METAL", "FX", "INDEX"),
    "timeframe": ("INTRADAY", "SWING", "TREND"),
    "stop_method": ("TECHNICAL", "ATR", "FIXED"),
    "target_method": ("NEXT_FUEL",),
    "weekly_trend_method": ("MA60", "MA200"),
    "fuel_source": FUEL_SOURCES,
}


@pytest.mark.parametrize(
    ("key", "value"),
    [(key, value) for key, values in CHOICES.items() for value in values],
)
def test_every_choice_value_is_accepted(tmp_path: Path, key: str, value: str) -> None:
    """枚举里少写一个取值就等于悄悄禁用它，所以逐值钉住。"""
    params = load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)

    assert getattr(params, key) == value


@pytest.mark.parametrize("key", sorted(CHOICES))
def test_every_choice_key_rejects_unknown(tmp_path: Path, key: str) -> None:
    """每个枚举键都必须拒绝未知值（且报错列出合法集合）。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: "nope"}), base=BTC_PARAMS)

    assert error.value.field == f"instrument_params.{key}"
    assert error.value.detail == f"必须是 {sorted(CHOICES[key])!r} 之一"


INT_FIELDS = (
    "time_stop_days",
    "bars_required",
    "blackout_minutes_before",
    "blackout_minutes_after",
    "fuel_bins",
    "fuel_lookback_bars",
)


@pytest.mark.parametrize("key", INT_FIELDS)
def test_integer_fields_reject_float_and_negative(tmp_path: Path, key: str) -> None:
    """整数键既不吃小数也不吃负数（两类错误文案都要精确）。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: 1.5}), base=BTC_PARAMS)
    assert error.value.detail == "必须是整数"

    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: -1}), base=BTC_PARAMS)
    assert error.value.detail == "不能为负数"


STR_FIELDS = ("instrument", "symbol", "exchange", "currency")


@pytest.mark.parametrize("key", STR_FIELDS)
def test_string_fields_reject_empty(tmp_path: Path, key: str) -> None:
    """空字符串不是合法标识（否则 symbol="" 会一路传到交易所）。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: ""}), base=BTC_PARAMS)

    assert error.value.detail == "必须是非空字符串"


BOOL_FIELDS = (
    "reduce_on_high_surprise",
    "dxy_rising_block_long",
    "programmatic_report_filed",
)


@pytest.mark.parametrize("key", BOOL_FIELDS)
def test_boolean_fields_accept_each_value(tmp_path: Path, key: str) -> None:
    """三个布尔键的 true/false 都要能写入（漏一个就等于写不进配置）。"""
    for value in (True, False):
        params = load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)
        assert getattr(params, key) is value


@pytest.mark.parametrize("key", BOOL_FIELDS)
def test_boolean_fields_reject_int(tmp_path: Path, key: str) -> None:
    """1/0 不是布尔值。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: 1}), base=BTC_PARAMS)

    assert error.value.detail == "必须是布尔值"


TUPLE_FIELDS = ("anchor_symbols", "blackout_events")


@pytest.mark.parametrize("key", TUPLE_FIELDS)
def test_tuple_fields_reject_non_list_and_bad_items(tmp_path: Path, key: str) -> None:
    """字符串 / 含非字符串项的数组都必须被拒。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: "DXY"}), base=BTC_PARAMS)
    assert error.value.detail == "必须是字符串数组"

    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: ["DXY", 1]}), base=BTC_PARAMS)
    assert error.value.detail == "必须是非空字符串"


@pytest.mark.parametrize("key", TUPLE_FIELDS)
def test_tuple_fields_accept_and_preserve_order(tmp_path: Path, key: str) -> None:
    """顺序必须保留（锚定资产的顺序会影响后续判定）。"""
    params = load_instrument_params(
        _write(tmp_path, {key: ["B", "A"]}), base=BTC_PARAMS
    )

    assert getattr(params, key) == ("B", "A")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("max_leverage", 10.0),
        ("max_risk_per_trade_pct", 0.05),
        ("max_position_pct", 1.0),
        ("stop_distance_pct", 1.0),
        ("atr_multiplier", 10.0),
        ("fuel_max_distance_pct", 100.0),
    ],
)
def test_every_range_upper_bound_is_inclusive(
    tmp_path: Path, key: str, value: float
) -> None:
    """每个有区间的浮点键都要能吃满上界（界写错就等于悄悄收紧风控）。"""
    params = load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)

    assert getattr(params, key) == pytest.approx(value)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("max_leverage", 0.0),
        ("max_risk_per_trade_pct", 0.0),
        ("max_position_pct", 0.0),
        ("stop_distance_pct", 0.0),
        ("atr_multiplier", -1.0),
        ("fuel_max_distance_pct", 0.0),
    ],
)
def test_every_range_lower_bound_is_exclusive(
    tmp_path: Path, key: str, value: float
) -> None:
    """下界是开区间：0 / 负数一律拒（0 会把风控变成"不许交易"却不报错）。"""
    with pytest.raises(SnapshotValidationError) as error:
        load_instrument_params(_write(tmp_path, {key: value}), base=BTC_PARAMS)

    assert error.value.field == f"instrument_params.{key}"
    assert error.value.detail.startswith("必须位于 (")
