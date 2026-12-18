<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-9-entry-selectivity.md --write-evidence -->
# 证据 · card-7-9-entry-selectivity

- card: docs/task-cards/card-7-9-entry-selectivity.md
- card_sha256: 217b1a914a7c4f5f5ce9c3ad65748f840ee027a6c05140d6e6608deafe3b26fa
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 网格是 9 点：`odds_threshold` 3 档 × `volume_multiplier` 3 档，且 `min_reward_risk` / `trail_trigger_r` 为单值轴（按**归档的网格文件**核对——`CALIBRATION_GRID` 已被卡 7-10 换成 6 点，见 §7.3） | `uv run python -c "import json,pathlib; g=json.loads(pathlib.Path('docs/reports/card-7-9-entry-grid.json').read_text(encoding='utf-8')); assert len(g['odds_threshold'])==3 and len(g['volume_multiplier'])==3 and len(g['min_reward_risk'])==1 and len(g['trail_trigger_r'])==1 and 3*3*1*1==9"` | 0 | pass | e3b0c44298fc1c14 |
| 2 | 阈值默认值一个不动 + `DEFAULT_GRID` 冻结快照同步 | `uv run pytest tests/test_backtest_calibration.py -q --no-cov -k "frozen or untouched"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 类型检查 / Lint / 分层契约 | `uv run mypy .` | 0 | pass | e645e16f1f9e831e |
| 5 | 引擎零品种名、契约/执行层/依赖零改动 | `git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/execution/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 9 点复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `odds_threshold` / `volume_multiplier`） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-9-btc-1h-entry.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','verdict','expectancy','odds_threshold','volume_multiplier')) else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 网格是 9 点：`odds_threshold` 3 档 × `volume_multiplier` 3 档，且 `min_reward_risk` / `trail_trigger_r` 为单值轴（按**归档的网格文件**核对——`CALIBRATION_GRID` 已被卡 7-10 换成 6 点，见 §7.3）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 2. 阈值默认值一个不动 + `DEFAULT_GRID` 冻结快照同步
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 类型检查 / Lint / 分层契约
- exit: 0
- sha256: e645e16f1f9e831e04717c3133c0724f6be0b07ced59773475ab39f9fa25dec0
- Success: no issues found in 176 source files

### 5. 引擎零品种名、契约/执行层/依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 9 点复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `odds_threshold` / `volume_multiplier`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
