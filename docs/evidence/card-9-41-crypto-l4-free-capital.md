<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-41-crypto-l4-free-capital.md --write-evidence -->
# 证据 · card-9-41-crypto-l4-free-capital

- card: docs/task-cards/card-9-41-crypto-l4-free-capital.md
- card_sha256: afcef0bc492231c35cb50c2e85567cb5986747a16ab7aee80040ea491f790467
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_watchlist_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 成功路径：`capital` 不在 `data_gaps`；失败路径：`capital` 仍在 `data_gaps` | `uv run pytest tests/test_watchlist_report.py -q --no-cov -k feeds_free_capital` | 0 | pass | 9ee9203ef08eee18 |
| 3 | `fragility` 同理（bars 足够则填，否则记缺） | `uv run pytest tests/test_watchlist_report.py -q --no-cov -k keeps_gaps_when_free_sources_fail` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `macro` / `events` 仍记缺（不改） | `uv run pytest tests/test_watchlist_report.py -q --no-cov -k proxy_gaps_are_dynamic` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 样例含 BNB / ADA 的费率读数与前后评级对照 | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-41-l4-before-after.md').read_text(encoding='utf-8'); sys.exit(0 if 'bnb' in t and 'ada' in t and 'funding' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 引擎 / 模型 / 阈值零改动（**适配器仅 +2 公开方法**，见 §2/§8） | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 依赖零改动 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 27fd3d1c84caa01b |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | 69ac08eaf0fddd59 |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 成功路径：`capital` 不在 `data_gaps`；失败路径：`capital` 仍在 `data_gaps`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `fragility` 同理（bars 足够则填，否则记缺）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `macro` / `events` 仍记缺（不改）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 样例含 BNB / ADA 的费率读数与前后评级对照
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 引擎 / 模型 / 阈值零改动（**适配器仅 +2 公开方法**，见 §2/§8）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: 27fd3d1c84caa01bdc133643f05a9260a8d14a245388f8d10db73aa86ece2bab
- 520 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: 69ac08eaf0fddd59d1205df043da3d1ebee09c30c44e6920e93ee734a1473881
- Success: no issues found in 293 source files

### 11. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 12. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
