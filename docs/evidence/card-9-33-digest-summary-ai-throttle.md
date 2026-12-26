<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-33-digest-summary-ai-throttle.md --write-evidence -->
# 证据 · card-9-33-digest-summary-ai-throttle

- card: docs/task-cards/card-9-33-digest-summary-ai-throttle.md
- card_sha256: 7133345c9f896ea9558d1f300eea42f76ce1b78684c39e6566f10146b71142a2
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_services_email_digest.py tests/test_monitor.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | `--help` 含 `--no-ai` / `--ai-force` | `uv run python -c "import os,subprocess,sys; env={**os.environ,'PYTHONIOENCODING':'utf-8'}; out=subprocess.run([sys.executable,'scripts/monitor.py','--help'],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env).stdout; sys.exit(0 if '--no-ai' in out and '--ai-force' in out else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | 样例归档：先总结、再逐品种、虚线分隔、含 AI 段 | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-33-digest-sample.md').read_text(encoding='utf-8'); sys.exit(0 if '- - - - -' in t and t.index('一、总结') < t.index('二、逐品种') < t.index('三、AI 叙事') else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 降频口径写进本卡 §7（每天 ≤1 轮 ≤5 次） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-33-digest-summary-ai-throttle.md').read_text(encoding='utf-8'); sys.exit(0 if '每天 ≤1 轮' in t and '≤5 次' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 9-31 / 9-17 / 9-22 交付物零改动 | `git diff --quiet -- src/structure_sentinel/services/ai_narrative.py src/structure_sentinel/services/sources/deepseek.py src/structure_sentinel/services/alerting.py src/structure_sentinel/services/watchlist_report.py scripts/watchlist_report.py scripts/ai_report.py` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 引擎 / 模型 / 适配器 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 893eeb9c31a72b84 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | bc9c7440d4ff3511 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `--help` 含 `--no-ai` / `--ai-force`
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. 样例归档：先总结、再逐品种、虚线分隔、含 AI 段
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 降频口径写进本卡 §7（每天 ≤1 轮 ≤5 次）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 9-31 / 9-17 / 9-22 交付物零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 引擎 / 模型 / 适配器 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: 893eeb9c31a72b84e590664c1c7f40498a6854fb7abcc2d9dec1a54ee7be1ce2
- 498 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: bc9c7440d4ff3511e500c331ca44e13cf127382dd033fb4d4949602404fc7863
- Success: no issues found in 288 source files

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
