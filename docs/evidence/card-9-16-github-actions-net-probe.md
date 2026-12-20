<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-16-github-actions-net-probe.md --write-evidence -->
# 证据 · card-9-16-github-actions-net-probe

- card: docs/task-cards/card-9-16-github-actions-net-probe.md
- card_sha256: 21c7b455ad8f839f210dea3c9b9dffa5904df07eacc4c34375304ac682ced9ce
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 探测脚本单测通过 | `uv run pytest tests/test_probe_sources.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用 | `uv run python scripts/probe_sources.py --help` | 0 | pass | 824dfbc50a79eb09 |
| 3 | `src/**` 与依赖零改动 | `git diff --quiet -- src/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 4 | workflow 含 push/dispatch/孤儿分支/secret 关键项 | `uv run python -c "import pathlib,sys; t=pathlib.Path('.github/workflows/net-probe.yml').read_text(encoding='utf-8'); need=('push:','workflow_dispatch','data/probe','secrets.FRED_API_KEY','contents: write'); sys.exit(0 if all(k in t for k in need) else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 91c10a815799bb2e |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | 5ea275449cab4848 |
| 8 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 9 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 10 | 9 项探测结论写入本卡 §7 | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-16-github-actions-net-probe.md').read_text(encoding='utf-8'); need=('eastmoney_rank','eastmoney_kline','tencent_us','sina_us','sina_futures','cboe_gex','binance_vision','coinlore','fred'); sys.exit(0 if all(k in t for k in need) and 'runner' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 探测脚本单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用
- exit: 0
- sha256: 824dfbc50a79eb09a713fa7130743fa0474c84e3212828234b1f2f4d6955bd56
- usage: probe_sources.py [-h] [--out OUT]
- GitHub Actions runner �ɴ���̽�⣨9 ������Դ��һ�� GET��
- options:

### 3. `src/**` 与依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. workflow 含 push/dispatch/孤儿分支/secret 关键项
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 6. 格式检查通过
- exit: 0
- sha256: 91c10a815799bb2ebc93e7de9f70ccc5ef7abb05a9afe3eec8667b2dbd2df0fa
- 400 files already formatted

### 7. 类型检查通过
- exit: 0
- sha256: 5ea275449cab4848836d2a72d7064ca631b4e35f0eb6411e59416681f7ec1f70
- Success: no issues found in 235 source files

### 8. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 9. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 10. 9 项探测结论写入本卡 §7
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
