<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-13-sina-futures-bars.md --write-evidence -->
# 证据 · card-9-13-sina-futures-bars

- card: docs/task-cards/card-9-13-sina-futures-bars.md
- card_sha256: 20628b8105f657e655f97550f4d6f75bc493d0c1fffec30b89e654d88ad3a943
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 源单测通过（JSONP 剥壳 / 行解析 / 客户端 / 重试缓存） | `uv run pytest tests/test_sources_sina_futures.py tests/test_adapters_commodity.py tests/test_adapters_internals.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 3 | 注册表只增不减（≥18；9-36/9-50 扩池后 91） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 5 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 88fcf1ef2ab6662e |
| 6 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 7 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 8 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 源单测通过（JSONP 剥壳 / 行解析 / 客户端 / 重试缓存）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. 注册表只增不减（≥18；9-36/9-50 扩池后 91）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 5. 格式检查通过
- exit: 0
- sha256: 88fcf1ef2ab6662e639aade59d9fb0d6cd0f051b05d641f178276bb12fd5fb57
- 589 files already formatted

### 6. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

### 7. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 8. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
