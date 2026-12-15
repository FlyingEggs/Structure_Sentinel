<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-1-position-risk-caliber.md --write-evidence -->
# 证据 · card-9-1-position-risk-caliber

- card: docs/task-cards/card-9-1-position-risk-caliber.md
- card_sha256: 612ff7be835a2a1d3ab299859406650ecd24ca833f95a7515d49c49e26abf993
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 风险恰好等于预算时不缩减（二进制精确边界 `1/32 × 2 × 0.5`） | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 风险超预算按 `max_risk / (leverage × distance)` 缩（杠杆翻倍 → 上限减半） | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | `size > max_position_pct` 时按上限缩 | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 止损缺失 / 距离为 0 / 入场价非正 → 退回「敞口 ≤ 预算」兜底 | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 杠杆为 0 / None 原样放行（禁止除零） | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 闸门全量用例通过 | `uv run pytest tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 全量测试通过（分支覆盖 ≥ 97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | 11f7df018c7c2240 |
| 9 | 分层契约不破 | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |

## 输出摘要

### 1. 风险恰好等于预算时不缩减（二进制精确边界 `1/32 × 2 × 0.5`）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 风险超预算按 `max_risk / (leverage × distance)` 缩（杠杆翻倍 → 上限减半）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `size > max_position_pct` 时按上限缩
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 止损缺失 / 距离为 0 / 入场价非正 → 退回「敞口 ≤ 预算」兜底
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 杠杆为 0 / None 原样放行（禁止除零）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 闸门全量用例通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 全量测试通过（分支覆盖 ≥ 97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 类型检查通过
- exit: 0
- sha256: 11f7df018c7c22401f88bb65fd88aed4cfa5df2b19660d6a34a8ed2c22a7e50b
- Success: no issues found in 163 source files

### 9. 分层契约不破
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============
