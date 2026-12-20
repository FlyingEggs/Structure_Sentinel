<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-12-github-actions-external-mirror.md --write-evidence -->
# 证据 · card-9-12-github-actions-external-mirror

- card: docs/task-cards/card-9-12-github-actions-external-mirror.md
- card_sha256: c8cc50f4283d0c6e197b494395053c114d39032c7bf79fcf5c2b29f0c87cb21d
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 工作流文件含 Nasdaq 候选端点与浏览器请求头 | `uv run python -c "import pathlib; t=pathlib.Path('.github/workflows/nasdaq-mirror.yml').read_text(encoding='utf-8'); assert 'api.nasdaq.com' in t and 'User-Agent' in t and 'data/nasdaq' in t"` | 0 | pass | e3b0c44298fc1c14 |
| 2 | `src/` 与依赖零改动 | `git diff --quiet -- src/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 3 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 5 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 10d89997d36881ad |
| 6 | 类型检查通过 | `uv run mypy .` | 0 | pass | e6f8035b1f20d7fb |
| 7 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 8 | 全量测试通过 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 工作流文件含 Nasdaq 候选端点与浏览器请求头
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 2. `src/` 与依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 5. 格式检查通过
- exit: 0
- sha256: 10d89997d36881ad0f820e878ae6d9ce059c03b190ee4926b77c443399fbb134
- 374 files already formatted

### 6. 类型检查通过
- exit: 0
- sha256: e6f8035b1f20d7fb8290403326b3d6f2ad8c9323d28a7d7acec387ff9d953db6
- Success: no issues found in 221 source files

### 7. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 8. 全量测试通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
