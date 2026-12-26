<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-58-stale-card-checks-backfill.md --write-evidence -->
# 证据 · card-9-58-stale-card-checks-backfill

- card: docs/task-cards/card-9-58-stale-card-checks-backfill.md
- card_sha256: 6315ea3f99a5ae1b662ae1388132401749ff5733e5e61b6d5c6a1fcd3c3a6b5d
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 28 张卡的注册表断言全部不再写死 `==18`（本卡正文引用除外） | `uv run python -c "import pathlib,sys; bad=[p.name for p in pathlib.Path('docs/task-cards').glob('card-*.md') if not p.name.startswith('card-9-58') and 'len(a())==18' in p.read_text(encoding='utf-8')]; sys.exit(1 if bad else 0)"` | 0 | pass | e3b0c44298fc1c14 |
| 2 | 注册表新断言可跑（只增不减 ≥18，现为 91） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | `card-8-7` 依赖断言可跑（httpx 仍在 + websockets 已入） | `uv run python -c "import pathlib; t=pathlib.Path('pyproject.toml').read_text(encoding='utf-8'); assert 'httpx>=0.27' in t and 'websockets>=16.1.1' in t and 'structure_sentinel.services.anchor' in t"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | `card-9-31` 无 key 断言可跑（2 例） | `uv run pytest tests/test_ai_report.py -q --no-cov -k missing_key_exits_2` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 业务代码 / 测试 / 依赖零改动 | `git diff --quiet -- src/ scripts/ tests/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 豁免表零改动 | `git diff --quiet -- docs/evidence/exemptions.txt` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | bf63edadc9f708bd |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 28 张卡的注册表断言全部不再写死 `==18`（本卡正文引用除外）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 2. 注册表新断言可跑（只增不减 ≥18，现为 91）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. `card-8-7` 依赖断言可跑（httpx 仍在 + websockets 已入）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. `card-9-31` 无 key 断言可跑（2 例）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 业务代码 / 测试 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 豁免表零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: bf63edadc9f708bd79844cd4f7bebb78d0453189c97c7b018ff40e8531edaa40
- 590 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

### 10. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 11. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
