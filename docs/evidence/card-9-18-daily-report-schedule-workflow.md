<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-18-daily-report-schedule-workflow.md --write-evidence -->
# 证据 · card-9-18-daily-report-schedule-workflow

- card: docs/task-cards/card-9-18-daily-report-schedule-workflow.md
- card_sha256: ba601cf9babc6d25219042ed750caff69fc54fa09b869ea41268106b67eddd77
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | workflow 含 cron / dispatch / 两个 secret / 孤儿分支 / 日报脚本关键项 | `uv run python -c "import pathlib,sys; t=pathlib.Path('.github/workflows/daily-report.yml').read_text(encoding='utf-8'); need=('cron:','30 23 * * *','workflow_dispatch','secrets.FRED_API_KEY','secrets.COINGLASS_API_KEY','data/reports','scripts/watchlist_report.py','contents: write'); sys.exit(0 if all(k in t for k in need) else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 2 | `src/`、`scripts/` 与依赖零改动 | `git diff --quiet -- src/ scripts/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 3 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 4 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | fc67927884abbea0 |
| 5 | 类型检查通过 | `uv run mypy .` | 0 | pass | 5ea275449cab4848 |
| 6 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 7 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 真机跑通一次并把结论写进 §7 | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-18-daily-report-schedule-workflow.md').read_text(encoding='utf-8'); sys.exit(0 if 'data/reports' in t and 'daily-20' in t and 'dispatch' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. workflow 含 cron / dispatch / 两个 secret / 孤儿分支 / 日报脚本关键项
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 2. `src/`、`scripts/` 与依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 4. 格式检查通过
- exit: 0
- sha256: fc67927884abbea0eab47ecdfeb758fb6f2698ba375d9e5db8e42ef311758762
- 401 files already formatted

### 5. 类型检查通过
- exit: 0
- sha256: 5ea275449cab4848836d2a72d7064ca631b4e35f0eb6411e59416681f7ec1f70
- Success: no issues found in 235 source files

### 6. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 7. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 真机跑通一次并把结论写进 §7
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
