"""把历史 K 线装配成回测的逐 bar ``EngineInput``（**禁止前视**，卡 7-5）。

为什么独立一处——旧 ``scripts/run_backtest.py::_inputs`` 有两个硬伤：

1. 对第 ``i`` 根都喂 ``bars[:i+1]`` → **O(n²) 内存**：5 年 1h 约 43,800 根
   会造出约 9.6 亿个 ``PriceBar`` 对象；改成**定长尾随窗口**后是 O(n·w)；
2. 清算区只能靠 ``--zones`` 传静态 JSON（全样本算一次）→ 用到了未来 K 线（**前视**）；
   这里改成「第 ``i`` 根的清算区只用它自己的尾随窗口现算」，并由反事实测试锁死。

口径：
- 第 ``i`` 根只允许用 ``bars[:i+1]`` 的**最后 ``window`` 根**；
- ``zones_from_bars=True`` 时，清算区由**同一段窗口**经 ``volume_profile.build_zones`` 现算；
- ``window`` 必须 ≥ ``2 * ADX(14)``（= 28），否则 L0.5 会静默降级成 ``None``——
  那等于悄悄少半个引擎。

为什么不放进 ``backtest/``：``backtest`` 包被 import-linter 禁止依赖 ``services.sources``
（见 ``pyproject.toml`` 契约「回测不得依赖接口层/适配层/数据层/面板」），
所以清算区现算只能留在 ``services/``（与 ``services/pipeline.py`` 同属装配/组合辅助）。
"""

from __future__ import annotations

from collections.abc import Sequence

from structure_sentinel.models.contracts import Bar, EngineInput, PriceBar
from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.models.market import MarketSnapshot
from structure_sentinel.services.sources.volume_profile import (
    DEFAULT_BINS,
    DEFAULT_LOOKBACK_BARS,
    build_zones,
)

WHERE = "backtest_inputs"
# 2 × ADX(14)：engine/layers/market_state.py 的最小样本要求（低于它 L0.5 直接返回 None）
MIN_WINDOW_BARS = 28
# 默认窗口 200：≥ MIN_WINDOW_BARS，且覆盖 volume_profile 的 168 根回看
DEFAULT_WINDOW_BARS = 200


def build_engine_inputs(
    bars: Sequence[Bar],
    *,
    window: int = DEFAULT_WINDOW_BARS,
    zones_from_bars: bool = False,
    bins: int = DEFAULT_BINS,
    zones_lookback: int = DEFAULT_LOOKBACK_BARS,
) -> tuple[EngineInput, ...]:
    """逐 bar 装配 ``EngineInput``：定长尾随窗口 +（可选）同窗口现算的清算区。

    ``PriceBar`` 只构造**一次**（与 ``bars`` 等长），每根 bar 只做**切片**——
    这样才是 O(n·w) 而不是 O(n·w) 次对象分配。
    """
    _require_window(window)
    price_bars = tuple(
        PriceBar(close=item.close, volume=item.volume, high=item.high, low=item.low)
        for item in bars
    )
    inputs: list[EngineInput] = []
    for index, bar in enumerate(bars):
        start = max(0, index + 1 - window)
        prefix = price_bars[start : index + 1]
        zones = (
            build_zones(prefix, bar.close, bins=bins, lookback_bars=zones_lookback)
            if zones_from_bars
            else ()
        )
        inputs.append(
            EngineInput(
                market=MarketSnapshot(
                    as_of=bar.timestamp, price=bar.close, zones=zones
                ),
                bars=prefix,
            )
        )
    return tuple(inputs)


def _require_window(window: int) -> None:
    if window < MIN_WINDOW_BARS:
        raise SnapshotValidationError(
            f"{WHERE}.window",
            f"窗口必须 ≥ {MIN_WINDOW_BARS}（= 2×ADX(14)）：{window}",
        )
