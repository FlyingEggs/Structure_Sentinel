# 卡 4-4 · L9 纪律强制 + L10 黑天鹅 + 状态落盘

- **状态**：✅ 已完成（2026-10-12）
- **前置**：4-3（需要 `trade_log`）
- **解锁**：4-6（商品期货合规窗口）、实盘卡 4-10
- **方案依据**：`docs/architecture.md` §2（L9/L10）§6 §9 §13
- **裁决**：D3 = 状态落盘在 `data/state/*.json`（可回放、进仓库）

## 1. 目标
把"纪律"和"黑天鹅"从人的自觉，变成系统的硬约束：
1) L9：冷却期、日内次数上限、连亏降档 → `allowed=False` 时引擎直接 `NO_TRADE`；
2) L10：事件黑名单窗口 → 仓位乘数 + `NEED_CONFIRM`；
3) `data/state/*.json` 作为**唯一**状态 I/O 边界，时钟可注入，状态可回放。

## 2. 修改范围（In-Scope）
- [ ] 新增 `src/structure_sentinel/services/state_store.py`
      `TradeState`（当日次数、连续亏损数、最后亏损时间、冷却截止）
      `load_state(path: Path) -> TradeState` / `save_state(path: Path, state: TradeState) -> None`
      原子写（临时文件 + `os.replace`）；损坏/非法 JSON → `SnapshotValidationError("state", ...)`
      文件不存在 → 返回 `EMPTY_STATE`（不报错）
- [ ] 新增 `engine/layers/discipline.py`（L9）
      `check_discipline(state, params, *, now) -> DisciplineResult{allowed, reason}`
      规则：`trades_today >= max_trades_per_day` → `TRADES_LIMIT`；
      `now < cooldown_until` → `COOLDOWN_ACTIVE`；
      `consecutive_losses >= no_trade_after_consecutive_losses` → `CONSECUTIVE_LOSSES`
- [ ] 新增 `engine/layers/tail_risk.py`（L10）
      `evaluate_tail_risk(event, params, calendar, *, now) -> TailRiskResult{blackout, position_multiplier}`
      命中 `params.blackout_events` 窗口 → `multiplier=0.5`（可配）；未命中 → `1.0`
- [ ] 修改 `models/contracts.py`：追加 `TradeState`、`DisciplineResult`、`TailRiskResult`
- [ ] 修改 `services/thresholds.py`：`blackout_position_multiplier=0.5`、`state_staleness_s`
- [ ] 修改 `engine/pipeline.py`：接入 L9/L10（替换 4-2 的 `None` 短路）
- [ ] 新增 `data/state/README.md`（状态文件格式与回放说明）、`data/state/.gitkeep`
- [ ] 新增 `tests/test_state_store.py`、`tests/test_engine_discipline.py`、`tests/test_engine_tail_risk.py`

## 3. 非任务范围（Out-of-Scope）
- [ ] 不实现交易日志统计聚合（`trade_log` 已有；统计在 `discipline` 内完成）
- [ ] 不做多账户/多品种共享状态（当前按 `instrument` 分文件：`data/state/<instrument>.json`）
- [ ] 不改 RiskGate（乘数在引擎侧生效，闸门只做最后复核）
- [ ] 不接入真实事件日历 API（卡 4-4 用 `InstrumentParams.blackout_events` + 注入的 `EventWindow` 元组）
- [ ] 不引入数据库/锁库；并发保护用 `os.replace` 原子写 + 单进程假设（文档写明）

## 4. 实现约束
- 所有时间判断走注入 `now: datetime`，禁止 `datetime.now()`
- L9/L10 都是**纯函数**，禁止在层内读写文件（I/O 只在 `state_store`）
- 状态文件必须可回放：字段含 `updated_at`，读取时校验时间戳格式
- 冷却期解除必须经人工确认（`GateResult.NEED_CONFIRM`，在 4-3 已定义）
- 乘数只作用于 `position_size_pct`，不改止损/止盈

## 5. 验收标准
- [ ] `uv run pytest` 全绿，覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] L9：`trades_today=3, max=3` → `allowed=False, reason="TRADES_LIMIT"`
- [ ] L9：`cooldown_until = now + 1min` → `COOLDOWN_ACTIVE`；`now = cooldown_until` → 放行（闭区间）
- [ ] L9：`consecutive_losses=3, threshold=3` → `CONSECUTIVE_LOSSES`
- [ ] L10：命中 `FOMC` 窗口 → `position_multiplier=0.5`；未命中 → `1.0`
- [ ] `save_state` → `load_state` 往返相等；写入损坏 JSON → 结构化报错；缺文件 → `EMPTY_STATE`
- [ ] 引擎集成：L9 拦截时 `TradePlan.decision == "NO_TRADE"` 且 `no_trade_reason` 以 `L9_` 开头
- [ ] `git diff --stat` 仅含上述 9 个文件
- [ ] 定向变异：`state_store.py`、两个新层 survived = 0

## 6. 回退方案
L9/L10 通过参数开关（`params.discipline.enabled` / `blackout_events=()`）可关闭；状态文件删除即回到初始态。

## 7. 修订记录与验收数据（实现期）

| # | 偏差/决策 | 原因 |
|---|---|---|
| 1 | `TradeState` 增 `updated_at`（可空） | 卡片要求状态可回放；该字段只用于审计，不参与判定 |
| 2 | 流动线用「`trade_state` 与 `now` 同时提供才启用 L9/L10」 | 保持卡 4-2 的纯 L2~L8 行为可回测复用；缺时钟时不做黑天鹅判断（显式 `SKIPPED`） |
| 3 | 黑天鹅只输出乘数，由流水线乘到仓位上 | 与卡 4-3 的 `RiskGate(blackout=...)` 解耦：引擎给数字，闸门决定是否要人工确认 |
| 4 | 冷却时间无法解析时按「仍在冷却」处理 | 状态损坏时宁可少做一笔；与「状态文件损坏直接报错」互补 |
| 5 | 状态文件去掉 `ensure_ascii` 参数 | 状态字段全为 ASCII，三个 `ensure_ascii` 变体均等价（`None`/默认/`True`），删参数从根上消除 |
| 6 | 事件窗口时间无法解析时跳过（不做黑天鹅） | 一条脏日历不应把所有交易打成黑天鹅；配合 4-3 的人工确认节点兜底 |

**验收数据**：`uv run pytest` → **424 passed / 覆盖率 97.99%**；`ruff check` 0；`ruff format --check` 通过；
`mypy` 71 文件 0 issue；`lint-imports` **6 条契约 KEPT**；清缓存全量变异 **2838 变异体 / killed 2450 / survived 387**。
本卡三个目标模块 **`state_store` / `discipline` / `tail_risk` survived = 0**；`pipeline` 剩 10 个（均为已记录的等价，见卡 4-2 §7 + `discipline_reason` 初值被覆盖）。

