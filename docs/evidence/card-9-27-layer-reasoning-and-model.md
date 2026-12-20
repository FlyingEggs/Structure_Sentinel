<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-27-layer-reasoning-and-model.md --write-evidence -->
# 证据 · card-9-27-layer-reasoning-and-model

- card: docs/task-cards/card-9-27-layer-reasoning-and-model.md
- card_sha256: 9a232653cdce6bcf744a2e34b5fc96d2c0875e6b08ee5d424a5690885b170fdf
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 参考模型 + 层解读 + 邮件 + 引擎 + 决策 + 日报单测通过 | `uv run pytest tests/test_services_expectancy.py tests/test_services_layer_notes.py tests/test_services_email_digest.py tests/test_engine_pipeline.py tests/test_decision.py tests/test_services_watchlist_report.py tests/test_watchlist_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 邮件里真的有「逐层」与「参考模型」（代码 + 样例双查） | `uv run python -c "import pathlib,sys; e=pathlib.Path('src/structure_sentinel/services/email_digest.py').read_text(encoding='utf-8'); s=pathlib.Path('docs/reports/card-9-26-digest-sample.md').read_text(encoding='utf-8'); sys.exit(0 if 'describe_layers' in e and '参考模型' in s and '逐层' in s else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | 阈值 / 跃迁提醒 / workflow / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/alerting.py .github/workflows/ pyproject.toml uv.lock src/structure_sentinel/models/contracts.py` | 0 | pass | e3b0c44298fc1c14 |
| 4 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 5 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 546acf37cc2d98af |
| 6 | 类型检查通过 | `uv run mypy .` | 0 | pass | 91c5f01262a4a031 |
| 7 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 8 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 参考模型 + 层解读 + 邮件 + 引擎 + 决策 + 日报单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 邮件里真的有「逐层」与「参考模型」（代码 + 样例双查）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. 阈值 / 跃迁提醒 / workflow / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 5. 格式检查通过
- exit: 0
- sha256: 546acf37cc2d98afe8e3cf008772cf9419424668a5137ff052c110787c0a302b
- 456 files already formatted

### 6. 类型检查通过
- exit: 0
- sha256: 91c5f01262a4a03171960b634b1ed6af55583d2fcf3fdfbb2104c3304c8613c0
- Success: no issues found in 267 source files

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
