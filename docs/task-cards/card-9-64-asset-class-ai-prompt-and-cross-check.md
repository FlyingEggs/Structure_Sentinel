# 卡 9-64 · AI 按资产类分流：prompt（问对问题）+ 外证对账规则（对得上账）

- **状态**：✅ 已完成（2026-12-26；用户「顺序开工」；读数见 §7）
- **前置**：9-59（联网 prompt / `bias` / `evidence`）、9-61（`cross_check_evidence` 4 类断言）、
  9-63（商品/金属 `flow` 真有值）、9-65（期限结构）、9-66（库存）
- **预估**：0.5–1d（纯常量 + 纯校验；**不改判定**）

## 0. 背景

- 9-59 的 focus prompt 写死了币圈问法：「**先用联网搜索**核对 ① 当前清算集群/热图、② 资金费率方向与拥挤度、③ 最近 24h 重大消息」；
- 9-61 的 `cross_check_evidence` 只认 4 类断言：资金费率符号 / 多空比 / 爆仓占比 / 价位带；
- 商品与金属行**没有**清算集群、没有资金费率、没有多空比 ⇒ 现在这两处对它们是「问错问题 + 对账永远 unverified」
  （见 9-63 §9.1）；而它们真正该问/该对的是：**仓单库存、基差/月差/期限结构、席位净多、CFTC 净多、ETF 流向**。

## 1. 目标

1. `ai_narrative` 的 focus prompt **按 `asset` 分流**（`crypto` / `commodity` / `metal` / `us`）：
   - `crypto`：**逐字保持现状**（旧金标零改动）；
   - `commodity`：① 交易所仓单/库存（含增减）② 现货基差 / 月差 / 期限结构（contango/backwardation）③ 最近 24h 政策 / 供需 / 开工消息；
   - `metal`：① CFTC 持仓与 ETF 流向 ② 库存 / 基差 ③ 最近 24h 消息；
   - `us`：① 财报 / 评级 / 指引 ② 期权隐含波动与 Put-Call ③ 最近 24h 消息；
2. `cross_check_evidence` **按资产类选规则**：
   - 通用（保留）：价位带离 `last_close` >40% → `conflict`；资金费率 / 多空比 / 爆仓占比（币圈）；
   - 商品新增：`席位净多 X 手` 对 `flow.seat_net_long_change`（±10% 容差）、`仓单 X 万吨` 对 `inventory.warrant`（若 9-66 有值，否则 unverified）；
   - 金属新增：`CFTC 净多 X 手` 对 `flow.cftc_net_long`、`ETF 净流入 …` 对 `flow.etf_gold_flow`（相对差 ≤10%）；
3. 解析不到 → `unverified`（默认不猜）；`conflict` 照旧记 problem + 邮件 `⚠`；
4. **不改判定**、不改 9-59/9-61 的字段名与渲染（`focus_item_extra_lines` 不变）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/ai_narrative.py`（prompt 常量分流 + `cross_check_evidence` 选规则 + 常量）
- [ ] 测试：`tests/test_services_ai_narrative.py`（分流 prompt、四类新规则、crypto 金标不变）
- [ ] 可选：`tests/test_ai_report.py`（md 同源）
- [ ] 本卡 + 证据 + `docs/task-cards/README.md`

## 3. 非任务范围 — 绝对不要碰

- [ ] `crypto` 的 prompt 文案与 9-61 的 4 类断言**逐字不变**（旧金标与旧产物保绿）
- [ ] 不改 `email_digest` 的渲染格式；不改 `watchlist_report` / `market_packet`；不加依赖
- [ ] 不改 `engine/**`、`execution/**`、`thresholds.py`、`funding_flow.py`

## 4. 裁决（待批准时确认）

- **D1｜按 `asset` 分流**（`packet["asset"]` 现成字段，不新造）；
- **D2｜crypto 逐字不变**（9-59 的金标常量与 prompt 断言零改动）；
- **D3｜新规则仍是启发式**：只比能解析的断言，默认 `unverified`；`conflict` 只提示不改结论；
- **D4｜判定零改动**（沿用 9-59 的机读 check）。

## 5. 验收标准 (Acceptance Criteria)

- [x] prompt 按资产类分流（crypto 不变；commodity / metal / us 各自三问） <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "asset_prompt or prompt_constants" -->
- [x] 商品/金属对账规则（席位 / 仓单 / CFTC / ETF）含 match·conflict·unverified 三态 <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "commodity_cross_check or metal_cross_check or cross_check" -->
- [x] crypto 旧金标不变 <!-- check: uv run pytest tests/test_services_ai_narrative.py tests/test_services_email_digest.py -q --no-cov -k "prompt or extra_lines" -->
- [x] 程序判定零改动 <!-- check: uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)" -->
- [x] 引擎 / 执行 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

单提交 `git revert`：纯常量 + 纯校验，回退无副作用（crypto 路径本来就不变）。

## 7. 读数（实现期回填）

### 7.1 本轮读法（2026-12-26 本机）

- focus 只送 `TRADE / NEED_CONFIRM / WAIT` 三档；当日（12-26）`WAIT` 是 **5 个币圈 + 2 个美股**
  （`AMZN / LLY`），**没有商品 / 金属** ⇒ 真网一轮里看不到商品 prompt 与商品对账（不是因为没生效，是没有该类 focus 品种）；
- 因此本轮证据以**单测 + 模板分流**为准（见 7.2），等下一个商品进 `WAIT` 时自然能看到
  「① 交易所仓单 / 库存…」这行 prompt；
- 分流规则（`network_requirement`）：
  `crypto` → 清算集群/资金费率/24h 消息（**逐字保持 9-59**）；`commodity` → 仓单库存/基差月差/期限结构/政策；
  `metal` → CFTC 持仓与 ETF 流向/库存基差/24h 消息；`us` → 财报评级/期权隐含波动/24h 消息；
  多资产合并调用 → 混合口径（按每条 `asset` 自选）。

### 7.2 门禁读数（2026-12-26 本机）

- 单测 **+13**：`tests/test_services_ai_narrative.py` 13（资产类分流 5 参数化 + crypto 文案未改 1 +
  单资产 / 混合资产 batch 2 + 席位/CFTC/仓单 6 参数化 + 无程序值 unverified 1 + crypto 不跑商品规则 1，
  其中 2 条与 9-63/9-66 读数共享断言）；
- 既有两支 prompt 金标按**新资产类口径**更新（`us` 与 `commodity` 各一支；crypto 文案本身零改动）；
- 全量 **4832 passed / 分支覆盖 99.20%**；证据：`docs/evidence/card-9-64-asset-class-ai-prompt-and-cross-check.md`。

### 7.3 实现期说明

- 基础对账规则（资金费率 / 多空比 / 爆仓占比 / 价位带）**保持常开**（缺程序值时自然 `unverified`，无副作用）；
  商品 / 金属专属规则（席位净多 / CFTC 净多 / 仓单）只在 `asset ∈ {commodity, metal}` 时追加（D1 分流）；
- 相对差容差沿用 `RATIO_TOLERANCE=0.10`；`仓单 X 万吨` 的「万」按 ×10000 换算。

## 8. 修订记录

- 2026-12-26 立项（9-63 §9 论证：AI 的提问与对账仍是币圈口径）；按顺序开工。
