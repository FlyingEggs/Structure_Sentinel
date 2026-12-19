"""GEX 客户端（卡 8-9）：CBOE 官方延迟期权链 → 归一化 GEX 数据段。

真源：``https://cdn.cboe.com/api/global/delayed_quotes/options/{SYMBOL}.json``
（免费、无 key、延迟约 15 分钟；**必须带浏览器 ``User-Agent`` 与 ``Referer``**，
缺任一项 CBOE 回 403——卡 8-8b 的"不可达"其实是缺少请求头）。

输出沿用卡 4-5 的既有契约（消费方 ``us_stock`` 零改动）：
``price`` / ``levels[]``（``kind``/``level``/``notional_usd``/``open_interest_share``）/
``gamma_flip`` / ``put_call_ratio``；**卡 8-15** 追加 ``iv30``（CBOE 的 30 天隐含波动率，
**百分点单位**：50.5 = 50.5%；缺失 → ``None``，非数/负 → 报错）。
真源不提供的 ``iv_percentile`` / ``net_buy_ratio`` / ``volume_change_pct`` 不输出（消费方读为 ``None``）——
``iv_percentile`` 由 ``us_stock`` 用本地滚动历史自算（卡 8-15）。

口径（卡 8-9 裁决 D1/D2/D3/D6；卡 8-10 补：别名根过滤）：
- **窗口**：到期日 ≤ 载荷 ``timestamp`` 日起 ``window_days``（默认 45）个自然日；
- **根过滤**：CBOE 同一文件会混多个根（实测 NVDA 链含 ``NVDA`` 4,490 条 + ``B1VDA`` 1,038 条别名根），
  OCC 根允许字母数字（``B1VDA``），但**只保留根 == ``data.symbol``** 的合约；
- **墙**：call / put 各自「γ × OI」最大的行权价（不是裸 OI）；权重全 ≤ 0 时不打墙；
- **``open_interest_share``**：该墙 OI ÷ **同类型**（call 或 put）窗口内总 OI；
- **``notional_usd``**：该墙 OI × 100 × 现价（名义敞口）；
- **``put_call_ratio``**：窗口内 put OI 合计 ÷ call OI 合计（call 合计为 0 → ``None``）；
- **``gamma_flip``（静态链估算）**：按行权价升序累加 ``net = Σcall(γ·OI) − Σput(γ·OI)``，
  取首个「由负转非负」的相邻区间做线性插值；无过零 → ``None``。
  假设：dealer 卖 put / 买 call（call 正、put 负）、``r = q = 0``、直接用链内 ``gamma``
  （**不是** BS 重定价网格——那属模型估算，留后续卡）。
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Literal

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTransport

DEFAULT_BASE_URL = "https://cdn.cboe.com/api/global/delayed_quotes/options"
DEFAULT_ATTEMPTS = 3
WINDOW_DAYS = 45
CONTRACT_MULTIPLIER = 100
TWO_DIGIT_YEAR_PIVOT = 2000
STRIKE_SCALE = 1000.0
TIMESTAMP_LENGTH = 10
DATE_LENGTH = 10
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
# 缺 Referer 或缺浏览器 UA 都会被 CBOE 判成脚本 → 403（卡 8-8b 教训）
REQUEST_HEADERS: dict[str, str] = {
    "Accept": "application/json",
    "User-Agent": BROWSER_USER_AGENT,
    "Referer": "https://www.cboe.com/",
}
# 卡 8-10：CBOE 的 OCC 根允许字母数字（实测有 `B1VDA...` 这类别名根），且必须以字母开头
OCC_PATTERN = re.compile(r"^([A-Z][A-Z0-9]*)(\d{6})([CP])(\d{8})$")
OptionKind = Literal["call", "put"]


@dataclass(frozen=True, slots=True)
class ChainContract:
    """窗口内一个合约的最小子集（只留墙/翻转/比率需要的字段）。"""

    strike: float
    kind: OptionKind
    gamma: float
    open_interest: float


class GexClient(DataSourceBase):
    """CBOE 延迟期权链客户端（返回归一化后的 ``data`` 段）。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        base_url: str = DEFAULT_BASE_URL,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = 0.0,
        window_days: int = WINDOW_DAYS,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._base_url = base_url
        self._window_days = window_days

    def fetch(self, symbol: str) -> Mapping[str, Any]:
        """取回某标的的 GEX 数据段（``data``）。"""
        payload = self.get_json(
            f"{self._base_url}/{symbol.upper()}.json",
            params={},
            headers=REQUEST_HEADERS,
        )
        return normalize_chain(payload, window_days=self._window_days)


def normalize_chain(
    payload: Mapping[str, Any], *, window_days: int = WINDOW_DAYS
) -> Mapping[str, Any]:
    """把 CBOE 期权链载荷归一化成 GEX 契约数据段（见模块 docstring 的口径）。"""
    data = _data_of(payload, "gex")
    price = _require_number(data, "current_price", "gex.data")
    if price <= 0.0:
        raise DataSourceError("gex.data.current_price 必须 > 0")
    horizon = _reference_date(payload) + timedelta(days=window_days)
    symbol = _require_str(data, "symbol", "gex.data")
    options = data.get("options")
    if not isinstance(options, list):
        raise DataSourceError("gex.data.options 必须是数组")
    contracts = _window_contracts(options, horizon, symbol)
    if not contracts:
        raise DataSourceError(f"gex.data.options 在 {window_days} 天窗口内没有可用合约")
    return _summary(contracts, price, _optional_iv(data))


def _reference_date(payload: Mapping[str, Any]) -> date:
    timestamp = payload.get("timestamp")
    if not isinstance(timestamp, str) or len(timestamp) < TIMESTAMP_LENGTH:
        raise DataSourceError("gex.timestamp 必须是 YYYY-MM-DD ... 字符串")
    try:
        return date.fromisoformat(timestamp[:DATE_LENGTH])
    except ValueError as error:
        raise DataSourceError(f"gex.timestamp 不是合法日期：{timestamp}") from error


def _window_contracts(
    options: list[Any], horizon: date, symbol: str
) -> tuple[ChainContract, ...]:
    contracts: list[ChainContract] = []
    for index, item in enumerate(options):
        where = f"gex.data.options[{index}]"
        mapping = _as_mapping(item, where)
        code = _require_str(mapping, "option", where)
        match = OCC_PATTERN.match(code)
        if match is None:
            raise DataSourceError(f"{where}.option 不是合法 OCC 代码：{code}")
        if match.group(1) != symbol:
            continue
        if _expiry_of(match.group(2), where) > horizon:
            continue
        contracts.append(
            ChainContract(
                strike=int(match.group(4)) / STRIKE_SCALE,
                kind="call" if match.group(3) == "C" else "put",
                gamma=_require_non_negative(mapping, "gamma", where),
                open_interest=_require_non_negative(mapping, "open_interest", where),
            )
        )
    return tuple(contracts)


def _expiry_of(digits: str, where: str) -> date:
    try:
        return date(
            TWO_DIGIT_YEAR_PIVOT + int(digits[:2]),
            int(digits[2:4]),
            int(digits[4:6]),
        )
    except ValueError as error:
        raise DataSourceError(f"{where}.option 到期日不合法：{digits}") from error


def _summary(
    contracts: tuple[ChainContract, ...], price: float, iv30: float | None
) -> Mapping[str, Any]:
    call_oi = _side_oi(contracts, "call")
    put_oi = _side_oi(contracts, "put")
    walls = (
        _wall(contracts, "call", call_oi, price),
        _wall(contracts, "put", put_oi, price),
    )
    return {
        "price": price,
        "levels": [item for item in walls if item is not None],
        "gamma_flip": _gamma_flip(contracts),
        "put_call_ratio": put_oi / call_oi if call_oi > 0.0 else None,
        "iv30": iv30,
    }


def _side_oi(contracts: tuple[ChainContract, ...], kind: OptionKind) -> float:
    return sum(
        contract.open_interest for contract in contracts if contract.kind == kind
    )


def _wall(
    contracts: tuple[ChainContract, ...],
    kind: OptionKind,
    side_oi: float,
    price: float,
) -> Mapping[str, Any] | None:
    weights: dict[float, float] = {}
    for contract in contracts:
        if contract.kind != kind:
            continue
        weight = contract.gamma * contract.open_interest
        weights[contract.strike] = weights.get(contract.strike, 0.0) + weight
    if not weights:
        return None
    strike = max(sorted(weights), key=lambda item: weights[item])
    if weights[strike] <= 0.0:
        return None
    oi_at_strike = sum(
        contract.open_interest
        for contract in contracts
        if contract.kind == kind and contract.strike == strike
    )
    return {
        "kind": f"{kind}_wall",
        "level": strike,
        "notional_usd": oi_at_strike * CONTRACT_MULTIPLIER * price,
        "open_interest_share": oi_at_strike / side_oi,
    }


def _gamma_flip(contracts: tuple[ChainContract, ...]) -> float | None:
    net_by_strike: dict[float, float] = {}
    for contract in contracts:
        signed = contract.gamma * contract.open_interest
        if contract.kind != "call":
            signed = -signed
        net_by_strike[contract.strike] = (
            net_by_strike.get(contract.strike, 0.0) + signed
        )
    cumulative = 0.0
    prior_strike: float | None = None
    for strike in sorted(net_by_strike):
        before = cumulative
        cumulative += net_by_strike[strike]
        if prior_strike is not None and before < 0.0 <= cumulative:
            gap = cumulative - before
            return prior_strike + (strike - prior_strike) * (-before) / gap
        prior_strike = strike
    return None


def _data_of(payload: Mapping[str, Any], section: str) -> Mapping[str, Any]:
    return _as_mapping(payload.get("data"), f"{section}.data")


def _as_mapping(item: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(item, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    return item


def _require_number(mapping: Mapping[str, Any], key: str, where: str) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataSourceError(f"{where}.{key} 必须是数字")
    return float(value)


def _optional_iv(data: Mapping[str, Any]) -> float | None:
    """CBOE ``data.iv30``（30 天 IV，百分点）：缺失 → ``None``；非数 / 负 → 报错（不猜）。"""
    value = data.get("iv30")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataSourceError("gex.data.iv30 必须是数字")
    if value < 0.0:
        raise DataSourceError("gex.data.iv30 不能为负")
    return float(value)


def _require_non_negative(mapping: Mapping[str, Any], key: str, where: str) -> float:
    """gamma / open_interest 不能为负（负值会让墙/份额口径失去意义）。"""
    value = _require_number(mapping, key, where)
    if value < 0.0:
        raise DataSourceError(f"{where}.{key} 不能为负")
    return value


def _require_str(mapping: Mapping[str, Any], key: str, where: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or value == "":
        raise DataSourceError(f"{where}.{key} 必须是非空字符串")
    return value
