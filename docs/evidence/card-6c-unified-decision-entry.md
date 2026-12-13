<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-6c-unified-decision-entry.md --write-evidence -->
# 证据 · card-6c-unified-decision-entry

- card: docs/task-cards/card-6c-unified-decision-entry.md
- card_sha256: ffca9642164e04d50db08f9bb0026754c681cdf9c648ffc49fbebc54f38eeee4
- tool_version: 1
- result: fail

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `--plan --snapshot data/sample_snapshot.json` 输出含 `decision` 字段且退出码 0 | `uv run pytest tests/test_cli.py -q --no-cov -k plan` | 5 | fail | 4482557eb570b70a |
| 2 | `DecisionView.data_gaps` 在 file 模式下必须包含 `macro`/`bars`/`events`/`capital`（不许静默为空） | `uv run pytest tests/test_decision.py -q --no-cov -k data_gaps` | 0 | pass | 4482557eb570b70a |
| 3 | `--record` 重复执行不产生第二条日志（幂等） | `uv run pytest tests/test_decision.py -q --no-cov -k idempotent` | 0 | pass | 4482557eb570b70a |
| 4 | `--live` 退出码 2 且不写任何文件 | `uv run pytest tests/test_decision.py -q --no-cov -k live_rejected` | 0 | pass | 4482557eb570b70a |
| 5 | 旧 `data/state/*.json`（无 `last_decision_id`）仍可读 | `uv run pytest tests/test_state_store.py -q --no-cov` | 0 | pass | 4482557eb570b70a |
| 6 | 组合根契约生效（8 kept / 0 broken） | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 7 | 全量测试通过，覆盖率不低于上一卡（1004 passed / 98.8%） | `uv run pytest -q` | 0 | pass | 4482557eb570b70a |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | 2665c3a1f525ab75 |
| 9 | 引擎零改动（本卡不碰 `engine/`） | `git diff --quiet -- src/structure_sentinel/engine/` | 0 | pass | e3b0c44298fc1c14 |
| 10 | 未改动依赖 | `git diff --quiet -- uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 11 | 定向变异：`app/decision.py` + `services/decision.py` survived = 0 | `uv run python scripts/mutmut_scope.py --run batch12` | 1 | fail | b87a187966ac3bbb |

## 输出摘要

### 1. `--plan --snapshot data/sample_snapshot.json` 输出含 `decision` 字段且退出码 0
- exit: 5
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `DecisionView.data_gaps` 在 file 模式下必须包含 `macro`/`bars`/`events`/`capital`（不许静默为空）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `--record` 重复执行不产生第二条日志（幂等）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `--live` 退出码 2 且不写任何文件
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 旧 `data/state/*.json`（无 `last_decision_id`）仍可读
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 组合根契约生效（8 kept / 0 broken）
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 7. 全量测试通过，覆盖率不低于上一卡（1004 passed / 98.8%）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 类型检查通过
- exit: 0
- sha256: 2665c3a1f525ab7506b0beee373a4437d4e3c2703e90db6030806ffd99f68ef2
- Success: no issues found in 142 source files

### 9. 引擎零改动（本卡不碰 `engine/`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. 未改动依赖
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 11. 定向变异：`app/decision.py` + `services/decision.py` survived = 0
- exit: 1
- sha256: b87a187966ac3bbbab577278e4a172de90cb7b2597d4c298014385788e5f6951
- [batch12] mutmut run --max-children 8
- ⠋ Generating mutants
- ⠙ Generating mutantssrc\structure_sentinel\app\decision.py
