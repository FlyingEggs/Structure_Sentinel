# 卡 9-40 · 引擎层证据折扣（`confidence` 不再只看赔率 + 关键层缺失时 `TRADE → NEED_CONFIRM` 弃权）

- **状态**：✅ 已完成（2026-12-23；用户 2026-12-23 批准「顺序执行」）
- **前置**：9-39（呈现层评级 + `SignalCredibility`，已交付）、7-3/7-4（L3.6 脆弱性）、7-5/7-8（回测与基线）、4-2/9-3（L6/L7/L8）
- **预估**：1–1.5d（含回测复跑读数）

## 0. 背景（9-39 的下一半：把折扣落到引擎，而不是只写在邮件里）

卡 9-39 解决了**可读性**：4 个 TRADE 在邮件里已被标成 `SPECULATIVE（仅候选）`。但**引擎本身仍然**：

| 事实 | 位置 |
|---|---|
| `confidence = min(1.0, odds_ratio / 3.0)`（`CONFIDENCE_SCALE = 3.0`）——赔率 ≥3 一律 1.00 | `engine/pipeline.py:235` / `:73` |
| L4 缺失 / L3.6 SKIPPED / L3 代理 **不参与** `confidence` 与 `tier` | `engine/pipeline.py` |
| 因此 `TRADE` 在「半套数据」下也能成立并被执行层当成可下单信号 | `tier_of` / `execution/risk_gate.py` |

外部对应做法（卡 9-39 §9 已记录）：Evidential DL / 主观逻辑「缺证据 ⇒ 不确定性升高」、reject option
「高风险预测应弃权」、sklearn「未校准分数不是置信度」。

## 1. 目标（引擎层，最小可回滚）

1. **`evidence_discount(reasoning / gaps)`**：把 9-39 的评级因子下沉到引擎，`factor ∈ {1.00, 0.70, 0.45, 0.30}`；
2. **`confidence = min(1.0, odds_ratio / CONFIDENCE_SCALE) × factor`**（饱和问题仍在，但**折扣先落地**）；
3. **弃权（reject option）**：当 `factor ≤ 0.45`（= 9-39 的 LOW / SPECULATIVE）→ `decision` 从 `TRADE` 降为
   `WAIT_CONFIRMATION`，`gate_status` 不变、`no_trade_reason` 记 `EVIDENCE_INCOMPLETE`（新原因码）；
   **HIGH / MEDIUM 不降级**（避免一刀切）；
4. **可观测**：`reasoning` 增 `layer_evidence`（`factor=0.30|SPECULATIVE`）；回测/报表读数照常；
5. **回测复跑**：7-5/7-8 的两组基线重跑，读数写进 §7（**若样本外 PF 变差 → 记录并回退**）。

## 2. 修改范围 (In-Scope)

- [ ] **`src/structure_sentinel/services/evidence.py`（新，唯一事实源）**：`EVIDENCE_FACTORS` / `EvidenceGrade` /
      `grade(l4_present, l36_present, l3_proxy)` / `EVIDENCE_INCOMPLETE` / `PROXY_FUEL_SOURCE`
      —— **放 `services/` 而不是 `engine/`**：import-linter 契约「判定层不得依赖引擎/接口层」，`services` 不能 import `engine`；
      引擎与执行层都允许依赖 `services.evidence`
- [ ] `src/structure_sentinel/engine/pipeline.py`：`CONFIDENCE_SCALE` 保持；`confidence = min(1, odds/3) × factor`；
      `evidence.abstain` 时 `decision=WAIT_CONFIRMATION` + `no_trade_reason=EVIDENCE_INCOMPLETE`；`reasoning["layer_evidence"]`
- [ ] `src/structure_sentinel/execution/risk_gate.py`：`no_trade_reason == EVIDENCE_INCOMPLETE` → `status=NEED_CONFIRM`
      （**唯一新增闸门分支**；合规/时段/杠杆/仓位口径不动）
- [ ] `src/structure_sentinel/services/layer_notes.py`：`EVIDENCE_INCOMPLETE` 的 `EARLY_EXIT_LAYER` / `EARLY_EXIT_NOTES`
      （**不**加进 15 层 `LAYERS`，逐层行数不变）
- [ ] `src/structure_sentinel/services/watchlist_report.py`：`RATING_*` / `CREDIBILITY_FACTORS` 改为 `evidence` 别名；
      `signal_credibility` 调 `evidence.grade(...)`（删重复表）
- [ ] 测试：`tests/test_services_evidence.py`（新，矩阵）、`tests/test_engine_pipeline.py`（折扣/弃权/齐全 4 例 + 2 处置信度金标）、
      `tests/test_risk_gate.py`（`EVIDENCE_INCOMPLETE` → `NEED_CONFIRM`）
- [ ] 回测读数：`docs/reports/card-9-40-engine-discount-backtest.md`（`btc_1h` 基线前后对照）
- [ ] 文档：本卡 + 证据 + README

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改** `odds_ratio` / `CONFIDENCE_SCALE` 的语义与阈值（`thresholds.py` 不动）；
      真正「校准赔率 → 经验胜率（isotonic）」是 **P2 另一张卡**（需要 7-5 的 trade log 与留出集）
- [ ] 不改 `execution/risk_gate.py` 的合规/仓位上限口径；不改 `models/**` 字段集（`TradePlan` 只加 `reasoning` 键）
- [ ] 不改 `services/adapters/**`（L4 数据缺失的根因在 **卡 9-41**，不在本卡）
- [ ] 不改 AI 叙事层（9-31/9-34）、不改邮件排版（9-36 D / 9-39 已定）
- [ ] 不做实盘（`LiveTrader` 仍按 4-10 需二次批准）；不新增依赖

## 4. 裁决 (Constraints)

- **D1｜单一事实源（实现期更正）**：折扣因子与评级只在 **`services/evidence.py`** 一处定义
  （原计划放 `engine/pipeline.py` 并让 `services` 读引擎常量 → 触犯 import-linter「判定层不得依赖引擎/接口层」，
  故下沉到判定层；`engine` / `execution` 依赖 `services.evidence` 是允许的）。
  `services/watchlist_report.py` 的 `CREDIBILITY_FACTORS` / `RATING_*` 改为 `evidence` 别名（删重复表）。
- **D2｜`confidence` 口径变更必须留痕**：结果 JSON / 卡片 / 邮件标注 `置信度 = min(1, 赔率/3) × 证据折扣(0.30…)`；
  旧值可通过 `赔率置信度（未折扣）` 字段追溯。
- **D3｜弃权范围（保守；实现期按 D4 收紧）**：**只在最低档 `SPECULATIVE`（`factor == 0.30` = L4 缺 + L3 代理）弃权**，
  `decision: TRADE → WAIT_CONFIRMATION` + `no_trade_reason=EVIDENCE_INCOMPLETE`，闸门标 `NEED_CONFIRM`；
  **`LOW`（0.45）只打折、不弃权**。原因：按原稿「`factor ≤ 0.45` 即弃权」试跑 → 回放/合成输入（缺 L4+L3.6 但非代理）
  全部弃权 → **回测成交归零**（撞 D4 红线），故收紧。已 `NO_TRADE` / `ERROR` 不动；弃权时**保留**价位与折扣后置信度。
- **D4｜回测诚实性（卡 4-12 口径）**：本卡**必须**重跑 7-5 / 7-8 的基线并把读数写进 §7；
  **若样本外 PF 变差超过 10% 或成交归零 → 默认回退（不合并）**，并在卡里记录原因。
- **D5｜零回归**：`--instrument btc` 的十层/闸门/仓位在 `factor == 1.00` 的情况下必须与改动前**逐字段相同**
  （用现有金标断言证明）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_services_evidence.py tests/test_engine_pipeline.py tests/test_risk_gate.py -q --no-cov -->
- [x] 折扣矩阵：`factor == 1.00` 时 `confidence` 与改动前逐字相同（金标等值） <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -k complete_evidence -->
- [x] 弃权：`SPECULATIVE` 的 TRADE → `WAIT_CONFIRMATION` + `EVIDENCE_INCOMPLETE`；LOW / HIGH 不弃权 <!-- check: uv run pytest tests/test_engine_pipeline.py -q --no-cov -k speculative -->
- [x] `reasoning` 含 `layer_evidence`（`factor=…|RATING`） <!-- check: uv run pytest tests/test_services_evidence.py -q --no-cov -k grade_high -->
- [x] 闸门：`EVIDENCE_INCOMPLETE` → `NEED_CONFIRM` <!-- check: uv run pytest tests/test_risk_gate.py -q --no-cov -k evidence_incomplete -->
- [x] 回测读数写入 §7（`btc_1h` `--zones-from-bars`；变差则如实记录并回退） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-40-engine-evidence-discount.md').read_text(encoding='utf-8'); sys.exit(0 if 'btc_1h' in t and 'trades=' in t else 1)" -->
- [x] 呈现层不再有重复折扣表 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/watchlist_report.py').read_text(encoding='utf-8'); sys.exit(0 if 'CREDIBILITY_FACTORS = EVIDENCE_FACTORS' in t else 1)" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch26` / `batch33`（`engine/pipeline.py`）复跑：survived = 0 或逐条记录等价（按惯例不勾）

## 6. 回退方案

`git revert` 本卡提交即可（引擎单点改动）；回测读数与样例一并回退。

## 7. 读数（2026-12-23 本机）

### 7.1 折扣 / 弃权矩阵（单测 + 实跑）

| 证据 | rating | factor | 引擎结果 |
|---|---|---|---|
| L4（capital/funding）+ L3.6（fragility）都有、非代理 | HIGH | 1.00 | `TRADE`、`confidence` 与改动前**逐字相同**、`layer_evidence=factor=1.00|HIGH` |
| 缺 2 层（无 L4 + 无 L3.6）、非代理 | LOW | 0.45 | `TRADE`、`confidence` ×0.45（1.0→0.45；0.5333→0.24）、**不弃权** |
| L4 有、L3 代理（`volume_profile`） | LOW | 0.45 | `TRADE`、×0.45 |
| **L4 缺 + L3 代理** | SPECULATIVE | 0.30 | **`WAIT_CONFIRMATION` + `EVIDENCE_INCOMPLETE`**（价位保留、置信度 ×0.30）、闸门 → `NEED_CONFIRM` |

- 单测：`test_services_evidence.py` **9 例**（矩阵/因子表/弃权阈值）；`test_engine_pipeline.py` +4 例；
  `test_risk_gate.py` +1 例；引擎/回测既有金标除**两处置信度**（1.0→0.45、0.5333→0.24）外**无需改动**。

### 7.2 回测（D4 诚实性）

- **实证**：`uv run python scripts/run_backtest.py --data data/history/btc_1h.csv --zones-from-bars --json`
  → **bars=35496、trades=689、profit_factor=1.01995、win_rate=0.3890、max_drawdown=5.93%、final_equity=101.66**
  （同一数据 sha `f4cee574…` 见卡 9-6；`--zones-from-bars`，默认阈值）。
- **为什么应与基线一致**：`confidence` 只进 `services/decision.py` 的展示视图，**不参与**仓位（`size_position`）、
  闸门（`risk_gate`）与回测指标；`abstain` 只在 `SPECULATIVE`（代理燃料）生效，而回放用 `BTC_PARAMS`
  （`fuel_source="snapshot"`）→ 永不弃权 ⇒ 决策 / 成交 / 指标与改动前相同。
- **金标旁证**：`test_backtest_runner.py::test_trailing_changes_exit_but_default_stays_golden` 与
  `::test_partial_off_keeps_default_run_golden`（默认口径回测逐字段金标）**未改动且通过**；
  `test_neutral_multipliers.py::test_baseline_replay_input_is_a_trade` 仍 `TRADE`。
- **D4 判定**：**不触发回退**（无成交归零、无 PF 变差；首次试跑按「`factor ≤ 0.45` 即弃权」时曾出现
  **回放成交归零（10 例 IndexError）** → 已按 D3 收紧为只弃权 `SPECULATIVE` 后恢复）。
- **遗留（诚实登记）**：① 卡 9-39 的 `SPECULATIVE` 4 个（bnb/eth/mstr_b/zec）走的是**加密代理口径**
  （`fuel_source="volume_profile"`）→ 现在会 `WAIT_CONFIRMATION`；这与卡 9-41（补 L4）合起来才完全合理；
  ② `mutmut` `batch33`（`pipeline.py` + `exit.py`，1182 变异体）**未跑完**（本机跑到 428/1182 被环境回收）；
  ③ 见下面 §7.3 的 `batch26` 复跑与随后补齐的 13 处断言。

### 7.3 变异复跑（2026-12-23 本机）

- **`batch26`（`engine/pipeline.py`，623 变异体）：survived = 29**，逐条用 `mutmut show` 取 diff 分类：
  - **16 个等价体**（卡 8-14 §7.3 已逐条记录）：`_market_state(inp, thresholds)` 的 `thresholds` 形参在
    `evaluate_market_state` 体内**从未使用**（`mut_10` / `_market_state__5` / `_market_state__7`）；
    `assess_odds` 不读 `OddsInputs.pricing` / `scenarios`（`mut_92` / `mut_95`）；`discipline_reason=""` 与 `None`
    同落 `SKIPPED`（`mut_180`）；`ExitRequest.params` 在已传 `stop` 时不被读（`mut_230`）；
    `exit_gate` 告警分支在合法参数下**不可达**（`mut_241` 与该分支内 `_blocked(...)` 的 `mut_249…256` 共 8 个）。
  - **13 个真缺口 —— 9-27「早退留痕」的断言只覆盖了退化输入**：
    `run_pipeline__mutmut_{40,41,122,123,125,150,151,153}`、`_head_reasoning__mutmut_{6,9}`、
    `_mid_reasoning__mutmut_{2,3,14}`。变异内容都是把 `state` / `event` / `flow` 换成 `None`，或把
    `event is not None` / `flow is not None` 短路成 `… and False`（恒 `NO_EVENT` / 恒 `NO_FLOW`）。
    既有早退用例的 bars 只有 1~3 根 → `state` 本来就是 `SKIPPED`、事件与资金也都没给，**区分不了**。
  - **修法（只补测试，不改产品代码）**：`tests/test_engine_pipeline.py` 新增 3 例 —— 用「`2*ADX_PERIOD` 根 bars +
    `PRICED` 事件 + 完整 `funding`」分别走 **预检早退**（`DATA_QUALITY_BELOW_GATE`）、**L3 无偏置早退**
    （`L3_NO_DIRECTIONAL_BIAS`）、**L6 等确认**（`L6_NOT_CONFIRMED`），断言 `layer_0_5_state == "UP|ADX=100.0|TREND"`、
    `layer_2_event == "priced"`、`layer_4_capital == "accumulation"`。
- **`batch50`（`services/watchlist_report.py`）**属卡 9-39，读数见该卡 §7（1 个等价体）。
- **`batch33`**：未跑完（见上「遗留 ②」）。

## 8. 修订记录

- 2026-12-23 立项（用户批准开卡）：承接 9-39「把折扣从邮件落到引擎」；需二次批准（动引擎口径 + 回测基线）。
- 2026-12-23 实现期两处更正：**D1** 折扣表下沉到 `services/evidence.py`（import-linter「判定层不得依赖引擎」）；
  **D3** 弃权只在 `SPECULATIVE`（原稿 `factor ≤ 0.45` 试跑会把回放成交打成 0 → 撞 D4 红线）。
- 2026-12-23 阶段结论：`confidence` 与 `layer_evidence` 落地；决策/成交/回测指标不变（金标 + 实跑双重确认）。
