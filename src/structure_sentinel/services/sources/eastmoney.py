"""商品期货席位（龙虎榜）客户端（卡 9-43）：**新浪** `contracts` + `positions` 两级取数。

口径（本机实测 2026-12-23）：

1. 品种 → 新浪 `mark`（`SYMBOL_MARKS` 静态表，逐条来自 `qihuohangqing.js` 实测；
   注意中文名不等于品种简称：**MA → 郑醇 `zc_qh`**、HC → 热轧卷板 `rzjb_qh`、AL → 沪铝 `lv_qh`）；
2. `getHQFuturesData?node={mark}` 取全合约（含 `position` 持仓量）→ **持仓量最大且非连续** = 主力合约；
3. `vFutures_Positions_cjcc.php?t_breed={主力合约}&t_date={YYYY-MM-DD}` → `seats[]`
   （复用 `sina_positions` 的 HTML 解析：`name` / `net_long_change` / `net_short_change` / `top_share`）。

任一步失败 → ``DataSourceError``（上层 `commodity._seats` 会降级为「无席位」，不填 0）。
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any, cast

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.base import DataSourceBase
from structure_sentinel.services.sources.http import HttpTextTransport, HttpTransport
from structure_sentinel.services.sources.sina_contracts import (
    ContractQuote,
    SinaContractsClient,
    SinaContractsTransport,
)
from structure_sentinel.services.sources.sina_positions import SinaPositionsClient

DEFAULT_ATTEMPTS = 3
DEFAULT_CACHE_TTL_S = 0.0
WHERE = "eastmoney"
CONTINUOUS_SUFFIX = "0"
LENGTH_DATE = 8
DATE_FALLBACK_DAYS = 2
# 品种代码 → 新浪 mark（2026-12-23 实测 qihuohangqing.js，93 条里逐个核到 19 个）。
# **聚丙烯 PP 在 marks 里没核到** ⇒ 不列（该品种降级「无席位」）。
SYMBOL_MARKS: dict[str, str] = {
    "RB": "lwg_qh",  # 螺纹钢
    "HC": "rzjb_qh",  # 热轧卷板
    "AG": "by_qh",  # 白银
    "AL": "lv_qh",  # 沪铝
    "CU": "tong_qh",  # 沪铜
    "MA": "zc_qh",  # 郑醇（甲醇）
    "TA": "pta_qh",  # PTA
    "SA": "cj_qh",  # 纯碱
    "FG": "bl_qh",  # 玻璃
    "CF": "mh_qh",  # 棉花
    "SR": "bst_qh",  # 白糖
    "OI": "czy_qh",  # 菜油
    "UR": "ns_qh",  # 尿素
    "V": "pvc_qh",  # PVC
    "EG": "yec_qh",  # 乙二醇
    "I": "tks_qh",  # 铁矿石
    "JM": "jm_qh",  # 焦煤
    "LH": "lh_qh",  # 生猪
    "M": "dp_qh",  # 豆粕
}


class EastmoneyClient(DataSourceBase):
    """商品期货席位（龙虎榜）：新浪全合约 → 主力合约 → 该合约的会员持仓排名。"""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        attempts: int = DEFAULT_ATTEMPTS,
        cache_ttl_s: float = DEFAULT_CACHE_TTL_S,
    ) -> None:
        super().__init__(transport, attempts=attempts, cache_ttl_s=cache_ttl_s)
        self._transport = transport

    def fetch(self, symbol: str, *, trade_date: str | None = None) -> Mapping[str, Any]:
        """取回某品种的席位（``seats[]`` 形状，与 `sina_positions` 一致）。

        实测（2026-12-23）：**当天**的持仓页还没有数据行（交易所当晚才发布）⇒ 从 `trade_date`
        往回最多 `DATE_FALLBACK_DAYS` 天找最近一个有数据的交易日，都拿不到才抛。
        """
        contract = self.main_contract(symbol)
        day = compact_date(trade_date)
        client = SinaPositionsClient(cast(HttpTextTransport, self._transport))
        last: DataSourceError | None = None
        for offset in range(DATE_FALLBACK_DAYS + 1):
            seats = _try_seats(client, contract, shift_date(day, offset))
            if seats is not None:
                return seats
            last = DataSourceError(f"{WHERE}.seats 取不到：{contract}")
        raise last if last is not None else DataSourceError(f"{WHERE}.seats 取不到")

    def main_contract(self, symbol: str) -> str:
        """主力合约 = 持仓量最大的**具体月份**合约（排除 `RB0` 这类连续合约）。"""
        code = symbol.strip().upper()
        mark = SYMBOL_MARKS.get(code)
        if mark is None:
            raise DataSourceError(f"{WHERE}.mark 未登记的品种：{code}")
        contracts = SinaContractsClient(
            cast(SinaContractsTransport, self._transport)
        ).fetch_contracts(mark)
        return _main_contract(contracts, code)


def _try_seats(
    client: SinaPositionsClient, contract: str, day: str
) -> Mapping[str, Any] | None:
    """取某日席位；当天还没发布（表无数据行）等失败 → ``None``（交给上层换日期）。"""
    try:
        return client.fetch(contract, day)
    except DataSourceError:
        return None


def shift_date(day: str, days: int) -> str:
    """``YYYYMMDD`` 往回挪 ``days`` 天（席位页当天常还没发布）。"""
    parsed = date(int(day[:4]), int(day[4:6]), int(day[6:8]))
    return (parsed - timedelta(days=days)).strftime("%Y%m%d")


def compact_date(trade_date: str | None) -> str:
    """``2026-12-23`` → ``20261223``；缺/格式不对 → ``DataSourceError``（不猜日期）。"""
    digits = (trade_date or "").replace("-", "").strip()
    if len(digits) != LENGTH_DATE or not digits.isdigit():
        raise DataSourceError(f"{WHERE}.trade_date 非法交易日：{trade_date!r}")
    return digits


def _main_contract(contracts: tuple[ContractQuote, ...], code: str) -> str:
    dated = [
        item
        for item in contracts
        if item.symbol.upper().startswith(code)
        and not item.symbol.upper().endswith(CONTINUOUS_SUFFIX)
    ]
    if not dated:
        raise DataSourceError(f"{WHERE}.contracts 找不到 {code} 的月份合约")
    return max(dated, key=lambda item: item.position).symbol


__all__: list[str] = [
    "SYMBOL_MARKS",
    "EastmoneyClient",
    "compact_date",
]
