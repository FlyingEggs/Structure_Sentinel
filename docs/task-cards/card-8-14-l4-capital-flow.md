# 卡 8-14 · L4 非衍生品口径接线（`capital` → L4；区分「缺数据降级」与「真矛盾」）

- **状态**：✅ 已完成（2026-12-18，方案 A′）｜`FlowVerdict.degraded`（缺数据降级 vs 真矛盾）+ L4 `funding`/`capital` 按数据分流 + `odds` 对 degraded 不再发「互相矛盾」告警；`batch38` 863 变异体 / 849 killed / 14 等价（全在既有 `pipeline` 代码）；全量 2564 passed / 分支覆盖 99.61%
- **前置**：8-13（美股数据补齐）、7-2（L4 免费源降级 + `capital` gap 口径）、8-9（GEX 真源）
- **预估**：0.5–1d
- **来源**：原草案（改 `odds` 告警文案）经「有没有更好方案」复核后改写 —— 见 §0.3 方案对比

## 0. 问题

### 0.1 美股 L4 永远跳过

引擎 L4 只读 `inp.market.funding`（`FundingFlowSnapshot`：资金费率 / 强平占比 / CVD / ETF）；
美股（以及金属/商品）走 `EngineInput.capital`（`CapitalFlow`），而 `capital` 目前只被 `_flip_level`（Gamma flip）用过
⇒ `run_pipeline` 里 `flow=None` ⇒ `reasoning["layer_4_capital"] == "NO_FLOW"`。
`docs/config_reference.md` §11 已写「股票/金属/商品的 L4 输入是 `EngineInput.capital`」，**引擎侧没接** → 文档与实现不一致。

### 0.2 「缺数据」被当成「真矛盾」告警

`classify_flow` 在五项不齐时返回 `conflict`（7-2 降级语义）；`services/odds.py::_flow_alerts` 对**任何** `conflict`
都发 review 告警「资金流向指标互相矛盾，请人工复核第三步结论。」——BTC live 免费源本来就缺「强平占比 / ETF」，
所以**今天每次 BTC live 决策都带这条误报告警**（8-12 实网首跑可复现）。根因不是文案，而是 `FlowVerdict` 没区分两种 `conflict`。

### 0.3 方案对比（"有没有更好的方案"的调研结论）

| 方案 | 做法 | 评价 |
|---|---|---|
| 原草案 | `classify_capital_flow` 恒 `conflict`（无标记）+ 把告警文案改模糊（「数据不全或互相矛盾」） | 美股/金属/商品**每次都多一条 review 告警**＝噪声；一个措辞同时覆盖两件事，丢信息 |
| **A′（本卡，推荐）** | `FlowVerdict` 加 `degraded: bool = False`；缺数据路径置 `True`；`odds` 对 `degraded` **不发**告警（真矛盾才发）；`capital`→L4 分流同原草案 | 根因修复：误报告警消失（对 BTC live 也生效）；美股 L4 有 verdict 且有事实；真矛盾的原文案/告警**一字不改** |
| C（只做事实层，不接 L4） | 不碰 `pipeline`；把 `CapitalFlow` 填满（`volume_change_pct` 用 bars） | 不改引擎，但 `layer_4_capital` 仍 `NO_FLOW`，文档 §11 继续与实现不符 |

**为什么不是「真有信号」的 L4**：本机 2026-12-18 实测更"硬"的免费源均不可得 ——
FINRA Reg SHO 每日卖空量（`cdn.finra.org/equity/regsho/daily/…`）与 `api.finra.org` short interest：**307 重定向环**
（`httpx follow_redirects=True` 亦 `TooManyRedirects`）；`www.finra.org` 文档页：**Cloudflare 403**；
CBOE 日度 Put/Call 页面 200 但是 JS 页、猜测的 CSV 路径 403；ICI 403；NYSE short interest 404。
另外：CBOE 期权链本身有 `volume` / `iv` / `delta`（8-9 的 `ChainContract` 只取了 `gamma`/`open_interest`）
—— 可算「Put/Call 成交量比」「ATM IV」「净 GEX」，但这些是**事实**不是「还债/建仓」判定，且需真网字段复核 ⇒ 留后续卡。

## 1. 目标 (Objective)

1. 契约层显式区分两种 `conflict`：**缺数据降级**（`degraded=True`）与**指标互相矛盾**（`degraded=False`）。
2. L4 输入按**数据是否存在**分流（**不**按品种名 / `asset_class`）：`funding` 有 → `classify_flow`（逻辑不变）；
   否则 `EngineInput.capital` 非空 → `classify_capital_flow`（`conflict` + `degraded=True` + 缺项 + 事实）；两者都没有 → `flow=None`。
3. `odds` 不再对「缺数据」发「互相矛盾」告警（真矛盾的告警与文案保持原样）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/models/analysis.py`：`FlowVerdict` 增加 `degraded: bool = False`
      （"缺数据降级"标记；默认 `False` ⇒ 既有 `FlowVerdict(label=…, reasons=…)` 构造零改动；`Panel` 的 `render_json` 由 `asdict` 自动带出该键）
- [ ] `src/structure_sentinel/services/funding_flow.py`：
  - `_degraded(funding)` 返回 `degraded=True`（`_repayment`/`_accumulation`/`_conflict` 保持默认 `False`）
  - 新增 `classify_capital_flow(capital: CapitalFlow | None) -> FlowVerdict | None`：
    - `None` 或 `capital == CapitalFlow()`（全默认＝没数据，与 `decision._value_of` 同口径）→ `None`
    - 否则 `FlowVerdict(label="conflict", degraded=True, reasons=(…))`：
      1. 「缺 资金费率、空单爆仓占比、合约 CVD、ETF 连续净流入天数，无法判定是还债还是建仓（非衍生品品种不提供这些指标）。」
      2. 已有数据（**只列非 `None`**，统一「已有数据：」前缀，不写 0）：`ETF 净流入 X 美元`（`etf_flow`）、
         `Put/Call 0.63`（`put_call_ratio`）、`Gamma flip $132.50`（`gex_flip_level`）
      3. 「请人工复核，不要用单一指标给上涨定性。」
- [ ] `src/structure_sentinel/engine/pipeline.py`：L4 分流（仅这一段）：
      `funding` 非 `None` → `classify_flow(funding, thresholds)`；否则 `classify_capital_flow(inp.capital)`；`None` 则 `flow` 仍 `None`。
      **禁止**在该文件出现 `asset_class` / 品种名
- [ ] `src/structure_sentinel/services/odds.py`：`_flow_alerts` 首行加 `if flow.degraded: return ()`
      （真矛盾 `degraded=False` 仍发原 `flow_conflict` 告警，**文案 / trigger / level 一字不改**）
- [ ] 测试：
  - `tests/test_funding_flow.py`：`_degraded` → `degraded is True`；`repayment`/`accumulation`/真 `conflict` → `degraded is False`；
    `classify_capital_flow`：`None`/全默认 → `None`；单/多字段事实行逐字；缺项说明逐字；恒 `conflict` + `degraded=True`；无数据的字段不出现「已有数据」行
  - `tests/test_odds.py`：`degraded=True` 的 `conflict` → **零告警**；`degraded` 默认 `False` 的 `conflict` → 原精确告警不变（既有用例不动）
  - `tests/test_engine_pipeline.py`：`funding` 优先（两者都有 → 用 funding 的 label）；仅 `capital` → `layer_4_capital == "conflict"`
    且 `layer_5_alerts` 不因它 +1；两者都无 → `NO_FLOW`（既有断言保持）；既有 `capital=CapitalFlow(gex_flip_level=…)` 用例逐条核对
  - `tests/test_panel_render.py`：补 `flow.degraded` 在 JSON 里的断言（不给字面量 JSON golden）
- [ ] `scripts/mutmut_scope.py`：新增 `batch38`（`services/funding_flow.py` + `services/odds.py` + `engine/pipeline.py` + 对应测试）
- [ ] 文档：`docs/architecture.md`（L4 行：`funding`/`capital` 分流 + `degraded` 语义）；
      `docs/config_reference.md` §11 补「引擎已按数据存在与否分流；缺数据降级不再发『矛盾』告警」；
      `docs/task-cards/README.md` 8-14 行；卡片 + 证据

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] 不改 `services/thresholds.py`（**零新阈值**）、不改 `FlowLabel` 三态、不加「还债/建仓」的美股标签
- [ ] **不**给美股伪造 `market.funding`（不填 0 的费率 / 爆仓 / CVD）
- [ ] 不改 `classify_flow` 的判定规则与任何既有文案；不改 `odds` 的告警文案 / `trigger` / `level`
- [ ] 不改 `panel.py` / `decision.py` / `app/**` / `api/**` / `adapters/**` / `scripts/**`
- [ ] **不**在本卡接入新数据源（FINRA 卖空量、CBOE `volume`/`iv` 派生指标留后续卡）
- [ ] 不改 `pyproject.toml` / `uv.lock`；不引依赖

## 4. 裁决 (Constraints)

- **D1**：`degraded` 是 `FlowVerdict` 的**默认 False** 追加字段 ⇒ 契约形状变了但既有构造/断言零改动（`models/analysis.py` 是本卡唯一模型改动）
- **D2**：分流看数据不看品种：`funding` 非 `None` 优先；`capital` 全默认视为「无数据」（否则 `CapitalFlow()` 会给每个空 capital 输入造结论）
- **D3**：`degraded` 的 verdict **不发** review 告警（缺数据的可见性由 `reasons` / `data_gaps` 承担）；真矛盾照旧告警 ⇒ 修掉 BTC live 的误报告警
- **D4**：`classify_capital_flow` 无阈值、无新标签（恒 `conflict` + `degraded=True`）—— 7-2「缺数据不许硬判」的延续
- **D5**：`layer_4_capital` 取值域不变（`NO_FLOW / repayment / accumulation / conflict`）；金属/商品/美股都会得到 `conflict`

## 5. 验收标准 (Acceptance Criteria)

- [x] funding_flow + odds 用例通过 <!-- check: uv run pytest tests/test_funding_flow.py tests/test_odds.py -q --no-cov -->
- [x] 引擎用例通过（含新分流断言） <!-- check: uv run pytest tests/test_engine_pipeline.py tests/test_engine_fragility.py -q --no-cov -->
- [x] 决策 / 面板 / CLI 不回归 <!-- check: uv run pytest tests/test_decision.py tests/test_panel.py tests/test_panel_render.py tests/test_cli.py -q --no-cov -->
- [x] 适配器 / 回测不回归 <!-- check: uv run pytest tests/test_adapters_us_stock.py tests/test_adapters_metal.py tests/test_adapters_commodity.py tests/test_backtest_inputs.py -q --no-cov -->
- [x] 阈值 / 依赖零改动（适配器 `us_stock.py` 的改动属前卡 8-11/8-13 且未提交 ⇒ 机读断言收敛为 thresholds + pyproject + uv.lock） <!-- check: git diff --quiet -- src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch38`：survived = 0 或逐条记录等价/补测


## 6. 回退方案

回退 `models/analysis.py`（删 `degraded`）、删 `classify_capital_flow`、`engine/pipeline.py` 恢复 `funding` 单分支、
`odds.py` 去掉 `if flow.degraded: return ()`、还原测试 / README / 卡片 / 证据；
回退后美股 L4 回到 `NO_FLOW`，BTC live 恢复旧告警。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `models/analysis.py`：`FlowVerdict` 新增 `degraded: bool = False`（缺数据降级标记；默认 False ⇒ 既有构造零改动）；
- `services/funding_flow.py`：
  - `_degraded(funding)` 返回 `degraded=True`（`_repayment`/`_accumulation`/`_conflict` 仍为默认 False）；
  - 新增 `classify_capital_flow(capital)`：`None` / `CapitalFlow()` 全默认 → `None`；否则 `conflict` + `degraded=True`
    + 固定缺项说明 + `_capital_facts`（只列非 None：`ETF 净流入 X 美元` / `Put/Call 0.63` / `Gamma flip $132.50`）+ 人工复核句；
- `engine/pipeline.py`：L4 `flow` 分流（`funding` 非空 → `classify_flow`；否则 → `classify_capital_flow(inp.capital)`）；
- `services/odds.py`：`_flow_alerts` 首行 `if flow is None or flow.degraded: return ()`（真矛盾 `degraded=False` 照旧告警，文案/trigger 未改）；
- 测试：`tests/test_funding_flow.py`（degraded 标记 2 组 + `classify_capital_flow` 4 组）、`tests/test_odds.py`（degraded 不发告警）、
  `tests/test_engine_pipeline.py`（capital 分流 / funding 优先 / 真矛盾仍告警）、`tests/test_panel_render.py`（JSON 带 `flow.degraded`）；
- `scripts/mutmut_scope.py`：新增 `batch38`（`funding_flow.py` + `odds.py` + `pipeline.py`；测试集 = batch26 的 pipeline 覆盖 ∪ funding_flow/odds/panel）；
- 文档：`docs/architecture.md` L4 行、`docs/config_reference.md` §11 补一段分流与 `degraded` 说明、`docs/task-cards/README.md` 8-14 行。

### 7.2 裁决执行

- **D1** 已按卡：`degraded` 默认 False，既有 `FlowVerdict(label=…, reasons=…)` 构造零改动；`Panel.render_json` 自动带出 `flow.degraded`（有专测）；
- **D2** 已按卡：`capital == CapitalFlow()` 视为无数据 → `None`（不给空输入造结论）；
- **D3** 已按卡：`degraded` 的 verdict 不产生 review 告警 —— **顺带修掉 BTC live（免费源缺强平占比/ETF）每次的误报「互相矛盾」**；
  真矛盾（五项齐全不一致）仍发原 `flow_conflict` 告警（引擎级专测：告警数 1）；
- **D4/D5** 已按卡：无新阈值、无新标签；`layer_4_capital` 取值域不变（`NO_FLOW / repayment / accumulation / conflict`）；
- 期间修过一处：`pipeline.py` 的 import 行过长 → `ruff format` 重排（门禁 ruff-check/format 复验通过）。

### 7.3 变异 `batch38`（`funding_flow.py` + `odds.py` + `engine/pipeline.py`，863 变异体）

- **863 变异体 / 849 killed / survived = 14 / 0 suspicious / 0 timeout**（1.34 mutations/s）
- **本卡新增/改动的代码（`funding_flow.py`、`odds.py`、pipeline 的 L4 分流与 import）零幸存**
- 14 个幸存体**全部落在 `pipeline.py` 的既有代码**（`run_pipeline` / `_market_state`）——正是卡 7-6 `batch26`
  「本地跑到 198/452、余 254 登记 CI 待办」从未本地复核的那部分；**逐条复核：14/14 等价，无一条可被合法输入的测试区分**：

| 变异体 | 改动 | 等价理由 |
|---|---|---|
| `run_pipeline__mutmut_10` | `_market_state(inp, None)` | `evaluate_market_state(bars, thresholds=…)` 的 `thresholds` 形参在函数体内**从未被使用**（`engine/layers/market_state.py` L90-101）⇒ 传 `None` 与传 `thresholds` 输出相同 |
| `run_pipeline__mutmut_72` | `OddsInputs(pricing=None)` | `assess_odds` **不读** `inputs.pricing`（`services/odds.py` 只用 fuel / price / flow / change_24h）⇒ 不可观测 |
| `run_pipeline__mutmut_75` | `OddsInputs(scenarios=None)` | 同上：`assess_odds` 不读 `inputs.scenarios` |
| `run_pipeline__mutmut_123` | `discipline_reason = ""` | 下游 `discipline_reason or "SKIPPED"`：`""` 与 `None` 同落 `"SKIPPED"` |
| `run_pipeline__mutmut_171` | `ExitRequest(params=None)` | 同一调用传了 `stop=stop`；`build_exit_plan` 只在 `request.stop is None` 时才读 `request.params`（`engine/layers/exit.py` L65） |
| `run_pipeline__mutmut_182` | `exit_gate = None` | 卡 7-7 之后 L8 目标口径保证 R:R ≥ `min_reward_risk`（候选区必须满足距离门槛，否则合成 `max(2R, min_rr)`）⇒ `_exit_gate` 在合法参数下恒 `None`，告警分支**不可达** |
| `run_pipeline__mutmut_190…195` | 不可达分支内 `_blocked(None / 错参)` 等 6 个 | 同 `mutmut_182`：分支不可达 ⇒ 不可观测 |
| `_market_state__mutmut_5` | `evaluate_market_state(bars, None)` | 同 `mutmut_10`：`thresholds` 形参未用 |
| `_market_state__mutmut_7` | `evaluate_market_state(bars)`（少传一个实参） | 该形参有默认值 `DEFAULT_THRESHOLDS` 且函数内未用 ⇒ 输出相同 |

- 顺带覆盖：`batch26` 的「CI 待办 254」中 `run_pipeline` 的变异体本批已全部复跑完毕（仅余上表等价），
  `batch26` 不再需要单独补跑 `run_pipeline`。

### 7.4 验证数据

- 受影响子集（`funding_flow` / `odds` / `engine_pipeline` / `panel_render` / `engine_fragility`）：**249 passed**；
- 全量 `uv run pytest -q`：**2564 passed / 分支覆盖 99.61%**；`ruff check`（All checks passed）/
  `ruff format --check`（318 files）/ `mypy`（196 source files）/ `lint-imports`（11 kept, 0 broken）全绿；
- 阈值 / 依赖零改动（`git diff --quiet -- thresholds.py pyproject.toml uv.lock` 通过；`adapters/us_stock.py` 的未提交改动属前卡 8-11/8-13）；
- 期间修过一处：`pipeline.py` 的 import 行经 `ruff format` 重排（首轮门禁 ruff-check/format 报 I001，重排后复验通过）。
