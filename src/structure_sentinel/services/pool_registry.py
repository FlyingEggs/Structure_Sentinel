"""品种池注册表纯函数层（卡 9-29）：三类来源选择 / 映射 / 组装 / 契约自检 / 摘要渲染。

职责边界（本模块**零 I/O**、不取当前时间、不发请求）：

- ``crypto``：CoinLore 市值榜（``market_cap_usd`` 降序）→ 剔除稳定币 / 包装品 → 必须是 Binance 现货
  ``status=TRADING`` 的 ``<BASE>USDT``（卡 8-2 口径）→ 前 ``top`` 个；**筛选单点住在这里**
  （名单 ``STABLE_BASES`` / ``WRAPPER_SYMBOLS`` 在 ``services/sources/crypto_universe.py``），
  ``scripts/scan_spot_market.py`` 复用同一函数（卡 9-29 D2）；
- ``us``：东财 ``UsRankRow(symbol, market)`` → ``PoolEntry("us", symbol, market)``，``market`` 直接取 ``f13``
  （105/106/107；不在集合里的行跳过并计数，**不猜、不映射**）；
- ``commodity``：新浪期货**根代码**（``RB``，非 ``RB0``；9-28 的 provider 自己补 ``0``）；
- 组装：``build_pool`` 产出 9-28 D1 的池 JSON，写前用 ``bars_pool.parse_pool`` 自检（不合格抛错，不写文件）。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.bars_pool import US_MARKETS, PoolEntry, parse_pool
from structure_sentinel.services.sources.crypto_universe import (
    STABLE_BASES,
    WRAPPER_SYMBOLS,
)
from structure_sentinel.services.sources.eastmoney_us import UsRankRow

WHERE = "pool_registry"
POOL_VERSION = 1
DEFAULT_CRYPTO_TOP = 10
# 卡 9-32：us 200 → 50；卡 9-50：50 → **20**（用户 2026-12-25 拍板：只看「美股前 20 + 金银 + 原油 +
# 国内商品 20 + 币圈前 10」；注册表 90 保留备用，日报默认范围见 `services/universe.py`）
DEFAULT_US_TOP = 20
DEFAULT_COMMODITY_TOP = 20
QUOTE_ASSET = "USDT"
DASH = "-"
DAY_LENGTH = 10
EMPTY = "（无）"
US_PREVIEW = 5
ASSET_CRYPTO = "crypto"
ASSET_US = "us"
ASSET_COMMODITY = "commodity"

# `STABLE_BASES` / `WRAPPER_SYMBOLS` 单点住在 `services/sources/crypto_universe.py`（卡 9-29）：
# 架构测试禁止 services 顶层出现品种名，而这两个名单天然含品种代号子串（包装品名字里带主币代号）；
# 本模块从那里 import 并继续对外导出，`scan_spot_market` / `build_pool` 用同一份。

POOL_NOTES: tuple[str, ...] = (
    "口径：crypto = CoinLore 市值降序 + 剔除稳定币/包装品 + Binance exchangeInfo(TRADING/USDT) 取前 10；"
    "us = 东财市值排名前 20（market 取 f13，105/106/107；卡 9-50 由 50 缩到 20）；"
    "commodity = 新浪期货根代码（9-19 的 20 日均 OI/量 ≥ 10 万 Top-20）。",
    "池只决定「看哪些品种」，不代表任何方向或买卖建议；单品种失败/被跳过不阻断整池。",
    "待观察池，不是已验证策略（7-x 默认阈值在加密 1h 回测 FAIL，PF 1.17）。",
)


@dataclass(frozen=True, slots=True)
class Selection:
    """一类资产的入选结果 + 检查时被跳过的行数（``us`` 用）。"""

    entries: tuple[PoolEntry, ...]
    skipped: int = 0


def crypto_candidates(
    market_caps: Sequence[tuple[str, float]],
    trading_symbols: frozenset[str],
    *,
    top: int,
) -> tuple[tuple[str, float], ...]:
    """市值降序 → 剔除稳定币/包装品 → ``<BASE>USDT`` 必须在 ``trading_symbols`` → 取前 ``top``。"""
    if top < 1:
        raise SnapshotValidationError(f"{WHERE}.top", "top 必须 ≥ 1")
    selected: list[tuple[str, float]] = []
    for base, market_cap in sorted(market_caps, key=lambda item: item[1], reverse=True):
        if base in STABLE_BASES or base in WRAPPER_SYMBOLS:
            continue
        if f"{base}{QUOTE_ASSET}" not in trading_symbols:
            continue
        selected.append((base, market_cap))
        if len(selected) >= top:
            break
    return tuple(selected)


def crypto_entries(candidates: Sequence[tuple[str, float]]) -> tuple[PoolEntry, ...]:
    """``(base, market_cap)`` → ``PoolEntry(crypto, "<BASE>USDT")``（保持顺序、去重、base 不能为空）。"""
    entries: list[PoolEntry] = []
    seen: set[str] = set()
    for base, _market_cap in candidates:
        code = base.strip().upper()
        if not code:
            raise SnapshotValidationError(f"{WHERE}.crypto", "base 不能为空")
        symbol = f"{code}{QUOTE_ASSET}"
        if symbol in seen:
            continue
        seen.add(symbol)
        entries.append(PoolEntry(asset=ASSET_CRYPTO, symbol=symbol))
    return tuple(entries)


def us_selection(rankings: Sequence[UsRankRow], *, top: int) -> Selection:
    """东财排名 → ``PoolEntry(us, symbol, market)``；非法 market / 空 symbol / 重复 → 跳过并计数。"""
    if top < 1:
        raise SnapshotValidationError(f"{WHERE}.top", "top 必须 ≥ 1")
    entries: list[PoolEntry] = []
    seen: set[str] = set()
    skipped = 0
    for row in rankings:
        if len(entries) >= top:
            break
        symbol = row.symbol.strip().upper()
        if not symbol or row.market not in US_MARKETS or symbol in seen:
            skipped += 1
            continue
        seen.add(symbol)
        entries.append(PoolEntry(asset=ASSET_US, symbol=symbol, market=row.market))
    return Selection(entries=tuple(entries), skipped=skipped)


def commodity_entries(codes: Sequence[str]) -> tuple[PoolEntry, ...]:
    """根代码列表 → ``PoolEntry(commodity, "<CODE>")``（大写去空白、去重、空代码报错）。"""
    entries: list[PoolEntry] = []
    seen: set[str] = set()
    for code in codes:
        text = code.strip().upper()
        if not text:
            raise SnapshotValidationError(f"{WHERE}.commodity", "code 不能为空")
        if text in seen:
            continue
        seen.add(text)
        entries.append(PoolEntry(asset=ASSET_COMMODITY, symbol=text))
    return tuple(entries)


def build_pool(
    *,
    crypto: Sequence[PoolEntry],
    us: Sequence[PoolEntry],
    commodity: Sequence[PoolEntry],
    generated_at: str,
) -> dict[str, object]:
    """组装 9-28 D1 的池 JSON（空类不写键），写前用 ``bars_pool.parse_pool`` 自检。"""
    assets: dict[str, list[dict[str, object]]] = {}
    _put(assets, ASSET_CRYPTO, crypto)
    _put(assets, ASSET_US, us)
    _put(assets, ASSET_COMMODITY, commodity)
    if not assets:
        raise SnapshotValidationError(f"{WHERE}.pool", "三类都为空：不生成空池")
    payload: dict[str, object] = {
        "version": POOL_VERSION,
        "generated_at": generated_at,
        "assets": assets,
    }
    parse_pool(payload)
    return payload


def _put(
    assets: dict[str, list[dict[str, object]]], asset: str, entries: Sequence[PoolEntry]
) -> None:
    """把一类条目放进 ``assets``（空类不写键）；条目资产类不符 → 报错（不静默混入）。"""
    rows: list[dict[str, object]] = []
    for entry in entries:
        if entry.asset != asset:
            raise SnapshotValidationError(
                f"{WHERE}.assets.{asset}", f"资产类不符：{entry.asset}"
            )
        if asset == ASSET_US:
            rows.append({"symbol": entry.symbol, "market": entry.market})
        else:
            rows.append({"symbol": entry.symbol})
    if rows:
        assets[asset] = rows


def pool_counts(pool: Mapping[str, object]) -> dict[str, int]:
    """从池 JSON 数每类条数（缺省键 → 0；形状不对 → 报错）。"""
    assets = pool.get("assets")
    if not isinstance(assets, Mapping):
        raise SnapshotValidationError(f"{WHERE}.assets", "assets 必须是 JSON 对象")
    counts: dict[str, int] = {}
    for asset in (ASSET_CRYPTO, ASSET_US, ASSET_COMMODITY):
        rows = assets.get(asset)
        if rows is None:
            counts[asset] = 0
            continue
        if not isinstance(rows, list):
            raise SnapshotValidationError(f"{WHERE}.assets.{asset}", "必须是数组")
        counts[asset] = len(rows)
    return counts


def render_markdown(  # noqa: PLR0913  # reason: 摘要要池本体 + 生成时间 + 三类请求数 + 跳过数 + 失败 + 口径，逐项传参便于单测
    *,
    pool: Mapping[str, object],
    generated_at: str,
    requested: Mapping[str, int],
    skipped_us: int = 0,
    failures: Sequence[str] = (),
    notes: Sequence[str] = POOL_NOTES,
) -> str:
    """渲染池摘要 Markdown（计数表 + crypto 全列 + us 前 5 + commodity 全列 + 失败 + 口径）。"""
    counts = pool_counts(pool)
    total = sum(counts.values())
    lines = [
        f"# 品种池注册表 · {generated_at[:DAY_LENGTH]}",
        "",
        f"- 生成时间（UTC）：{generated_at}",
        f"- 规模：crypto={counts[ASSET_CRYPTO]} · us={counts[ASSET_US]} · "
        f"commodity={counts[ASSET_COMMODITY]}（合计 {total}）",
        "- 数据源：crypto = CoinLore 市值榜 + Binance exchangeInfo(TRADING/USDT)；"
        "us = 东财市值排名（market 取 f13）；commodity = 新浪期货连续合约（9-19 窗口均 OI/量 Top-N）",
        "",
        "## 一、计数",
        "",
        "| 资产类 | 请求 | 入选 | 跳过/失败 |",
        "|---|---|---|---|",
        f"| crypto | {requested.get(ASSET_CRYPTO, 0)} | {counts[ASSET_CRYPTO]} | {DASH} |",
        f"| us | {requested.get(ASSET_US, 0)} | {counts[ASSET_US]} | {skipped_us} |",
        f"| commodity | {requested.get(ASSET_COMMODITY, 0)} | {counts[ASSET_COMMODITY]} "
        f"| {len(failures)} |",
        "",
    ]
    lines.extend(
        _plain_list(
            f"二、crypto（{counts[ASSET_CRYPTO]}）", _symbols(pool, ASSET_CRYPTO)
        )
    )
    lines.extend(_us_block(pool, counts[ASSET_US]))
    lines.extend(
        _plain_list(
            f"四、commodity（{counts[ASSET_COMMODITY]}）",
            _symbols(pool, ASSET_COMMODITY),
        )
    )
    lines.extend(_failure_block(failures))
    lines.extend(["", "## 六、口径与免责", ""])
    lines.extend(f"- {_cell(note)}" for note in notes)
    return "\n".join(lines)


def _rows(pool: Mapping[str, object], asset: str) -> list[Mapping[str, object]]:
    """取某一类的行（缺省 → 空；非对象行忽略，交给 ``pool_counts`` 的口径去挡坏形状）。"""
    assets = pool.get("assets")
    if not isinstance(assets, Mapping):
        return []
    rows = assets.get(asset)
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, Mapping)]


def _symbols(pool: Mapping[str, object], asset: str) -> list[str]:
    return [str(row.get("symbol", DASH)) for row in _rows(pool, asset)]


def _plain_list(title: str, items: Sequence[str]) -> list[str]:
    lines = [f"## {title}", ""]
    if not items:
        return [*lines, EMPTY]
    return [*lines, *(f"- {_cell(item)}" for item in items)]


def _us_block(pool: Mapping[str, object], total: int) -> list[str]:
    rows = _rows(pool, ASSET_US)
    lines = [f"## 三、us 前 {US_PREVIEW}（共 {total}）", ""]
    if not rows:
        return [*lines, EMPTY]
    lines.extend(
        f"{index}. {_cell(row.get('symbol', DASH))} · market={_cell(row.get('market', DASH))}"
        for index, row in enumerate(rows[:US_PREVIEW], start=1)
    )
    return lines


def _failure_block(failures: Sequence[str]) -> list[str]:
    lines = ["", f"## 五、失败（{len(failures)}）", ""]
    if not failures:
        return [*lines, EMPTY]
    return [*lines, *(f"- {_cell(item)}" for item in failures)]


def _cell(value: object) -> str:
    text = DASH if value is None else str(value)
    return text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")


__all__ = [
    "ASSET_COMMODITY",
    "ASSET_CRYPTO",
    "ASSET_US",
    "DEFAULT_COMMODITY_TOP",
    "DEFAULT_CRYPTO_TOP",
    "DEFAULT_US_TOP",
    "POOL_NOTES",
    "POOL_VERSION",
    "QUOTE_ASSET",
    "STABLE_BASES",
    "WRAPPER_SYMBOLS",
    "Selection",
    "build_pool",
    "commodity_entries",
    "crypto_candidates",
    "crypto_entries",
    "pool_counts",
    "render_markdown",
    "us_selection",
]
