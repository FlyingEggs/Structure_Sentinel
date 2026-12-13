<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-6b-evidence-gate.md --write-evidence -->
# 证据 · card-6b-evidence-gate

- card: docs/task-cards/card-6b-evidence-gate.md
- card_sha256: 74336ddd51366f3f8d0e7cca46245454ff4f7bdb9f15e3f51e5f4ed29df831e5
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `scripts/card_check.py` 支持 §5.1 全部参数，退出码与 §5.2 完全一致 | `uv run pytest tests/test_card_check.py -q --no-cov` | 0 | pass | 4482557eb570b70a |
| 2 | 本卡语法与合规通过严格校验（演示新规可用，不含自证循环） | `uv run python scripts/card_check.py --card docs/task-cards/card-6b-evidence-gate.md --strict --list-checks` | 0 | pass | 3897b61a0d8ea5e9 |
| 3 | 全部已完卡的语法与豁免逻辑合规（`--list-checks`，证据新鲜度由 CI 的 `--all --strict` 把关） | `uv run python scripts/card_check.py --all --strict --list-checks` | 0 | pass | b3f4cae3d4267f37 |
| 4 | 证据生成具备确定性（同状态重跑字节相同） | `uv run pytest tests/test_card_check.py -q --no-cov -k deterministic` | 0 | pass | 4482557eb570b70a |
| 5 | 无 `check` 标注的 `[x]` 会被判不合规 | `uv run pytest tests/test_card_check.py -q --no-cov -k missing_check_exits_2` | 0 | pass | 4482557eb570b70a |
| 6 | 豁免过期会被判失败 | `uv run pytest tests/test_card_check.py -q --no-cov -k expired_exemption` | 0 | pass | 4482557eb570b70a |
| 7 | `uv run ruff check .` / `uv run ruff format --check .` / `uv run mypy .` 全绿 | `uv run mypy .` | 0 | pass | 2665c3a1f525ab75 |
| 8 | `uv run lint-imports` 契约不破 | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 9 | 全量测试通过，覆盖率不低于上一卡 | `uv run pytest -q` | 0 | pass | 4482557eb570b70a |
| 10 | 未新增依赖 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 11 | 未触碰业务代码 | `git diff --quiet -- src/` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. `scripts/card_check.py` 支持 §5.1 全部参数，退出码与 §5.2 完全一致
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 本卡语法与合规通过严格校验（演示新规可用，不含自证循环）
- exit: 0
- sha256: 3897b61a0d8ea5e9bcb5000667ad3e115e8c5987b7b1a455211c663eb22dc0f7
- [docs/task-cards/card-6b-evidence-gate.md] 计划执行 11 条 check：
- - uv run pytest tests/test_card_check.py -q --no-cov
- - uv run python scripts/card_check.py --card docs/task-cards/card-6b-evidence-gate.md --strict --list-checks

### 3. 全部已完卡的语法与豁免逻辑合规（`--list-checks`，证据新鲜度由 CI 的 `--all --strict` 把关）
- exit: 0
- sha256: b3f4cae3d4267f371bace195827f16c042425d7b37ab155d04a63d7dee5a4914
- [docs/task-cards/card-4-1-instrument-adapter-skeleton.md] SKIP 豁免至 2026-12-31：历史卡（卡 6b 之前完成），验收项为散文，待回填机读标注
- [docs/task-cards/card-4-11-combined-risk.md] 计划执行 5 条 check：
- - uv run pytest tests/test_engine_portfolio.py tests/test_engine_portfolio_internals.py -q --no-cov

### 4. 证据生成具备确定性（同状态重跑字节相同）
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 无 `check` 标注的 `[x]` 会被判不合规
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 豁免过期会被判失败
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. `uv run ruff check .` / `uv run ruff format --check .` / `uv run mypy .` 全绿
- exit: 0
- sha256: 2665c3a1f525ab7506b0beee373a4437d4e3c2703e90db6030806ffd99f68ef2
- Success: no issues found in 142 source files

### 8. `uv run lint-imports` 契约不破
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 9. 全量测试通过，覆盖率不低于上一卡
- exit: 0
- sha256: 4482557eb570b70a315ad81d91f448743451a88b6a18b46f336a7cb9637fea29
- ============================= test session starts =============================
- platform win32 -- Python 3.15.2, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 10. 未新增依赖
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 11. 未触碰业务代码
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
