# 任务卡索引（Structure Sentinel v2.1）

> 方案正文：`docs/architecture.md`（v2.1 冻结版）
> 通用门禁：`uv run ruff check .` / `uv run ruff format --check .` / `uv run mypy .` / `uv run pytest` / `uv run lint-imports`
> 变异纪律：每卡**新增模块 survived = 0**；等价变异体只改结构，不写假测试。
> 批准规则：`AGENTS.md` 硬门禁——未回复「批准」不写业务代码。

## 一、卡片清单

| 卡 | 文件 | 内容 | 前置 | 预估 | 状态 |
|---|---|---|---|---|---|
| 4-1 | [card-4-1-instrument-adapter-skeleton.md](card-4-1-instrument-adapter-skeleton.md) | 契约 + 适配端口 + BTC adapter + 架构测试 | — | 1–2d | ✅ 已完成（230 tests / 本卡变异 0 幸存） |
| 4-1b | [card-4-1b-instrument-params-json.md](card-4-1b-instrument-params-json.md) | 参数外置 JSON + `--instrument` | 4-1 | 1d | ✅ 已完成（268 tests / 本卡变异 0 幸存） |
| 4-2 | [card-4-2-engine-trade-plan-l6-l7-l8.md](card-4-2-engine-trade-plan-l6-l7-l8.md) | `engine/` + L6/L7/L8 + `TradePlan` + 4 条契约 | 4-1、4-1b | 3–5d | ✅ 已完成（327 tests / 引擎 10 个等价已记录） |
| 4-3 | [card-4-3-execution-risk-gate-paper.md](card-4-3-execution-risk-gate-paper.md) | RiskGate + PaperTrader + trade_log | 4-2 | 3–5d | ✅ 已完成（372 tests / 执行层 3 个等价已记录） |
| 4-4 | [card-4-4-discipline-tail-risk-state.md](card-4-4-discipline-tail-risk-state.md) | L9/L10 + `data/state` 落盘 | 4-3 | 2–3d | ✅ 已完成（424 tests / 三个新模块变异 0 幸存） |
| 4-5 | [card-4-5-us-stock-adapter.md](card-4-5-us-stock-adapter.md) | 美股 adapter（GEX） | 4-1b、4-2 | 3–5d | ✅ 已完成（501 tests / 本卡 6 模块变异 0 幸存 / 引擎零 diff） |
| 4-6 | [card-4-6-metal-commodity-adapter.md](card-4-6-metal-commodity-adapter.md) | 黄金 + 商品期货 adapter（夜盘/涨跌停/合规） | 4-3、4-5 | 5–8d | ✅ 已完成（815 tests / 98.47% / 引擎零改动） |
| 4-7 | [card-4-7-backtest-infrastructure.md](card-4-7-backtest-infrastructure.md) | 回测基建（回放 + 成本 + 指标 + 清单）**v2** | 4-3、4-8 | 6–10d | ✅ 已完成（659 tests / 98.52% / 变异挂卡 5 批 8） |
| 4-12 | [card-4-12-backtest-honesty-audit.md](card-4-12-backtest-honesty-audit.md) | 回测诚实性审计（P0/P1 分级） | 4-7 | 4–6d | ✅ 已完成（738 tests / 作弊必被抓） |
| 4-8 | [card-4-8-macro-market-state.md](card-4-8-macro-market-state.md) | L0/L0.5（macro + ADX/结构） | 4-2 | 2–3d | ✅ 已完成（581 tests / 十层闭环；变异复跑挂卡 5 批 7） |
| 4-9 | [card-4-9-eth-adapter.md](card-4-9-eth-adapter.md) | ETH adapter（可插拔性最小验证） | 4-5 | 1d | ✅ 已完成（516 tests / 引擎+执行层零 diff；变异复核挂卡 5） |
| 4-10 | [card-4-10-live-trader-gated.md](card-4-10-live-trader-gated.md) | LiveTrader + 实盘灰度 | 4-3/4-4/4-6/4-7 | 待评估 | **禁止开工（需二次批准）** |
| 4-11 | [card-4-11-combined-risk.md](card-4-11-combined-risk.md) | 组合级风控（跨品种总风险/单品种上限/相关性归零保护） | 4-6 | 3–5d | ✅ 已完成（857 tests / 98.53%） |
| 5 | [card-5-mutation-debt.md](card-5-mutation-debt.md) | 变异债务 387 → 0（11 批 + CI 流水线） | — | 10–15d | 🚧 进行中（批 4/5/6/7/8/9/10a/11/14/16/17/18 清零；1+3 剩 2、2 剩 3、4/8/9/12 各剩 1、10b 剩 2 等价；待处理 0） |
| 6b | [card-6b-evidence-gate.md](card-6b-evidence-gate.md) | 证据门禁（卡片即代码，堵死自评结账） | — | 2–3d | ✅ 已完成（1004 tests / 48 例契约测试 / 4 张卡有证据） |
| 6c | [card-6c-unified-decision-entry.md](card-6c-unified-decision-entry.md) | 统一决策入口 `--plan`（组合根 + 闸门 + 记账） | 4-2、4-3、4-4、4-11 | 1–1.5d | ✅ 已完成（1052 tests / 8 契约 / PR #2） |
| 6d | [card-6d-review-fixes.md](card-6d-review-fixes.md) | 云端审查整改（CodeRabbit on PR #2，8 条 → 6 个问题） | 6c | 0.5–1d | ✅ 已完成（1061 tests / 6 条全部修复） |
| 6e | [card-6e-review-loop-gate.md](card-6e-review-loop-gate.md) | 审查闭环门禁（未回应的 review 意见直接拦合） | 6b、6d | 0.5d | ✅ 已完成（1080 tests / 19 例契约测试） |
| 6f | [card-6f-test-env-isolation.md](card-6f-test-env-isolation.md) | 测试环境隔离（禁止依赖宿主环境变量） | 6e | 0.5h | ✅ 已完成（1089 tests / 注入 CI 环境仍全绿） |
| 7-1 | [card-7-1-data-feeds.md](card-7-1-data-feeds.md) | 数据供电补齐（BTC：bars/macro/events，解 L0/L0.5/L6/L10） | 4-8、4-9、6c | 2–3d | ✅ 已完成（1196 tests / 变异 557:1 等价） |
| 6a | [card-6a-quality-gate-hardening.md](card-6a-quality-gate-hardening.md) | 门禁内容加固（分支/逐文件/改动行覆盖 + 3 条契约 + 扫描扩面 + ruff/mypy 收紧） | 6b | 2–3d | ✅ 已完成（1247 tests / 分支覆盖 98.98% / 11 契约 / batch14 变异 58:0） |
| 7-2 | [card-7-2-l4-funding-free-sources.md](card-7-2-l4-funding-free-sources.md) | 免费补 L4 资金验证（Binance 合约 funding/OI/taker）+ L3 燃料代理 | 7-1 | 2.5–3.5d | ✅ 已完成（1379 tests；Phase 1 = PR #7、Phase 2 = PR #8；batch16 变异 90:2 等价已记录） |
| 9-1 | [card-9-1-position-risk-caliber.md](card-9-1-position-risk-caliber.md) | 闸门「单笔风险」口径修正（`size×leverage×止损距离` + 接上 `max_position_pct`） | 4-3、4-7、4-11 | 0.5d | ✅ 已完成（2026-12-15；行为变化见卡 §7.2，遗留 4 项见 §7.4） |
| 7-3 | [card-7-3-fragility-state.md](card-7-3-fragility-state.md) | L3.6 脆弱性状态（只出敞口乘数，不做方向否决） | 7-1、7-2、9-1 | 1–2d（阶段 A） | ✅ 已完成（2026-12-15；只交引擎层 + 契约，适配器填充留阶段 B；变异见卡 §9.3） |
| 7-4 | [card-7-4-fragility-inputs.md](card-7-4-fragility-inputs.md) | L3.6 阶段 B：适配器填分位（BBW + 多空比历史）+ `data_gaps` 增 fragility | 7-3、7-2 | 0.5–1d | ✅ 已完成（2026-12-15；阈值仍未校准，deviation/decay 缺口见卡 §8.4） |
| 7-5 | [card-7-5-real-history-calibration.md](card-7-5-real-history-calibration.md) | 真实历史数据 + 回测供电加固 + 首轮阈值校准（§10.3 判定落地） | 4-7、4-12、7-1、7-2 | 2–3d | ✅ 已完成（2026-12-16；首轮真实数据判定 **FAIL**，见卡 §7.4；batch25 变异 690 → 15 个缺口补测后逐个复验 15/15 变红 + 4 个等价，见卡 §7.3） |
| 7-6 | [card-7-6-reward-risk-floor.md](card-7-6-reward-risk-floor.md) | 出场/赔率口径：给「止盈 vs 止损」加 R:R 下限（关闭卡 7-5 §7.4 的根因） | 4-2、4-12、7-5 | 0.5–1d | ✅ 已完成（2026-12-17；1h 复测 **9 点全 0 成交 → INSUFFICIENT/NO_CANDIDATE**：R:R 闸门把「结构性赢小亏大」暴露成零成交；`batch26` 变异 198/452 → 19 killed + 2 等价） |
| 7-7 | [card-7-7-exit-target-stop-caliber.md](card-7-7-exit-target-stop-caliber.md) | 出场口径：目标顺延到「满足 R:R 的燃料区」+ 止损接上 `stop_method`/ATR（关闭卡 7-6 §7.2 的结论） | 4-2、7-5、7-6 | 1d | ✅ 已完成（2026-12-17；三组 1h 复测 **PF 0.20→0.91–0.95、OOS 首次转正**（ATR×3：+1.54%/笔）仍 FAIL；`batch27` 变异 114:1 等价） |
| 7-8 | [card-7-8-trailing-stop.md](card-7-8-trailing-stop.md) | 出场时点：移动止损（trailing stop，阈值默认关闭）+ 成本敏感性 4 组 | 4-7、7-5、7-6、7-7 | 1d | ✅ 已完成（2026-12-17；trail 网格 9 点：`trail_trigger_r=1` 把样本内期望翻正，（R 基准缺陷修正后重跑）选中点 OOS PF **1.1753** / MDD 3.74% 仍 **FAIL**；成本 2/4 后 PF 1.0671；`batch28` 503:500 killed + 2 等价 + 1 补测后复验变红） |
| 7-9 | [card-7-9-entry-selectivity.md](card-7-9-entry-selectivity.md) | 入场侧选择性：在 7-8 出场口径下重扫 L5 `odds_threshold` × L6 `volume_multiplier`（9 点，零业务代码改动） | 7-5、7-6、7-7、7-8 | 0.5d | ✅ 已完成（2026-12-17；9 点全 FAIL（**修正 R 基准后重跑**）：`volume_multiplier` 收紧反而降 PF（4.0 档 0.87–0.91）、`odds_threshold=2.0` 样本内最好（PF 1.0972）但 OOS 1.0868 < 7-8 的 1.1753 → 不采纳） |
| 7-10 | [card-7-10-partial-take-profit.md](card-7-10-partial-take-profit.md) | 分段离场（分批止盈）：到 `X`R 先平 `f` 比例，剩余腿继续走原规则（**动契约：`TradeOutcome` 加 2 个带默认值字段**） | 4-7、7-5、7-6、7-7、7-8、7-9 | 1–1.5d | ✅ 已完成（2026-12-17；6 点全 FAIL、选优落在**关闭** `partial=0`：PF 1.0706 → 分批后 1.0301/1.0468/1.0097/1.0350；**实现期发现并修掉 R 基准缺陷**（7-8 trailing + 7-10 分批复用当前止损 ⇒ 棘轮），7-8/7-9 读数已按修正后重跑；`batch29` 618:6 survived → 2 真缺口补测+手工复验 + 4 等价） |
| 8-1 | [card-8-1-binance-spot-token-instruments.md](card-8-1-binance-spot-token-instruments.md) | Binance 现货口径接入：金银代币（PAXG/XAUT）+ 代币化股票（`*B` 系列）共 8 个新品种 + 零 API key 的「看当前一根」脚本 | 4-1b、7-5 | 1–1.5d | ✅ 已完成（2026-12-17；注册 8 个（共 18）走 CryptoAdapter + volume_profile；读数见 `docs/reports/card-8-1-spot-calibration.md`：只有 paxg 够 3 年历史，其余为 2026 年上线；默认阈值下 5/8 PF<1） |
| 8-2 | [card-8-2-spot-top-n-scan.md](card-8-2-spot-top-n-scan.md) | Binance 现货 Top-N（**按市值**，跳过稳定币/包装币/停牌；零 API key，不改注册表）多空结构快照扫描 | 8-1、7-5 | 0.5d | ✅ 已完成（2026-12-18；首次扫描 20/20 跑通、**0 TRADE**：14 `WAIT_CONFIRMATION`(L6 量能确认) + 6 `NO_TRADE`(L5 赔率)；排名源 CoinLore（CoinGecko/CoinCap/CryptoCompare 本机不可用）） |
| 8-3 | [card-8-3-spot-scan-loop.md](card-8-3-spot-scan-loop.md) | 现货 Top-N 扫描的每小时轮询：丢弃**未收盘** K 线（修 8-2 残缺 bar 缺陷）+ `change`/`# ALERT` + `--state` 落盘 | 8-2、8-1 | 0.5–1d | ✅ 已完成（2026-12-18；真实单轮 Top-20 **9 TRADE**/7 WAIT/4 NO_TRADE —— 8-2 的 0 TRADE 是残缺 bar 所致；循环 2 轮 `changed=5→0`、状态文件 round 1→2；`src/` 零改动） |
| 8-4 | [card-8-4-crypto10-us100-scan.md](card-8-4-crypto10-us100-scan.md) | 币圈 Top-10 + 美股 Top-100：打通东财美股数据源（排名 + 日线）、腾讯日线降级、扫描脚本含轮询 | 8-2、8-3、4-5 | 1.5–2d | ✅ 已完成（2026-12-18；币圈 Top-10 `0 TRADE`（9 WAIT + 1 NO_TRADE）；美股 Top-100 `ok=92 error=8 trade=0`（58 WAIT + 34 NO_TRADE；8 ERROR = 3 次新股 + BRK_A/B + 3 AMEX）；东财 kline 限流 ⇒ 加腾讯备选（`--bars-source`）；`batch30` 374/374 killed） |
| 8-5 | [card-8-5-us-market-verification.md](card-8-5-us-market-verification.md) | 美股 Top-100 口径加固：SEC 官方代码表校验（`verify`/CIK 去重）+ 新浪美股日线第三源 | 8-4、4-5 | 1.5–2d | ✅ 已完成（2026-12-18；Top-100 `ok=97 error=3 trade=1`（新浪补齐 BRK_A/BRK_B + 3 只 AMEX）；`verify` = ok 66 / multi_ticker 34；`--dedupe cik` → 97 行；`batch31` 281:0） |
| 8-6 | [card-8-6-fuel-type-contract.md](card-8-6-fuel-type-contract.md) | 燃料形态契约（`FuelType`/`FundamentalAnchor`/`spiral_trigger`，**零行为变更**） | 7-3、7-10、8-5 | 0.5–1d | ✅ 已完成（2026-12-18；零行为变更（3 条 pipeline 等值断言）；`FuelType` 五态默认 `UNKNOWN`；快照 `fuel_type` 往返一致；`batch32` 154:0） |
| 8-7 | [card-8-7-fuel-interpretation-anchor-spiral.md](card-8-7-fuel-interpretation-anchor-spiral.md) | L3 形态分支（Gamma 反转乘数）+ L3.5 锚定校验 + L3.6 螺旋（**全部默认关闭**） | 8-6、7-3、7-10 | 1–1.5d | ✅ 已完成（2026-12-18；`anchor.py` 新增 gamma/锚定；7 个中性阈值；`batch33` 1068:14（14 个等价已记录）；`uv.lock` 零改动、pyproject 仅 +1 契约行；全量测试通过 / 分支覆盖 99.60%） |
| 8-8 | [card-8-8-fuel-type-annotation-panel.md](card-8-8-fuel-type-annotation-panel.md) | 燃料形态标注（adapter 填 `fuel_type`）+ Panel 展示 | 8-6、8-7、4-5、4-6、7-2 | 0.5–1d | ✅ 已完成（2026-12-18；GEX→`GAMMA_HEDGE` / 席位+CFTC→`SEAT_SQUEEZE` / Coinglass→`FORCED_LIQUIDATION`；代理与快照保持 `UNKNOWN`；panel 增「燃料形态」行；全量 2430 passed / 99.61%） |
| 8-8b | [card-8-8b-gex-real-source.md](card-8-8b-gex-real-source.md) | GEX / 期权链真源接入（阻塞 → 解除） | 4-5、8-5、8-7、8-8、8-9 | 0.5–1d | ✅ 已完成（2026-12-18；**403 是缺浏览器 UA/Referer**，`cdn.cboe.com` 加 Referer 即 200；实际实施见卡 8-9） |
| 8-9 | [card-8-9-gex-cboe-source.md](card-8-9-gex-cboe-source.md) | GEX 真源接入：CBOE 延迟期权链 → `normalize_chain` 归一化（窗口 45d / γ·OI 墙 / 静态 gamma_flip） | 8-8b、8-8、4-5 | 1d | ✅ 已完成（2026-12-18；`GexClient` 指向 `cdn.cboe.com` 期权链（须 UA+Referer）；输出沿用 4-5 契约、`us_stock` 零改动；`batch34` 323:2（2 个等价已记录）；全量测试通过 / 分支覆盖 99.58%） |
| 8-10 | [card-8-10-http-follow-redirects.md](card-8-10-http-follow-redirects.md) | HTTP 传输层跟随重定向（解 CBOE 307）+ GEX 解析器真网缺陷（字母数字 root / 按 `data.symbol` 过滤） | 8-9 | 0.5d | ✅ 已完成（2026-12-18；`HttpxTransport` 开 `follow_redirects=True`；`GexClient.fetch("NVDA")` 真网成功（price 136.6765 / call_wall 140 / put_wall 130 / flip 135.03）；`batch34` 340:2（等价）；全量 2503 passed / 99.58%） |
| 8-11 | [card-8-11-us-stock-bars-and-etf-degrade.md](card-8-11-us-stock-bars-and-etf-degrade.md) | UsStockAdapter 接入日线 `bars`（东财→腾讯→新浪 auto 降级）+ ETF 失败降级（`etf_flow=None` 不阻断） | 8-5、8-10 | 1d | ✅ 已完成（2026-12-18；`bars=max(bars_required,4)=100` 三源 auto、全失败 `()`；ETF 三态降级 `etf_flow=None`；`batch35` 453:5（5 个等价，10 suspicious=import TypeError 被检出）；全量 2524 passed / 99.65%） |
| 8-12 | [card-8-12-non-crypto-live-entry.md](card-8-12-non-crypto-live-entry.md) | 非加密 `--source live` 入口：key 按品种校验（仅加密需 COINGLASS）+ 不混基准快照（plan 与面板） | 8-11、6c/6d | 0.5–1d | ✅ 已完成（2026-12-18；`api/cli.py` key 仅加密品种校验；`build_engine_input`/`collect_snapshot` 非加密 live 直接用适配器数据（不读快照）；`--plan --instrument nvda --source live` 无 key 跑通；`batch36` 460:0；全量 2529 passed / 99.65%） |
| 8-13 | [card-8-13-us-stock-data-completeness.md](card-8-13-us-stock-data-completeness.md) | UsStockAdapter 数据补齐：`fragility`（bars→BBW 分位）+ `macro`（FRED 三序列）+ `events`（FRED 日历/OPEX 降级） | 8-11、7-1、7-4 | 0.5–1d | ✅ 已完成（2026-12-18；`fragility` 填 compression 分位 `bars:bbw`；`macro` 三序列缺 key→None；`events` 注入优先→FRED 日历→OPEX 兜底；`batch37` 597 变异体 5 等价已记录；全量 2549 passed / 99.61%） |
| 8-14 | [card-8-14-l4-capital-flow.md](card-8-14-l4-capital-flow.md) | L4 非衍生品口径接线：`capital` → L4 分流 + `FlowVerdict.degraded`（缺数据降级不再发「矛盾」告警） | 8-13、7-2、8-9 | 0.5–1d | ✅ 已完成（2026-12-18；`FlowVerdict.degraded` 默认 False；`classify_capital_flow` 恒 conflict+degraded（只出缺项+事实）；L4 按 funding→capital 数据分流（不按品种）；`odds` 对 degraded 不发告警（真矛盾照旧）；`batch38` 863:14（全等价，既有 pipeline 代码）；全量 2564 passed / 99.61%） |
| 8-15 | [card-8-15-us-stock-iv-percentile.md](card-8-15-us-stock-iv-percentile.md) | 美股 IV 分位接入：CBOE `iv30` → 本地滚动历史 → `CapitalFlow.iv_percentile` | 8-9、8-13、7-4 | 0.5–1d | ✅ 已完成（2026-12-18；`gex` 输出加 `iv30`（百分点，缺→None / 坏→报错）；新增 `services/iv_history.py`（严格小于分位、不含当日、同日覆盖、原子写、`MIN_SAMPLES=20`）；`us_stock` 填 `iv_percentile`（IO/坏行→warning+None）；`batch39` 1093:15（全等价）；全量 2599 passed / 99.62%） |
| 8-15b | [card-8-15b-iv-history-backfill.md](card-8-15b-iv-history-backfill.md) | IV 冷启动回填：DoltHub 历史期权链 → 近 30 天 ATM IV（近似口径）→ 只补缺失日 | 8-15 | 0.5–1d | ✅ 已完成（2026-12-18；`services/sources/dolthub.py`（逐日窄查询；区间查询会 deadline）+ `services/iv_backfill.py`（20–45 天窗 / `|Δ−0.5|` 最小 / 只补缺失日 / 原子写）+ `scripts/backfill_iv_history.py`（`--days 30`）；`batch41` 213:8（全等价）；全量 2652 passed / 99.62%） |
| 8-16 | [card-8-16-finra-short-volume-mirror.md](card-8-16-finra-short-volume-mirror.md) | FINRA 每日卖空量：GitHub Actions 自建镜像（`data/finra` 分支）+ `HttpTextTransport` + `CapitalFlow.short_volume_*` | 8-13、8-15 | 1d | ✅ 已完成（2026-12-18；`HttpTextTransport` + `HttpxTransport.get_text`；`finra.py` 解析/日文件客户端/镜像客户端；`CapitalFlow.short_volume_ratio/date`（默认 None）；`us_stock` 镜像接线（失败→warning+None）；workflow 推 `data/finra` 分支；`batch40` 896:6（全等价）；全量 2746 passed / 99.64%；**workflow 待合入 main 后 dispatch 验证**） |
| 8-17 | [card-8-17-etf-shares-snapshot.md](card-8-17-etf-shares-snapshot.md) | ETF 份额快照：stockanalysis 页面 → `shares_est = assets/price` → `flow_usd_est = Δshares × price`（只做 ETF 级） | 8-15、8-16 | 0.5–1d | ✅ 已完成（2026-12-18；`sources/stockanalysis.py`（数值缩放 + 页面三字段 + 客户端）+ `services/etf_shares.py`（JSONL 同日覆盖 / 原子写 / `flow_usd_est`）+ `scripts/snapshot_etf_shares.py`（`--tickers SPY,QQQ,IVV`）；只做 ETF 级、不接 `us_stock`；`batch42` 234:3（全等价）；全量 2752 passed / 99.64%） |
| 8-18 | [card-8-18-card-evidence-ci-timeout.md](card-8-18-card-evidence-ci-timeout.md) | `card-evidence` CI 超时修复（同命令跨卡去重 + job 超时 10→30） | 6b、6c | 0.5d | ✅ 已完成（2026-12-19；`--all` 下 `run_item` 实测 **423 → 196**（-53.7%）；job 超时 10→30 分钟；`tests/test_card_check.py` 57 passed / 全量 2756 passed / 99.64%） |
| 8-19 | [card-8-19-portfolio-context-wiring.md](card-8-19-portfolio-context-wiring.md) | L11 组合层接线：`data/portfolio.json` + `data/state/portfolio.json` → `EngineInput.portfolio`（不再是 `SKIPPED`） | 4-11、6c、8-12 | 0.5d | ✅ 已完成（2026-12-19；`build_engine_input` 三条路径注入 `PortfolioContext`（参数=`data/portfolio.json`、状态=`<state_dir>/portfolio.json`）；`run_decision` 传 `state_dir`；`batch12` 425:1（1 等价）；全量 2766 passed / 99.64%） |
| 9-6 | [card-9-6-inert-knobs-calibration.md](card-9-6-inert-knobs-calibration.md) | 新旋钮（L3 形态/锚定/螺旋）校准尝试：回放无触发输入 → **不可区分** → 保持默认关闭 | 8-7、7-8、7-10 | 0.5–1d | ✅ 已完成（2026-12-19；BTC 1h 两组网格读数逐字段相同（trades 563 / OOS 126 全同）→ 不可校准；`tests/test_neutral_multipliers.py` 22 passed；零 `src/` 改动） |
| 9-7 | [card-9-7-tca-minimal.md](card-9-7-tca-minimal.md) | TCA 最小闭环：`Fill`/`TradeRecord` 记 `expected_price` / `slippage_bps` + `execution/tca.py` 汇总与三态对照 | 4-3、4-7、4-12 | 0.5–1d | ✅ 已完成（2026-12-19；`paper_trader` 支持 `slippage_bps`（默认 0 逐字兼容）；新增 `execution/tca.py`；`batch43` 172:1（1 等价）；全量 2803 passed / 99.64%） |
| 9-8 | [card-9-8-fragility-deviation-bars.md](card-9-8-fragility-deviation-bars.md) | L3.6 数据补全：`deviation_percentile`（bars 自给 z 分位）落地；`decay` 仍 BLOCKED（fapi 5 端点实测不可达） | 7-3、7-4、8-13 | 0.5d | ✅ 已完成（2026-12-19；`deviation_percentile` + btc/us_stock 接线 `bars:deviation`；`decay` BLOCKED（fapi 5 端点 timeout）；`batch44` 96:1（1 等价）；全量 2813 passed / 99.62%） |
| 9-9 | [card-9-9-binance-metrics-archive.md](card-9-9-binance-metrics-archive.md) | `data.binance.vision` futures metrics 归档接入 → `decay` 真源（卡 9-8 的 BLOCKED 解除） | 7-3、7-4、9-8 | 0.5–1d | ✅ 已完成（2026-12-19；`binance_metrics.py` + `HttpxTransport.get_bytes`；btc `_fragility` 填 `decay`（近 3 日 top-trader 多空比）；`batch45` 100:1（`decode("UTF-8")` 等价）；全量 2833 passed / 99.60%） |
| 9-10 | [card-9-10-etf-flows-data-source.md](card-9-10-etf-flows-data-source.md) | ETF 流向/份额数据集客户端（`isaergun/etf-flows-data` CSV 真源，仅客户端不接 adapter） | 8-17、8-11 | 0.5d | ✅ 已完成（2026-12-19；`etf_flows_data.py` 解析 + `latest_*` + client；`batch46` 114:0；全量 2851 passed / 99.60%；仅客户端，接入点见卡 §1） |
| 9-11 | [card-9-11-fragility-threshold-distribution.md](card-9-11-fragility-threshold-distribution.md) | L3.6 阈值分布口径实测（BTC 1h：compression 触发 21.26% vs 目标 15%；deviation 6.14% vs 5%；**不改默认**） | 7-3、7-4、7-5、9-6、9-8、9-9 | 0.5d | ✅ 已完成（2026-12-19；1,416 个 100 根窗口样本；仅报告 + 卡，零代码改动；全量 2851 passed / 99.60%） |
| 9-12 | [card-9-12-github-actions-external-mirror.md](card-9-12-github-actions-external-mirror.md) | GitHub Actions 代取外网源：Nasdaq API（screener/analyst/quote）+ Yahoo 探测 → 孤儿分支 `data/nasdaq` | 8-16 | 0.5d | ✅ 已完成（2026-12-19；`.github/workflows/nasdaq-mirror.yml`（4 轮 run 迭代）；结论：Nasdaq 对 runner 也超时（Akamai）/ Yahoo 429 → 曲线无新增可达性；机制可用（孤儿分支 `data/nasdaq`）；`src/` 零改动；`card_check` 8/8） |
| 9-13 | [card-9-13-sina-futures-bars.md](card-9-13-sina-futures-bars.md) | 新浪国内商品期货日线（JSONP）→ `commodity` 适配器接 bars / fragility | 4-5、8-11、8-13、9-8 | 0.5–1d | ✅ 已完成（2026-12-20；`sina_futures.py`（JSONP 剥壳 / 行解析 / client）+ `commodity._bars/_fragility`；实测 RB0 4306 根、M0 ≥5000 根到 2026-12-18；`batch47` 166:0；全量 2891 passed / 99.58%） |
| 9-14 | [card-9-14-daily-report.md](card-9-14-daily-report.md) | 每日分析与策略日报（结构快照两段 + 日线波段 setup → Markdown / JSON） | 9-15、8-3、8-5、8-15、9-13 | 0.5–1d | ✅ 已完成（2026-12-20；`services/daily_report.py` 153 stmts/24 branches 100% + `scripts/daily_report.py` 子进程扫描/波段取数/`--out`/`--json`；样例 2026-12-20：加密 10 行 0 TRADE、美股 20 行 2 TRADE、波段 22 行；全量 2988 passed / 99.60%；`batch49` 见卡 §7.5） |
| 9-15 | [card-9-15-swing-setups.md](card-9-15-swing-setups.md) | 经典波段 setup 判定（趋势回调 / 唐奇安突破 / RSI2 均值回归 / 压缩突破） | 9-13、8-11、7-3、7-4 | 0.5–1d | ✅ 已完成（2026-12-20；`swing_setups.py` 纯函数 + 24 条单测；`batch48` 331:3（3 全等价）；全量 2918 passed / 99.59%） |
| 9-16 | [card-9-16-github-actions-net-probe.md](card-9-16-github-actions-net-probe.md) | GitHub Actions 可达性探测（东财 / 腾讯 / 新浪 / CBOE / Binance vision / CoinLore / FRED 从 runner 能否访问） | 9-12、8-16 | 0.5d | ✅ 已完成（2026-12-20；runner 上 **8/9 通**（唯一失败 = 东财 kline，已有腾讯/新浪兜底）；FRED Secrets 在 runner 生效（200）；产物在 `data/probe` 分支；`test_probe_sources.py` 17 例） |
| 9-17 | [card-9-17-watchlist-ten-layer-report.md](card-9-17-watchlist-ten-layer-report.md) | 全品种十层日报 v2（注册表 18 个逐品种：`run_decision` 十层 + 闸门 + 9-15 波段 → 富信息：理由 / 风险 / R:R / 幅度 / 仓位 / 杠杆 / 缺口） | 9-14、9-15、6c、8-11、8-13、9-13 | 1.5–2d | ✅ 已完成（2026-12-20；`services/watchlist_report.py` 138 stmts/28 branches 100% + `scripts/watchlist_report.py`（逐品种 `run_decision` + 加密代理回退 + 商品主力连续）；样例 18 品种 WAIT 7 / NO_TRADE 7 / ERROR 4；全量 3048 passed / 99.61%；`batch50` 219:1（1 等价）） |
| 9-18 | [card-9-18-daily-report-schedule-workflow.md](card-9-18-daily-report-schedule-workflow.md) | 每日定时 workflow（GH Actions `schedule` 23:30 UTC 跑全品种日报 → 孤儿分支 `data/reports`） | 9-16、9-17、9-14 | 0.5d | ✅ 已完成（2026-12-20；真机 run `50581096134` **success**（build 43s + publish 2s）；产物 `data/reports:reports/daily-2026-12-20.md|json`；FRED secret 生效；`schedule` 需合入 main 后生效） |
| 9-19 | [card-9-19-commodity-universe.md](card-9-19-commodity-universe.md) | 商品期货品种池筛选（近 20 日均持仓量/成交量 Top-N，门槛过滤 → 品种池 JSON） | 9-13、9-17 | 0.5d | ✅ 已完成（2026-12-20；31 个候选连续合约 → 入选 15 / 淘汰 16 / 失败 0（M、RB、HC 前三）；`services/commodity_universe.py` 158 stmts/30 branches 100%；读数见 `docs/reports/card-9-19-commodity-universe-2026-12-20.md`；全量 3265 passed / 99.64%；`batch51` 315:1（1 等价）） |
| 9-20 | [card-9-20-seasonality.md](card-9-20-seasonality.md) | 商品季节性统计（月份效应：月均收益/胜率/样本数；仅参考注释，不接引擎） | 9-13、9-19 | 0.5d | ✅ 已完成（2026-12-20；RB0/M0 各 12 个月全覆盖（样本 16–17 ≥ 5）：RB 5 月 −3.35%/胜率 18.8%、12 月 +2.85%/64.7%；`services/seasonality.py` 115 stmts/24 branches 100%；读数见 `docs/reports/card-9-20-seasonality-2026-12-20.md`；全量 3265 passed / 99.64%；`batch52` 190:1（1 等价）） |
| 9-21 | [card-9-21-commodity-source-probe.md](card-9-21-commodity-source-probe.md) | 商品真源探测（新浪实时报价/东财席位/交易所持仓排名/仓单/多月份合约；先探测再接入） | 9-13、9-16 | 0.5d | ✅ 已完成（2026-12-20；6 类 / 11 条 URL 各一次 GET：`sina_quote` **200**（GBK 正常解码，可接入实时报价）、SHFE 首页 **200**、东财 datacenter 200 但报表名不存在、DCE/CZCE **412**、仓单页全 BLOCKED、多月份合约返回空串、东财 kline 仍 `RemoteProtocolError`；`tests/test_probe_commodity_sources.py` 22 例；`src/` 零改动、无变异批次；全量 3287 passed / 99.64%） |
| 9-22 | [card-9-22-realtime-monitor-email.md](card-9-22-realtime-monitor-email.md) | 实时监控守护 + 邮件 SMTP 提醒（本机常驻；tier 跃迁才提醒 + 冷却；每日总结仍由 9-18） | 9-17、9-18 | 1–1.5d | ✅ 已完成（2026-12-20；`services/alerting.py` 157 stmts/50 branches 100% + `scripts/monitor.py`（单轮/循环/SMTP/退出码，33 例）；只对 tier 跃迁到 `TRADE`/`NEED_CONFIRM` 提醒 + 冷却 + 发信失败保事件下轮重试；样例 `docs/reports/card-9-22-monitor-sample.md`；全量 3265 passed / 99.64%；`batch53` 317:1（1 等价）） |
| 9-23 | [card-9-23-commodity-seat-sources.md](card-9-23-commodity-seat-sources.md) | 商品席位真源：新浪龙虎榜（HTML 三表）+ SHFE 持仓排名（`pm{date}.dat`）→ 统一 `seats[]` 形状 | 9-21、4-6、9-13 | 0.5–1d | ✅ 已完成（2026-12-20；`sina_positions.py` 99% / `shfe.py` 100%；两源各 29 条、前 3 条 `net_long_change / net_short_change` 逐字相同（交叉校验通过）；读数见卡 §7.3；全量 3512 passed / 99.61%；`batch54` 436:0） |
| 9-24 | [card-9-24-commodity-contracts-term-structure.md](card-9-24-commodity-contracts-term-structure.md) | 商品全合约与期限结构：新浪 `getHQFuturesData`（node 映射）+ `roll_yield` 纯函数 | 9-21、9-13、4-6、9-23 | 0.5–1d | ✅ 已完成（2026-12-20；`sina_contracts.py` 98% / `roll_yield.py` 100%；`mark_for("螺纹钢")=lwg_qh`、13 个合约、`roll_yield=-0.0532 → CONTANGO`（RB2703/RB2705）；全量 3512 passed / 99.61%；`batch55` 273:0（2 等价已记录）） |
| 9-25 | [card-9-25-eastmoney-inventory.md](card-9-25-eastmoney-inventory.md) | 商品供给端：东财库存（`RPT_FUTU_POSITIONCODE` / `RPT_FUTU_STOCKDATA`）+ 库存读数脚本 | 9-21、9-10、9-19 | 0.5–1d | ✅ 已完成（2026-12-20；`eastmoney_inventory.py` 100% + `scripts/commodity_inventory.py`；RB / M 各 15 条（12-18 RB 仓单归零、M `warrant=47715`）；样例 `docs/reports/card-9-25-inventory-2026-12-20.md`；全量 3512 passed / 99.61%；`batch56` 277:0） |
| 9-26 | [card-9-26-daily-digest-email.md](card-9-26-daily-digest-email.md) | 十层分析定时邮件（工作日 08:50 起每小时、0 点后停；本机常驻 `--digest`） | 9-17、9-22、9-15 | 0.5–1d | ✅ 已完成（2026-12-20；`services/email_digest.py` 100%（155 stmts / 42 branches）+ `scripts/monitor.py --digest`（45 例）；样例 `docs/reports/card-9-26-digest-sample.md`；全量 3629 passed / 99.62%；`batch57` 361:0） |
| 9-27 | [card-9-27-layer-reasoning-and-model.md](card-9-27-layer-reasoning-and-model.md) | 十层逐层留痕（早退也记录已评估层）+ 参考模型（保本胜率 / 几何参考胜率 / 期望 / Kelly）进邮件 | 9-26、9-17、9-22 | 0.5–1d | ✅ 已完成（2026-12-20；`services/layer_notes.py` + `services/expectancy.py`；邮件重点卡片加「参考模型」+「逐层」15 行 + `MODEL_DISCLAIMER`；全量 3780 passed / 99.63%；`batch58` 308:0；`batch26/50/12/57` 的全量复跑按 7-6 先例登记 CI 待办） |
| 9-28 | [card-9-28-batch-bars-cache.md](card-9-28-batch-bars-cache.md) | 批量日线行情层（230 品种：并发抓取 + 本地缓存 `data/bars/` + 缺口/过期检测；LLM 链路的地基） | 7-5、8-4、8-5、9-13、9-17、9-19 | 0.5–1d | ✅ 已完成（2026-12-21；`services/bars_pool.py` 100%（169 stmts / 62 branches）+ `services/bars_provider.py` 94%（Protocol 桩未计）+ `scripts/batch_bars.py`，129 例；实测 NVDA/RB/BTCUSDT 各 400 根（东财被断连 → 自动降级 tencent；国内/美股节假日为 D5 已知缺线误报）；全量 3913 passed / 99.56%；`batch59` 614:4（4 等价已记录）） |
| 9-30 | [card-9-30-market-packet.md](card-9-30-market-packet.md) | 标准化输入包（每品种一份 `packet.json`：池 + 日线缓存 + 十层行投影；缺失显式 `MISSING`，供 9-31 LLM） | 9-29、9-28、9-17 | 0.5d | ✅ 已完成（2026-12-21；`services/market_packet.py` 100%（190 stmts / 50 branches）+ `scripts/build_packets.py`；全池 230 出包（`data/packets/` 已 gitignore）：`written=230 / with_bars=3 / with_ten_layer=0`（未接 9-17 JSON），样例 `docs/reports/card-9-30-packet-sample.md`；测试 74；全量 4056 passed / 99.56%；`batch61` 615:0） |
| 9-29 | [card-9-29-pool-registry.md](card-9-29-pool-registry.md) | 品种池注册表（crypto 10 + us 200 + commodity 20 → `data/pools/watchlist.json`，供 9-28 `batch_bars --pool` 使用） | 9-28、9-19、8-2、8-4、8-5 | 0.5d | ✅ 已完成（2026-12-21；`services/pool_registry.py`（99%）+ `services/sources/crypto_universe.py`（100%，名单单点）+ `scripts/build_pool.py`；真实池 **230 = 10/200/20**（`data/pools/watchlist.json` 入库，`skipped_us=0`、`failures=0`），报告 `docs/reports/card-9-29-pool-2026-12-21.md`；`scan_spot_market.py` 只做最小下沉（委托 `crypto_candidates`，38 例回归绿）；全量 3982 passed / 99.55%；`batch60` 328:4（4 等价已记录）） |
| 9-2 | [card-9-2-decision-adjust-plan.md](card-9-2-decision-adjust-plan.md) | 决策入口采用 `gate.adjusted_plan`（关闭卡 9-1 §7.4-②） | 4-3、6c、9-1 | 0.5d | ✅ 已完成（2026-12-15；batch12 变异 393:1 等价已记录） |
| 9-3 | [card-9-3-position-cap.md](card-9-3-position-cap.md) | L7 仓位上限 + 杠杆进分母（关闭卡 9-1 §7.4-①） | 4-2、9-1、9-2 | 0.5d | ✅ 已完成（2026-12-15；BTC 引擎 size 1.0→0.10） |
| 9-4 | [card-9-4-backtest-gate.md](card-9-4-backtest-gate.md) | 回测 runner 走 `evaluate_gate`（关闭卡 9-1 §7.4-③） | 4-7、4-3、9-1、9-3 | 0.5d | ✅ 已完成（2026-12-15；REJECT 不建仓 / NEED_CONFIRM 视作已确认） |
| 9-5 | [card-9-5-large-position-caliber.md](card-9-5-large-position-caliber.md) | 大仓位确认口径统一（关闭卡 9-1 §7.4-④） | 4-3、9-1、9-3 | 0.5d | ✅ 已完成（2026-12-16；判据改为「原始仓位 > 上限」，batch24 变异 138:0） |

## 二、依赖图与关键路径

```
4-1 ──> 4-1b ──> 4-2 ──> 4-3 ──> 4-4 ──┐
                    │        │           ├──> 4-11 ──> 4-10（需二次批准）
                    │        └──> 4-7 ───┤
                    ├──> 4-8 ─────┘        │
                    └──> 4-5 ──> 4-6 ─────┘
                              └──> 4-9
4-7 ──> 4-12（诚实性审计；4-10 的证据门槛）

卡 5（变异债务）可与任意卡并行，建议先做批 1（http/sources，11 个）
```

**关键路径**：`4-1 → 4-1b → 4-2 → 4-3 → 4-8 → 4-7 → 4-12 → 4-6 → 4-11 → 4-10`
**当前建议顺序**：7-8/7-9/7-10 已完成（阈值旋钮 + 分批止盈全试过，样本外最好 PF **1.1753**，仍 FAIL）→ 下一步只剩**结构/数据侧**：多时间框架口径（另卡，需契约+数据）、或重审入场信号本身（L2/L3 代理质量：回测用的是 volume_profile 代理而非真清算热图）→ 卡 4-10（需二次批准）
**最短可用增量**：`4-1 → 4-1b → 4-2`（此时十层中缺失 L0/L0.5/L9/L10，但可产出 `TradePlan`）
**文档交付物**：`docs/config_reference.md`（卡 4-1b）、`docs/adapter_guide.md`（卡 4-5）

## 三、每卡通用完成定义（DoD）

> 卡 6b 落地后，本节每条都会绑定机器判定命令（`<!-- check: ... -->`）；无命令的条目必须标 `⚠️ BLOCKED`。
> 在那之前，以下顺序是**人肉执行**的临时约定。

1. `uv run pytest` 全绿，**分支**覆盖率不低于 97%（卡 6a 起基线 98.98%）
2. `uv run ruff check .` / `uv run ruff format --check .` / `uv run mypy .` 全绿
3. `uv run lint-imports` 通过（11 条分层契约，卡 6a 起）
4. 新增模块 `uv run mutmut run <新增变异体>` → survived = 0
5. `git diff --quiet -- src/structure_sentinel/engine/` 通过（引擎零改动）且 `git diff --name-only` ⊆ 卡片 §2
6. `uv run python scripts/coverage_guard.py`（逐文件 ≥90%）与 `scripts/diff_coverage.py`（改动行 ≥95%）通过
7. 门禁全景见 `docs/quality-gates.md`
6. 未新增 `skip` / `xfail` / 裸 `mock.patch` / `print`
7. 未新增依赖（`git diff --quiet -- pyproject.toml uv.lock`）

## 四、跨卡通用禁止清单

- 禁止在 `engine/` 出现任何品种名（由 `tests/test_architecture.py` 强制）
- 禁止面板出现仓位/止损/买卖/开平仓字段或文案（现有测试保留）
- 禁止 `api` 直接 import `models`（import-linter 强制）
- 禁止用 YAML/TOML/Pydantic/pandas（依赖与 3.10 兼容性）
- 禁止把 `MarketSnapshot` 改成字典或重写字段（会炸 170 变异体基线）
- 禁止在无批准情况下触碰 `pyproject.toml` 依赖与 mutmut 配置
- 禁止实盘代码（`LiveTrader` 仅卡 4-10，且需二次批准）

## 五、状态维护

- 每张卡完成后，把本表的「状态」改为 `✅ 已完成 (YYYY-MM-DD, PR #n)`。
- 若卡片范围在实现中被证伪（如接口不可行），**先改卡再改代码**，并在卡内追加「修订记录」小节。
