# 卡 9-67 · focus 输出截断稳健性（`finish_reason=length`）+ 商品对账方向词（增/减）

- **状态**：✅ 已完成（2026-12-26 真跑复盘 → 用户「需要」→ 实现 + 真网验证；读数见 §7）
- **前置**：9-59（`DEFAULT_MAX_TOKENS` 8192 + thinking）、9-61（`cross_check_evidence`）、9-64（商品 / 金属对账规则）
- **预估**：0.5–1d（客户端一处报错 + 正则方向词；**不改判定**）

## 0. 背景（2026-12-26 15:1x 真跑复盘）

1. **focus 一次要 11 条时被截断**：`ai_report --mode focus` 在 focus=11（9 加密 + 2 美股）时
   `focus.error = SnapshotValidationError: ai_narrative.reply: 回复不是合法 JSON`、`items=0`（整轮 focus 空，邮件 AI 段只剩规则表）；
   降到 `--focus-limit 8` 仍同样失败，**降到 5 才成功**（`searches=19`）。
   根因：`thinking` 的推理 token 也计入 `max_tokens=8192`，11 条 JSON + 联网搜索会把输出顶到上限（`finish_reason=length`），
   拿到的 content 是**半截 JSON**，于是被 `parse_reply` 报成「回复不是合法 JSON」——错误信息误导（看不出是截断）。
2. **商品对账假阳性**：同一轮单独跑 4 个真实商品 packet（RB/M/HC/MA）时，AI 写「席位净多**减**2625」，
   `SEAT_RE` 把「减」当填充词、把数字解析成 `+2625`，与程序 `seat_net_long_change=-2625` 判 `conflict（差 200%）`
   —— 断言本身是对的，是我们**没识别方向词**。
3. 同轮两个「正常」现象（记录，不改）：AI 给 MA 的 `levels.stop=3189 / target=3307` 不在事实价位集 → 被价位幻觉守卫降级
   「不确定」；MA 重复条目被丢弃并记 problem。
4. **复跑又一假阳性**：`focus: LLY 外证与程序数字冲突（价位带 12–14）` —— `PRICE_BAND_RE` 把**日期片段**
   （`12-14` / `2026-12`）当成价位带 → 偏离 `last_close` 100% → 误报 `conflict`。

## 1. 目标

1. `services/sources/deepseek.py`：
   - `DEFAULT_MAX_TOKENS` 8192 → **16384**（真网验证 11 条一次过；若 API 拒收则回落并记录）；
   - 解析 `choices[0].finish_reason`：`== "length"` → 抛**带说明**的 `DataSourceError`
     （如 `deepseek.choices[0].finish_reason=length（输出被 max_tokens 截断）`），取代含糊的「回复不是合法 JSON」；
2. `services/ai_narrative.py`：商品 / 金属对账规则（席位净多 / CFTC 净多 / 仓单）**识别方向词**：
   无显式正负号时，数字前的 增/升/上升/增加 → 正、减/降/下降/减少 → 负；
3. `services/ai_narrative.py`：价位带对账**跳过日期片段**（`1900≤a≤2100 且 1≤b≤12` 的年-月、`1≤a≤12 且 1≤b≤31`
   的月-日，且两段都是纯整数）；
4. **不改** `FOCUS_LIMIT`（仍 12）、预算（≤2 次/天）、不加重试；不改判定。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/deepseek.py`（`DEFAULT_MAX_TOKENS` + `finish_reason` 检查）
- [ ] `src/structure_sentinel/services/ai_narrative.py`（`_claim_value` 方向词 + 三处规则改用）
- [ ] 测试：`tests/test_sources_deepseek.py`、`tests/test_services_ai_narrative.py`
- [ ] 本卡 + 证据 + `docs/task-cards/README.md`

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `FOCUS_LIMIT` / `DAILY_CALL_BUDGET` / prompt 文案；不加自动重试
- [ ] 不改 `email_digest` / `watchlist_report` / `market_packet`；不加依赖
- [ ] 不改 `engine/**`、`execution/**`、`thresholds.py`、`funding_flow.py`

## 4. 裁决（开工确认）

- **D1｜`max_tokens=16384`**：先真网验证（11 条 focus 一次过）；若 API 拒绝该值 → 回落 8192 并在 §7 记明；
- **D2｜`finish_reason=length` 只报错不重试**（预算敏感：重试要花钱）；
- **D3｜方向词表固定**：`("增","升","上升","增加")` → 正；`("减","降","下降","减少")` → 负；显式 `+/-` 优先；
- **D4｜判定零改动**（沿用 9-59 的机读 check）。

## 5. 验收标准 (Acceptance Criteria)

- [x] `finish_reason=length` → `DataSourceError` 且文案点明「截断」（content 非空也算截断） <!-- check: uv run pytest tests/test_sources_deepseek.py -q --no-cov -k "truncat or length or stop_reply" -->
- [x] 默认 `max_tokens` 为 16384（payload 断言） <!-- check: uv run pytest tests/test_sources_deepseek.py -q --no-cov -k "max_tokens or payload" -->
- [x] 席位净多 / CFTC 净多 / 仓单：`减` / `降` 判负、`增` / `升` 判正；与程序值对账正确 <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "asset_specific_cross_check or direction_word or seat or cftc or warrant" -->
- [x] 价位带跳过日期片段（`12-14` / `2026-12` 不再被当价位带） <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "date_fragments or price_band" -->
- [x] 程序判定零改动 <!-- check: uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)" -->
- [x] 引擎 / 执行 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

单提交 `git revert`：客户端与正则两处，判定未动。

## 7. 读数（实现期回填）

### 7.1 真网（2026-12-26 本机，`DEEPSEEK_API_KEY` 取自 User 环境变量）

- **截断修复生效**：`ai_report --mode focus`（**不加 `--focus-limit`，11 条**）→
  `packets=50 focus_items=11 skipped=39 called=2 problems=1`（改前 11 条 / 8 条全失败、5 条才成）；
  `searches=13`；`problems=1` 是下面的日期误配，不是截断；
- **方向词修复生效**：复跑商品 4 条（RB/M/HC/MA）时，AI 写「席位净多**减**2625」→ **不再出现** `席位净多 conflict`；
  且 `仓单 139041` 判 `match（差 0%）`；
- **日期误配已抓现行**：同一轮 `problems=['focus: LLY 外证与程序数字冲突（价位带 12–14）']`；
  修复后用**同一份 AI 输出**重新对账：`LLY → []`、`LINK / TRX → 价位带 unverified`、`BTC → 资金费率 match`，**0 条 conflict**；
- 两个「正常」现象继续观察：AI 给 MA 的 `levels.stop / target` 不在事实价位 → 降级「不确定」；MA 重复条目被丢弃并记 problem。

### 7.2 门禁读数（2026-12-26 本机）

- 单测 **+8**：`tests/test_sources_deepseek.py` +2（`finish_reason=length` 截断报错 / `stop` 与缺字段不误报）+ 既有
  `max_tokens` 金标 8192 → 16384；`tests/test_services_ai_narrative.py` +5 参数化方向词（席位 / CFTC / 仓单，含 `减/增/降`）
  +3 日期片段跳过；`DEFAULT_MAX_TOKENS` 相关断言同步；
- 全量 **4842 passed / 分支覆盖 99.22%**（改前 4832）；逐文件 135 个全 ≥90%；
  ruff / format / mypy（322 文件）/ lint-imports（11 kept, 0 broken）全 0；
- 证据：`docs/evidence/card-9-67-focus-truncation-and-commodity-claim-signs.md`。

### 7.3 实现期说明

- 方向词表：只列**负向**词（`减 / 降 / 下降 / 减少`），**正向是默认**（`abs`）——比逐字列举正向词更稳
  （`增/升` 不单列，缺失时仍按正数处理，符合模型绝大多数写法）；
- 日期片段判定：两段都是纯整数，且 `1900≤a≤2100, 1≤b≤12`（年-月）或 `1≤a≤12, 1≤b≤31`（月-日）→ 跳过；
  代价：`10–25` 这类「纯整数小价位带」也会被当成日期跳过（对当前 53 个品种的真实价位量级可接受，已在 `_date_like` 注释写明）；
- `finish_reason=length` 在客户端就报错（带「max_tokens 截断」字样），下游不再误报「回复不是合法 JSON」。

## 8. 修订记录

- 2026-12-26 立项（真跑复盘 3 条：截断 / 对账方向词 / 幻觉守卫正常）；用户「需要」→ 开工。
- 2026-12-26 实现 + 真网验证（见 §7）：`DEFAULT_MAX_TOKENS` 8192→16384（11 条一次过）、`finish_reason=length` 明确报错、
  方向词定号、**另修**复跑中暴露的「日期片段被当价位带」（`_date_like`）；README 索引已更新。
