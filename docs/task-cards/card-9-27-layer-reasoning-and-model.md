# 卡 9-27 · 十层逐层留痕 + 参考模型（保本胜率 / 几何胜率 / 期望 / Kelly）

- **状态**：🚧 进行中（2026-12-20 已批准）
- **前置**：9-26（定时邮件）、9-17（十层日报）、9-22、4-2（`TradePlan.reasoning` 键名契约）
- **预估**：0.5–1d

## 0. 背景（用户 2026-12-20 诉求）

> 邮件内容不够详细啊，里面只是一些简单的数字，我看到还得重新去看盘分析。我要的是分析过程，
> 10 层中每 1 层的理由是什么，我想看到这个邮件就能根据这个来做判断。盈亏比，风险概率这些能做一个模型
> 计算出来给我参考。

现状：

- 引擎 `TradePlan.reasoning` **已有**逐层标签（`layer_0_trend / layer_0_5_state / layer_2_event / layer_3_fuel /
  layer_3_5_anchor / layer_3_6_fragility / layer_4_capital / layer_5_odds / layer_5_alerts / layer_6_confirmation /
  layer_7_position / layer_8_exit / layer_9_discipline / layer_10_tail_risk / layer_11_portfolio`），
  但**只有 `decision=TRADE` 的计划有**；`NO_TRADE` / `WAIT_CONFIRMATION` 是 `reasoning={}` + 一个早退原因码；
- `DecisionView` 没带 `reasoning` → 9-17 `--out-json` 里没有逐层字段 → 9-26 邮件只剩数字；
- 只有 `R:R` / `risk_pct` / `reward_pct`，没有胜率 / 期望 / 风险概率这类参考数。

## 1. 目标

1. **早退也逐层留痕**（`engine/pipeline.py`）：`NO_TRADE` / `WAIT_CONFIRMATION` 的 `reasoning` 填「已评估到的层」
   （最后一条就是卡住的那层）；**TRADE 路径的键与值逐字不变**；
2. **字段贯通**：`DecisionView.reasoning: tuple[tuple[str, str], ...] = ()` → `app/decision.py` 填充 →
   9-17 JSON 新增 `reasoning` / `model`；
3. **中文解读层**（新 `services/layer_notes.py`，纯函数）：层序 + 中文层名 + 标签释义（含阈值对照）+
   早退原因码中文 + 「未评估（在 Lx 早退）」；
4. **参考模型**（新 `services/expectancy.py`，纯函数、零 I/O）：盈亏比 / 保本胜率 / 几何参考胜率 / 止损概率 /
   期望（R 与 %）/ Kelly；只用邮件已有的价位与幅度，**不发新请求**；
5. **邮件升级**（`services/email_digest.py`）：重点品种卡片加「参考模型」一行 + 「逐层」15 行；
   其余行补早退中文原因；尾部追加模型免责（`MODEL_DISCLAIMER`）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/engine/pipeline.py`：`_head_reasoning` / `_mid_reasoning` 两个 helper；
  `_blocked` / `_waiting` / `_empty_plan` 带 `reasoning` 参数（必填）；早退调用点逐层累积
- [ ] `src/structure_sentinel/models/analysis.py`：`DecisionView` 追加 `reasoning: tuple[tuple[str, str], ...] = ()`
- [ ] `src/structure_sentinel/app/decision.py`：`run_decision` 传 `tuple(executable.reasoning.items())`；
  `render_text` 在 `reasoning` 非空时追加 `逐层` 行（空则输出逐字不变）
- [ ] `src/structure_sentinel/services/layer_notes.py`（新）：`LAYERS`（15 层键 + 中文名）/ `LABELS` /
  `SPECIAL_FORMATTERS` / `EARLY_EXIT_LAYER` / `EARLY_EXIT_NOTES` / `LayerNote` / `translate` /
  `describe_layers` / `early_exit_layer` / `early_exit_note`
- [ ] `src/structure_sentinel/services/expectancy.py`（新）：`SetupModel` / `reward_risk` / `breakeven_win_rate` /
  `geometric_win_rate` / `expectancy_r` / `expectancy_pct` / `kelly_fraction` / `model_setup` / `MODEL_DISCLAIMER`
- [ ] `src/structure_sentinel/services/watchlist_report.py`：`InstrumentRow` 追加 `reasoning` / `model`（带默认）；
  `_row_payload` 输出 `reasoning`（JSON 对象）与 `model`（字段字典或 `null`）
- [ ] `scripts/watchlist_report.py`：`DecisionOutcome.reasoning`；`decide_live` / `decide_crypto_proxy` 填；
  `build_row` 调 `model_setup`
- [ ] `src/structure_sentinel/services/email_digest.py`：解析 `reasoning` / `model`（缺/坏形状有口径）；
  `_card` 加「参考模型」+「逐层」；`_rest_line` 用早退中文；尾部 `MODEL_DISCLAIMER`
- [ ] 测试：`tests/test_services_expectancy.py`（新）、`tests/test_services_layer_notes.py`（新）、
  `tests/test_engine_pipeline.py`（改 `reasoning == {}` 三处 + 新用例）、`tests/test_decision.py`（字段序 + 新用例）、
  `tests/test_services_watchlist_report.py`（JSON 键 + 新用例）、`tests/test_services_email_digest.py`（逐字 + 解析新字段）
- [ ] `scripts/mutmut_scope.py`：新增 `batch58`（`layer_notes.py` + `expectancy.py`）；
  **复跑 `batch26`（pipeline）/ `batch50`（watchlist_report）/ `batch12`（app.decision）/ `batch57`（email_digest）**
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-27 行 + 更新 9-26 邮件样例（逐层 + 参考模型）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `services/thresholds.py`、`models/contracts.py`（`TradePlan` 字段不变）、`services/alerting.py`、
  `.github/workflows/*`、`backtest/**`；不引新依赖（`pyproject.toml` / `uv.lock` 零改动）；
- [ ] 不做历史胜率校准 / 波动率 / 漂移估计（**另卡 9-28**；本卡只做价位几何换算的参考值）；
- [ ] 不用模型自动改仓位 / 方向 / 闸门（只展示，人工判断）；
- [ ] 不改 9-17 的 Markdown 渲染（邮件才是交付面，避免大范围快照改动）；不改 `watchlist_report` 的分档口径。

## 4. 裁决 (Constraints)

- **D1｜早退留痕只写已评估层**：预检早退（数据质量 / L0 / L2）→ `layer_0_trend` + `layer_0_5_state` + `layer_2_event`；
  L3~L5 早退 → 再加 `layer_3_fuel` / `layer_3_6_fragility` / `layer_4_capital` / `layer_5_alerts`；
  L6 早退（`WAIT_CONFIRMATION`）与 L9 早退 → 再加 `layer_3_5_anchor` / `layer_5_odds` / `layer_6_confirmation`；
  **未走到的层不补假值**；**TRADE 路径 `reasoning` 的键与值逐字不变**（只补早退，不改成功路径）。
- **D2｜中文解读只翻译不判定**（`layer_notes`）：15 层固定顺序；未收录的键 / 值**原样返回**（不猜）；
  早退原因码 → 所在层 + 中文（`L9_*` 前缀一律归 L9 纪律层）；`odds` 与**传入的 `thresholds.odds_threshold`** 比较
  给「≥ 门槛 X（通过）/ < 门槛 X（不通过）」；`describe_layers` 里「已有标签」优先于「未通过」（同一格只画一条）。
- **D3｜参考模型口径**（`expectancy`）：`rr = |tp − entry| / |entry − stop|`；`保本胜率 = 1/(1+rr)`；
  `几何参考胜率 = (ln S − ln L) / (ln U − ln L)`（**对数空间、零漂移**；LONG：L=止损 / U=目标，SHORT 镜像）；
  `止损概率 = 1 − p`；`期望(R) = p·rr − (1−p)`；`期望(%) = p·reward_pct − (1−p)·risk_pct`；
  `Kelly f* = p − (1−p)/rr` 截断到 `[0, 1]`。**全部是价位几何换算，不是胜率预测**。
- **D4｜非法输入一律 `None`**（不猜、不填 0）：缺价 / 价格 ≤ 0 / 止损=入场 / 方向非 `LONG`/`SHORT` / 价位与方向矛盾；
  方向非 `LONG`/`SHORT` 时只保留 `reward_risk` 与 `breakeven_win_rate`。
- **D5｜兼容**：`DecisionView` / `InstrumentRow` 新字段**带默认**（旧构造点与旧输出逐字兼容）；JSON **只加字段不删**；
  邮件解析缺 `reasoning` / `model` → `()` / `None`，坏形状 → `SnapshotValidationError`；`--plan` 文本在无逐层时不变。
- **D6｜披露**：邮件尾部追加 `MODEL_DISCLAIMER`（写清零漂移 / 无成本 / 不看波动率 / 不是胜率预测）；
  **不动** 9-17 的 `WATCHLIST_NOTES`（避免改 9-17 已验收文案）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 参考模型 + 层解读 + 邮件 + 引擎 + 决策 + 日报单测通过 <!-- check: uv run pytest tests/test_services_expectancy.py tests/test_services_layer_notes.py tests/test_services_email_digest.py tests/test_engine_pipeline.py tests/test_decision.py tests/test_services_watchlist_report.py tests/test_watchlist_report.py -q --no-cov -->
- [x] 邮件里真的有「逐层」与「参考模型」（代码 + 样例双查） <!-- check: uv run python -c "import pathlib,sys; e=pathlib.Path('src/structure_sentinel/services/email_digest.py').read_text(encoding='utf-8'); s=pathlib.Path('docs/reports/card-9-26-digest-sample.md').read_text(encoding='utf-8'); sys.exit(0 if 'describe_layers' in e and '参考模型' in s and '逐层' in s else 1)" -->
- [x] 阈值 / 跃迁提醒 / workflow / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/alerting.py .github/workflows/ pyproject.toml uv.lock src/structure_sentinel/models/contracts.py -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch58` survived=0；`batch26` / `batch50` / `batch12` / `batch57` 复跑不新增幸存（变异行不写 `check`，按惯例不勾）

## 6. 回退方案

删 `services/layer_notes.py`、`services/expectancy.py` 与两个新测试；`pipeline.py` 恢复 `_blocked/_waiting/_empty_plan`
三参签名与 `reasoning={}`；`DecisionView.reasoning` / `InstrumentRow.reasoning|model` / `_row_payload` 两个键、
`email_digest` 的解析与「逐层 / 参考模型 / MODEL_DISCLAIMER」一并回退；`mutmut_scope.py` 去 `batch58`；
`docs/task-cards/README.md` 去 9-27 行。

## 7. 用户看到的邮件样式（重点品种片段）

```
### nvda（US_STOCK · NVDA）· WAIT · WAIT_CONFIRMATION / LONG
- 理由：确认信号不足（等人工确认）
- 入场 140 / 止损 132 / 目标 152
- R:R 1.50（风险 5.71% · 目标 8.57%）
- 仓位 10.00% / 杠杆 2x / 置信度 0.62
- 参考模型：盈亏比 1.50 ｜ 保本胜率 40.0% ｜ 几何参考胜率 42.0% ｜ 止损概率 58.0% ｜ 期望 +0.05R ｜ 期望幅度 +0.30% ｜ 满 Kelly 2.0%（半 Kelly 1.0%）
- 闸门 APPROVE：APPROVED
- 缺失层：macro
- 波段命中：DONCHIAN_BREAKOUT/long
- 逐层：
  - L0 趋势：上升趋势
  - L0.5 市况：—（未评估）
  - L2 事件定价：—（未评估）
  - L3 燃料不对称：—（未评估）
  - L3.5 基本面锚定：—（未评估）
  - L3.6 脆弱性：—（未评估）
  - L4 资金面：—（未评估）
  - L5 赔率比：1.842 ≥ 门槛 1.5（通过）
  - L5 观察预警：—（未评估）
  - L6 确认信号：无确认信号
  - L7 仓位：—（未评估）
  - L8 出场：—（未评估）
  - L9 纪律：—（未评估）
  - L10 尾部风险：—（未评估）
  - L11 组合：—（未评估）
- 备注：l2
```

## 8. 修订记录与验收数据（实现期）

### 8.1 改动清单

- `src/structure_sentinel/engine/pipeline.py`：新增 `_head_reasoning`（L0/L0.5/L2）与 `_mid_reasoning`
  （再加 L3/L3.6/L4/L5 预警数）两个 helper；`_blocked` / `_waiting` / `_empty_plan` 增加必填的
  `reasoning` 参数；预检早退 / L5 早退 / L6 早退（`WAIT_CONFIRMATION`）/ L9 早退 / L8 早退逐层累积；
  已确认的早退点（L6/L9）再合并 `layer_3_5_anchor` / `layer_5_odds` / `layer_6_confirmation`；
  **TRADE 路径的 `reasoning` 字典字面量逐字未动**；
- `src/structure_sentinel/models/analysis.py`：`DecisionView` 追加 `reasoning: tuple[tuple[str, str], ...] = ()`；
- `src/structure_sentinel/app/decision.py`：`run_decision` 传 `tuple(executable.reasoning.items())`（用**可执行计划**
  的 reasoning）；`render_text` 在 `reasoning` 非空时追加 `逐层` 行（空 → 输出逐字不变）；
- `src/structure_sentinel/services/layer_notes.py`（新，纯函数）：`LAYERS`（15 层键 + 中文名）/
  `TREND_LABELS` / `EVENT_LABELS` / `FUEL_LABELS` / `ANCHOR_LABELS` / `CAPITAL_LABELS` / `DISCIPLINE_LABELS` /
  `EARLY_EXIT_LAYER` / `EARLY_EXIT_NOTES` / `SPECIAL_FORMATTERS` / `LABEL_TABLES` / `LayerNote` /
  `translate` / `describe_layers` / `early_exit_layer` / `early_exit_note`；
- `src/structure_sentinel/services/expectancy.py`（新，纯函数）：`SetupModel` / `reward_risk` /
  `breakeven_win_rate` / `geometric_win_rate` / `expectancy_r` / `expectancy_pct` / `kelly_fraction` /
  `model_setup` / `MODEL_DISCLAIMER`；
- `src/structure_sentinel/services/watchlist_report.py`：`InstrumentRow` 追加 `reasoning` / `model`（带默认）；
  `_row_payload` 输出 `reasoning`（JSON 对象）与 `model`（字段字典或 `null`）；**Markdown 渲染未改**；
- `scripts/watchlist_report.py`：`DecisionOutcome.reasoning`；`decide_live` 用 `view.reasoning`、
  `decide_crypto_proxy` 用 `tuple(executable.reasoning.items())`；`build_row` 调 `model_setup` 并写入行；
- `src/structure_sentinel/services/email_digest.py`：解析 `reasoning`（对象 → 有序对）与 `model`（字段字典 →
  `SetupModel`，缺/坏形状有口径）；`_card` 加「参考模型」一行 + 「逐层」15 行；`_rest_line` 的「原因」走
  `early_exit_note`（中文）；尾部追加 `MODEL_DISCLAIMER`；
- 测试：`tests/test_services_expectancy.py`（新）、`tests/test_services_layer_notes.py`（新）、
  `tests/test_engine_pipeline.py`（三处 `reasoning == {}` 断言改为「只含已评估层」+ 新增
  `test_early_exit_reasoning_keeps_only_evaluated_layers` + L9 断言）、`tests/test_decision.py`（JSON 字段序加
  `reasoning` + `render_text` 逐层 + `run_decision` 传 reasoning 两条）、
  `tests/test_services_watchlist_report.py`（JSON 键 + 新用例）、`tests/test_services_email_digest.py`
  （逐字邮件 + 解析新字段 + 缺失模型降级）；
- `scripts/mutmut_scope.py`：新增 `batch58`（`layer_notes.py` + `expectancy.py`）；
- 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-27 行 + 更新 `docs/reports/card-9-26-digest-sample.md`
  （逐层 + 参考模型 + 模型免责）。

### 8.2 验证数据

- 受影响子集：`uv run pytest tests/test_services_expectancy.py tests/test_services_layer_notes.py tests/test_services_email_digest.py tests/test_engine_pipeline.py tests/test_decision.py tests/test_services_watchlist_report.py tests/test_watchlist_report.py -q --no-cov` →
  **455 passed**；
- 全量：`uv run pytest -q --cov-report=json` → **3780 passed / 99.63%**（分支门槛 97%）；
- `uv run ruff check .` → All checks passed；`uv run ruff format --check .` → 456 files already formatted；
  `uv run mypy .` → Success: no issues found in 267 source files；
  `uv run lint-imports` → 119 files / 376 dependencies / 11 contracts kept / 0 broken；
- `scripts/coverage_guard.py --min 90` → 118 个文件全部 ≥ 90%（rc=0）；
  `scripts/diff_coverage.py --base origin/main` → 改动行覆盖率 **99.92%**（可执行改动行 1281，覆盖 1280，rc=0）；
- 邮件样例已更新：`docs/reports/card-9-26-digest-sample.md`（含「参考模型」行、「逐层」15 行、`MODEL_DISCLAIMER`）。

### 8.3 变异（`batch58` 新增；`batch26` / `batch50` / `batch12` / `batch57` 复跑）

- **`batch58`（新：`layer_notes.py` + `expectancy.py`）**：**308 变异体 / survived = 0**。迭代：
  1. 首跑 361 变异体 / survived = 21：`geometric_win_rate` 的三段零价判断（每段被后续顺序检查遮蔽）、
     `reward_risk` 的 `risk == 0.0`、`kelly_fraction` 的 `min(1.0, raw)`；`layer_notes` 的 `_trend` / `_odds` /
     `_exit` / `_portfolio` 边界与 `describe_layers` 的 `title`；
     修法：`reward_risk` 的 `risk == 0.0` → `if not risk`；`geometric_win_rate` 零价判断 →
     `all(price > 0.0 for price in (...))`；补「单价 < 1」「odds 门槛等值」「降级标签变体」「`stop=` 无来源」
     「Kelly `raw > 1` 截断」用例；
  2. 复跑 308 变异体 / survived = 8（`entry <= 1.0`、`min` 去掉 `entry`、`min(2.0, raw)`、`title=None`×3、
     `partition` → `rpartition`）；再补「小额价格」「`raw>1`」「`title` 断言」「多段 `|`」用例，
     并把 `min(...)` 换成 `all(...)`（消掉「去 entry」这个等价体）；
  3. 复跑 **308 变异体 / survived = 0**。
- **`batch26`（`engine/pipeline.py`）/ `batch50`（`watchlist_report.py`）/ `batch12`（`app/decision.py`）/
  `batch57`（`email_digest.py`）**：本卡改了这四个文件；`batch26` 从 452 变异体增至 **599**（新增
  `_head_reasoning` / `_mid_reasoning` / 三处早退 `reasoning` 字典 / `reasoning=` 传参）。
  **全量复跑按卡 7-6 §5 / 卡 8-14 先例登记 CI 待办**
  （`uv run python scripts/mutmut_scope.py --run batch26|batch50|batch12|batch57`）；
  本轮以 `tests/test_engine_pipeline.py` 等 455 项受影响用例 + `diff_coverage` **99.92%** 兜底，
  并新增了早退 reasoning 的三组精确断言（预检 / L5 / L6 + L9）。

