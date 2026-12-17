<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-6-reward-risk-floor.md --write-evidence -->
# 证据 · card-7-6-reward-risk-floor

- card: docs/task-cards/card-7-6-reward-risk-floor.md
- card_sha256: 277f57fc24b150103ab47a3e9aacee63523d6eaf36fe5dc14d101797d09f756a
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `min_reward_risk` 默认 1.5 且可被阈值覆盖 | `uv run pytest tests/test_thresholds.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | R:R < 阈值 → `NO_TRADE` + `no_trade_reason == "L8_REWARD_RISK_BELOW_MIN"` | `uv run pytest tests/test_engine_pipeline.py -q --no-cov -k reward_risk` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 边界：R:R **恰等于**阈值 → 放行（不是失败） | `uv run pytest tests/test_engine_pipeline.py -q --no-cov -k reward_risk_boundary` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 无燃料区（走 2R 回退，R:R=2.0）行为不变（回归） | `uv run pytest tests/test_engine_exit.py tests/test_engine_pipeline.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 阈值快照与验收门槛冻结测试同步通过 | `uv run pytest tests/test_backtest_calibration.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 类型检查 / Lint / 分层契约 | `uv run mypy .` | 0 | pass | e645e16f1f9e831e |
| 8 | 引擎零品种名 | `uv run pytest tests/test_architecture.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 9 | 契约/执行层/回测零改动 | `git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/execution/ src/structure_sentinel/backtest/` | 0 | pass | e3b0c44298fc1c14 |
| 10 | 不新增依赖 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 11 | 1h 复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `profit_factor`） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-6-btc-1h-rr-recalibration.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','verdict','expectancy','profit_factor')) else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. `min_reward_risk` 默认 1.5 且可被阈值覆盖
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. R:R < 阈值 → `NO_TRADE` + `no_trade_reason == "L8_REWARD_RISK_BELOW_MIN"`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 边界：R:R **恰等于**阈值 → 放行（不是失败）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 无燃料区（走 2R 回退，R:R=2.0）行为不变（回归）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 阈值快照与验收门槛冻结测试同步通过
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

### 7. 类型检查 / Lint / 分层契约
- exit: 0
- sha256: e645e16f1f9e831e04717c3133c0724f6be0b07ced59773475ab39f9fa25dec0
- Success: no issues found in 176 source files

### 8. 引擎零品种名
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. 契约/执行层/回测零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. 不新增依赖
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 11. 1h 复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `profit_factor`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
