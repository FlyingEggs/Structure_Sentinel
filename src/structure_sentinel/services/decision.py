"""卡 6c：把「快照 + 品种参数」翻译成引擎输入，并如实上报缺失项。

本模块**只做翻译**，不 import `engine`（否则违反「判定层不得依赖引擎」契约）。
真正的编排在组合根 `structure_sentinel.app.decision`。

约定：缺数据必须上报，禁止用默认值冒充——`MacroState()`（全 None）不算"有宏观数据"，
缺失的 `capital` 也不许当 0。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import is_dataclass, replace
from datetime import datetime
from pathlib import Path

from structure_sentinel.models.contracts import (
    DataQuality,
    EngineInput,
    PortfolioContext,
    PortfolioState,
)
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import state_store
from structure_sentinel.services.adapters import InstrumentAdapter, adapter_for
from structure_sentinel.services.adapters.btc import CRYPTO_CONSTRAINTS
from structure_sentinel.services.pipeline import collect_snapshot
from structure_sentinel.services.sources import SourceMode, merge_live
from structure_sentinel.services.sources.coinglass import utc_now
from structure_sentinel.services.sources.http import HttpTransport

WHERE = "decision"
# file 模式只支持静态约束可得的品种（加密）；其余品种的约束需 live 报价派生
FILE_MODE_INSTRUMENTS: tuple[str, ...] = ("btc", "eth")
_GAP_FIELDS: tuple[str, ...] = (
    "macro",
    "state",
    "bars",
    "events",
    "capital",
    "fragility",
)
# 缺哪一项会让哪一层不工作（用于把「为什么没交易」追到层号）
_GAP_LAYERS: dict[str, str] = {
    "macro": "L0",
    "state": "L0.5",
    "bars": "L6",
    "events": "L10",
    "capital": "L4",
    "fragility": "L3.6",
}
# 卡 7-2：L4 的输入按品种口径不同 ——
# - 加密：引擎读 ``market.funding``（FundingFlowSnapshot：费率/爆仓/CVD/ETF）
# - 股票/金属/商品：引擎侧用 ``EngineInput.capital``（CapitalFlow：GEX/ETF 口径）
# gap 名统一叫 ``capital``（表示"L4 没数据"），但取值来源按 asset_class 切换。
CRYPTO_ASSET_CLASS = "CRYPTO"


def gap_layers(gaps: tuple[str, ...]) -> tuple[str, ...]:
    """把缺数据翻译成「哪一层因此不生效」（顺序与 gaps 一致，供人读输出使用）。"""
    return tuple(f"{gap}({_GAP_LAYERS[gap]} 未生效)" for gap in gaps)


def build_engine_input(  # noqa: PLR0913  # reason: 公开入口，3 个注入依赖 + 4 个业务参数 + 卡 9-57 的可选适配器复用
    *,
    snapshot_path: Path,
    source: SourceMode = "file",
    instrument: str = "btc",
    api_key: str | None = None,
    transport: HttpTransport | None = None,
    clock: Callable[[], datetime] | None = None,
    state_dir: Path | None = None,
    adapter: InstrumentAdapter | None = None,
) -> EngineInput:
    """装配引擎输入：live 用适配器的完整输入，file 只填 market + 静态约束。

    file 模式对非加密品种直接报错：它们的合约约束由 live 报价派生，
    离线没有合法来源，硬造等于伪造。

    卡 8-19：三条返回路径都会注入 ``PortfolioContext``（L11 组合层输入）——
    参数读仓库 ``data/portfolio.json``，状态读 ``state_dir/portfolio.json``
    （``state_dir`` 缺省 = 空态，不读文件）。适配器自带 ``portfolio`` 时保留（D3）。

    卡 9-57：``adapter`` 非空则**复用它**取数（不再新建一个同品种适配器）——
    组合根要拿同一个实例的 ``notes()`` 才能报出本轮真正用了哪个源
    （此前是两次 ``adapter_for``：取数用的那个实例与读 ``notes`` 的不是同一个 ⇒ 备注恒空）。
    """
    if source == "file":
        if instrument not in FILE_MODE_INSTRUMENTS:
            raise SnapshotValidationError(
                f"{WHERE}.instrument",
                f"file 模式仅支持 {'/'.join(FILE_MODE_INSTRUMENTS)}："
                "该品种的合约约束需 live 报价派生",
            )
        return _with_portfolio(
            EngineInput(
                market=collect_snapshot(snapshot_path=snapshot_path, source="file"),
                constraints=CRYPTO_CONSTRAINTS,
                quality=DataQuality(sources=("snapshot",)),
            ),
            state_dir,
        )
    adapter = adapter or adapter_for(
        instrument, api_key=api_key, transport=transport, clock=clock or utc_now
    )
    live = adapter.fetch_engine_input()
    if adapter.params.asset_class != CRYPTO_ASSET_CLASS:
        # 卡 8-12：非加密 live 不借用别的品种的基准快照（默认基准快照属于加密品种，会串 event/scenarios）
        return _with_portfolio(live, state_dir)
    base = collect_snapshot(snapshot_path=snapshot_path, source="file")
    return _with_portfolio(
        EngineInput(
            market=merge_live(base, live.market),
            macro=live.macro,
            state=live.state,
            constraints=live.constraints,
            quality=live.quality,
            bars=live.bars,
            events=live.events,
            capital=live.capital,
            portfolio=live.portfolio,
            fragility=live.fragility,
        ),
        state_dir,
    )


def _with_portfolio(engine_input: EngineInput, state_dir: Path | None) -> EngineInput:
    """注入组合层输入（卡 8-19）：适配器自带 ``portfolio`` 时保留其值（D3），否则补默认上下文。"""
    if engine_input.portfolio is not None:
        return engine_input
    return replace(engine_input, portfolio=_portfolio_context(state_dir))


def _portfolio_context(state_dir: Path | None) -> PortfolioContext:
    """L11 的输入：参数读 ``data/portfolio.json``（D1），状态读 ``<state_dir>/portfolio.json``（D2）。

    ``state_dir is None`` → 空态 ``PortfolioState()``（不读文件）；
    参数文件缺失/坏 JSON 由 ``load_portfolio_params`` 抛结构化错误（不静默回落默认值）。
    """
    params = state_store.load_portfolio_params(state_store.DEFAULT_PORTFOLIO_PARAMS)
    state = (
        state_store.load_portfolio_state(state_dir)
        if state_dir is not None
        else PortfolioState()
    )
    return PortfolioContext(params=params, state=state)


def data_gaps(
    engine_input: EngineInput, *, asset_class: str = CRYPTO_ASSET_CLASS
) -> tuple[str, ...]:
    """列出**未提供**的输入（顺序固定，便于断言与证据复现）。

    ``capital`` 这一项按品种口径取：加密看 ``market.funding``（L4 的真实输入），
    其它品种看 ``EngineInput.capital``——只看一个会让另一类品种永远误报或漏报。
    """
    gaps = [
        name
        for name in _GAP_FIELDS
        if name != "capital" and _value_of(engine_input, name) is None
    ]
    if _l4_missing(engine_input, asset_class):
        gaps.append("capital")
    # L0.5 由引擎自己从 bars 推导（pipeline._market_state），有 bars 就不算缺 state
    if "bars" not in gaps and "state" in gaps:
        gaps.remove("state")
    return tuple(gaps)


def _l4_missing(engine_input: EngineInput, asset_class: str) -> bool:
    """L4 是否真的没数据（加密看 ``market.funding``，其它看 ``capital``）。"""
    if asset_class == CRYPTO_ASSET_CLASS:
        return engine_input.market.funding is None
    return _value_of(engine_input, "capital") is None


def _value_of(engine_input: EngineInput, name: str) -> object | None:
    """空元组与"全默认模型"都算没提供：`bars=()` 不代表"有 0 根 K 线"。

    卡 6d：金属适配器能产出**全字段为 None** 的 ``CapitalFlow``，仅判 ``None`` 会漏报；
    用 ``value == type(value)()`` 判定"只有默认值"，数值 0 仍是有效数据。
    """
    value: object = getattr(engine_input, name)
    if isinstance(value, tuple):
        return value or None
    if is_dataclass(value) and not isinstance(value, type) and value == type(value)():
        return None
    return value
