<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-9-entry-selectivity.md --write-evidence -->
# 证据 · card-7-9-entry-selectivity

- card: docs/task-cards/card-7-9-entry-selectivity.md
- card_sha256: 086200a2d1d18747ded359f91c603b31121275fda562717e61e07eb4a1d1f066
- tool_version: 1
- result: fail

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 网格是 9 点：`odds_threshold` 3 档 × `volume_multiplier` 3 档，且 `min_reward_risk` / `trail_trigger_r` 为单值轴 | `uv run python -c "from structure_sentinel.services.thresholds import CALIBRATION_GRID as g; from structure_sentinel.backtest.calibration import grid_points; p=grid_points(g); assert len(p)==9 and len(g['odds_threshold'])==3 and len(g['volume_multiplier'])==3 and len(g['min_reward_risk'])==1 and len(g['trail_trigger_r'])==1"` | 1 | fail | a8512eede7c7f568 |
| 2 | 阈值默认值一个不动 + `DEFAULT_GRID` 冻结快照同步 | `uv run pytest tests/test_backtest_calibration.py -q --no-cov -k "frozen or untouched"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 类型检查 / Lint / 分层契约 | `uv run mypy .` | 0 | pass | e645e16f1f9e831e |
| 5 | 引擎零品种名、契约/执行层/依赖零改动 | `git diff --quiet -- src/structure_sentinel/models/ src/structure_sentinel/execution/ pyproject.toml uv.lock` | 1 | fail | e3b0c44298fc1c14 |
| 6 | 9 点复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `odds_threshold` / `volume_multiplier`） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-7-9-btc-1h-entry.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('data_sha256','verdict','expectancy','odds_threshold','volume_multiplier')) else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 本卡不改业务代码 ⇒ **不新增 mutmut batch**（只改网格常量，`batch25` 的测试集已覆盖 `calibration`） | `uv run python -c "import pathlib,sys; t=pathlib.Path('scripts/mutmut_scope.py').read_text(encoding='utf-8'); sys.exit(0 if 'batch29' not in t else 1)"` | 1 | fail | e3b0c44298fc1c14 |

## 输出摘要

### 1. 网格是 9 点：`odds_threshold` 3 档 × `volume_multiplier` 3 档，且 `min_reward_risk` / `trail_trigger_r` 为单值轴
- exit: 1
- sha256: a8512eede7c7f568986ed6507d5b442fd642c1ec20695a87e30aa572ee015945
- Traceback (most recent call last):
- File "<string>", line 1, in <module>
- AssertionError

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
- exit: 1
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 9 点复测报表已归档（含 `data_sha256` / `verdict` / `expectancy` / `odds_threshold` / `volume_multiplier`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 本卡不改业务代码 ⇒ **不新增 mutmut batch**（只改网格常量，`batch25` 的测试集已覆盖 `calibration`）
- exit: 1
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
