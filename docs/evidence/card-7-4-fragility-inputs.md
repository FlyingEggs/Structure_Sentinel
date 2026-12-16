<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-4-fragility-inputs.md --write-evidence -->
# 证据 · card-7-4-fragility-inputs

- card: docs/task-cards/card-7-4-fragility-inputs.md
- card_sha256: 883b5105a9e702df95c4a79bdc07b724ffeecd1dcf80f40a02011a3dd6423cbf
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | BBW / 分位 / compression 的边界与退化（样本不足、全平、非正价）都有断言 | `uv run pytest tests/test_fragility_metrics.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | BTC 适配器：有 bars → 填 `compression_percentile`；多空比历史可用 → 填 `crowding_percentile` | `uv run pytest tests/test_adapters_market_data.py -q --no-cov -k fragility` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 两个源都不可用 → `EngineInput.fragility is None`（不编造分位） | `uv run pytest tests/test_adapters_market_data.py -q --no-cov -k fragility` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `data_gaps` 含 `fragility`，`gap_layers` 映射到 `L3.6` | `uv run pytest tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | live 装配不丢 `fragility`（`build_engine_input` 透传） | `uv run pytest tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 全量 pytest 通过 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. BBW / 分位 / compression 的边界与退化（样本不足、全平、非正价）都有断言
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. BTC 适配器：有 bars → 填 `compression_percentile`；多空比历史可用 → 填 `crowding_percentile`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 两个源都不可用 → `EngineInput.fragility is None`（不编造分位）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `data_gaps` 含 `fragility`，`gap_layers` 映射到 `L3.6`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. live 装配不丢 `fragility`（`build_engine_input` 透传）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 全量 pytest 通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
