<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-6d-review-fixes.md --write-evidence -->
# 证据 · card-6d-review-fixes

- card: docs/task-cards/card-6d-review-fixes.md
- card_sha256: 59b245da687b3d263b80bf00f51981ae1f42d1af7d43d0f7ca503fea7348e6be
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 取数后读取判断时间（时段边界用新时间） | `uv run pytest tests/test_decision.py -q --no-cov -k now_after_fetch` | 0 | pass | 4482557eb570b70a |
| 2 | 全空 `CapitalFlow` 被报为缺失，数值 0 不算缺失 | `uv run pytest tests/test_decision.py -q --no-cov -k all_none` | 0 | pass | 4482557eb570b70a |
| 3 | `--plan --out` 返回 2 且不写文件 | `uv run pytest tests/test_decision.py -q --no-cov -k plan_out_rejected` | 0 | pass | 4482557eb570b70a |
| 4 | `--write-evidence` + `--evidence-only` 互斥返回 4 | `uv run pytest tests/test_card_check.py -q --no-cov -k mutually_exclusive` | 0 | pass | 4482557eb570b70a |
| 5 | 日志已写但状态未保存时重试不重复记账 | `uv run pytest tests/test_decision.py -q --no-cov -k no_duplicate_after_state_failure` | 0 | pass | 4482557eb570b70a |
| 6 | 旧 `trades.jsonl`（无 `decision_id`）仍可读 | `uv run pytest tests/test_decision.py -q --no-cov -k legacy_log` | 0 | pass | 4482557eb570b70a |
| 7 | 全量测试通过 | `uv run pytest -q` | 0 | pass | 4482557eb570b70a |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | 2665c3a1f525ab75 |
| 9 | 分层契约不破 | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 10 | 引擎零改动（本卡不碰 `engine/`） | `git diff --quiet -- src/structure_sentinel/engine/` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 取数后读取判断时间（时段边界用新时间）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 全空 `CapitalFlow` 被报为缺失，数值 0 不算缺失
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `--plan --out` 返回 2 且不写文件
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `--write-evidence` + `--evidence-only` 互斥返回 4
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 日志已写但状态未保存时重试不重复记账
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 旧 `trades.jsonl`（无 `decision_id`）仍可读
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 全量测试通过
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 类型检查通过
- exit: 0
- sha256: 2665c3a1f525ab7506b0beee373a4437d4e3c2703e90db6030806ffd99f68ef2
- Success: no issues found in 142 source files

### 9. 分层契约不破
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 10. 引擎零改动（本卡不碰 `engine/`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
