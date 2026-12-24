<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-43-commodity-real-sources.md --write-evidence -->
# 证据 · card-9-43-commodity-real-sources

- card: docs/task-cards/card-9-43-commodity-real-sources.md
- card_sha256: 509587b3f79d49176905007c0406f6b4033d739cfb754ee5e9c1ade1d51d3a74
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_sources_exchange.py tests/test_sources_eastmoney.py tests/test_adapters_commodity.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | `secid` 映射：`SHFE HC → 113.hcm`、`DCE I → 114.im`、`CZCE MA → 115.mam` | `uv run pytest tests/test_sources_exchange.py -q --no-cov -k secid` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 字段顺序（开/收/高/低）用真实数字钉住 | `uv run pytest tests/test_sources_exchange.py -q --no-cov -k field_order` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 源失败 → 不填 0（`None` + gaps） | `uv run pytest tests/test_sources_exchange.py -q --no-cov -k failure_keeps_none` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 4 个商品真网读数写入报告 | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-36-stage-bc-real.md').read_text(encoding='utf-8'); sys.exit(0 if 'hot_rolled_coil' in t and '2026-12-23' in t and 'push2his' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 87a7875a750436e7 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 186c5365156c3486 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `secid` 映射：`SHFE HC → 113.hcm`、`DCE I → 114.im`、`CZCE MA → 115.mam`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 字段顺序（开/收/高/低）用真实数字钉住
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 源失败 → 不填 0（`None` + gaps）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 4 个商品真网读数写入报告
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: 87a7875a750436e7628bdacf10f1fde26cd8857b929226ef7e49d3b49c000f84
- 529 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 186c5365156c3486d9efa3da05a32e957e7809bfac8eb8e5ef1581037ce83112
- Success: no issues found in 295 source files

### 10. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 11. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
