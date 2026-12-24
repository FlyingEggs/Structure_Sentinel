<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-45-summary-filter.md --write-evidence -->
# 证据 · card-9-45-summary-filter

- card: docs/task-cards/card-9-45-summary-filter.md
- card_sha256: 1b2694b7d7f440c6ec752b4ca4e80e9fe10d08d1e278b069e186c29a43f9be2f
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | `render_table` 只剩可做档 + 一行计数 | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k render_table_drops_unsuitable` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 整类 ERROR 只在计数行出现（不出明细行） | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k whole_class_error_is_counted` | 0 | pass | 9ee9203ef08eee18 |
| 3 | SPECULATIVE 的 WAIT 仍在表内（带标注） | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k speculative_stays_in_table` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 邮件未展开档变成单行计数 | `uv run pytest tests/test_services_email_digest.py -q --no-cov -k compact_rows_collapsed_to_count` | 0 | pass | 9ee9203ef08eee18 |
| 5 | `_is_focus` / `classify_packets` 口径未变（分档用例回归） | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k classify` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 引擎 / 阈值 / 闸门 / 证据折扣零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | f1fca6a9fe452d52 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0802f772f5c63f0d |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. `render_table` 只剩可做档 + 一行计数
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 整类 ERROR 只在计数行出现（不出明细行）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. SPECULATIVE 的 WAIT 仍在表内（带标注）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 邮件未展开档变成单行计数
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. `_is_focus` / `classify_packets` 口径未变（分档用例回归）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 引擎 / 阈值 / 闸门 / 证据折扣零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: f1fca6a9fe452d52927d65c7431c74359b6a0080acd6f64397d83f0cd217f9ef
- 539 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 0802f772f5c63f0d0452077e8afad6a0eeecc04ec9907068e7fa773beaaf2792
- Success: no issues found in 301 source files

### 10. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 11. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
