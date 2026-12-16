<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-7-3-fragility-state.md --write-evidence -->
# 证据 · card-7-3-fragility-state

- card: docs/task-cards/card-7-3-fragility-state.md
- card_sha256: 91b6407f5e6e07a1f99350f8cdac9592f818748a191ff0041198d89caa8728fb
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 缺输入：`assessed is False`、乘数 1.0、reasoning 含 `SKIPPED\|NO_INPUT` | `uv run pytest tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 压缩且拥挤 → `HIGH_FRAGILE`、乘数 0.5 | `uv run pytest tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 仅单侧条件不产生虚假的衰减/方向理由 | `uv run pytest tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `decay` 只用三态 `Literal`（`LONG/SHORT/NONE`），非法组合不可表示 | `uv run pytest tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | L10 × L3.6 同时命中：乘数与 floor 精确断言 | `uv run pytest tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 模块内无 `NO_TRADE` / `veto` / `allowed_directions` 关键词 | `uv run pytest tests/test_engine_fragility.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 7 | L7/L8 零改动 | `git diff --quiet -- src/structure_sentinel/engine/layers/position.py src/structure_sentinel/engine/layers/exit.py` | 0 | pass | e3b0c44298fc1c14 |
| 8 | 全量测试通过 | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 缺输入：`assessed is False`、乘数 1.0、reasoning 含 `SKIPPED|NO_INPUT`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 压缩且拥挤 → `HIGH_FRAGILE`、乘数 0.5
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 仅单侧条件不产生虚假的衰减/方向理由
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `decay` 只用三态 `Literal`（`LONG/SHORT/NONE`），非法组合不可表示
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. L10 × L3.6 同时命中：乘数与 floor 精确断言
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 模块内无 `NO_TRADE` / `veto` / `allowed_directions` 关键词
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. L7/L8 零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. 全量测试通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
