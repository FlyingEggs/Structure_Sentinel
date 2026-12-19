"""卡 8-9：CBOE 延迟期权链 → GEX 契约数据段的归一化（纯函数，无网络）。

覆盖：窗口过滤 / OCC 解析 / 墙（γ·OI 而非裸 OI）/ 份额分母（同类型）/ 名义敞口 /
gamma_flip 过零点（含恰好落在行权价、首个过零、无过零）/ put_call_ratio 边界 / 全部结构错误路径。
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pytest

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.gex import (
    CONTRACT_MULTIPLIER,
    WINDOW_DAYS,
    normalize_chain,
)

Payloads = Callable[[str], Mapping[str, Any]]

BASE_TIMESTAMP = "2026-12-18 12:06:16"
NVDA_PRICE = 141.0
DEFAULT_WINDOW = 45
WALL_150 = 150.0
WALL_130 = 130.0
WALL_110 = 110.0
WALL_100 = 100.0
CALL_150 = "NVDA270115C00150000"
CALL_160 = "NVDA270115C00160000"
PUT_120 = "NVDA270115P00120000"
PUT_200 = "NVDA270115P00200000"
FAR_CALL_150 = "NVDA270618C00150000"
WINDOW_ERROR = "45 天窗口"


def _chain(
    *options: Mapping[str, Any], price: float = NVDA_PRICE, symbol: str = "NVDA"
) -> dict[str, Any]:
    return {
        "timestamp": BASE_TIMESTAMP,
        "data": {
            "symbol": symbol,
            "current_price": price,
            "options": list(options),
        },
    }


def _option(code: str, *, gamma: float = 0.01, oi: float = 10.0) -> Mapping[str, Any]:
    return {"option": code, "gamma": gamma, "open_interest": oi}


def test_fixture_chain_is_normalised_to_contract(
    coinglass_payloads: Payloads,
) -> None:
    """金标 fixture（tests/fixtures/gex_nvda.json）逐字段归一化结果。"""
    result = normalize_chain(coinglass_payloads("gex_nvda.json"))

    assert result["price"] == pytest.approx(NVDA_PRICE)
    assert result["levels"] == [
        {
            "kind": "call_wall",
            "level": 150.0,
            "notional_usd": 48.0 * CONTRACT_MULTIPLIER * NVDA_PRICE,
            "open_interest_share": 0.6,
        },
        {
            "kind": "put_wall",
            "level": 120.0,
            "notional_usd": 20.0 * CONTRACT_MULTIPLIER * NVDA_PRICE,
            "open_interest_share": 0.4,
        },
    ]
    assert result["gamma_flip"] == pytest.approx(132.5)
    assert result["put_call_ratio"] == pytest.approx(0.625)


def test_far_expiry_contracts_are_filtered_out() -> None:
    """窗口外（>45 天）合约不算墙/翻转/比率：只剩它时必须报空窗口错。"""
    with pytest.raises(DataSourceError, match=WINDOW_ERROR):
        normalize_chain(_chain(_option(FAR_CALL_150, oi=999.0)))


def test_window_boundary_is_inclusive_and_customisable() -> None:
    """到期日恰好等于边界算「窗口内」；window_days 可改。"""
    payload = _chain(_option(FAR_CALL_150, oi=5.0))

    # 2026-12-18 + 183 天 = 2027-06-19 ≥ 2027-06-18 → 入窗
    result = normalize_chain(payload, window_days=183)

    assert result["levels"][0]["level"] == WALL_150
    assert result["put_call_ratio"] == 0.0


def test_default_window_constant_is_45_days() -> None:
    """默认窗口 45 天是契约的一部分（改它必须有记录）。"""
    assert WINDOW_DAYS == DEFAULT_WINDOW


@pytest.mark.parametrize(
    "code",
    [
        "BADCODE",
        "NVDA27011C00150000",
        "NVDA270115X00150000",
        "nvda270115c00150000",
        "NVDA270115C0015000",
        123,
        None,
    ],
)
def test_bad_option_code_is_rejected(code: Any) -> None:
    """OCC 代码不合法（含非字符串）必须报错并指出字段路径。"""
    with pytest.raises(DataSourceError) as error:
        normalize_chain(_chain(_option(code)))

    message = str(error.value)
    assert "gex.data.options[0].option" in message


def test_empty_option_code_message_is_exact() -> None:
    """空串走「必须是非空字符串」而不是「不是合法 OCC 代码」（错误分类必须精确）。"""
    with pytest.raises(DataSourceError) as error:
        normalize_chain(_chain(_option("")))

    assert str(error.value) == "gex.data.options[0].option 必须是非空字符串"


def test_invalid_expiry_date_in_code_is_rejected() -> None:
    """OCC 代码里的月/日非法（如 13 月）必须报错（含精确字段路径）。"""
    with pytest.raises(DataSourceError) as error:
        normalize_chain(_chain(_option("NVDA261332C00150000")))

    assert str(error.value) == "gex.data.options[0].option 到期日不合法：261332"


@pytest.mark.parametrize("timestamp", [None, 20261218, "2026-12"])
def test_bad_timestamp_shape_is_exact(timestamp: Any) -> None:
    """时间戳缺失/非字符串/太短必须报同一条精确错误。"""
    with pytest.raises(DataSourceError) as error:
        normalize_chain(
            {
                "timestamp": timestamp,
                "data": {
                    "symbol": "NVDA",
                    "current_price": NVDA_PRICE,
                    "options": [],
                },
            }
        )

    assert str(error.value) == "gex.timestamp 必须是 YYYY-MM-DD ... 字符串"


def test_invalid_timestamp_date_is_exact() -> None:
    """日期本身非法（13 月）必须报精确错误（带原始时间戳）。"""
    with pytest.raises(DataSourceError) as error:
        normalize_chain(
            {
                "timestamp": "2026-13-01 12:00:00",
                "data": {
                    "symbol": "NVDA",
                    "current_price": NVDA_PRICE,
                    "options": [],
                },
            }
        )

    assert str(error.value) == "gex.timestamp 不是合法日期：2026-13-01 12:00:00"


def test_timestamp_of_exactly_ten_chars_is_accepted() -> None:
    """YYYY-MM-DD（10 字符、无时分秒）是合法时间戳（边界是 <10 才报错）。"""
    payload = {
        "timestamp": "2027-01-05",
        "data": {
            "symbol": "NVDA",
            "current_price": NVDA_PRICE,
            "options": [_option("NVDA270115C00150000", oi=48.0)],
        },
    }

    result = normalize_chain(payload)

    assert result["price"] == pytest.approx(NVDA_PRICE)


@pytest.mark.parametrize(
    ("price", "message"),
    [
        (0.0, "必须 > 0"),
        (-1.0, "必须 > 0"),
        ("141", "必须是数字"),
        (None, "必须是数字"),
        (True, "必须是数字"),
    ],
)
def test_price_validation(price: Any, message: str) -> None:
    """现价必须为正数字（bool 不算数字）——错误信息精确到整句。"""
    with pytest.raises(DataSourceError) as error:
        normalize_chain(_chain(_option(CALL_150), price=price))

    assert str(error.value) == f"gex.data.current_price {message}"


def test_price_equal_to_one_is_accepted() -> None:
    """1 美元的股票也是合法现价（边界是 <=0 才拒绝）。"""
    result = normalize_chain(_chain(_option(CALL_150, oi=48.0), price=1.0))

    assert result["price"] == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (None, "必须是数组"),
        ("bad", "必须是数组"),
        ({"option": CALL_150}, "必须是数组"),
        (["bad"], "必须是 JSON 对象"),
        ([{"gamma": 0.01, "open_interest": 1.0}], "option 必须是非空字符串"),
        ([{"option": CALL_150, "open_interest": 1.0}], "gamma 必须是数字"),
        (
            [{"option": CALL_150, "gamma": True, "open_interest": 1.0}],
            "gamma 必须是数字",
        ),
        ([{"option": CALL_150, "gamma": 0.01}], "open_interest 必须是数字"),
    ],
)
def test_options_shape_errors_are_structured(options: Any, message: str) -> None:
    """options 形态与逐合约字段错误必须报 gex.data.options 路径。"""
    payload: dict[str, Any] = {
        "timestamp": BASE_TIMESTAMP,
        "data": {"symbol": "NVDA", "current_price": NVDA_PRICE},
    }
    if options is not None:
        payload["data"]["options"] = options

    with pytest.raises(DataSourceError) as error:
        normalize_chain(payload)

    text = str(error.value)
    assert "gex.data.options" in text
    assert message in text


@pytest.mark.parametrize("options", [None, "bad", {"option": CALL_150}])
def test_options_not_list_message_is_exact(options: Any) -> None:
    """options 不是数组时整句精确（防止文案被改坏仍「子串通过」）。"""
    payload: dict[str, Any] = {
        "timestamp": BASE_TIMESTAMP,
        "data": {"symbol": "NVDA", "current_price": NVDA_PRICE, "options": options},
    }

    with pytest.raises(DataSourceError) as error:
        normalize_chain(payload)

    assert str(error.value) == "gex.data.options 必须是数组"


@pytest.mark.parametrize(
    ("field", "extra"),
    [
        ("gamma", {"gamma": -0.01, "open_interest": 1.0}),
        ("open_interest", {"gamma": 0.01, "open_interest": -1.0}),
    ],
)
def test_negative_gamma_or_open_interest_is_rejected(
    field: str, extra: Mapping[str, Any]
) -> None:
    """gamma / OI 为负必须报精确错误（负值让墙与份额失去意义）。"""
    with pytest.raises(DataSourceError) as error:
        normalize_chain(_chain({"option": CALL_150, **extra}))

    assert str(error.value) == f"gex.data.options[0].{field} 不能为负"


def test_far_expiry_before_near_does_not_stop_the_scan() -> None:
    """窗口外合约出现后仍要扫描后面的近月合约（过滤是 continue 不是 break）。"""
    payload = _chain(
        _option(FAR_CALL_150, gamma=0.01, oi=999.0),
        _option(CALL_150, gamma=0.01, oi=48.0),
    )

    result = normalize_chain(payload)

    assert result["levels"][0]["level"] == WALL_150
    assert result["levels"][0]["open_interest_share"] == pytest.approx(1.0)


def test_two_digit_month_in_expiry_is_parsed() -> None:
    """11 月（两位月份）不能只读成 1 月：差 10 个月必须被窗口过滤掉。"""
    payload = {
        "timestamp": "2027-01-01 12:00:00",
        "data": {
            "symbol": "NVDA",
            "current_price": NVDA_PRICE,
            "options": [_option("NVDA271115C00150000", oi=5.0)],
        },
    }

    with pytest.raises(DataSourceError, match=WINDOW_ERROR):
        normalize_chain(payload)


def test_put_call_ratio_keeps_fractional_side_open_interest() -> None:
    """call OI 小于 1 但大于 0 时仍要算 PCR（阈值是 >0 不是 >1）。"""
    payload = _chain(
        _option(CALL_150, gamma=0.01, oi=0.5),
        _option(PUT_120, gamma=0.01, oi=2.0),
    )

    result = normalize_chain(payload)

    assert result["put_call_ratio"] == pytest.approx(4.0)


def test_wall_weight_is_gamma_times_open_interest() -> None:
    """墙权重是 γ×OI（除法会选出错的行权价：这里乘法选 100、除法选 130）。"""
    payload = _chain(
        _option("NVDA270115C00100000", gamma=0.01, oi=100.0),
        _option("NVDA270115C00130000", gamma=0.02, oi=10.0),
    )

    result = normalize_chain(payload)

    assert result["levels"][0]["level"] == WALL_100


def test_duplicate_strike_contracts_are_summed() -> None:
    """同一行权价的多个合约要累加（墙权重与 flip 的 γ·OI 都是合计值）。"""
    payload = _chain(
        _option("NVDA270115P00100000", gamma=0.01, oi=10.0),
        _option("NVDA270115P00100000", gamma=0.01, oi=10.0),
        _option("NVDA270115C00120000", gamma=0.01, oi=25.0),
    )

    result = normalize_chain(payload)

    # put 合计 −0.2，call +0.25 ⇒ 100 + 20×0.2/0.25 = 116
    assert result["gamma_flip"] == pytest.approx(116.0)
    put_wall = next(item for item in result["levels"] if item["kind"] == "put_wall")
    assert put_wall["level"] == WALL_100
    assert put_wall["open_interest_share"] == pytest.approx(1.0)


def test_tiny_side_open_interest_still_builds_wall() -> None:
    """同类型总 OI 只有 1 张也必须打墙（边界是 >0 不是 >1）。"""
    result = normalize_chain(_chain(_option(CALL_150, gamma=0.01, oi=1.0)))

    assert result["levels"][0]["kind"] == "call_wall"
    assert result["levels"][0]["open_interest_share"] == pytest.approx(1.0)


def test_duplicate_strike_weights_are_summed_for_wall() -> None:
    """同行权价多合约的 γ·OI 必须累加后再比墙（漏累加会错选 130）。"""
    payload = _chain(
        _option("NVDA270115C00100000", gamma=0.01, oi=50.0),
        _option("NVDA270115C00100000", gamma=0.01, oi=50.0),
        _option("NVDA270115C00130000", gamma=0.02, oi=40.0),
    )

    result = normalize_chain(payload)

    wall = result["levels"][0]
    assert wall["level"] == WALL_100
    assert wall["open_interest_share"] == pytest.approx(100.0 / 140.0)


def test_root_with_digits_is_parsed() -> None:
    """卡 8-10：OCC 根允许字母数字（CBOE 实测有 `B1VDA...` 这类别名根）。"""
    payload = _chain(
        _option("B1VDA270115C00150000", gamma=0.01, oi=48.0), symbol="B1VDA"
    )

    result = normalize_chain(payload)

    assert result["levels"][0]["level"] == WALL_150


def test_other_root_contracts_are_filtered_out() -> None:
    """卡 8-10：同文件混多根时只取 data.symbol 根（`B1VDA` 不参与墙/份额/PCR）。"""
    payload = _chain(
        _option(CALL_150, gamma=0.01, oi=48.0),
        _option("B1VDA270115C00150000", gamma=0.02, oi=777.0),
    )

    result = normalize_chain(payload)

    assert result["levels"][0]["level"] == WALL_150
    assert result["levels"][0]["open_interest_share"] == pytest.approx(1.0)
    assert result["put_call_ratio"] == 0.0


def test_alias_root_before_primary_root_does_not_stop_scan() -> None:
    """别名根出现在前面时只能跳过该条（continue），不能提前结束扫描（break）。"""
    payload = _chain(
        _option("B1VDA270115C00150000", gamma=0.02, oi=777.0),
        _option(CALL_150, gamma=0.01, oi=48.0),
    )

    result = normalize_chain(payload)

    assert result["levels"][0]["level"] == WALL_150
    assert result["levels"][0]["open_interest_share"] == pytest.approx(1.0)


def test_fixture_alias_root_is_ignored(coinglass_payloads: Payloads) -> None:
    """金标 fixture 里的 `B1VDA` 别名根（OI 777）不得污染 NVDA 的墙与 PCR。"""
    result = normalize_chain(coinglass_payloads("gex_nvda.json"))

    assert result["put_call_ratio"] == pytest.approx(0.625)
    assert result["levels"][0]["open_interest_share"] == pytest.approx(0.6)
    assert result["levels"][1]["open_interest_share"] == pytest.approx(0.4)


def test_leading_digit_root_is_rejected() -> None:
    """根必须以字母开头（OCC 规范）：数字开头的代码不是合法 OCC。"""
    with pytest.raises(DataSourceError) as error:
        normalize_chain(_chain(_option("1VDA270115C00150000")))

    assert (
        str(error.value)
        == "gex.data.options[0].option 不是合法 OCC 代码：1VDA270115C00150000"
    )


@pytest.mark.parametrize("symbol", [None, "", 123, True])
def test_bad_symbol_is_rejected(symbol: Any) -> None:
    """data.symbol 缺失/空/非字符串必须精确报错（根过滤的依据不能猜）。"""
    payload: dict[str, Any] = {
        "timestamp": BASE_TIMESTAMP,
        "data": {
            "symbol": symbol,
            "current_price": NVDA_PRICE,
            "options": [_option(CALL_150, oi=48.0)],
        },
    }

    with pytest.raises(DataSourceError) as error:
        normalize_chain(payload)

    assert str(error.value) == "gex.data.symbol 必须是非空字符串"


def test_missing_symbol_is_rejected() -> None:
    """data 里根本没有 symbol 键同样必须报错（不静默跳过根过滤）。"""
    payload: dict[str, Any] = {
        "timestamp": BASE_TIMESTAMP,
        "data": {
            "current_price": NVDA_PRICE,
            "options": [_option(CALL_150, oi=48.0)],
        },
    }

    with pytest.raises(DataSourceError) as error:
        normalize_chain(payload)

    assert str(error.value) == "gex.data.symbol 必须是非空字符串"


def test_expiry_equal_to_horizon_is_kept() -> None:
    """到期日恰好等于窗口边界必须保留（过滤条件是严格大于）。"""
    payload = _chain(_option(FAR_CALL_150, oi=5.0))

    result = normalize_chain(payload, window_days=182)

    assert result["levels"][0]["level"] == WALL_150


def test_expiry_one_day_inside_horizon_is_dropped() -> None:
    """差一天出界就必须被过滤（边界不是「差不多」）。"""
    payload = _chain(_option(FAR_CALL_150, oi=5.0))

    with pytest.raises(DataSourceError, match="181 天窗口"):
        normalize_chain(payload, window_days=181)


def test_calls_only_chain_has_no_put_side() -> None:
    """只有 call：打完 call 墙、put_call_ratio=0.0、无过零点 ⇒ gamma_flip=None。"""
    result = normalize_chain(_chain(_option(CALL_150, gamma=0.01, oi=48.0)))

    assert result["levels"] == [
        {
            "kind": "call_wall",
            "level": 150.0,
            "notional_usd": 48.0 * CONTRACT_MULTIPLIER * NVDA_PRICE,
            "open_interest_share": 1.0,
        }
    ]
    assert result["put_call_ratio"] == 0.0
    assert result["gamma_flip"] is None


def test_puts_only_chain_has_no_call_side() -> None:
    """只有 put：put_call_ratio=None（分母为 0）、只有 put 墙、无过零点。"""
    result = normalize_chain(_chain(_option(PUT_120, gamma=0.01, oi=20.0)))

    assert result["levels"] == [
        {
            "kind": "put_wall",
            "level": 120.0,
            "notional_usd": 20.0 * CONTRACT_MULTIPLIER * NVDA_PRICE,
            "open_interest_share": 1.0,
        }
    ]
    assert result["put_call_ratio"] is None
    assert result["gamma_flip"] is None


def test_gamma_flip_lands_exactly_on_strike_when_cumulative_hits_zero() -> None:
    """累计净 γ 恰好在行权价归零：翻转位就是该行权价。"""
    payload = _chain(
        _option("NVDA270115P00100000", gamma=0.01, oi=10.0),
        _option("NVDA270115C00120000", gamma=0.01, oi=10.0),
    )

    assert normalize_chain(payload)["gamma_flip"] == pytest.approx(120.0)


def test_gamma_flip_returns_first_zero_crossing() -> None:
    """多次过零只取首个「由负转非负」（100→120 区间，插值得 110）。"""
    payload = _chain(
        _option("NVDA270115P00100000", gamma=0.01, oi=10.0),
        _option("NVDA270115C00120000", gamma=0.01, oi=20.0),
        _option("NVDA270115P00140000", gamma=0.01, oi=10.0),
    )

    result = normalize_chain(payload)

    assert result["gamma_flip"] == pytest.approx(110.0)


def test_gamma_flip_stays_none_when_net_gamma_never_turns_positive() -> None:
    """净 γ 始终为负（put 主导）时不得硬造翻转位。"""
    payload = _chain(
        _option("NVDA270115P00100000", gamma=0.02, oi=50.0),
        _option("NVDA270115C00120000", gamma=0.01, oi=10.0),
    )

    assert normalize_chain(payload)["gamma_flip"] is None


def test_wall_uses_gamma_weight_not_raw_open_interest() -> None:
    """墙按 γ·OI 选：OI 更小但 γ 更大的行权价胜出。"""
    payload = _chain(
        _option("NVDA270115C00100000", gamma=0.001, oi=100.0),
        _option("NVDA270115C00130000", gamma=0.05, oi=10.0),
    )

    result = normalize_chain(payload)

    wall = result["levels"][0]
    assert wall["level"] == WALL_130
    assert wall["open_interest_share"] == pytest.approx(10.0 / 110.0)


def test_wall_share_denominator_is_same_kind_total() -> None:
    """份额分母是同类型总 OI（put 的 OI 不稀释 call 墙的集中度）。"""
    payload = _chain(
        _option(CALL_150, gamma=0.01, oi=30.0),
        _option(PUT_120, gamma=0.01, oi=70.0),
    )

    result = normalize_chain(payload)

    call_wall = next(item for item in result["levels"] if item["kind"] == "call_wall")
    assert call_wall["open_interest_share"] == pytest.approx(1.0)
    assert result["put_call_ratio"] == pytest.approx(70.0 / 30.0)


def test_all_zero_gamma_yields_no_walls() -> None:
    """γ 全为 0：没有可用的 Gamma 墙（不按纯 OI 硬打墙）。"""
    payload = _chain(
        _option(CALL_150, gamma=0.0, oi=48.0),
        _option(PUT_120, gamma=0.0, oi=20.0),
    )

    result = normalize_chain(payload)

    assert result["levels"] == []
    assert result["gamma_flip"] is None
    assert result["put_call_ratio"] == pytest.approx(20.0 / 48.0)


def test_wall_tie_picks_the_lower_strike() -> None:
    """γ·OI 打平取较低行权价（顺序确定，保证快照可复现）。"""
    payload = _chain(
        _option("NVDA270115C00130000", gamma=0.01, oi=10.0),
        _option("NVDA270115C00110000", gamma=0.01, oi=10.0),
    )

    result = normalize_chain(payload)

    assert result["levels"][0]["level"] == WALL_110


def test_strike_scale_supports_fractional_strikes() -> None:
    """千分位行权价（如 141.5）不能被截断成整数。"""
    payload = _chain(_option("NVDA270115C00141500", gamma=0.01, oi=10.0))

    result = normalize_chain(payload)

    assert result["levels"][0]["level"] == pytest.approx(141.5)


# —— 卡 8-15：data.iv30（30 天 IV，百分点）——————————————————————————


def test_missing_data_section_message_is_exact() -> None:
    """缺 ``data`` 段：错误信息必须带 ``gex.data`` 前缀（section 名不能被丢 / 改大小写）。"""
    with pytest.raises(DataSourceError) as error:
        normalize_chain({"timestamp": BASE_TIMESTAMP, "data": None})

    assert str(error.value) == "gex.data 必须是 JSON 对象"


def test_iv30_is_carried_from_payload(coinglass_payloads: Payloads) -> None:
    """fixture 的 0.58 与真网样例的 50.497（百分点）都原样带出。"""
    fixture = normalize_chain(coinglass_payloads("gex_nvda.json"))
    assert fixture["iv30"] == pytest.approx(0.58)
    payload = _chain(_option(CALL_150))
    payload["data"]["iv30"] = 50.497

    assert normalize_chain(payload)["iv30"] == pytest.approx(50.497)


def test_missing_iv30_is_none() -> None:
    """载荷没有 iv30 → None（不拿 0 冒充「无波动」）。"""
    assert normalize_chain(_chain(_option(CALL_150)))["iv30"] is None


def test_zero_iv30_is_accepted() -> None:
    """iv30 = 0.0 是合法数值（不是「缺失」）——不能因为 falsy 就被当成 None。"""
    payload = _chain(_option(CALL_150))
    payload["data"]["iv30"] = 0.0

    assert normalize_chain(payload)["iv30"] == pytest.approx(0.0)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("50", "gex.data.iv30 必须是数字"),
        (True, "gex.data.iv30 必须是数字"),
        (-0.5, "gex.data.iv30 不能为负"),
    ],
)
def test_bad_iv30_is_rejected(value: Any, message: str) -> None:
    """非数（含 bool）/ 负 iv30 必须报精确错误。"""
    payload = _chain(_option(CALL_150))
    payload["data"]["iv30"] = value

    with pytest.raises(DataSourceError) as error:
        normalize_chain(payload)

    assert str(error.value) == message
