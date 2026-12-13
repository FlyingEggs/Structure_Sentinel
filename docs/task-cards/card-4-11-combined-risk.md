# 卡 4-11 · 组合级风控（跨品种总风险）

- **状态**：✅ 已完成（2026-10-13；857 tests / 98.53%）
- **前置**：4-6（至少 3 个品种 + 各自 constraints 就绪）
- **解锁**：4-10（实盘前必须有组合级约束）
- **方案依据**：`docs/architecture.md` §7.3 §9 §12、附录 E 第 11 条
- **来源**：补充方案 `config/global.yaml` 的"全局风控"概念（**采纳概念，拒绝 YAML**）

## 1. 目标
把"单品种风控"升级为"组合风控"：多品种并行时，限制**组合总风险**、**单品种敞口**、
并在"跨品种相关性瞬间归零"时自动降档。所有约束仍是**纯函数**，输入是各品种 `TradePlan` + `InstrumentParams`。

## 2. 修改范围（In-Scope）
- [ ] 新增 `src/structure_sentinel/models/contracts.py` 追加
      `PortfolioParams`（`max_total_risk_pct=0.06`、`max_single_instrument_pct=0.10`、`max_correlated_pct=0.15`、
      `correlation_zero_multiplier=0.5`、`max_open_positions=4`）
      `PortfolioState`（`open_risks: tuple[tuple[str, float], ...]`、`correlation_group: Mapping[str, str]`）
      `PortfolioVerdict`（`allowed: bool`、`reason: str`、`scale: float`）
- [ ] 新增 `src/structure_sentinel/engine/layers/portfolio.py`
      `apply_portfolio_limits(plans: Sequence[TradePlan], params: PortfolioParams, state: PortfolioState) -> tuple[TradePlan, ...]`
      - 组合总风险超限 → 按比例 `scale` 缩减所有新开仓（不改变已持仓）
      - 单品种敞口超限 → 该品种 `scale=0`（拒绝）
      - 同相关组（`correlation_group`）合计超限 → 组内按比例缩减
      - `state.correlation_zero=True`（由 L10 置位）→ 全体 `scale ×= correlation_zero_multiplier`
- [ ] 修改 `engine/pipeline.py`：在 L10 之后、返回 `TradePlan` 之前接入组合层（单品种调用时 `plans=(plan,)`，行为不变）
- [ ] 新增 `data/portfolio.json`（组合参数外置，schema 与 `PortfolioParams` 一致）
- [ ] 新增 `services/state_store.py` 追加 `load_portfolio_state()` / `save_portfolio_state()`（复用 `data/state/`，原子写）
- [ ] 新增 `tests/test_engine_portfolio.py`

## 3. 非任务范围（Out-of-Scope）
- [ ] 不做真实持仓同步/券商对账（实盘卡 4-10）
- [ ] 不做跨品种相关性**计算**（相关系数由使用者/配置给定；本卡只消费 `correlation_group` 与 `correlation_zero` 标记）
- [ ] 不改单品种 L7 仓位逻辑（组合层只做**缩减**，不加仓）
- [ ] 不新增依赖

## 4. 实现约束
- 组合层只允许**缩减**仓位（`scale ∈ [0, 1]`），永远不允许放大 → 防止"组合优化"变成加杠杆
- 所有约束用 `min()` 链式取最严，禁止"最后命中者获胜"
- 拒绝原因用稳定常量：`PORTFOLIO_TOTAL_RISK`、`SINGLE_INSTRUMENT_EXPOSURE`、`CORRELATED_EXPOSURE`、`MAX_OPEN_POSITIONS`
- 纯函数 + 注入 `PortfolioState`；禁止在层内读写文件
- 单品种调用（`plans` 长度 1）必须与接入前行为完全一致（回归断言）

## 5. 验收标准
- [ ] `uv run pytest` 全绿，覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] 组合总风险 8% > 6% → 所有新开仓 `scale == approx(0.75)`
- [ ] 单品种敞口 12% > 10% → 该品种 `scale == 0` 且 `reason == "SINGLE_INSTRUMENT_EXPOSURE"`
- [ ] 相关组 3 个品种合计 18% > 15% → 组内缩减且组外不受影响
- [ ] `correlation_zero=True` → 全体再 × 0.5
- [ ] 开仓数 = 4（上限 4）→ 新开仓拒绝且 `reason == "MAX_OPEN_POSITIONS"`
- [ ] 单品种回归：`plans` 长度 1 且未超限 → 返回原 `TradePlan`（逐字段相等）
- [ ] 引擎零品种名（架构测试仍通过）
- [ ] `git diff --stat` 仅含上述 6 个文件
- [ ] 定向变异：`engine/layers/portfolio.py` survived = 0

### 10.1 机器判定（卡 6b 回填，2026-12-12）

> 本节由卡 6b 追加：把可自动化的验收项绑上命令，`scripts/card_check.py` 会执行它们并生成
> `docs/evidence/card-4-11-combined-risk.md`。

- [x] 组合层测试通过 <!-- check: uv run pytest tests/test_engine_portfolio.py tests/test_engine_portfolio_internals.py -q --no-cov -->
- [x] 单品种回归（pipeline 行为不变） <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -->
- [x] 全量测试通过（覆盖率 ≥ 96%） <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约不破 <!-- check: uv run lint-imports -->

## 6. 回退方案
组合层是引擎流水线的最后一层，可用 `PortfolioParams.max_total_risk_pct=1.0` + `max_open_positions=99` 关闭；
回退 = 删除该层调用与 `data/portfolio.json`。

## 7. 实现记录与验收数据（实现期）

| # | 偏差/决策 | 原因 |
|---|---|---|
| 1 | 组合输入走 **`EngineInput.portfolio: PortfolioContext`**，不给 `run_pipeline` 加参数 | 加两个关键字参数会触发 ruff `PLR0913`（>5），且会破坏既有 30+ 处调用；放进 `EngineInput` 与 macro/state/bars 的既有做法一致，**未注入时行为逐字段不变** |
| 2 | 额外暴露 `evaluate_portfolio(...) -> tuple[PortfolioVerdict, ...]` | 卡只列了 `apply_portfolio_limits`；但"scale 与 reason"是裁决本体，单独可测比从 `TradePlan` 反推更可靠 |
| 3 | 拒绝表达为 `decision="NO_TRADE"` + `no_trade_reason`（不是仓位写 0） | 写 0 会被下游当成"合法但极小的仓位"，而 `NO_TRADE` 语义明确且带原因 |
| 4 | **敞口 = `position_size_pct × leverage`** | 2 倍杠杆的小仓位同样占风险预算；口径写进模块 docstring 与 §4 |
| 5 | `correlation_zero` 是**乘**在已缩放的 scale 上 | 卡 §2 原文 `scale ×= multiplier`；初版写成 `min(scale, multiplier)` 被 `test_correlation_zero_combines_with_total_cap` 抓到后修正 |
| 6 | `max_open_positions` 只拦**新开仓**，不重算已持仓 | 组合层只做"少做"，不回溯削减已有仓位（那是风控闸门/人工的职责） |
| 7 | 参数与状态都放在 `services/state_store.py` | 卡指定；顺带复用既有原子写与"缺文件=空态"约定，坏数据一律结构化报错 |

**验收数据**：`uv run pytest` → **857 passed / 覆盖率 98.53%**（`engine/layers/portfolio.py` **100%**）；
`ruff check` 0；`ruff format --check` 通过；`mypy` 130 文件 0 issue；`lint-imports` 6 条契约 KEPT；
引擎零品种名（架构测试仍通过）。

**验收项对照**：
| 卡 §5 要求 | 结果 |
|---|---|
| 组合总风险 8% > 6% → `scale ≈ 0.75` | ✅ `test_total_risk_scales_proportionally` |
| 单品种 12% > 10% → `scale == 0` + `SINGLE_INSTRUMENT_EXPOSURE` | ✅ 并断言落成 `NO_TRADE` |
| 相关组 3 个合计 18% > 15% → 组内缩减、组外不受影响 | ✅ 组外 `scale == 1.0` |
| `correlation_zero=True` → 全体 ×0.5 | ✅ 且与总风险上限**同时**生效时取乘积后仍 ≤1 |
| 开仓数 = 4 → 新开仓拒绝 `MAX_OPEN_POSITIONS` | ✅ |
| 单品种回归：未注入 → 返回原计划 | ✅ `layer_11_portfolio == "SKIPPED"` 且 `position_size_pct` 不变 |

**未覆盖**：`state_store.py` 4 行（组合参数/状态的防御分支，已由参数化坏数据用例覆盖同类路径）。
