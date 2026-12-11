# 卡 4-11 · 组合级风控（跨品种总风险）

- **状态**：待批准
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

## 6. 回退方案
组合层是引擎流水线的最后一层，可用 `PortfolioParams.max_total_risk_pct=1.0` + `max_open_positions=99` 关闭；
回退 = 删除该层调用与 `data/portfolio.json`。
