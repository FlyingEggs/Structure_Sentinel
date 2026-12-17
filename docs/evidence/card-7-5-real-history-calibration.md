<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-5-real-history-calibration.md --write-evidence -->
# 证据 · card-7-5-real-history-calibration

- card: docs/task-cards/card-7-5-real-history-calibration.md
- card_sha256: 382fc678fef337328878f4fdb35b03f39da596bf185777c85a08e17ef5b88bdd
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 历史 CSV 与 `backtest/loader.py` 往返一致（写→读 逐字段相等） | `uv run pytest tests/test_history.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 分页抓取：`startTime` 递进、末页不足 `limit` 即止、**重复/乱序/缺列/超上限**显式报错 | `uv run pytest tests/test_history.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 无前视（反事实）：改动第 `i` 根之后的 K 线，`EngineInput[i]` 逐字段不变 | `uv run pytest tests/test_backtest_inputs.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `--zones-from-bars` 跑通且与 `--zones` 互斥（同时给 → 退出码 2） | `uv run pytest tests/test_run_backtest_cli.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 校准：样本内选优确定性、样本外三态判定、跨度 <3 年 → `INSUFFICIENT` | `uv run pytest tests/test_backtest_calibration.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | e645e16f1f9e831e |
| 8 | Lint 通过 | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 分层契约不破 | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 10 | 引擎零改动 | `git diff --quiet -- src/structure_sentinel/engine/` | 0 | pass | e3b0c44298fc1c14 |
| 11 | 阈值默认值零改动 | `uv run pytest tests/test_backtest_calibration.py::test_threshold_defaults_are_untouched -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 12 | 默认网格住在阈值模块、回测子包不含阈值名（架构测试） | `uv run pytest tests/test_architecture.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 13 | 不新增依赖 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 14 | 首轮真实数据报表已归档（含 `data_sha256` / `rows` / `verdict` / 样本内外指标） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-5-btc-1h-calibration.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','rows','verdict','in_sample','out_of_sample')) else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 历史 CSV 与 `backtest/loader.py` 往返一致（写→读 逐字段相等）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 分页抓取：`startTime` 递进、末页不足 `limit` 即止、**重复/乱序/缺列/超上限**显式报错
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 无前视（反事实）：改动第 `i` 根之后的 K 线，`EngineInput[i]` 逐字段不变
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `--zones-from-bars` 跑通且与 `--zones` 互斥（同时给 → 退出码 2）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 校准：样本内选优确定性、样本外三态判定、跨度 <3 年 → `INSUFFICIENT`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 类型检查通过
- exit: 0
- sha256: e645e16f1f9e831e04717c3133c0724f6be0b07ced59773475ab39f9fa25dec0
- Success: no issues found in 176 source files

### 8. Lint 通过
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 分层契约不破
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 10. 引擎零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 11. 阈值默认值零改动
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 12. 默认网格住在阈值模块、回测子包不含阈值名（架构测试）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 13. 不新增依赖
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 14. 首轮真实数据报表已归档（含 `data_sha256` / `rows` / `verdict` / 样本内外指标）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
