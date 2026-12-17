<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-7-exit-target-stop-caliber.md --write-evidence -->
# 证据 · card-7-7-exit-target-stop-caliber

- card: docs/task-cards/card-7-7-exit-target-stop-caliber.md
- card_sha256: fdf151d6e464194e90a90051b562908c6e023710271da7c138a23389a3cc4db9
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `stop_method="ATR"` 用 `atr_pct ÷ 100 × atr_multiplier`；K 线不足 → 回退固定距离（源标 `ATR_FALLBACK`） | `uv run pytest tests/test_engine_exit.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 目标取「同侧第一个满足 R:R 门槛的燃料区」；无合格档 → 合成 `max(2R, min_reward_risk)` 目标 | `uv run pytest tests/test_engine_exit.py -q --no-cov -k target` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 无燃料区时仍是 2R 回退（既有用例零改动通过） | `uv run pytest tests/test_engine_exit.py -q --no-cov -k two_r` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `layer_8_exit` 带口径标签；ATR 止损下 R:R 闸门能放行 | `uv run pytest tests/test_engine_pipeline.py -q --no-cov -k layer_8` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 类型检查 / Lint / 分层契约 | `uv run mypy .` | 0 | pass | e645e16f1f9e831e |
| 7 | 引擎零品种名 | `uv run pytest tests/test_architecture.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 契约 / 品种参数 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/models/ data/instruments/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 9 | 三组 1h 复测报表已归档（各含 `data_sha256` / `verdict` / `expectancy` / `stop_method`） | `uv run python -c "import pathlib,sys; names=('card-7-7-btc-1h-target-a.md','card-7-7-btc-1h-atr2.md','card-7-7-btc-1h-atr3.md'); ok=all(all(k in (pathlib.Path('docs/reports')/n).read_text(encoding='utf-8') for k in ('data_sha256','verdict','expectancy','stop_method')) for n in names if (pathlib.Path('docs/reports')/n).exists()); sys.exit(0 if ok else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. `stop_method="ATR"` 用 `atr_pct ÷ 100 × atr_multiplier`；K 线不足 → 回退固定距离（源标 `ATR_FALLBACK`）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 目标取「同侧第一个满足 R:R 门槛的燃料区」；无合格档 → 合成 `max(2R, min_reward_risk)` 目标
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 无燃料区时仍是 2R 回退（既有用例零改动通过）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `layer_8_exit` 带口径标签；ATR 止损下 R:R 闸门能放行
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 类型检查 / Lint / 分层契约
- exit: 0
- sha256: e645e16f1f9e831e04717c3133c0724f6be0b07ced59773475ab39f9fa25dec0
- Success: no issues found in 176 source files

### 7. 引擎零品种名
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 契约 / 品种参数 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. 三组 1h 复测报表已归档（各含 `data_sha256` / `verdict` / `expectancy` / `stop_method`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
