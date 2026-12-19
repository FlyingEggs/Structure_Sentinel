<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-12-non-crypto-live-entry.md --write-evidence -->
# 证据 · card-8-12-non-crypto-live-entry

- card: docs/task-cards/card-8-12-non-crypto-live-entry.md
- card_sha256: ace05a849f8844310e687509076364edbaff609e47ebdbda6ca6c36007e0a44f
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | CLI：live key 校验按品种（nvda 放行 / eth、btc 拦截）+ parser help 契约 | `uv run pytest tests/test_cli.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 决策翻译：非加密 live 不碰快照；加密 live 不变 | `uv run pytest tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 面板采集：非加密 live 返回 live.market；加密 live 仍 merge | `uv run pytest tests/test_pipeline.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 引擎/模型/来源/阈值/依赖零改动（`services/adapters/**` 的未提交改动属于卡 8-11，故机读断言只覆盖本卡未触碰路径） | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/sources/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 7 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | a82f3d234d707493 |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | 3c4d3c63f036fbc7 |
| 9 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 10 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. CLI：live key 校验按品种（nvda 放行 / eth、btc 拦截）+ parser help 契约
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 决策翻译：非加密 live 不碰快照；加密 live 不变
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 面板采集：非加密 live 返回 live.market；加密 live 仍 merge
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 引擎/模型/来源/阈值/依赖零改动（`services/adapters/**` 的未提交改动属于卡 8-11，故机读断言只覆盖本卡未触碰路径）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 7. 格式检查通过
- exit: 0
- sha256: a82f3d234d7074932715f3a3405e4132b2839e1ae3537d9147e8928f99f7f8a4
- 315 files already formatted

### 8. 类型检查通过
- exit: 0
- sha256: 3c4d3c63f036fbc730d016edc33bb851e1ea95e18d97d421f1414cf0819bb74c
- Success: no issues found in 196 source files

### 9. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 10. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
