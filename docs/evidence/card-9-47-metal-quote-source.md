<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-47-metal-quote-source.md --write-evidence -->
# 证据 · card-9-47-metal-quote-source

- card: docs/task-cards/card-9-47-metal-quote-source.md
- card_sha256: 32c12d7dd591cb1b5e3032f5d52186e757254243058552b09126d3e5d54ae4b2
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_adapters_metal.py tests/test_adapters_internals.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | gold 报价走 Binance 现货并带 `source` | `uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_quote_comes_from_binance_spot` | 0 | pass | 9ee9203ef08eee18 |
| 3 | Binance 挂 → 降级 exchange（顺序可断言） | `uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_quote_falls_back_to_exchange` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 规格表缺失时显式报错（不填默认值） | `uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_specs_missing_is_an_error` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 金属行 `notes` 有来源标注 | `uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_source_is_declared` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 引擎 / 阈值 / 闸门 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | f66fdaada6d68c58 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0802f772f5c63f0d |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. gold 报价走 Binance 现货并带 `source`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. Binance 挂 → 降级 exchange（顺序可断言）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 规格表缺失时显式报错（不填默认值）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 金属行 `notes` 有来源标注
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 引擎 / 阈值 / 闸门 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: f66fdaada6d68c58c6815c701670b26eef7c1f7292f087d6ebc89e522b8e6258
- 547 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 0802f772f5c63f0d0452077e8afad6a0eeecc04ec9907068e7fa773beaaf2792
- Success: no issues found in 301 source files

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
