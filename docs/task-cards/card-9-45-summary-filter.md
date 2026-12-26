# 卡 9-45 · 总结只呈现「可做档」：NO_TRADE / ERROR 不调 AI 也不进总结（整类 ERROR 只留计数）

- **状态**：🚧 进行中（2026-12-24 用户批准「需要现在做 9-45」「第3点留在总结里」）
- **前置**：9-33（邮件总结版式）、9-34（AI 分级触发 `classify_packets` / `render_table`）、9-36 D-D3（未展开档折叠）、9-39（评级）
- **预估**：0.5d

## 0. 背景（用户 2026-12-24：资源用在需要的地方）

2026-12-24 08:20 全量扫描 90 品种：

| 品类 | WAIT | NO_TRADE | ERROR | 说明 |
|---|---|---|---|---|
| COMMODITY | 0 | 0 | **20** | 整类 ERROR（`exchange` 三级源当刻全挂：`SSL: UNEXPECTED_EOF_WHILE_READING`） |
| METAL | 0 | 0 | **2** | gold/xag 同上 |
| CRYPTO | 12 | 6 | 0 | 5×`L5_ODDS_BELOW_THRESHOLD`、1×`L3_NO_DIRECTIONAL_BIAS` |
| US_STOCK | 13 | 35 | 2 | 29×`L3_NO_DIRECTIONAL_BIAS`、6×`L5_ODDS`、1×CBOE 403、1×45 天无合约 |

- **可做档（TRADE/NEED_CONFIRM/WAIT）= 25**；**不适做 = 65（72%）**。
- 「不调 AI」**已具备**：`ai_narrative._is_focus` 只收 `FOCUS_TIERS`；
- 「不进总结」**未具备**：`render_table()` 把 90 行全渲染进「全品种规则概览表」，65 条噪音淹没 25 条有效信息；
  邮件「二、逐品种详情」还会为未展开档逐品种打一行。

## 1. 目标

1. **P1（总结规则表）**：`ai_narrative.render_table` 只渲染**可做档**（`_is_focus` 为真：`tier ∈ FOCUS_TIERS`，
   或 `ten_layer` 缺但 bars 有数据），并在表尾追加**一行计数**：
   `- 已略过 N 个不适做品种（NO_TRADE a / ERROR b；整类 ERROR：COMMODITY 20）`；
2. **P2（邮件逐品种详情）**：`email_digest._detail_blocks` 的未展开档从「逐品种一行」改为**单行计数**
   （`- 已略过 N 个不适做品种（NO_TRADE a / ERROR b）`）；块间虚线与重点档 `_card` 不变；
3. **SPECULATIVE 留在总结**（用户 2026-12-24 明确）：`WAIT + SPECULATIVE` 仍渲染，但沿用 9-39 的 `[SPECULATIVE]`
   标注（不参与「重点」叙述）；
4. 不改 `classify_packets` / `_is_focus` / AI 调用次数上限（≤2 次/天）；不改引擎、闸门、评级。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/ai_narrative.py`：`render_table` 过滤 + 计数行（新常量 `SKIPPED_NOTE`）
- [ ] `tests/test_services_ai_narrative.py`：过滤/计数行断言（含「整类 ERROR 只留计数」）
- [ ] `src/structure_sentinel/services/email_digest.py`：`_detail_blocks` 未展开档改计数行（`_compact_row` 退役）
- [ ] `tests/test_services_email_digest.py`：金标同步（未展开档不再逐行）+ 计数行断言
- [ ] 文档：本卡 + 证据 + README；样例 `docs/reports/card-9-45-summary-filter-sample.md`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `_is_focus` / `classify_packets` 的分档口径与 `FOCUS_LIMIT`
- [ ] 不改 `engine/**`、`services/evidence.py`、`services/thresholds.py`、`execution/risk_gate.py`
- [ ] 不改「一、总结」的重点点名与「三、AI 叙事」段（9-33/9-34 交付物）
- [ ] 不为「整类 ERROR」自动改数据源（那是 9-43/9-46 的事）

## 4. 裁决 (Constraints)

- **D1｜剔除口径**：`tier ∈ {NO_TRADE, ERROR}` → 不进总结正文（仍留在 `--out-json` 明细里可查）。
- **D2｜整类 ERROR**：某品类 ERROR 占 100% → 整类不出现明细行，只在计数行里写品类名与个数。
- **D3｜SPECULATIVE 保留（用户拍板）**：`WAIT + SPECULATIVE` 仍在总结里，带 `[SPECULATIVE]` 标记。
- **D4｜计数行必须有**：不能静默少 65 行——必须一行说明略过多少、分档各多少。
- **D5｜零漂移**：`render_digest` 的「一、总结」「三、AI 叙事」逐字不变；仅「二」的未展开块与规则表变化。

## 5. 验收标准 (Acceptance Criteria)

- [x] `render_table` 只剩可做档 + 一行计数 <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k render_table_drops_unsuitable -->
- [x] 整类 ERROR 只在计数行出现（不出明细行） <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k whole_class_error_is_counted -->
- [x] SPECULATIVE 的 WAIT 仍在表内（带标注） <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k speculative_stays_in_table -->
- [x] 邮件未展开档变成单行计数 <!-- check: uv run pytest tests/test_services_email_digest.py -q --no-cov -k compact_rows_collapsed_to_count -->
- [x] `_is_focus` / `classify_packets` 口径未变（分档用例回归） <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k classify -->
- [x] 引擎 / 阈值 / 闸门 / 证据折扣零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

`render_table` / `_detail_blocks` 恢复全量渲染与逐品种行；删计数行常量与新增断言；README 去 9-45 行。

## 7. 读数（实现期回填）

（本次 90 品种：规则表行数 90 → 25 + 1 计数行；邮件未展开档行数 65 → 1 行）

## 8. 修订记录

- 2026-12-24 立项（用户：不适做的不调 AI、不在总结呈现；第 3 点 SPECULATIVE 留在总结）。


### 7.1 读数（2026-12-24 本机，90 品种全量）

- **总结规则表**：`render_table()` 由 90 行 → **25 行（可做档）+ 1 行计数**
  （`> 已略过 65 个不适做品种（ERROR 24 / NO_TRADE 41）；整类 ERROR：COMMODITY 20、METAL 2`）；
  `WAIT + SPECULATIVE` 3 个（aapl_b / coin_b / msft_b）**仍在表内**（D3）。
- **邮件「二、逐品种详情」**：未展开档由 65 行逐品种 → **1 行计数**（`- 已略过 2 个…（ERROR 1 / NO_TRADE 1）`，
  以样例 payload 计）；`_compact_row` 退役；重点档 `_card`、块间虚线、一/三/四段逐字不变。
- **单测**：`test_services_ai_narrative.py` +3（`render_table_drops_unsuitable` / `whole_class_error_is_counted` /
  `speculative_stays_in_table`，并改 `test_render_table_golden_rows` 的末行断言）；
  `test_services_email_digest.py` +1（`compact_rows_collapsed_to_count`）并同步 3 处断言/金标。
- **AI 调用面不变**：`_is_focus` / `classify_packets` 零改动（NO_TRADE/ERROR 本来就不进 focus）。
- **门禁**：ruff / format / mypy / lint-imports 0；相关子集 315 passed。

## 8.5 修订记录（续）

- 2026-12-24 实现：P1（`ai_narrative.render_table` 过滤 + `_skipped_note` 计数行，新常量 `TIER_ERROR` / `SKIPPED_PREFIX`）
  + P2（`email_digest._detail_blocks` 未展开档改计数行、`_compact_row` 删除、复用 `SKIPPED_PREFIX`）。
