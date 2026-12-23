# 卡 9-39 · 信号可信度评级（数据完整性折扣：把「赔率置信度」与「信号可信度」分开）

- **状态**：📝 待批准（用户 2026-12-23 诊断：TRADE 信号在关键层缺失下仍给出「置信度 1.00」，可信度被系统性高估）
- **前置**：9-17（`watchlist_report` 行 + 置信度字段）、9-27（逐层留痕 `reasoning`）、9-33/9-36 D（邮件 `_card`）
- **预估**：0.5–1d

## 0. 背景（用户诊断 + 代码事实）

用户 2026-12-23：**数据层 / 缺失标记 / WAIT·NO_TRADE 判断 / 闸门都可信；误导性集中在 TRADE 这一层**——
4 个 TRADE 在 `L4 缺失 + L3.6 SKIPPED + L3 用 volume_profile 代理` 的条件下仍显示 `置信度 1.00 / 0.56`，
而 BNB 资金费率年化 19.7%、ADA 负费率与做空信号矛盾，程序**不知道**（L4 没数据）。

**代码根因（已核实）**：

| 事实 | 位置 |
|---|---|
| `confidence = min(1.0, odds_ratio / 3.0)`，`CONFIDENCE_SCALE = 3.0` | `engine/pipeline.py:235` / `:73` |
| 缺失层名单（`macro, events, capital, fragility`）已在行上 | `InstrumentRow.data_gaps` |
| L3 代理标记 `l3=volume_profile(proxy)` / `capital(L4 未生效)` | `scripts/watchlist_report.py::PROXY_NOTES`（行 `notes`） |
| L3.6 状态 `SKIPPED|NO_INPUT` / `PARTIAL` / `SPIRAL` | `engine/pipeline.py:438-440`（行 `reasoning`） |
| 置信度渲染点 | `services/watchlist_report.py:187`（md）/ `:226`（JSON）/ `services/email_digest.py:456`（`_card`） |

⇒ **1.00 只是「赔率 ≥ 3」的饱和值，与数据完整性无关**；缺失层没有进任何折扣 → 读到的「1.00」被误当成「判断几乎确定」。

## 1. 目标（只动呈现层；引擎零改动）

1. **`services/watchlist_report.py`（纯函数、零 I/O）**：
   - `SignalCredibility(frozen, slots)`：`rating`（`HIGH/MEDIUM/LOW/SPECULATIVE`）+ `missing`（缺的关键层标签）+
     `proxy_l3`（bool）+ `factor`（折扣系数）；
   - `signal_credibility(row)`：只读 `row.data_gaps` / `row.notes` / `row.reasoning` 推导，**不改 `row.confidence`**；
   - `discounted_confidence(row)`：`round(confidence * factor, 2)`（**呈现层参考值**，标注「非引擎判定」）；
2. **三处呈现同步**：
   - md 行：`… / 置信度 1.00（赔率口径）· 信号可信度 SPECULATIVE`；
   - `render_json`：行新增 `signal_credibility`（`{rating, missing, proxy_l3, factor, discounted_confidence}`）；
   - `email_digest._card`：`- 仓位 … / 杠杆 … / 置信度 1.00（赔率口径 min(1, 赔率/3)）· 信号可信度 SPECULATIVE
     （L4 缺失 · L3 代理）· 参考 0.30`；
3. **邮件顺序（用户要求「先提示再信号」）**：总结段**先**数据完整性提示行（有非 HIGH 入场项时）**再**点名；
   入场段改 `- 入场候选（TRADE）N 个：` 且每个后缀 `[RATING]`；待观察段同样后缀；
4. 单测 + 样例（用当前 4 个 TRADE 的真实行验证全部落到 `SPECULATIVE`）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/watchlist_report.py`：`SIGNAL_RATINGS` / `CRITICAL_LAYERS` / `SignalCredibility` /
      `signal_credibility` / `discounted_confidence` / md 行 + JSON 字段
- [ ] `src/structure_sentinel/services/email_digest.py`：`_card` 行；`render_summary_block` 顺序与评级后缀
      （`parse_report` 不动：评级从既有字段推导，新键可选）
- [ ] `tests/test_services_watchlist_report.py`（评级矩阵 + 边界）、`tests/test_watchlist_report.py`（md 行 / JSON 字段）、
      `tests/test_services_email_digest.py`（金标同步 + 提示行 + 后缀）
- [ ] `docs/reports/card-9-39-signal-credibility-sample.md`（4 个 TRADE → SPECULATIVE 的前后对照）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 新增 9-39 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改引擎**：`engine/pipeline.py` 的 `confidence` 公式、`CONFIDENCE_SCALE`、tier/decision/闸门口径一字不动；
      **不把折扣写回** `confidence` 字段（引擎判定仍是唯一事实源）
- [ ] 不改 `models/**`、`services/adapters/**`、`services/thresholds.py`、`data/instruments/**`、`pyproject.toml`/`uv.lock`
- [ ] 不改 `ai_narrative.py` / `sources/deepseek.py` / `scripts/ai_report.py`（9-31 的 `missing_ack` 硬校验已覆盖缺失层）
- [ ] 不改 `scripts/watchlist_report.py` 的取数/并发/`--workers`（9-36 D）；不改 `email_digest` 的 slot / AI 段
- [ ] **不抓新数据、不补 L4**（资金费率冲突的可见性留待「补 L4 数据」的另一张卡）；不新增依赖
- [ ] 不改 `scripts/daily_report.py`（9-14 的 universe 与渲染另议）

## 4. 裁决 (Constraints)

- **D1｜评级规则（确定性，取最严重者）**：关键层 = `L4 资金面`（`data_gaps` 含 `capital`）、`L3.6 脆弱性`
  （`data_gaps` 含 `fragility` 或 `reasoning` 的 L3.6 标签含 `SKIPPED`）、`L3 燃料真实`（`notes` 含
  `volume_profile(proxy)` → 算「代理」）：

  | 条件 | rating | factor |
  |---|---|---|
  | `capital` 缺失 **且** L3 代理 | **SPECULATIVE** | 0.30 |
  | 缺 ≥ 2 个关键层，或 L3 代理（不含上一条） | **LOW** | 0.45 |
  | 缺 1 个关键层，且 L3 非代理 | **MEDIUM** | 0.70 |
  | 三个关键层齐全（L4 有数据、L3.6 有输入、L3 非代理） | **HIGH** | 1.00 |

  判定顺序：SPECULATIVE → LOW → MEDIUM → 否则 HIGH；`missing` 列缺的层（中文标签 `L4 资金面` / `L3.6 脆弱性`，
  代理记 `L3 代理`）。
- **D2｜不改引擎数字**：`confidence` 原样；新增 `discounted_confidence` 只作**呈现层参考**，文案写明
  `置信度 = 赔率口径`、`参考 = 置信度 × 数据完整性折扣`。
- **D3｜邮件顺序**：`一、总结` 里**先**数据完整性提示行（有非 HIGH 入场项时），**再**入场候选点名（带 `[RATING]`）；
  无入场项时不打印该提示。
- **D4｜非 TRADE 行也给评级**（NEED_CONFIRM / WAIT 点名时后缀）；`NO_TRADE / ERROR` 不展开、不加后缀（9-36 D 已收成一行）。
- **D5｜字段缺失兜底**：`data_gaps`/`notes`/`reasoning` 为空（如老 JSON）→ 按「无缺失证据」评 HIGH，不崩；
  `confidence is None` → `discounted_confidence = None`。
- **D6｜兼容**：`render_json` 新键是**追加**（旧消费者忽略）；`parse_report` 仍按旧形状解析（不要求新键）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_services_watchlist_report.py tests/test_watchlist_report.py tests/test_services_email_digest.py -q --no-cov -->
- [x] 评级矩阵（4 档 + 边界）：`capital` 缺 + L3 代理 → SPECULATIVE；缺 2 层 → LOW；缺 1 层 → MEDIUM；齐全 → HIGH <!-- check: uv run pytest tests/test_services_watchlist_report.py -q --no-cov -k credibility -->
- [x] 引擎零改动（`confidence` 公式与数值不变） <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py -->
- [x] JSON 行含 `signal_credibility`（rating/missing/proxy_l3/factor/discounted_confidence） <!-- check: uv run pytest tests/test_services_watchlist_report.py -q --no-cov -k render_json_round_trip -->
- [x] 邮件：提示行在点名之前；入场项带 `[RATING]` 后缀 <!-- check: uv run pytest tests/test_services_email_digest.py -q --no-cov -k subject_and_summary_verbatim -->
- [x] 样例读数写入本卡 §7（当前 4 个 TRADE → 全部 SPECULATIVE） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-39-signal-credibility.md').read_text(encoding='utf-8'); sys.exit(0 if 'SPECULATIVE' in t and 'bnb' in t and '0.30' in t else 1)" -->
- [x] 9-31 / 9-34 交付物零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/ai_narrative.py src/structure_sentinel/services/sources/deepseek.py scripts/ai_report.py -->
- [x] 依赖零改动 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch50`（`services/watchlist_report.py`）复跑：survived = 0 或逐条记录等价（变异行不写 `check`、按惯例不勾）

## 6. 回退方案

删 `SignalCredibility` / `signal_credibility` / `discounted_confidence` 与三处渲染改动；删样例；README 去 9-39 行。

## 7. 读数（2026-12-23 本机，`data/state/latest.json` 26 品种）

| 品种 | tier | 赔率置信度（引擎） | 信号可信度 | 折扣 | 参考置信度 | 证据完整度 | 缺口 | 建议 |
|---|---|---|---|---|---|---|---|---|
| bnb | TRADE | 1.00 | **SPECULATIVE** | ×0.30 | 0.30 | 0/3 | L4 资金面 / L3.6 脆弱性 / L3 代理 | 仅候选（不下单） |
| eth | TRADE | 1.00 | **SPECULATIVE** | ×0.30 | 0.30 | 0/3 | 同上 | 仅候选（不下单） |
| mstr_b | TRADE | 1.00 | **SPECULATIVE** | ×0.30 | 0.30 | 0/3 | 同上 | 仅候选（不下单） |
| zec | TRADE | 1.00 | **SPECULATIVE** | ×0.30 | 0.30 | 0/3 | 同上 | 仅候选（不下单） |

- 分档 × 评级：TRADE **4 全 SPECULATIVE**；WAIT 2 HIGH / 6 SPECULATIVE；NO_TRADE 2 HIGH / 8 SPECULATIVE；ERROR 4 HIGH。
- 对照：`googl / msft`（WAIT，三层齐全）→ **HIGH ×1.00**（未一刀切降级）。
- 样例：`docs/reports/card-9-39-signal-credibility-sample.md`。
- 单测：`tests/test_services_watchlist_report.py` +8 例（评级矩阵 4 档 + L3.6 SKIPPED/PARTIAL 边界 + `confidence=None` +
  `credibility_tag`）；md 金标 / JSON 金标 / 邮件金标（2 处）同步。
- **变异 `batch50`（2026-12-23 本机复跑）**：**304 变异体 / survived = 1** →
  `structure_sentinel.services.watchlist_report.x_render_json__mutmut_15`：
  `json.dumps(..., ensure_ascii=False, ...)` → `ensure_ascii=None`。**等价体**：`json.encoder` 里 `ensure_ascii`
  只按真值分支（`if self.ensure_ascii:`），`None` 与 `False` 走同一路径 → 任意输入下输出逐字相同，不可观测。
  其余 303 个（含本卡新增的 `signal_credibility` / `credibility_tag` / md·JSON·邮件三处渲染）**全部被杀**。

## 8. 修订记录

- 2026-12-23 立项（用户诊断）：把「赔率置信度」与「信号可信度」分开；只加评级与顺序，不改引擎与 tier。

## 9. 外部对照与推荐口径（2026-12-23 检索）

> 检索来源（本机 Wikipedia / DuckDuckGo 不可达，以下为可直接读到的一手页面）：
> scikit-learn「Probability calibration」；arXiv:1806.01768（Evidential Deep Learning）；
> arXiv:1402.3319 / arXiv:2605.05121（主观逻辑 evidence discounting）；
> arXiv:2304.04906 / arXiv:2606.23448（reject option / selective forecasting）；
> arXiv:2107.07511（Conformal Prediction）；IBM「Data quality dimensions」；qoppac / pysystemtrade（forecast 缩放与仓位分离）。

- **① 语义分离（外部一致）**：未校准打分不是置信度（sklearn）；`confidence = min(1, 赔率/3)` 在赔率 ≥3 处**饱和**，
  判别信息被抹平 → 必须把「原始分」与「证据/不确定」分成两个字段。
- **② 缺失证据 → 不确定（EDS / 主观逻辑）**：证据折扣 `r_i`（L4 真数据 1.0 / L3 代理 0.5 / 缺失 0.0）之后再合成；
  **缺证据只允许把不确定性抬高**，不允许把置信度抬到 1.0。本卡用离散评级 + 因子实现其可读版。
- **③ reject option（择性弃权）**：高分但证据不全的信号应**降档或弃权**，不是照常输出；本卡只在**建议文案**上体现
  （`仅候选（不下单）` / `降半仓候选` / `可按计划`），**不动 `decision` / `tier`**（动它们要另开引擎卡 + 回测）。
- **④ 概率校准（P2，根治）**：折扣因子 0.30 / 0.45 / 0.70 / 1.00 是**暂定常量**；P2 用 7-5 回测数据对
  「赔率 + 缺失层数」做 isotonic/Platt 校准（→ 经验胜率），再乘完整性折扣。
- **⑤ 数据质量维度（IBM）**：完整性是独立维度 → 新增**证据完整度**字段（`2/5（缺 L4 资金面、L3.6 脆弱性；L3=代理）`）。
- **⑥ 仓位与信号分离（Carver）**：forecast 先缩放/cap 再决定仓位；本卡的「建议档位」即把折扣落到**仓位建议**而非改判定。

**推荐实现（在 §1 目标之上追加两条，其余不变）**：
- [ ] 新增 `evidence_coverage(row)`：返回 `(有证据层数, 总关键层数=3, 缺失标签)` → 渲染
      `证据完整度 2/3（缺 L4 资金面；L3 代理）`；
- [ ] 新增 `action_hint(rating)`：`HIGH→可按计划` / `MEDIUM→可按计划（注意缺口）` / `LOW→降半仓候选` /
      `SPECULATIVE→仅候选（不下单）`；**只进 md / JSON / 邮件文案**，不进 `decision` / `tier` / 闸门。
- [ ] 折扣因子常量集中在一处（`CREDIBILITY_FACTORS`），并在卡片与文档标注「暂定，P2 校准」。
- **仍不做**：把折扣写回 `confidence`、把 TRADE 降级为 NEED_CONFIRM（→ 另开 9-40 引擎卡，需回测基线与二次批准）；
  补 L4 数据（→ 另开数据卡，才是 BNB/ADA 费率冲突"让程序知道"的正解）。


