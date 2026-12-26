# 卡 8-19 · 组合层接线：`data/portfolio.json` + `data/state/portfolio.json` → `EngineInput.portfolio`（L11 不再是 `SKIPPED`）

- **状态**：✅ 已完成（2026-12-19）｜`build_engine_input` 三条返回路径注入 `PortfolioContext`（参数=`data/portfolio.json`、状态=`<state_dir>/portfolio.json`）；`run_decision` 传 `state_dir`；`tests/test_decision.py`+`test_cli.py` 119 passed；全量 2766 passed / 分支覆盖 99.64%；`batch12` 425 变异体 424 killed / 1 等价
- **前置**：4-11（组合层模块 ✅）、6c（`build_engine_input` / `run_decision` ✅）、8-12（非加密 live 分流 ✅）
- **预估**：0.5d（1 个装配点 + 1 处透传 + 测试/文档）

## 0. 问题（2026-12-19 实测）

L11（`engine/layers/portfolio.py`）**模块与单测都在**（卡 4-11 ✅，857 tests），但生产链路里它永远是 `SKIPPED`：

| 事实 | 证据 |
|---|---|
| `EngineInput.portfolio` 只由 `services/decision.py:104` 从 `live.portfolio` 透传 | 全库 grep `portfolio=` 只有这一处 |
| **没有任何适配器/入口构造 `PortfolioContext`** | grep `PortfolioContext(` 在 `src/` 零命中（只在 `engine/pipeline.py` 的类型注解里） |
| `state_store.load_portfolio_params` / `load_portfolio_state` / `save_portfolio_state` **无生产调用方**（只有 tests） | grep `load_portfolio` 只命中 `state_store.py` 定义处 |
| `data/portfolio.json` 存在（= `PortfolioParams()` 默认值）但**没人读** | 文件在，`load_portfolio_params` 无调用 |
| 结果：`reasoning["layer_11_portfolio"]` 恒为 `"SKIPPED"` | `engine/pipeline.py:227` |

即「组合层已实现但没接线」——本卡只做接线，不改任何判定逻辑。

## 1. 目标

`services/decision.py::build_engine_input` 注入 `PortfolioContext`：
参数读 `data/portfolio.json`（`state_store.DEFAULT_PORTFOLIO_PARAMS`，`load_portfolio_params`）；
状态读 `<state_dir>/portfolio.json`（`load_portfolio_state`，`state_dir` 缺省 → 空态 `PortfolioState()`）；
`app/decision.py::run_decision` 把 `request.state_dir` 传给 `build_engine_input`（CLI 的 `--data-dir` 因此同时供电 L9 与 L11）。
`engine/**`、`models/**`、`state_store.py` 的逻辑**零改动**。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/decision.py`：
  - `build_engine_input(..., state_dir: Path | None = None)`（keyword-only，带默认值）；
  - 新增 `_portfolio_context(state_dir)`：`PortfolioContext(params=load_portfolio_params(DEFAULT_PORTFOLIO_PARAMS), state=load_portfolio_state(state_dir) if state_dir is not None else PortfolioState())`；
  - 新增 `_with_portfolio(engine_input, state_dir)`：`engine_input.portfolio is not None` 时原样返回，否则 `replace(..., portfolio=_portfolio_context(state_dir))`；
  - 三处返回都走 `_with_portfolio`：file 分支、crypto live 合并分支、非加密 live 分支
- [ ] `src/structure_sentinel/app/decision.py`：`run_decision` 调 `build_engine_input` 时补 `state_dir=request.state_dir`
- [ ] `tests/test_decision.py`：
  - 更新 `test_file_mode_fills_exactly_three_fields`（file 模式现在也带默认 `PortfolioContext`）；
  - 更新 `test_non_crypto_live_returns_adapter_input_without_reading_snapshot`（返回值不再是 `is adapter.result`：`replace` 后是新对象，字段逐一断言）；
  - 新增：`state_dir` 下 `portfolio.json` 的 `open_risks` / `correlation_group` / `correlation_zero` 被读进 `EngineInput.portfolio.state`；
  - 新增：`state_dir=None` → `PortfolioState()` 空态；
  - 新增：适配器自带 `portfolio` 时**保留适配器的**（`test_live_mode_passes_every_field_through` 既覆盖）；
  - 新增：`data/portfolio.json` 缺失/坏 JSON → 结构化 `SnapshotValidationError`（走 `load_portfolio_params` 既有行为）
- [ ] `tests/test_cli.py` / `tests/test_decision.py::test_run_decision_*`：如因 L11 生效导致读数变化，按新口径更新断言（逐条写进 §7）
- [ ] 文档：`docs/config_reference.md`（portfolio 段补「8-19 起谁读它」）、`docs/task-cards/README.md` 索引加 8-19 行
- [ ] 证据：`card_check --card ... --strict --write-evidence`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`（含 `engine/layers/portfolio.py`）、`models/**`、`services/thresholds.py`
- [ ] 不改 `services/state_store.py` 的读写逻辑（只调用既有函数）
- [ ] 不改 `data_gaps` 的缺口清单（`portfolio` 不列入——8-19 起它总是有）
- [ ] 不做 **VaR / 相关性计算**（卡 4-11 §3 已定 out-of-scope）
- [ ] 不改 `services/backtest_inputs.py`（回测无组合状态，不注入）
- [ ] 不改 `pyproject.toml` / `uv.lock`；不改 `execution/**`

## 4. 裁决 (Constraints)

- **D1｜参数来源固定**：`state_store.DEFAULT_PORTFOLIO_PARAMS`（仓库 `data/portfolio.json`）→ `load_portfolio_params`；
  文件缺失/坏 JSON → 既有 `SnapshotValidationError`（**不静默回落默认值**）；
- **D2｜状态来源**：`state_dir` 给定 → `load_portfolio_state(state_dir)`（缺文件 → `PortfolioState()` 空态，既有行为）；
  `state_dir is None` → 直接 `PortfolioState()`（不读文件）；
- **D3｜适配器优先**：`live.portfolio is not None` 时保留适配器给的（本卡的适配器都不填它，这条是防未来覆盖）；
- **D4｜`data_gaps` 不变**：不把 `portfolio` 列为缺口（它现在是「配置 + 可选状态」，不是缺数据）；
- **D5｜回测不注入**：`services/backtest_inputs.build_engine_inputs` 不变（回测没有组合状态，注入空态会静默套上限）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 决策装配测试通过（含新用例） <!-- check: uv run pytest tests/test_decision.py -q --no-cov -->
- [x] CLI 回归通过 <!-- check: uv run pytest tests/test_cli.py -q --no-cov -->
- [x] 组合层单测不受影响 <!-- check: uv run pytest tests/test_engine_portfolio.py tests/test_engine_portfolio_internals.py -q --no-cov -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 状态存储零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/state_store.py -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch12`（`app/decision.py` + `services/decision.py`，本卡两个文件都在本批次）：首轮 425:5 → 补 4 条用例后复跑 **425 / 424 killed / survived = 1（等价：`render_json` 的 `ensure_ascii=None`）**，见 §7.3

## 6. 回退方案

删 `build_engine_input` 的 `state_dir` 形参与 `_portfolio_context`，恢复 `return live` 与 file 分支的三字段返回，
去掉 `app/decision.py` 的 `state_dir=` 实参；回退后 `EngineInput.portfolio` 又回到恒 `None`（L11 又 `SKIPPED`）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/decision.py`：
  - `build_engine_input(..., state_dir: Path | None = None)`（keyword-only，默认 `None`）；
  - 新增 `_with_portfolio(engine_input, state_dir)`：`engine_input.portfolio is not None` → 原样返回（D3），否则
    `replace(engine_input, portfolio=_portfolio_context(state_dir))`；
  - 新增 `_portfolio_context(state_dir)`：`PortfolioContext(params=load_portfolio_params(DEFAULT_PORTFOLIO_PARAMS),`
    `state=load_portfolio_state(state_dir) if state_dir is not None else PortfolioState())`；
  - 三条返回路径（file / 非加密 live / 加密 live 合并）都走 `_with_portfolio`；
  - 新增 import：`replace`、`PortfolioContext`、`PortfolioState`、`services.state_store`。
- `src/structure_sentinel/app/decision.py`：`run_decision` 调 `build_engine_input` 时补 `state_dir=request.state_dir`。
- `tests/test_decision.py`：
  - 更新 3 条既有断言：`test_file_mode_fills_exactly_three_fields`（`portfolio == PortfolioContext(params=PortfolioParams(), state=PortfolioState())`）、
    `test_non_crypto_live_returns_adapter_input_without_reading_snapshot`（`is not adapter.result` + 字段逐一断言 + portfolio 注入）、
    `test_run_decision_forwards_request_to_dependencies`（builder kwargs 增 `"state_dir": None`）；
  - 新增 10 条：`test_portfolio_context_uses_repo_params_and_empty_state`、`test_state_dir_portfolio_state_is_loaded`、
    `test_state_dir_without_portfolio_file_is_empty_state`、`test_adapter_supplied_portfolio_is_not_overridden`、
    `test_live_merge_injects_portfolio_when_adapter_gives_none`、`test_bad_portfolio_params_is_reported`、
    `test_portfolio_params_are_read_from_the_file`、`test_non_crypto_live_loads_portfolio_state`、
    `test_live_merge_loads_portfolio_state`、`test_run_decision_forwards_state_dir_to_builder`。
- 文档：`docs/config_reference.md` §10.2/§10.3（接线口径 + 回测不注入）、`docs/task-cards/README.md` 8-19 行。

### 7.2 裁决执行

- **D1**：参数读 `state_store.DEFAULT_PORTFOLIO_PARAMS`；坏路径 → `SnapshotValidationError("portfolio.path")`
  （`test_bad_portfolio_params_is_reported`）；改文件 → 读数跟着变（`test_portfolio_params_are_read_from_the_file`）；
- **D2**：`state_dir is None` → `PortfolioState()`（`test_portfolio_context_uses_repo_params_and_empty_state`）；
  给定 `state_dir` → 读 `<state_dir>/portfolio.json`（`test_state_dir_portfolio_state_is_loaded` /
  `test_non_crypto_live_loads_portfolio_state` / `test_live_merge_loads_portfolio_state`）；
- **D3**：适配器自带 `portfolio` 保留（`test_adapter_supplied_portfolio_is_not_overridden`，用 `is` 断言同一对象）；
- **D4**：`data_gaps` 未改（`test_data_gaps_lists_every_missing_input` 等原断言全绿）；
- **D5**：`services/backtest_inputs.py` 未改（回测仍无组合上下文）。

### 7.3 变异 `batch12`（`app/decision.py` + `services/decision.py`，425 变异体）

- **首轮：425 变异体 / 420 killed / survived = 5**（3.0 mutations/s）：

| 幸存体 | 变异 | 判定 |
|---|---|---|
| `app.decision.x_run_decision__mutmut_18` | `state_dir=request.state_dir` → `state_dir=None` | 缺口（既有转发用例 request 的 state_dir 恰为 None） |
| `services.decision.x_build_engine_input__mutmut_49` | 非加密 live 分支 `_with_portfolio(live, state_dir)` → `(live, None)` | 缺口 |
| `services.decision.x_build_engine_input__mutmut_60` | 加密 live 合并分支 `state_dir` 实参 → `None` | 缺口 |
| `services.decision.x__portfolio_context__mutmut_10` | `PortfolioContext(params=params, state=state)` → `PortfolioContext(state=state)` | 缺口（默认参数恰等于文件值，看不出来） |
| `app.decision.x_render_json__mutmut_2` | `ensure_ascii=False` → `None` | **等价**（`json.dumps` 按真值判断；卡 9-2 §8.3 已记录同一等价体） |

- 补 4 条用例（`test_run_decision_forwards_state_dir_to_builder`、`test_non_crypto_live_loads_portfolio_state`、
  `test_live_merge_loads_portfolio_state`、`test_portfolio_params_are_read_from_the_file`）后复跑：
  **425 变异体 / 424 killed / survived = 1**（仅 `render_json__mutmut_2`，等价）→ **新代码零幸存**。

### 7.4 验证数据

- `tests/test_decision.py` + `tests/test_cli.py`：**119 passed**；
- 全量 `uv run pytest -q`：**2766 passed / 分支覆盖 99.64%**（阈值 97%）；
- `ruff check .` / `ruff format --check .` / `mypy .`（214 files）/ `lint-imports`（11 kept, 0 broken）全绿；
- `coverage_guard`：100 文件全部 ≥90%，`services/decision.py` **100%**；
- `card_check --card docs/task-cards/card-8-19-portfolio-context-wiring.md --strict --write-evidence`：**11/11 PASS**。
