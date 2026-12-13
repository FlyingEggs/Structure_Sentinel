<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-6f-test-env-isolation.md --write-evidence -->
# 证据 · card-6f-test-env-isolation

- card: docs/task-cards/card-6f-test-env-isolation.md
- card_sha256: 99cc33336b59ccadc67afe9843d176b62e38d03ba6fe9adf061128016a997d2b
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `CI` / `GITHUB_*` / `COINGLASS_API_KEY` / `FRED_API_KEY` 在测试内一律不存在 | `uv run pytest tests/test_env_isolation.py -q --no-cov -k denylist` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 子进程注入 `GITHUB_EVENT_PATH` 后仍被清掉（自证接线有效） | `uv run pytest tests/test_env_isolation.py -q --no-cov -k subprocess` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 用例可以显式设置环境（`test_cli` 的「缺 key」用例仍然有效） | `uv run pytest tests/test_cli.py -q --no-cov -k live` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 全量测试通过（1080 例，不得因清理环境而失败） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0115a25e0e09111c |
| 6 | 分层契约不破 | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |

## 输出摘要

### 1. `CI` / `GITHUB_*` / `COINGLASS_API_KEY` / `FRED_API_KEY` 在测试内一律不存在
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 子进程注入 `GITHUB_EVENT_PATH` 后仍被清掉（自证接线有效）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 用例可以显式设置环境（`test_cli` 的「缺 key」用例仍然有效）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 全量测试通过（1080 例，不得因清理环境而失败）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 类型检查通过
- exit: 0
- sha256: 0115a25e0e09111c12d7e0383dc7bf17d6e0773a630193687e3b7616c2a302a0
- Success: no issues found in 145 source files

### 6. 分层契约不破
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============
