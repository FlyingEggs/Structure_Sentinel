<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-67-focus-truncation-and-commodity-claim-signs.md --write-evidence -->
# 证据 · card-9-67-focus-truncation-and-commodity-claim-signs

- card: docs/task-cards/card-9-67-focus-truncation-and-commodity-claim-signs.md
- card_sha256: ff79582dfe5250a7a71494989ed301cb0e1e77cc1ab6db6040ddb44f29af1fe8
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `finish_reason=length` → `DataSourceError` 且文案点明「截断」（content 非空也算截断） | `uv run pytest tests/test_sources_deepseek.py -q --no-cov -k "truncat or length or stop_reply"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 默认 `max_tokens` 为 16384（payload 断言） | `uv run pytest tests/test_sources_deepseek.py -q --no-cov -k "max_tokens or payload"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 席位净多 / CFTC 净多 / 仓单：`减` / `降` 判负、`增` / `升` 判正；与程序值对账正确 | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "asset_specific_cross_check or direction_word or seat or cftc or warrant"` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 价位带跳过日期片段（`12-14` / `2026-12` 不再被当价位带） | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "date_fragments or price_band"` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 程序判定零改动 | `uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 引擎 / 执行 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/funding_flow.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | fde0157d7ce3f0dd |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 9fc15e08f9a57a16 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. `finish_reason=length` → `DataSourceError` 且文案点明「截断」（content 非空也算截断）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 默认 `max_tokens` 为 16384（payload 断言）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 席位净多 / CFTC 净多 / 仓单：`减` / `降` 判负、`增` / `升` 判正；与程序值对账正确
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 价位带跳过日期片段（`12-14` / `2026-12` 不再被当价位带）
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
- sha256: fde0157d7ce3f0ddf768f062f6d83c7a08749dd00f37c832c550220ef4a6081e
- 610 files already formatted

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
