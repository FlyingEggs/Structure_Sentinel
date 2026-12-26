# 卡 9-65 · 期限结构 / 展期收益接进 live（商品最核心的 L4 从「恒 None」变「有数」）

- **状态**：✅ 已完成（2026-12-26；用户「顺序开工」；读数见 §7）
- **前置**：9-24（新浪全合约 + `services/roll_yield.py`，真网读数 RB `roll_yield=-0.0532` → `CONTANGO`）、
  9-43（真实行情源契约）、9-63（把 `roll_yield`/`term_structure` 导出进 `flow`）
- **预估**：0.5–1d（取数一个源 + 纯函数组合；**不改判定**）

## 0. 背景

- 商品期货的 L4「资金面」= **期限结构 / 展期收益**（contango/backwardation 直接对应持有成本与便利收益）；
  币圈的「资金费率」在商品上没有对应物（见 9-63 §9.1）；
- 9-24 已经做好了 `services/sources/sina_contracts.py`（全合约报价）+ `services/roll_yield.py`
  （`pick_pair` / `annualized_roll_yield` / `term_type` / `term_signal`，RB 真网 `CONTANGO`、`roll_yield=-0.0532`）；
- 但 9-43 接真行情源时**明确写了**：`commodity.py::_capital` 的真实源**不给 `term_structure`**，
  整段缺省 `{}` ⇒ live 上 `CapitalFlow.roll_yield` / `term_structure` **恒 None**（2026-12-26 探针实证）。

## 1. 目标

1. `CommodityAdapter` 在 `fetch_engine_input()` 里，用 `SinaContractsClient`（9-24 现成客户端）取全合约报价 →
   `roll_yield.term_signal(...)` → 填 `CapitalFlow.roll_yield` / `CapitalFlow.term_structure`；
2. 取不到（该品种不在全合约表 / 缺次主力 / 解析失败）→ 两个字段仍 `None` + 一条 warning（**不猜、不阻断**）；
3. 9-63 导出后，AI 的 `flow` 里就能看到 `roll_yield` 与 `term_structure`；
4. **不改判定**（`engine/**`、`thresholds`、`tier_of` 一字不动）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/adapters/commodity.py`（`_capital` 增 `term` 入参 / 新 `_term_signal` 取数）
- [ ] 测试：`tests/test_adapters_commodity.py`（有信号 / 缺信号 / 取数失败 / 符号口径）
- [ ] 本卡 + 证据 + `docs/task-cards/README.md`

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `services/roll_yield.py` 的公式与符号（D5：`ln(P_near/P_far)/months×12`）
- [ ] 不改 `engine/**`、`execution/**`、`services/thresholds.py`、`services/funding_flow.py`；不加依赖
- [ ] 不改 metal / crypto 路径；不改 `L3` 的燃料口径（期限结构只进 L4 证据，不参与选中方向）

## 4. 裁决（待批准时确认）

- **D1｜源复用 9-24**：只用已有的 `SinaContractsClient`（全合约表）+ 幂等缓存，不新增第三方源；
- **D2｜失败即缺**：任何一步取不到 → `roll_yield=None` / `term_structure=None` + warning，**不阻断整行**；
- **D3｜只填 `CapitalFlow` 两字段**：不改 `_capital` 里席位 / taker / 放量的既有口径；
- **D4｜判定零改动**：`def tier_of` / `decision=` / `gate_status=` 不得进 diff。

## 5. 验收标准 (Acceptance Criteria)

- [x] `term_signal` 接入：有全合约 → `roll_yield` / `term_structure` 有值；缺月 → None；取数失败 → None + warning <!-- check: uv run pytest tests/test_adapters_commodity.py -q --no-cov -k "term_structure or roll_yield" -->
- [x] 符号口径沿用 9-24（`BACKWARDATION` 为正值） <!-- check: uv run pytest tests/test_roll_yield.py tests/test_adapters_commodity.py -q --no-cov -k "backwardation or contango or sign" -->
- [x] 程序判定零改动 <!-- check: uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)" -->
- [x] 引擎 / 执行 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

单提交 `git revert`：`_capital` 少传一个可选入参即回到「恒 None」，判定未动。

## 7. 读数（实现期回填）

### 7.1 真网一轮（2026-12-26 本机）

- 品种 → 新浪 node（mark）**20 个商品逐个真网核对**「mark → 合约前缀」一致：
  `RB→lwg_qh`、`M→dp_qh`、`I→tks_qh`、`JM→jm_qh`、`HC→rzjb_qh`、`CU→tong_qh`、`AL→lv_qh`、`TA→pta_qh`、
  `V→pvc_qh`、`EG→yec_qh`、`SR→bst_qh`、`OI→czy_qh`、`FG→bl_qh`、`SA→cj_qh`、`UR→ns_qh`、`CF→mh_qh`、
  `LH→lh_qh`、`AG→by_qh`、`MA→zc_qh`、`PP→jbx_qh`（静态表 `COMMODITY_TERM_MARKS`，注释标中文名）；
- 读表：商品 21 行（含原油 `WTIUSD`，它走金属适配器口径）里 **`term_structure` 有值 20/21**、**`roll_yield` 有值 20/21**；
  样例：`RB` → `roll_yield=-0.03434931`、`term_structure=CONTANGO`（与 9-24 §7 的 RB 读数同为 CONTANGO 方向）；
  `M`（豆粕）→ `roll_yield=0.3996839`、`term_structure=BACKWARDATION`；`WTIUSD` 无（不在商品 mark 表）；
- 口径：价格用新浪 `trade`（最新价）—— **估算口径**，不接引擎阈值（与 9-24 D5 一致）。

### 7.2 门禁读数（2026-12-26 本机）

- 单测 **+4**（`tests/test_adapters_commodity.py`：quote 无期限段 → 用全合约；全合约坏数据 → warning + 两个字段
  `None`；未配 mark → 不发请求 + `None`；旧 quote 段优先的契约保持不变）；
- 全量 **4832 passed / 分支覆盖 99.20%**；证据：`docs/evidence/card-9-65-commodity-term-structure-live.md`。

### 7.3 实现期说明

- `_capital(..., term=…)`：**quote 的 `term_structure` 段优先**（保住 9-43 的旧 fixture 契约与 `_mutated(term=None)` 报错用例）；
  段里没有值时用全合约 `term`；两者都没有 → 两个字段 `None`；
- **未加进程内缓存**：每轮 20 个商品各 1 次全合约请求（约 6 KB/次）；如需再按 9-49 的共享 TTL 缓存先例加。

## 8. 修订记录

- 2026-12-26 立项（9-63 §9 论证：期限结构是商品 L4 的核心，但 live 上恒 None）；按顺序开工。
