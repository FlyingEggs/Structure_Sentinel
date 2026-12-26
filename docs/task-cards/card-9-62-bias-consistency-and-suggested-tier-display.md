# 卡 9-62 · AI 建议档位进邮件分区 + `bias` 与触发结构方向一致性校验

- **状态**：✅ 已完成（2026-12-26；用户「批准 9-61（按 D1–D5 原样），做完按顺序接着做 9-62、9-60」；读数见 §7）
- **前置**：9-59（`bias` / `trigger_structure` / `suggested_tier` / `evidence`）、9-33（digest AI 段）、9-34（AI 分级与预算）
- **预估**：0.5–1d（纯展示与校验；**不改判定**）

## 0. 背景

- 9-59 真网读数（2026-12-26）里 **4 个品种 `bias` 与触发方向打架**：
  - `SOLUSDT`：`bias=SHORT`，但 `trigger=放量站上62.69并在62.09上方站稳`、`trigger_structure=放量突破62.69后回抽不破62.09`；
  - `ADAUSDT`：`bias=SHORT`，`trigger=放量站上0.1345`；
  - `LINKUSDT`：`bias=SHORT`，`trigger=放量突破8.117`；
  - 邮件里读起来自相矛盾（方向说空、触发却在等向上确认）；
- `suggested_tier` 现在逐条并列一行（「建议档位：NEED_CONFIRM（AI 建议，程序 tier 未被改写）」），
  10 个重点里 7 个 `NEED_CONFIRM` / 3 个 `WAIT` 散在 10 段文字里 ⇒ **看不出 AI 认为哪几个更接近可做**。

## 1. 目标

1. `ai_narrative.validate_focus`：新增**方向一致性校验** → per item `bias_conflict: bool`
   （只在「`bias` 是 LONG 但 `trigger`/`trigger_structure` **只**出现下行词」或反向时置真；
   两个方向词都出现 → 不判冲突），冲突时追加一条 problem；
2. `email_digest.render_ai_block`：焦点条目按 `suggested_tier` **分组展示**
   （`TRADE → NEED_CONFIRM → WAIT → NO_TRADE → 空`），组首一行标题；段首加一行汇总
   `AI 建议档位：NEED_CONFIRM 7 · WAIT 3`；
   **只影响 AI 段展示顺序与计数**——程序 `tier`、`tier_counts`、邮件主题、分区计数一字不动；
3. `focus_item_extra_lines`：`bias_conflict` 为真时加一行 `⚠ 方向与触发结构矛盾（仅提示，不下结论）`；
4. `scripts/ai_report.py` 产物落盘 `bias_conflict`（md 与 JSON 同源）；
5. **缺省（无 `suggested_tier` / 无冲突）时 AI 段逐字不变**。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/ai_narrative.py`（`bias_conflict` 校验 + `focus_item_extra_lines` 一行 + 分组辅助）
- [ ] `src/structure_sentinel/services/email_digest.py`（`_ai_focus` 按档位分组 + 段首汇总）
- [ ] `scripts/ai_report.py`（若 md 渲染走 `ai_narrative`，只需透传字段）
- [ ] 测试：`tests/test_services_ai_narrative.py`、`tests/test_services_email_digest.py`、`tests/test_ai_report.py`
- [ ] 本卡 + 证据 + `docs/task-cards/README.md`

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `tier_of` / decision / gate / `tier_counts` / `render_summary_block` / 邮件主题
- [ ] 不改 9-59 已定的 prompt 主干与字段名；不加依赖；不新增 AI 调用（预算仍是 ≤2 次/天）
- [ ] 不改 `engine/**`、`execution/**`、`thresholds.py`、`funding_flow.py`
- [ ] 不把 `bias` / `suggested_tier` 写回程序 tier（D-A 约定继续有效）

## 4. 裁决（待批准时确认）

- **D1｜方向词表固定**：上行 = `上破 / 突破 / 站上 / 站稳 / 收复 / 上看`；下行 = `跌破 / 失守 / 下破 / 下看 / 转弱 / 回落`；
  只有「**单向**且与 `bias` 相反」才置 `bias_conflict`（双向出现不判，避免误报）；
- **D2｜分组只改展示**：AI 段内按 `suggested_tier` 分组排序；程序 tier 值与 `tier_counts` 不变；
- **D3｜`bias_conflict` 只提示**：不改 `verdict` / `confidence` / `suggested_tier` / 价位，不改程序判定；
- **D4｜缺省逐字不变**：旧产物（无新字段）渲染与今天完全一致（旧金标零改动）；
- **D5｜判定零改动**：沿用 9-59 的机读 check。

## 5. 验收标准 (Acceptance Criteria)

- [x] `bias_conflict`：单向反向词 → 真；双向词 → 假；无 `bias` → 假；并记 problem <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "bias_conflict or direction_conflict" -->
- [x] AI 段按 `suggested_tier` 分组 + 段首汇总（分组顺序固定） <!-- check: uv run pytest tests/test_services_email_digest.py -q --no-cov -k "suggested_tier or ai_block_group" -->
- [x] `focus_item_extra_lines` 冲突行（缺省不打印） <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "extra_lines" -->
- [x] 程序 tier 与计数零改动（`tier_counts` / 主题不变） <!-- check: uv run pytest tests/test_services_email_digest.py tests/test_services_watchlist_report.py -q --no-cov -k "tier_counts or subject or summary_block" -->
- [x] 程序判定零改动 <!-- check: uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)" -->
- [x] 引擎 / 执行 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

单提交 `git revert`；纯展示 + 提示字段，旧产物无新字段时逐字不变。

## 7. 读数（实现期回填）

### 7.1 真网一轮（2026-12-26 本机；与 9-61 同一份 packet）

```
uv run python scripts/ai_report.py --mode focus --budget-state data/state/ai_62_budget.json
```

- `focus_items=7 / called=2 / searches=18 / problems=0`；**`bias_conflict` 命中 0 / 7**（无误报）：
  本轮的 7 条 `bias` 与 `trigger` 自洽（LINKUSDT `bias=SHORT` + `trigger=跌破7.789…`、BNBUSDT `bias=LONG` + `trigger=放量突破476.0…`）；
  9-59 那轮出现过的 SOL/ADA `SHORT` + 「放量站上…」这类矛盾，本轮模型自己没再犯；
- 断言函数单测覆盖了 **8 组**正反例（单向反向 → 真；双向 / 无方向词 / `NEUTRAL` / `UNKNOWN` → 假），
  所以冲突一旦再出现会立刻标 `⚠` 并进 `problems`；
- 真实邮件 AI 段（同一份产物用 `render_ai_block` 渲染）分组后的样子：

```
- AI 建议档位：NEED_CONFIRM 4 / WAIT 2 / NO_TRADE 1
【建议档位 NEED_CONFIRM】（AI 建议，非程序判定）
- ZECUSDT · 中性 · 置信度 0.45
- BNBUSDT · 中性 · 置信度 0.55
- ADAUSDT · 中性 · 置信度 0.50
- LINKUSDT · 偏空 · 置信度 0.55
【建议档位 WAIT】（AI 建议，非程序判定）
- TRXUSDT · 中性 · 置信度 0.50
- AMZN · 中性 · 置信度 0.50
【建议档位 NO_TRADE】（AI 建议，非程序判定）
- LLY · 中性 · 置信度 0.45
```

- 程序 `tier` / `tier_counts` / 邮件主题**一字未动**（机读 check 保绿）。

### 7.2 门禁读数（2026-12-26 本机）

- 新增单测 **17 例**：`tests/test_services_ai_narrative.py` +15（`bias_conflict` 8 参数化 + `direction_of` 4 参数化 +
  `validate_focus` 两条 + `extra_lines` 一条）、`tests/test_services_email_digest.py` +2（分组 + 缺省不分组）；
- 全量 **4796 passed / 分支覆盖 99.19%**；逐文件 135 个全 ≥90%；改动行 **98.68%**；
  ruff / format / mypy（322 文件）/ lint-imports 11·0 全 0；
- 证据：`docs/evidence/card-9-62-bias-consistency-and-suggested-tier-display.md`。

## 8. 修订记录

- 2026-12-26 立项（9-59 收尾复盘 2/3：AI 输出内部一致性 + 可读性）；待批准。
