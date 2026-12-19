<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-18-card-evidence-ci-timeout.md --write-evidence -->
# 证据 · card-8-18-card-evidence-ci-timeout

- card: docs/task-cards/card-8-18-card-evidence-ci-timeout.md
- card_sha256: 622a18a13a95127bd2d4a02fd27605892fa1f0ad7be7de759997c936befb5ed2
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 同命令跨卡只执行一次 + 复用不串卡 + 单卡不受影响 | `uv run pytest tests/test_card_check.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | job 超时 30 分钟 | `uv run python -c "import pathlib; t=pathlib.Path('.github/workflows/card-evidence.yml').read_text(encoding='utf-8'); assert 'timeout-minutes: 30' in t and 'timeout-minutes: 10' not in t"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | `src/**` 与依赖零改动 | `git diff --quiet -- src/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 5e0c8597cc3879e6 |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | 6bfaebd961be6d54 |
| 8 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 9 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 同命令跨卡只执行一次 + 复用不串卡 + 单卡不受影响
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. job 超时 30 分钟
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. `src/**` 与依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 6. 格式检查通过
- exit: 0
- sha256: 5e0c8597cc3879e6a1b68400f9ff2540433db6e547857d8f1021655fe20e6472
- 346 files already formatted

### 7. 类型检查通过
- exit: 0
- sha256: 6bfaebd961be6d54114c15fa765b61fac5e2e3c31f23ccc9831055d86b97c528
- Success: no issues found in 214 source files

### 8. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 9. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
