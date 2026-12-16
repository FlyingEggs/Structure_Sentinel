<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-3-position-cap.md --write-evidence -->
# 证据 · card-9-3-position-cap

- card: docs/task-cards/card-9-3-position-cap.md
- card_sha256: 5f428542197c37ac2695ada6fc977b3ef387e92a3730125f7727aff65e11ccd8
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 上限触发：BTC 默认参数 `size == 0.10`（不是 1.0 / 0.33） | `uv run pytest tests/test_engine_position.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 上限未触发：`size == risk / (leverage × distance)`（杠杆进分母） | `uv run pytest tests/test_engine_position.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 距离 0 / 杠杆 0 → 全 0 + 原因码，不除零 | `uv run pytest tests/test_engine_position.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 流水线/脆弱性尺寸全部按新口径 | `uv run pytest tests/test_engine_pipeline.py tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 全量测试通过 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 上限触发：BTC 默认参数 `size == 0.10`（不是 1.0 / 0.33）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 上限未触发：`size == risk / (leverage × distance)`（杠杆进分母）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 距离 0 / 杠杆 0 → 全 0 + 原因码，不除零
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 流水线/脆弱性尺寸全部按新口径
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 全量测试通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
