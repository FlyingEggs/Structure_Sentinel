# 卡 9-11 · L3.6 阈值的分布口径实测（BTC 1h，2026-12-19）

> 口径：`data/history/btc_1h.csv`（rows 35496，`2022-12-01..2026-12-19`，sha256 `f4cee57405b7713d755477d6910dda3f480461e016f9b130567a59048bb63575`）；
> 以**生产同口径**切片：窗口 100 根（= live 的 `bars_required`）、步长 25 → **1,416 个样本**；
> 每个样本调用 `services.fragility_metrics.compression_percentile` / `deviation_percentile`（与 live 是同一个函数）。

复算（可直接粘贴运行）：

```python
import csv
from structure_sentinel.models.contracts import PriceBar
from structure_sentinel.services.fragility_metrics import (
    compression_percentile,
    deviation_percentile,
)

rows = list(csv.DictReader(open("data/history/btc_1h.csv", encoding="utf-8")))
bars = [PriceBar(close=float(r["close"]), volume=1.0) for r in rows]
comp = [compression_percentile(bars[i : i + 100]) for i in range(0, len(bars) - 99, 25)]
dev = [deviation_percentile(bars[i : i + 100]) for i in range(0, len(bars) - 99, 25)]
comp = [v for v in comp if v is not None]
dev = [v for v in dev if v is not None]
print(
    len(comp),
    sum(v <= 15.0 for v in comp) / len(comp),
    sum(v >= 95.0 for v in dev) / len(dev),
)
```

## 1. 实测分布

| 分位序列 | n | min | p10 | p25 | p50 | p75 | p90 | max | mean |
|---|---|---|---|---|---|---|---|---|---|
| `compression_percentile` | 1416 | 0.0 | 5.0 | 20.0 | 51.25 | 78.75 | 96.25 | 100.0 | 50.24 |
| `deviation_percentile` | 1416 | 0.0 | 10.0 | 25.0 | 52.5 | 76.25 | 90.0 | 100.0 | 50.95 |

（两者都近似均匀分布，符合「滚动分位」的自洽性——说明实现没有系统偏斜。）

## 2. 默认阈值的实测触发率 vs 设计目标

| 阈值（`services/thresholds.py`） | 默认 | 设计目标（卡 7-4 §5） | 实测触发率 | 判定 |
|---|---|---|---|---|
| `fragility_compression_below` | 15.0 | 压缩 ~15% | **21.26%**（`≤15`）；`≤10` 时为 **15.89%** | ⚠️ 偏松（约 1.4× 目标） |
| `fragility_deviation_above` | 95.0 | 偏离 ~5% | **6.14%** | ✅ 接近（1.2×） |
| `fragility_crowding_above` | 90.0 | 拥挤 ~10% | **未测**（需多空比历史；9-9 的 metrics 归档 `sum_toptrader_long_short_ratio` 可用，留后卡） | ⚠️ 未核 |
| `fragility_decay_multiplier` | 1.0 | 只留标签 | **不是阈值**（乘数）→ 不能按频率校准；回放没有 fragility 输入（9-6 结论）→ 只能保持 1.0 | — |

补充实测：`deviation ≥ 90` 为 **11.02%**、`≥ 80` 为 **20.97%**；压缩侧只测了 `≤15`（21.26%）与 `≤10`（15.89%）两档。

## 3. 结论（本卡不改默认值）

1. **`fragility_compression_below = 15.0` 偏松**：实测触发率 21.3%，明显高于设计目标 ~15%。若按目标对齐，应取 **≈10.0**（实测 15.9%）。
2. **`fragility_deviation_above = 95.0` 基本对齐**（6.1% vs ~5%），保留。
3. **`fragility_crowding_above = 90.0` 未核**：需要多空比历史（9-9 的 metrics 归档可算）；另卡。
4. **`fragility_decay_multiplier` 不是频率阈值**（是乘数），且回放没有 fragility 输入 → 维持 1.0。
5. **本卡不修改默认值**（改默认会牵动 `tests/test_thresholds.py` / 卡 7-5 的金标快照与 7-5~7-10 的回测口径结论）；建议下一张「阈值变更卡」按上述实测把 compression 阈值调到 10.0 并同步金标（如果决定采纳）。
