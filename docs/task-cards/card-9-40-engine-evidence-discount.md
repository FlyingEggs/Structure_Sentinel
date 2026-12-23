# 卡 9-40 · 引擎层证据折扣（`confidence` 不再只看赔率 + 关键层缺失时 `TRADE → NEED_CONFIRM` 弃权）

- **状态**：📝 待批准（用户 2026-12-23：「批准 9-39，并同时开 9-40（引擎层：折扣进 confidence、TRADE→NEED_CONFIRM 弃权）+ 9-41（补 L4 数据）」）
  —— **会动引擎口径与回测基线，按卡 9-39 §9 与卡 4-10 的先例需**二次明确批准**后才写代码**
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

- [ ] `src/structure_sentinel/engine/pipeline.py`：`CONFIDENCE_SCALE` 保持；新增 `EVIDENCE_FACTORS` /
      `evidence_factor(...)`；`confidence` 乘折扣；`tier` 弃权分支；`reasoning["layer_evidence"]`
- [ ] `src/structure_sentinel/services/layer_notes.py`：新原因码 `EVIDENCE_INCOMPLETE` 的文案 + `layer_evidence` 标签
- [ ] `src/structure_sentinel/services/watchlist_report.py`：`tier_of` / 评级取引擎的 factor（避免两套口径）
- [ ] 测试：`tests/test_engine_pipeline.py`（折扣/弃权/不降级矩阵）、`tests/test_services_layer_notes.py`、
      受影响金标（`test_backtest_calibration.py` / `test_engine_*` / `test_watchlist_report*`）
- [ ] 回测读数：`docs/reports/card-9-40-engine-discount-backtest.md`（7-5 / 7-8 两组基线前后对照）
- [ ] 文档：本卡 + 证据 + README

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改** `odds_ratio` / `CONFIDENCE_SCALE` 的语义与阈值（`thresholds.py` 不动）；
      真正「校准赔率 → 经验胜率（isotonic）」是 **P2 另一张卡**（需要 7-5 的 trade log 与留出集）
- [ ] 不改 `execution/risk_gate.py` 的合规/仓位上限口径；不改 `models/**` 字段集（`TradePlan` 只加 `reasoning` 键）
- [ ] 不改 `services/adapters/**`（L4 数据缺失的根因在 **卡 9-41**，不在本卡）
- [ ] 不改 AI 叙事层（9-31/9-34）、不改邮件排版（9-36 D / 9-39 已定）
- [ ] 不做实盘（`LiveTrader` 仍按 4-10 需二次批准）；不新增依赖

## 4. 裁决 (Constraints)

- **D1｜单一事实源**：折扣因子与评级只在引擎一处定义，`services/watchlist_report.py` / `email_digest.py` **读**引擎结论，
  不再各算一套（9-39 的 `CREDIBILITY_FACTORS` 改为引用引擎常量，删重复表）。
- **D2｜`confidence` 口径变更必须留痕**：结果 JSON / 卡片 / 邮件标注 `置信度 = min(1, 赔率/3) × 证据折扣(0.30…)`；
  旧值可通过 `赔率置信度（未折扣）` 字段追溯。
- **D3｜弃权范围（保守）**：只对 `factor ≤ 0.45` 且 `decision == TRADE` 生效；`NEED_CONFIRM` 不变的；
  已 `NO_TRADE` / `ERROR` 不动。原因码 `EVIDENCE_INCOMPLETE`。
- **D4｜回测诚实性（卡 4-12 口径）**：本卡**必须**重跑 7-5 / 7-8 的基线并把读数写进 §7；
  **若样本外 PF 变差超过 10% 或成交归零 → 默认回退（不合并）**，并在卡里记录原因。
- **D5｜零回归**：`--instrument btc` 的十层/闸门/仓位在 `factor == 1.00` 的情况下必须与改动前**逐字段相同**
  （用现有金标断言证明）。

## 5. 验收标准 (Acceptance Criteria)

- [ ] 单测通过 <!-- check: uv run pytest tests/test_engine_pipeline.py tests/test_services_layer_notes.py -q --no-cov -->
- [ ] 折扣矩阵：`factor == 1.00` 时 `confidence` 与改动前逐字相同（金标等值）
- [ ] 弃权：`factor ≤ 0.45` 的 TRADE → `WAIT_CONFIRMATION` + `EVIDENCE_INCOMPLETE`；HIGH/MEDIUM 不降级
- [ ] `reasoning` 含 `layer_evidence`（`factor=…|RATING`）
- [ ] 回测读数写入 §7（7-5 / 7-8 前后对照；变差则如实记录并回退）
- [ ] 呈现层不再有重复折扣表 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/watchlist_report.py').read_text(encoding='utf-8'); sys.exit(0 if 'CREDIBILITY_FACTORS' in t else 1)" -->
- [ ] Lint 0 error <!-- check: uv run ruff check . -->
- [ ] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [ ] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch26` / `batch33`（`engine/pipeline.py`）复跑：survived = 0 或逐条记录等价（按惯例不勾）

## 6. 回退方案

`git revert` 本卡提交即可（引擎单点改动）；回测读数与样例一并回退。

## 7. 读数（实现期回填）

（回测前后对照 + 折扣/弃权矩阵读数）

## 8. 修订记录

- 2026-12-23 立项（用户批准开卡）：承接 9-39「把折扣从邮件落到引擎」；需二次批准（动引擎口径 + 回测基线）。
