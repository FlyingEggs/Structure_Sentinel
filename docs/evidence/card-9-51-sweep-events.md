<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-51-sweep-events.md --write-evidence -->
# 证据 · card-9-51-sweep-events

- card: docs/task-cards/card-9-51-sweep-events.md
- card_sha256: 5b3f1a9e3fb000350654660d225ec8b81e7f0dc5ab144479d686c04ac684ce63
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 前高/前低扫荡（上/下）与「不收回不算扫荡」 | `uv run pytest tests/test_services_sweep_events.py -q --no-cov -k swing_sweep` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 成交密集带扫荡（带由 i−1 之前的窗口算） | `uv run pytest tests/test_services_sweep_events.py -q --no-cov -k band_sweep` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 前向收益越界/非法基价 → None | `uv run pytest tests/test_services_sweep_events.py -q --no-cov -k forward_return` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 基线与数据（手算样例：基线 50%、edge +50pp） | `uv run pytest tests/test_services_sweep_events.py -q --no-cov -k summarize_compares_events_against_the_all_bars_baseline` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 衰减默认关 + 打开生效 + 负半衰期报错 | `uv run pytest tests/test_sources_volume_profile.py -q --no-cov -k decay` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 读数报告已落盘 | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-51-sweep-stats.md').read_text(encoding='utf-8'); sys.exit(0 if 'band_sweep' in t and '基线' in t and '衰减' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 引擎 / 闸门 / 阈值 / 适配器 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/risk_gate.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py src/structure_sentinel/services/adapters/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | d58f559d9f9dd43d |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | 1d4a7be703c3373d |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 前高/前低扫荡（上/下）与「不收回不算扫荡」
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 成交密集带扫荡（带由 i−1 之前的窗口算）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 前向收益越界/非法基价 → None
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 基线与数据（手算样例：基线 50%、edge +50pp）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 衰减默认关 + 打开生效 + 负半衰期报错
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 读数报告已落盘
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 引擎 / 闸门 / 阈值 / 适配器 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: d58f559d9f9dd43d338d405380b9d55b9e2436c18601a021724710e1b2692263
- 563 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: 1d4a7be703c3373d14728a944ff96938cf9bff46c211683013852050135ce268
- Success: no issues found in 306 source files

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
