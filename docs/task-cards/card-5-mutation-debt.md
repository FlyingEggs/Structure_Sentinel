# 卡 5 · 变异债务清零（377 → 0）

- **状态**：待批准（可与 4-1~4-9 并行推进）
- **前置**：无（但建议在 4-2 之前先做批次 1，先把小模块清干净）
- **方案依据**：`docs/architecture.md` §10.4
- **纪律**：禁止 `pytest.skip` / `xfail` / 删断言 / mock 被测逻辑；等价变异体只能**改实现结构**，不能写假测试。

## 0. 现状（清缓存全量跑基线）

| 模块 | survived | 批次 |
|---|---|---|
| `services/sources/http.py` | 8 | 批 1 |
| `services/sources/__init__.py` | 3 | 批 1 |
| `services/panel.py` | 49 | 批 2 |
| `services/sources/coinglass.py` | 63 | 批 3 |
| `services/snapshot_io.py` | 170 | 批 4 |
| `api/cli.py` | 80（含 `_build_parser` 与 `--instrument` 声明块） | 批 5 |
| `engine/**`（10 个等价，见卡 4-2 §7） | 10 | 记录，不追 |
| `execution/**`（3 个等价，见卡 4-3 §7） | 3 | 记录，不追 |
| `engine.pipeline` 剩余 | 10 | 等价，见卡 4-2 §7 |
| `adapters/eth.py` + `adapters/btc.py`（`CryptoAdapter` 重构） | 待测（eth 仅 1 个 default-arg 变异体） | 批 6 |
| 合计 | **387 + 待测** | — |

## 1. 批次与目标

| 批次 | 范围 | 目标 | 说明 |
|---|---|---|---|
| 批 1 | `http.py` + `sources/__init__.py` | 11 → 0 | `HttpxTransport.__init__/get_json/close` 的客户端归属、`merge_live` 字段覆盖 |
| 批 2 | `panel.py` | 49 → 0 | 渲染缺省分支与文案精确断言 |
| 批 3 | `coinglass.py` | 72 → 0 | `_get` 的 URL/header/params 接线、`map_*` 的字段映射与错误路径 |
| 批 4 | `snapshot_io.py` | 170 → 0 | 校验族：`_as_* / _require_* / _parse_*` 的边界与错误字段路径 |
| 批 5 | `api/cli.py` | 75 → 0 | 按裁决：**argparse 类变异体全部杀死**（不豁免） |
| 批 6 | `adapters/eth.py` + `adapters/btc.py`（`CryptoAdapter`） | 待测 → 0 | 卡 4-9 遗留：本机 `mutmut run <名称>` 在 GBK 控制台下名称过滤失效（`nothing matches`），需在统一全量跑里复核；跑前先 `chcp 65001` 或改用 UTF-8 PowerShell 7 |
| 批 7 | `engine/layers/trend.py`、`engine/layers/market_state.py`、`services/sources/fred.py` | 435 个 → 0 | 卡 4-8 遗留：已跑出 15 个幸存者并逐条补测（见卡 4-8 §8），但全量复跑需 ~1h/本机。**收窄配方**：临时把 `source_paths` 设为本批 3 个文件、`also_copy = ["data/", "src/"]`（否则 sandbox 缺模块无法 import）、`pytest_add_cli_args_test_selection` 设为本批 3 个测试文件；跑完 `git checkout -- pyproject.toml` |
| 批 8 | `backtest/`（loader/costs/metrics/manifest/export/report/runner） | 待测 → 0 | 卡 4-7 遗留：本机跑不动全量，按批 7 的收窄配方（`source_paths` 指向 `src/structure_sentinel/backtest`，测试选择指向 `tests/test_backtest_*.py`）在 CI 复跑 |
| 批 9 | `backtest/audit/`（types/stats/七项检验/report） | 待测 → 0 | 卡 4-12 遗留：同批 8 配方；`source_paths` 指向 `src/structure_sentinel/backtest/audit`，测试选择指向 `tests/test_backtest_audit_*.py` |
| 批 10 | `adapters/metal.py`、`adapters/commodity.py`、`adapters/parsing.py`、`services/session_rules.py`、`sources/{cftc,eastmoney,exchange}.py` | 待测 → 0 | 卡 4-6 遗留：`source_paths` 指向这批 7 个文件，测试选择指向 `tests/test_adapters_{metal,commodity,parsing}.py` + `tests/test_session_rules.py`；`also_copy` 仍需带 `src/` |
| 批 11 | `engine/layers/portfolio.py`、`services/state_store.py`（组合部分） | 待测 → 0 | 卡 4-11 遗留：`source_paths` 指向这两个文件，测试选择指向 `tests/test_engine_portfolio.py` + `tests/test_state_store.py` |

## 2. 每批的固定动作
- [ ] `uv run mutmut show <mutant>` 逐条看清"变异改了什么"
- [ ] 在对应 `tests/test_*.py` 追加**行为断言**（不写"为了变绿"的断言）
- [ ] 定向验证：`uv run mutmut run <本批变异体名...>`
- [ ] 记录等价变异体：若确认行为等价，**改实现结构**（参考卡 1：`bool` 参数 → `Literal` + 字典查表）
- [ ] 批次结束做一次**清 `mutants/` 的全量跑**，确认没有因缓存导致的假清零

## 3. 非任务范围（Out-of-Scope）
- [ ] 不改 `pyproject.toml` 的 mutmut 配置（`do_not_mutate` / `pytest_add_cli_args`）
- [ ] 不在 `src/` 加 `# pragma: no mutate`（如确需，单独立卡批准）
- [ ] 不重构被测模块的公开接口
- [ ] 不新增依赖

## 4. 实现约束
- 测试组织：按模块建文件（`test_snapshot_io.py` / `test_panel.py` / `test_http_transport.py` / `test_cli.py` 已存在则扩充）
- 相似用例必须 `@pytest.mark.parametrize`；共享构造抽 `conftest.py` fixture
- 单文件新增用例 ≤ 20 条/批次，超出拆细（避免巨型测试文件）
- 断言必须包含**精确值或精确字符串**（`"XX...XX"` 类变异只有精确断言才杀得掉）

## 5. 验收标准（每批独立验收）
- [ ] 本批模块 survived = 0（`uv run mutmut results` 输出为证）
- [ ] `uv run pytest` 全绿，覆盖率不低于 96.05%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] `git diff -U0 tests/ | grep '^-'` 只包含 import 行改写（无断言删除）
- [ ] 无新增 `skip` / `xfail` / `mock.patch`（`grep -r "pytest.skip\|xfail\|mock.patch" tests/` 为空）
- [ ] 全量跑（清 `mutants/`）后总 survived 等于"377 − 本批已清零数"，无异常回弹

## 6. 全部完成的总验收
- [ ] 全量 `uv run mutmut run`：**survived = 0**（suspicious 若有需逐条说明）
- [ ] killed 总数 ≈ 1689（±新模块引入的变异体）
- [ ] 覆盖率 ≥ 96%
- [ ] 四道门禁 + import-linter 全绿
