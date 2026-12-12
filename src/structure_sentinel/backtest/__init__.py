"""回测子包：把历史数据喂进**现有引擎**、把成交记准、把报表算对。

边界（违反即越权）：
- 只读 ``engine.pipeline.run_pipeline`` 的产物，不复制任何层逻辑；
- 不参与 CLI 主链路，也不改 ``services`` / ``execution`` 的行为；
- 「回测可不可信」的判定归卡 4-12（``backtest/audit``），本包只负责算数。
"""

from __future__ import annotations

from structure_sentinel.backtest.loader import load_bars, split_by_time
from structure_sentinel.backtest.metrics import summarize
from structure_sentinel.backtest.runner import run_backtest

__all__ = ["load_bars", "run_backtest", "split_by_time", "summarize"]
