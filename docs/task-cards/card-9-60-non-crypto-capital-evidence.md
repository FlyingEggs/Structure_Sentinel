# 卡 9-60 · 非加密 `capital` 证据进 packet（美股 / 金属 / 商品的 L4 数值与缺项）

- **状态**：✅ 已完成（2026-12-26；用户「批准 9-61（按 D1–D5 原样），做完按顺序接着做 9-62、9-60」；实现见 §8，
  读数见 §7）
- **前置**：9-59（packet 喂料机制 `flow`/`fragility` + AI 新字段）、9-30（packet）、9-17（十层日报行）、8-14（L4 `capital` 口径）、8-13/9-8（非加密 L3.6）
- **预估**：0.5–1d（纯喂料 + 测试；**不改判定**）

## 0. 背景

- 卡 9-59 只把**币圈**的 L4 数值（9-41 免费合约 `funding`：费率 / OI 变化 / 多空账户比 / taker 买卖比）喂进 9-17 行与 packet；
- 美股 / 金属 / 商品的 L4 口径是 **`capital`**（`CapitalFlow`：`etf_flow` / `put_call_ratio` / `gex_flip_level`，卡 8-14），
  走 `app.decision.run_decision` 的 live 路径；这些数值**目前不在 `DecisionView` / 行 JSON / packet 里** ⇒ AI 只看得到
  `layer_4_capital=conflict` 一个词（`services/funding_flow.classify_capital_flow` 的口径：非衍生品恒 `conflict` + `degraded=True`，
  但 `reasons` 里其实列了「已有数据：ETF 净流入 / Put/Call / Gamma flip」）。
- 今天（2026-12-26）实测：`COMMODITY 21 / US_STOCK 20 / METAL 2` 共 43 行全是 `flow=null` 的候选；它们的早退原因 38 个是
  `L3_NO_DIRECTIONAL_BIAS`（不是 L4）——但 AI 要写「方向倾斜 + 触发结构」时仍需 L4 的 `capital` 事实做依据。

## 1. 目标

1. `models/analysis.py::DecisionView` / `app/decision.py::run_decision`：带出 `capital`（`CapitalFlow | None`）——
   或直接带 `flow` 证据（与 9-59 同名字段，非加密填 `capital` 的数值）；
2. `services/watchlist_report.py::InstrumentRow` + `render_json`、`services/market_packet.TEN_LAYER_KEYS`：
   非加密行/包补 `flow`（ETF / Put-Call / GEX flip + `missing`）；
3. **不改** `classify_capital_flow` 的 `conflict` 口径（非衍生品缺费率/爆仓/CVD/ETF 天数 ⇒ 仍 conflict）；只把**已有数值**展示出来；
4. 不改判定（`tier_of` / decision / gate 一字不动）；`L3_NO_DIRECTIONAL_BIAS` 的早退逻辑不动。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/models/analysis.py`（`DecisionView` 增可选 `capital` 或复用 9-59 的 `flow` 证据类型）
- [ ] `src/structure_sentinel/app/decision.py`（`run_decision` 填 `capital`）
- [ ] `src/structure_sentinel/services/watchlist_report.py`（非加密行 `flow` + JSON 键）
- [ ] `scripts/watchlist_report.py`（`decide_live` 透传 `capital`）
- [ ] `src/structure_sentinel/services/market_packet.py`（`TEN_LAYER_KEYS` 若 9-59 未含则补）
- [ ] 测试：`tests/test_services_watchlist_report.py`、`tests/test_services_market_packet.py`、`tests/test_decision.py` / `tests/test_ai_report.py`
- [ ] 本卡 + 证据 + README

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `engine/**`、`execution/**`、`services/thresholds.py`、`services/evidence.py`、`services/funding_flow.py`（口径不改）
- [ ] 不改 `tier_of` / decision / gate；不改 9-59 已定的 AI 字段与 prompt
- [ ] 不接新数据源、不加依赖；不把 `capital` 当「多/空证据」硬判（只展示事实 + missing）

## 4. 裁决（待批准时确认）

- **D1｜只喂已有数值**：`etf_flow` / `put_call_ratio` / `gex_flip_level` 有就填、缺就 `null`，`missing` 列缺项名；
- **D2｜不改 `conflict` 口径**：非衍生品仍 `conflict`（`degraded=True`），只是把 `reasons` 里的「已有数据」搬进 packet；
- **D3｜字段名与 9-59 对齐**：非加密写 `flow`（同名字段，币圈=funding 四项、非加密=capital 三项），AI 与渲染零分叉；
- **D4｜判定零改动**：同 9-59 的机读 check（`def tier_of` / `decision=` / `gate_status=` 不进 diff）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 非加密 `flow` 进 JSON 与 packet（`etf_flow` / `put_call_ratio` / `gex_flip_level` + `missing`；缺 → `null`） <!-- check: uv run pytest tests/test_services_watchlist_report.py tests/test_services_market_packet.py -q --no-cov -k "capital or flow" -->
- [x] `classify_capital_flow` 口径未改（仍 `conflict` + `degraded=True`） <!-- check: uv run pytest tests/test_funding_flow.py -q --no-cov -k "capital_flow or non_derivative or degraded" -->
- [x] 程序判定零改动 <!-- check: uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

单提交 `git revert`；纯喂料 + 展示，判定未动，回退无副作用。

## 7. 读数（实现期回填）

### 7.1 真网一轮（2026-12-26 本机，`--out-json data/state/latest.json`）

- `rows=53`（CRYPTO 10 / 非加密 43）；
- **非加密 43 行**：`flow` 非空 **39**（其中 **18** 行带真值：美股 18 只有 `put_call_ratio` + `gex_flip_level`，
  `etf_flow` 缺；其余 21 行 `flow` 三项全 `null` 但 `missing` 列明三项）；
  `flow` 为 `null` 的 **4** 行：`XAGUSD` / `PP` / `BRK_A` / `BRK_B`（这些行 `capital` 没提供或全默认 —— 不造结论）；
- 样例：`AAPL` → `put_call_ratio=0.7665`、`gex_flip_level=343.16`、`etf_flow=null`；
  `XAUUSD` → 三项全 `null`，`missing=['etf_flow','put_call_ratio','gex_flip_level']`；
- **币圈 10 行**：`flow` 仍 10/10 非空，JSON 里多出的 `etf_flow` / `put_call_ratio` / `gex_flip_level` 全是 `null`
  （9-59 的 `funding_rate` 等四项与 `missing` 一字未变）；
- 程序 `tier` / `data_gaps` / 早退原因**未受影响**（`classify_capital_flow` 的 `conflict` 口径与 9-58 一致，机读 check 保绿）。

### 7.2 门禁读数（2026-12-26 本机）

- 单测 **4 例**：`tests/test_decision.py` +3（`run_decision` 带出 `flow` / `capital_evidence` 两条）、
  `tests/test_services_watchlist_report.py` +1（非加密 `flow` 进 JSON）；既有 crypto `flow` 金标与 `render_json` 键表按新字段同步；
- 全量 **4800 passed / 分支覆盖 99.19%**；逐文件 135 个全 ≥90%；改动行 **98.68%**（9-61+9-62+9-60 合计）；
  ruff / format / mypy（322 文件）/ lint-imports 11·0 全 0；
- 证据：`docs/evidence/card-9-60-non-crypto-capital-evidence.md`。

## 8. 修订记录

- 2026-12-26 立项（由卡 9-59 二次裁决拆出）。
- 2026-12-26 实现（用户「批准 9-61（按 D1–D5 原样），做完按顺序接着做 9-62、9-60」）：
  `models/analysis.FlowEvidence` 增 `etf_flow` / `put_call_ratio` / `gex_flip_level`（币圈行恒为 `None`）
  + `CAPITAL_EVIDENCE_FIELDS` + `capital_evidence()`（`None` / 全默认 `CapitalFlow()` → `None`；缺的列进 `missing`）；
  `DecisionView.flow` 由 `run_decision` 用 `capital_evidence(engine_input.capital)` 填；
  `scripts/watchlist_report.decide_live` 透传 `flow=view.flow`（`InstrumentRow.flow` 与 `_row_payload` 早已在 9-59 就位）。
  实现期说明：**用同一个 `FlowEvidence` 类型承载两套 L4**（币圈四项 / 非加密三项），JSON 里字段缺就是 `null`
  ——AI prompt 里 `flow` 形状统一，多出的三个 `null` 在币圈行不影响任何判定与渲染。
  `classify_capital_flow` 的 `conflict` 口径、`tier_of` / decision / gate **一字未动**。
