<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-46-source-health-and-retry.md --write-evidence -->
# 证据 · card-9-46-source-health-and-retry

- card: docs/task-cards/card-9-46-source-health-and-retry.md
- card_sha256: f95e0f72edff1a02fc556c0d2e2319fb90fea62a9216b73b600ce83e7f9c31c9
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_sources_exchange.py tests/test_adapters_commodity.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 连续 2 次失败 → 该源熔断 120 s（本轮其余品种不再试它） | `uv run pytest tests/test_sources_exchange.py -q --no-cov -k breaker_opens_after_threshold` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 熔断到点后半开：再试一次成功即恢复 | `uv run pytest tests/test_sources_exchange.py -q --no-cov -k breaker_half_open_recovers` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 限流/断连会退避重试，结构错不重试 | `uv run pytest tests/test_sources_exchange.py -q --no-cov -k transport_error_retries_structure_error_does_not` | 0 | pass | 9ee9203ef08eee18 |
| 5 | `SOURCE_ORDER` 可经环境变量切主源（默认不变） | `uv run pytest tests/test_sources_exchange.py -q --no-cov -k source_order_is_configurable` | 0 | pass | 9ee9203ef08eee18 |
| 6 | quote 带 `source`、行 `notes` 有 `bars_source=` | `uv run pytest tests/test_sources_exchange.py tests/test_adapters_commodity.py -q --no-cov -k source_is_declared` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 引擎 / 阈值 / 闸门 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | c334313e0a0d116f |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0802f772f5c63f0d |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 连续 2 次失败 → 该源熔断 120 s（本轮其余品种不再试它）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 熔断到点后半开：再试一次成功即恢复
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 限流/断连会退避重试，结构错不重试
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. `SOURCE_ORDER` 可经环境变量切主源（默认不变）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. quote 带 `source`、行 `notes` 有 `bars_source=`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 引擎 / 阈值 / 闸门 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: c334313e0a0d116fb264cd7afd61ad9fdaad4f0b45dc5c7397d01116f2a748fa
- 543 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: 0802f772f5c63f0d0452077e8afad6a0eeecc04ec9907068e7fa773beaaf2792
- Success: no issues found in 301 source files

### 11. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 12. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
