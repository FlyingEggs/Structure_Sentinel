# 卡 9-63 · 商品期货 / 金属的 L4 证据补齐（按资产类导出真正的 `capital` 字段）

- **状态**：✅ 已完成（2026-12-26；用户「商品期货也按照这个方案来补充全」→「顺序开工」；读数见 §7）
- **前置**：9-60（`FlowEvidence` 承载 capital 三项 + `capital_evidence()`）、9-43（商品 adapter `_capital`）、9-48（金属 CFTC / ETF 腿）、9-41、9-17、9-30
- **预估**：0.5–1d（纯喂料 + 测试；**不改判定**）

## 0. 背景（9-60 的尾巴）

- 9-60 把**非加密 `capital`** 接进 `flow`，但只导出**美股口径**的三项：
  `etf_flow` / `put_call_ratio` / `gex_flip_level`；
- 可是三个适配器实际填的字段各不相同（`commodity.py::_capital` / `metal.py::_capital`）：

| 资产类 | `CapitalFlow` 实际填的字段 | 9-60 之后在 `flow` 里看到的 |
|---|---|---|
| `COMMODITY`（国内 20 个） | `roll_yield`、`term_structure`、`seat_net_long_change`、`seat_consensus`、`net_buy_ratio`、`volume_change_pct` | **三项全 null + `missing=[etf_flow, put_call_ratio, gex_flip_level]`**（不是它该有的字段） |
| `METAL`（XAU / XAG / 原油） | `cftc_net_long`、`etf_gold_flow`、`net_buy_ratio`、`volume_change_pct` | 同上 |
| `US_STOCK`（20 个） | `put_call_ratio`、`gex_flip_level`（+ FINRA 卖空占比） | ✅ 18 行有真值 |

即：**商品期货的 L4 数据一直在，只是没有被导出**（2026-12-26 `latest.json` 实证：21 行 `flow` 三项全 null
但 `missing` 列的是美股字段；`XAUUSD` 也是全 null）。AI 因此只能写「L4 无数据」。

## 1. 目标

1. `models/analysis.FlowEvidence` 增 8 个字段（全部 `| None = None`，缺就是 `null`）：
   - 商品：`roll_yield`、`term_structure`、`seat_net_long_change`、`seat_consensus`、`net_buy_ratio`、`volume_change_pct`；
   - 金属：`cftc_net_long`、`etf_gold_flow`；
2. `capital_evidence(capital, *, asset_class=…)` 按资产类决定「应有字段」并只把**非空**的填进去，
   `missing` 只列**该资产类应有而缺**的字段（商品不再报 `etf_flow` 缺）；
   - `COMMODITY` → 6 项；`METAL` → 4 项；其余非加密（`US_STOCK` 等）→ 9-60 的三项（行为不变）；
3. `run_decision` 传 `asset_class=adapter.params.asset_class`（`DecisionView.flow` 不变名）；
4. **不改判定**：`classify_capital_flow` 的 `conflict` 口径、`tier_of` / decision / gate 一字不动。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/models/analysis.py`（`FlowEvidence` 8 字段 + `COMMODITY_CAPITAL_FIELDS` / `METAL_CAPITAL_FIELDS` + `capital_evidence(..., asset_class=…)`）
- [ ] `src/structure_sentinel/app/decision.py`（`run_decision` 传 `asset_class`）
- [ ] 测试：`tests/test_decision.py`、`tests/test_services_watchlist_report.py`、`tests/test_services_market_packet.py`（金标同步 + 新增）
- [ ] 本卡 + 证据 + `docs/task-cards/README.md`

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `services/adapters/commodity.py` / `metal.py` 的 `_capital`（数据源与字段口径不动）
- [ ] 不改 `engine/**`、`execution/**`、`services/thresholds.py`、`services/funding_flow.py`；不加依赖
- [ ] 不改 9-59/9-61/9-62 的 AI 字段与 prompt；不把 `flow` 写进判定

## 4. 裁决（待批准时确认）

- **D1｜按资产类定「应有字段」表**：`missing` 只列该类真缺的字段（商品不再报美股字段）；
- **D2｜统一 `FlowEvidence` 承载**：字段缺就是 `null`（AI prompt 形状统一），导入时只填**实际有值**的字段；
- **D3｜`capital_evidence(capital, *, asset_class=…=None)`**：`None` / 全默认 `CapitalFlow()` → `None`；
  `asset_class` 未知 → 按 9-60 的三项（向后兼容）；
- **D4｜字段名/单位原样**：`term_structure` / `seat_consensus` 是 `Literal` 字符串，其余是浮点；不换算、不补 0；
- **D5｜判定零改动**：沿用 9-59 的机读 check（`def tier_of` / `decision=` / `gate_status=` 不得进 diff）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 商品行 `flow` 带 `roll_yield` / `term_structure` / `seat_net_long_change` / `seat_consensus` / `net_buy_ratio` / `volume_change_pct`，`missing` 只列该类缺项 <!-- check: uv run pytest tests/test_services_watchlist_report.py tests/test_decision.py -q --no-cov -k "commodity_capital or capital_evidence or flow" -->
- [x] 金属行 `flow` 带 `cftc_net_long` / `etf_gold_flow` / `net_buy_ratio` / `volume_change_pct` <!-- check: uv run pytest tests/test_decision.py -q --no-cov -k "metal_capital or capital_evidence" -->
- [x] `US_STOCK` 行为逐字不变（仍三项 + 原 missing） <!-- check: uv run pytest tests/test_decision.py tests/test_services_watchlist_report.py -q --no-cov -k "capital_evidence or capital_flow_evidence" -->
- [x] 程序判定零改动 <!-- check: uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)" -->
- [x] 引擎 / 执行 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

单提交 `git revert`：只加字段 + 传参，缺省 `None` 时旧行为不变，判定未动。

## 7. 读数（实现期回填）

### 7.1 真网一轮（2026-12-26 本机；`--out-json data/state/latest.json`）

- `rows=53`（COM 21 / MET 2 / US 20 / CRYPTO 10）；
- **商品 21 行**：`flow` 非空 **21/21**；`seat_net_long_change` **18/21**、`term_structure` **20/21**（9-65 接上后）、
  `roll_yield` **20/21**；样例 `RB`：`roll_yield=-0.0343`、`term_structure=CONTANGO`、
  `seat_net_long_change=-6917`、`seat_consensus=BEARISH`，`missing=['net_buy_ratio','volume_change_pct']`
  （只列商品六项里真缺的 —— **不再报美股的 `etf_flow`**）；
- **金属 2 行**：`XAUUSD` → `cftc_net_long` + `etf_gold_flow` 有值（+ `missing`）；`XAGUSD` → `flow` 非空但四项全 `null`
  （capital 有其它字段、这四项确实没有 —— 不造 0）；
- **美股 20 行**：`flow` 非空 **18/20**，与 9-60 读数一致（三项 + 原 missing）；
- **币圈 10 行**：`flow` 非空 10/10（9-59 四项 + 9-60/9-63 新字段全 `null`）。

### 7.2 门禁读数（2026-12-26 本机）

- 单测 **+4**（`tests/test_decision.py`：商品 6 项 missing / 金属 4 项 missing / 未知资产类回落三项）；
  既有 crypto `flow` JSON 金标按新增字段同步；
- 全量 **4832 passed / 分支覆盖 99.20%**；逐文件 135 个全 ≥90%；改动行 **98.80%**（9-63+9-65+9-66+9-64 合计）；
- 证据：`docs/evidence/card-9-63-commodity-capital-evidence.md`。

## 8. 修订记录

- 2026-12-26 立项（用户「商品期货也按照这个方案来补充全」：9-60 只导出美股三项，商品/金属的 L4 没被导出）。
- 2026-12-26 二次查证（用户「币圈原理和商品期货原理不一样，查一下具有论证方案」）：本卡**范围收窄**为
  「只导出已有字段」，另拆 9-64 / 9-65 / 9-66 三卡（见 §9）；待批准。
- 2026-12-26 实现（用户「顺序开工」）：`FlowEvidence` 增 8 字段（商品 6 + 金属 2）；
  `capital_evidence(capital, *, asset_class=…)` 按资产类定 `missing`（`COMMODITY_CAPITAL_FIELDS` /
  `METAL_CAPITAL_FIELDS`，未知 / 缺省回落 9-60 三项）；`run_decision` 传 `adapter.params.asset_class`。
  **实现期说明**：有值的字段一律填（不按资产类裁剪），所以币圈 / 美股行的 `flow` 里会多出几个 `null`
  ——AI prompt 形状统一，判定与渲染都不看它们。

## 9. 论证（2026-12-26 查证）：为什么不能把币圈那套直接搬到商品

### 9.1 机制差异（L4 的「资金面」在两类资产里根本不是同一回事）

| 维度 | 币圈永续（9-41 / 9-59 / 9-61） | 国内商品期货（9-23 / 9-24 / 9-25 / 9-43） |
|---|---|---|
| 定价锚 | 现货指数 + **资金费率**（8h 支付，把永续拉回现货） | 现货 + 持有成本/便利收益 ⇒ **期限结构 / 基差**（contango / backwardation） |
| 杠杆成本 | **资金费率**可观测，多空互付、可正可负 | 保证金 + 隐含利息（藏在月差里）；**没有**「多头付钱给空头」这种费率 |
| 强平 | 全网 `!forceOrder` 强平流、清算地图、爆仓占比 | 逐日盯市强平存在，但**无公开全市场强平流**；风险是涨跌停 / 提保证金 / 交割月限仓 |
| 持仓结构 | 账户多空比、taker 买卖比、OI（小时级） | 交易所**会员席位排名**（前 20 净多净空、席位增减，日频）、单边持仓量 |
| 供给端 | 无库存概念（有交易所余额 / ETF 流向） | **交易所仓单 / 库存**（日频，9-25 东财 `RPT_FUTU_STOCKDATA`）、开工率、产量/进口 |
| 情绪/微观 | 资金费率、清算热图、爆仓 | 月差/升贴水、成交持仓比、主力换月 |

⇒ 结论 1：商品**没有**「资金费率 / 清算集群」的对应物。把 9-61 的 4 类对账断言（费率符号 / 多空比 / 爆仓占比 /
价位带）套到商品行，**前三类永远 unverified**；把 9-59 的 prompt（「联网核对清算集群 / 资金费率」）套到商品行，
是把 AI 引去问一个不存在的市场。

### 9.2 实物探针（2026-12-26 本机 `fetch_engine_input()` 实测）

| 品种 | `CapitalFlow` 里**真有值**的字段 | 恒 None 的字段 |
|---|---|---|
| `rebar`（螺纹） | `seat_net_long_change=-6917`、`seat_consensus=BEARISH` | `roll_yield` / `term_structure` / `net_buy_ratio` / `volume_change_pct` |
| `silver`（沪银） | `seat_net_long_change=2540`、`seat_consensus=BULLISH` | 同上 |
| `gold` | `cftc_net_long=169813`、`etf_gold_flow=-5.13e8` | `net_buy_ratio` / `volume_change_pct` |
| `crude_oil` | `cftc_net_long=30039`（D7：ETF 腿留空） | `net_buy_ratio` / `volume_change_pct` |

⇒ 结论 2：本卡落地后，商品行最多只有**席位 2 项**有值，金属行**CFTC/ETF 2 项**有值；
`roll_yield` / `term_structure` 因为 **9-43 明确「真实行情源不给 `term_structure`」**（9-24 有源有纯函数，
但没接进 live 的 `_capital`）而恒 None；库存/仓单 **9-25 有真源但没接**。
所以 **9-63 是必要的（修掉「错配的 missing」），但不足以「补齐商品证据」**。

### 9.3 拆分（顺序：9-63 → 9-65 → 9-66 → 9-64）

| 卡 | 做什么 | 为什么在这个位置 |
|---|---|---|
| **9-63**（本卡，已收窄） | 按资产类导出**已有** capital 字段 + `missing` 只列该类缺项 | 先把程序手里已有的（席位 / CFTC / ETF）喂给 AI，零新数据源 |
| **9-65** | 把 9-24 的**期限结构 / 展期收益**（新浪全合约 + `roll_yield` 纯函数）接进 live `_capital` | 商品最核心的 L4（contango/backwardation = 持有成本与供需），现在恒 None |
| **9-66** | 把 9-25 的**仓单 / 库存**（东财 `RPT_FUTU_STOCKDATA`）接成 `inventory` 证据进 packet | 币圈没有的「供给端」维度，也是判断月差是否可持续的关键 |
| **9-64** | AI **按资产类分流**：prompt（商品问库存/基差/月差/开工；金属问 CFTC/ETF）+ 对账规则（席位 / 仓单 / CFTC） | 放在最后：等 9-65/9-66 让程序**自己有数**，再让 AI 去问、去对账，否则仍是「问错问题 + 全 unverified」 |

> 判定（`tier_of` / decision / gate）四张卡**都不动**；AI 只做并列的叙事与提示。
