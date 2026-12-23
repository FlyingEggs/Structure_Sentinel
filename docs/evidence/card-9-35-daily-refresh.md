<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-35-daily-refresh.md --write-evidence -->
# 证据 · card-9-35-daily-refresh

- card: docs/task-cards/card-9-35-daily-refresh.md
- card_sha256: 206fd5a5a3c6f08dcc2dece67bb916f8178afa6af489562fb19a34a9fc8865af
- tool_version: 1
- result: fail

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_daily_refresh.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | `--help` 可用且列出 4 步 | `uv run python -c "import os,subprocess,sys; env={**os.environ,'PYTHONIOENCODING':'utf-8'}; out=subprocess.run([sys.executable,'scripts/daily_refresh.py','--help'],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env).stdout; sys.exit(0 if 'batch_bars' in out and 'build_packets' in out and 'ai_report' in out and 'watchlist_report' in out else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | `--dry-run --json` 输出 4 步计划且不执行 | `uv run python -c "import json,subprocess,sys; r=subprocess.run([sys.executable,'scripts/daily_refresh.py','--dry-run','--json'],capture_output=True,text=True,encoding='utf-8'); d=json.loads(r.stdout); sys.exit(0 if d.get('dry_run') and len(d.get('steps',[]))==4 else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 一次真实全量运行成功（`ok=true`、4 步齐）且状态落盘 —— 本机读数写入 §8（`data/state/*.json` 是运行态、不入库，CI 全新检出上没有；行为口径由 `tests/test_daily_refresh.py` 钉住） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-35-daily-refresh.md').read_text(encoding='utf-8'); sys.exit(0 if 'ok=true' in t and 'packets 0.3s' in t and 'ai 1.3s' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 计划任务注册命令已记录（每天 08:20，任务名 `StructureSentinel DailyRefresh`；本机已注册，读数见 §8） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-35-daily-refresh.md').read_text(encoding='utf-8'); sys.exit(0 if 'schtasks /create' in t and '/sc daily /st 08:20' in t and 'StructureSentinel DailyRefresh' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 上游脚本零改动 | `git diff --quiet -- scripts/ai_report.py scripts/batch_bars.py scripts/build_packets.py scripts/watchlist_report.py src/structure_sentinel/services/watchlist_report.py` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 引擎 / 模型 / 适配器 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 1 | fail | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | aa98671911e4b0f9 |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | a8a48b66f47b1a50 |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `--help` 可用且列出 4 步
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. `--dry-run --json` 输出 4 步计划且不执行
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 一次真实全量运行成功（`ok=true`、4 步齐）且状态落盘 —— 本机读数写入 §8（`data/state/*.json` 是运行态、不入库，CI 全新检出上没有；行为口径由 `tests/test_daily_refresh.py` 钉住）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 计划任务注册命令已记录（每天 08:20，任务名 `StructureSentinel DailyRefresh`；本机已注册，读数见 §8）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 上游脚本零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 引擎 / 模型 / 适配器 / 依赖零改动
- exit: 1
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: aa98671911e4b0f998d0322abc49b4072e7173997a896737d3d1c22df27522f1
- 506 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: a8a48b66f47b1a50c5b385b5298f3adb556bf03d4a107d1a45172a1e15194120
- Success: no issues found in 291 source files

### 11. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 12. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
