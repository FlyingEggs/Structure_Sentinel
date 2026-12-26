# 卡 9-61 · 清算统计进 packet + AI 外证交叉校验（把"AI 搜来的数字"变成"能和程序数字对账的数字"）

- **状态**：✅ 已完成（2026-12-26；用户「批准 9-61（按 D1–D5 原样）」；实现 + 真网读数见 §7）
- **前置**：9-59（AI `evidence` / `flow` 喂料）、9-54（清算流采集器，本机 0 帧）、9-41（免费 funding/OI/多空比/taker）、9-30/9-17（packet 与行 JSON）、9-51（`volume_profile` 代理）
- **预估**：1–1.5d（纯喂料 + 纯校验；**不改判定**）

## 0. 背景

- 9-59 真网跑完，AI 给了「SOL 62.09 上方空头清算区」「ZEC 24h 空单爆仓占 66%」这类**外证**；
  但程序只校验了 URL 形状（http(s) / 同 url 去重 / ≤5 条），**没有任何一条与程序自己的数字对过账**；
- 同日早先探针里模型还报过自相矛盾的 BTC 价（8.4 万 vs 7.4 万）⇒ 外证「看起来有来源」≠「数字可信」；
- 程序手上其实有两块可对账的数字：
  1. `flow`（9-59 已进 packet）：官方 `funding_rate` / `open_interest_change_pct` / `long_short_ratio` / `taker_buy_sell_ratio`；
  2. 9-54 的本地清算流 `data/liquidations/<YYYY-MM-DD>.jsonl`（`ts/symbol/side/price/qty`）——**目前没人读它**，
     且本机 2026-12-25 冒烟为 0 帧（`data/liquidations/` 目录尚不存在）⇒ 设计必须「无数据就如实 `None`」。

## 1. 目标

1. `services/liquidation_stats.py`（新，纯函数）：把 9-54 的 JSONL 聚合为每 symbol 的窗口统计
   —— `events` / `long_usd` / `short_usd` / `short_share`（空单名义额占比）/ `sampled: true`；
   文件缺失 / 该 symbol 无事件 / 全坏行 → `None`（**不造 0**）；
2. 该统计进 9-17 行 JSON（键 `liquidations`）与 packet（`TEN_LAYER_KEYS` 增 `liquidations`）；
3. `services/ai_narrative.py` 增 `cross_check_evidence(item, packet)`：把 AI `evidence[].title` / `thesis` 里
   **可解析的数字断言**与 packet 事实比对 → per item 落 `evidence_checks`（`match` / `conflict` / `unverified`）；
4. `focus_item_extra_lines` 的「外部证据」行加计数（已核 / 冲突 / 未核），冲突行单独 `⚠`；
5. **不改判定**（`tier_of` / decision / gate / 引擎 / 阈值 / 依赖）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/liquidation_stats.py`（新增）
- [ ] `src/structure_sentinel/models/analysis.py`（`LiquidationEvidence` + `liquidation_evidence()` 纯转换）
- [ ] `src/structure_sentinel/services/watchlist_report.py` + `scripts/watchlist_report.py`（行 `liquidations`）
- [ ] `src/structure_sentinel/services/market_packet.py`（`TEN_LAYER_KEYS` + `liquidations` 投影）
- [ ] `src/structure_sentinel/services/ai_narrative.py`（`cross_check_evidence` + `evidence_checks` 校验 + 渲染）
- [ ] `src/structure_sentinel/services/email_digest.py`（若有独立渲染处，只走 `focus_item_extra_lines`，不另写一份）
- [ ] 测试：`tests/test_services_liquidation_stats.py`（新）、`tests/test_services_market_packet.py`、
      `tests/test_services_watchlist_report.py`、`tests/test_services_ai_narrative.py`、
      `tests/test_services_email_digest.py`、`tests/test_ai_report.py`
- [ ] 本卡 + 证据 + `docs/task-cards/README.md`

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `services/funding_flow.py` 的 `conflict` 口径；不改 `engine/**`、`execution/**`、`thresholds.py`、`evidence.py`
- [ ] 不改 9-59 已定的 AI 字段名与 prompt 主干；不新增依赖；不接付费源；不改 `pyproject.toml` / `uv.lock`
- [ ] 不把 `liquidations` 或 `evidence_checks` 接进判定链路（只进报文 / 叙述 / 邮件提示）

## 4. 裁决（待批准时确认）

- **D1｜清算统计是「采样」，不是全量**：字段带 `sampled: true`；**没有数据就 `None`**（本机现在就是这种状态）
  ——绝不用 0 冒充「无强平」；缺项在 packet/prompt 里就是 `"liquidations": null`，对账明细里写明「程序无本地清算统计」
  （**实现期修订**：不另造 `missing` 清单，避免与 `flow.missing` 语义重复，见 §8）；
- **D2｜交叉校验是启发式，默认 `unverified`**：只比 4 类可解析断言，解析不到一律 `unverified`（不猜）；
  `conflict` 只记一条 problem + 邮件 `⚠`，**不改 AI 的 verdict / 置信度 / 建议档位，也不改程序判定**；
- **D3｜费率只比符号**：外部网页常给 8h 费率、我们的 `funding_rate` 是平台口径，**幅度不可比** ⇒ 只比同号/异号；
- **D4｜字段名**：行 / packet 用 `liquidations`（与 `flow` 并列），AI 侧用 `evidence_checks`
  （`{"claim": str, "status": "match|conflict|unverified", "detail": str}` ≤5 条）；
- **D5｜判定零改动**：沿用 9-59 的机读 check（`def tier_of` / `decision=` / `gate_status=` 不得进 diff）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 清算聚合：空文件 / 坏行 / 分桶 / `short_share` / 无数据 → `None` <!-- check: uv run pytest tests/test_services_liquidation_stats.py -q --no-cov -k "aggregate or share or missing" -->
- [x] `liquidations` 进 9-17 行与 packet（有数据 → 值；无数据 → `null`） <!-- check: uv run pytest tests/test_services_watchlist_report.py tests/test_services_market_packet.py -q --no-cov -k "liquidations" -->
- [x] 交叉校验 4 类断言 + `unverified` 默认 + 冲突记 problem <!-- check: uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "cross_check or evidence_checks" -->
- [x] 渲染「已核 / 冲突 / 未核」与 `⚠` 行（缺省逐字不变） <!-- check: uv run pytest tests/test_services_email_digest.py tests/test_ai_report.py -q --no-cov -k "evidence_check or cross_check or extra_lines" -->
- [x] 程序判定零改动 <!-- check: uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)" -->
- [x] 引擎 / 执行 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

单提交 `git revert`：新增文件删除、其余为字段追加（缺省 `None` 时逐字不变），判定未动，回退无副作用。

## 7. 读数（实现期回填）

### 7.1 真网一轮（2026-12-26 本机）

```
uv run python scripts/watchlist_report.py --out-json data/state/latest.json     # 重建 53 行（含 liquidations 键）
uv run python scripts/build_packets.py --watchlist-json data/state/latest.json  # 重出 50 份 packet
uv run python scripts/ai_report.py --mode focus --budget-state data/state/ai_61_budget.json
```

- **本机 `data/liquidations/` 不存在**（9-54 冒烟 0 帧）⇒ `latest.json` 53 行里 `liquidations` **全部为 `null`**
  （`liq non-null=0`）、packet 投影 `liquidations: null`、对账明细写「程序无本地清算统计」——**没有一处用 0 冒充**；
- 真网 AI 一轮：`focus_items=7 / skipped=43 / called=2 / searches=9 / evidence=9 / problems=2`；
- **外证对账分布：`match 7 / conflict 2 / unverified 2`**（11 条可解析断言）：

| 品种 | 断言 | 状态 |
|---|---|---|
| ZECUSDT | 资金费率 0.0064% / 多空比 0.74 | match / match |
| BNBUSDT | 资金费率 0.0097% / 多空比 2.49 | match / match |
| ADAUSDT | 资金费率 0.0024% / 多空比 2.18 / 价位带 0.126–0.134 | **conflict** / match / unverified |
| LINKUSDT | 资金费率 -0.0022% / 多空比 1.78 | **conflict** / match |
| TRXUSDT | 资金费率 0.0009% | match |
| AMZN | 价位带 264.38–274.21 | unverified |
| LLY | （标题无可解析数字） | — |

- 两条 `conflict` 都是**资金费率符号相反**（外部页面与程序 `flow.funding_rate` 口径/时点不同），
  已进 `problems`（`focus: ADAUSDT 外证与程序数字冲突（资金费率 0.0024%）` 等）并在邮件里带 `⚠ 外证冲突`
  —— 这正是本卡要的「让用户看见冲突，而不是默认信外部数字」。

### 7.2 门禁读数（2026-12-26 本机）

- 新增单测 **49 例**：`tests/test_services_liquidation_stats.py` 24（解析 / 坏形状 12 参数化 / 聚合 / 窗口 / 读数失败）、
  `tests/test_services_ai_narrative.py` +16（4 类断言 + 缺数据 unverified + 上限 + 冲突 problem + 渲染）、
  `tests/test_services_watchlist_report.py` +1、`tests/test_services_market_packet.py` +1、
  `tests/test_services_email_digest.py` +1、`tests/test_watchlist_report.py` +6（`local_liquidations` / `_collect` 注入 / main）；
- 全量 **4779 passed / 分支覆盖 99.20%**；逐文件 135 个全 ≥90%（`liquidation_stats.py` **100%**）；
  改动行 **98.67%**；ruff / format / mypy（322 文件）/ lint-imports 11·0 全 0；
- 证据：`docs/evidence/card-9-61-liquidation-facts-and-evidence-cross-check.md`。

## 8. 修订记录

- 2026-12-26 立项（9-59 收尾复盘 1/3：外证可信度）；用户「批准 9-61（按 D1–D5 原样）」。
- 2026-12-26 实现期修订：D1 的「`missing` 列 `liquidation_flow`」改为 `liquidations: null` + 对账明细「程序无本地清算统计」
  （不另造缺项清单，避免与 9-59 `flow.missing` 重复）；`scripts/watchlist_report.py` 增 `local_liquidations()` 与
  `main(..., liquidations=…)` 注入点（照 `proxy_funding` 的写法，失败只告警不阻断）。
