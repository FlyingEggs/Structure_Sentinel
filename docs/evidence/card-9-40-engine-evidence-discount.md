<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-40-engine-evidence-discount.md --write-evidence -->
# 证据 · card-9-40-engine-evidence-discount

- card: docs/task-cards/card-9-40-engine-evidence-discount.md
- card_sha256: a59e16ae05ba26ff41a75df2c5cde30c9e33816dc712fb370b654b9ac255b9f6
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_services_evidence.py tests/test_engine_pipeline.py tests/test_risk_gate.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 折扣矩阵：`factor == 1.00` 时 `confidence` 与改动前逐字相同（金标等值） | `uv run pytest tests/test_engine_pipeline.py -q --no-cov -k complete_evidence` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 弃权：`SPECULATIVE` 的 TRADE → `WAIT_CONFIRMATION` + `EVIDENCE_INCOMPLETE`；LOW / HIGH 不弃权 | `uv run pytest tests/test_engine_pipeline.py -q --no-cov -k speculative` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `reasoning` 含 `layer_evidence`（`factor=…\|RATING`） | `uv run pytest tests/test_services_evidence.py -q --no-cov -k grade_high` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 闸门：`EVIDENCE_INCOMPLETE` → `NEED_CONFIRM` | `uv run pytest tests/test_risk_gate.py -q --no-cov -k evidence_incomplete` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 回测读数写入 §7（`btc_1h` `--zones-from-bars`；变差则如实记录并回退） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-40-engine-evidence-discount.md').read_text(encoding='utf-8'); sys.exit(0 if 'btc_1h' in t and 'trades=' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 呈现层不再有重复折扣表 | `uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/watchlist_report.py').read_text(encoding='utf-8'); sys.exit(0 if 'CREDIBILITY_FACTORS = EVIDENCE_FACTORS' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 05a7c1aa4755ee86 |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | 69ac08eaf0fddd59 |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 折扣矩阵：`factor == 1.00` 时 `confidence` 与改动前逐字相同（金标等值）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 弃权：`SPECULATIVE` 的 TRADE → `WAIT_CONFIRMATION` + `EVIDENCE_INCOMPLETE`；LOW / HIGH 不弃权
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `reasoning` 含 `layer_evidence`（`factor=…|RATING`）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 闸门：`EVIDENCE_INCOMPLETE` → `NEED_CONFIRM`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 回测读数写入 §7（`btc_1h` `--zones-from-bars`；变差则如实记录并回退）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 呈现层不再有重复折扣表
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: 05a7c1aa4755ee86ebaef2e0daedf8d57937c7b05b779e62ceae98ffc8ebaf32
- 524 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: 69ac08eaf0fddd59d1205df043da3d1ebee09c30c44e6920e93ee734a1473881
- Success: no issues found in 293 source files

### 11. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 12. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
