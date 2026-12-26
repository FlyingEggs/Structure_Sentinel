<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-62-bias-consistency-and-suggested-tier-display.md --write-evidence -->
# 证据 · card-9-62-bias-consistency-and-suggested-tier-display

- card: docs/task-cards/card-9-62-bias-consistency-and-suggested-tier-display.md
- card_sha256: 909fb77df6d4cb3d479251ba065182744f5ad4b088b35a023b5c584754bea581
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `bias_conflict`：单向反向词 → 真；双向词 → 假；无 `bias` → 假；并记 problem | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "bias_conflict or direction_conflict"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | AI 段按 `suggested_tier` 分组 + 段首汇总（分组顺序固定） | `uv run pytest tests/test_services_email_digest.py -q --no-cov -k "suggested_tier or ai_block_group"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | `focus_item_extra_lines` 冲突行（缺省不打印） | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "extra_lines"` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 程序 tier 与计数零改动（`tier_counts` / 主题不变） | `uv run pytest tests/test_services_email_digest.py tests/test_services_watchlist_report.py -q --no-cov -k "tier_counts or subject or summary_block"` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 程序判定零改动 | `uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 引擎 / 执行 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 2e6f5af0d6d5f13b |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 9fc15e08f9a57a16 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. `bias_conflict`：单向反向词 → 真；双向词 → 假；无 `bias` → 假；并记 problem
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. AI 段按 `suggested_tier` 分组 + 段首汇总（分组顺序固定）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. `focus_item_extra_lines` 冲突行（缺省不打印）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 程序 tier 与计数零改动（`tier_counts` / 主题不变）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 程序判定零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 引擎 / 执行 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: 2e6f5af0d6d5f13bf4616fcceec671361969f451d2e8e79d180f57add7f572fb
- 599 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 9fc15e08f9a57a1637ef0077812fc29cd5dd13287594801fc1e547b8dc44dccd
- Success: no issues found in 322 source files

### 10. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 11. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
