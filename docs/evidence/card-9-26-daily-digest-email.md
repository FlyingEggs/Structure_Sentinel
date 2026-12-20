<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-26-daily-digest-email.md --write-evidence -->
# 证据 · card-9-26-daily-digest-email

- card: docs/task-cards/card-9-26-daily-digest-email.md
- card_sha256: 4fda74f2a36142321fa69d68be1c2fb3653d84c60281cb17e42e41838e324a85
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 纯函数层 + 监控编排单测通过 | `uv run pytest tests/test_services_email_digest.py tests/test_monitor.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 含 `--digest` | `uv run python -c "import os,subprocess,sys; env={**os.environ,'PYTHONIOENCODING':'utf-8'}; out=subprocess.run([sys.executable,'scripts/monitor.py','--help'],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env).stdout; sys.exit(0 if '--digest' in out else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | 时段/样例写入本卡 §8 且样例已归档 | `uv run python -c "import pathlib,sys; c=pathlib.Path('docs/task-cards/card-9-26-daily-digest-email.md').read_text(encoding='utf-8'); r=pathlib.Path('docs/reports/card-9-26-digest-sample.md'); sys.exit(0 if '--digest' in c and '08:50' in c and r.exists() else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 9-22 的跃迁提醒与 9-17/9-18 未触碰 | `git diff --quiet -- src/structure_sentinel/services/alerting.py scripts/watchlist_report.py src/structure_sentinel/services/watchlist_report.py .github/workflows/daily-report.yml` | 0 | pass | e3b0c44298fc1c14 |
| 6 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 7 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 7699eeb31a31e81d |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | d3db10f259fde61e |
| 9 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 10 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 纯函数层 + 监控编排单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 含 `--digest`
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. 时段/样例写入本卡 §8 且样例已归档
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 9-22 的跃迁提醒与 9-17/9-18 未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 7. 格式检查通过
- exit: 0
- sha256: 7699eeb31a31e81d56ea08b6c6a11ecf34454f144a4f6880565c3bcd12b5a484
- 451 files already formatted

### 8. 类型检查通过
- exit: 0
- sha256: d3db10f259fde61ec70f4e6dd5846b988d71fa97dcfb49d2872e48548b7adb08
- Success: no issues found in 263 source files

### 9. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 10. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
