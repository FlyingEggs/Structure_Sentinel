<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-37-overview-batching.md --write-evidence -->
# 证据 · card-9-37-overview-batching

- card: docs/task-cards/card-9-37-overview-batching.md
- card_sha256: f29db3881162b45e0546955bdebabd0e78b34751e4dfca401dc5511ed77ec83b
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_services_ai_narrative.py tests/test_ai_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | `chunk_packets` 边界：30/31 个 → 2 批；0 个 → 0 批；`size=1` → 每批 1 个；顺序与输入一致 | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k chunk_packets` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 合并去重：两批含同 symbol → 只留第一条；`problems` 按批序串接 | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k merge_overview` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 分批调用次数 = `ceil(n / batch)`（替身 client 计数） | `uv run pytest tests/test_ai_report.py -q --no-cov -k "run_overview_batches_in_order or run_layers_batches"` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 单批失败不崩：其余批条目仍在，`problems` 含该批 error | `uv run pytest tests/test_ai_report.py -q --no-cov -k single_batch_failure` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 全批失败 → 退出码 1（三层全失败口径） | `uv run pytest tests/test_ai_report.py -q --no-cov -k all_batches_failed` | 0 | pass | 9ee9203ef08eee18 |
| 7 | `--overview-batch 0` / `201` → 退出码 2 | `uv run pytest tests/test_ai_report.py -q --no-cov -k overview_batch` | 0 | pass | 9ee9203ef08eee18 |
| 8 | `--mode full --dry-run --json` 含 `overview_batches` 且 `overview_bytes == 各批字节之和` | `uv run pytest tests/test_ai_report.py -q --no-cov -k emit_dry_run_reports_overview_batches` | 0 | pass | 9ee9203ef08eee18 |
| 9 | 读数写入本卡 §7（`overview_batches=` / 逐批字节 / 合并条数） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-37-overview-batching.md').read_text(encoding='utf-8'); sys.exit(0 if 'overview_batches=3' in t and 'overview_bytes=21966' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 10 | `focus` 模式零行为变更（既有 `ai_report` 测试全绿） | `uv run pytest tests/test_ai_report.py -q --no-cov -k focus_mode` | 0 | pass | 9ee9203ef08eee18 |
| 11 | 9-31 / 9-34 交付物零改动（`deepseek.py` / `market_packet.py` / `email_digest.py` / `monitor.py` / `thresholds.py`） | `git diff --quiet -- src/structure_sentinel/services/sources/deepseek.py src/structure_sentinel/services/market_packet.py src/structure_sentinel/services/email_digest.py scripts/monitor.py src/structure_sentinel/services/thresholds.py` | 0 | pass | e3b0c44298fc1c14 |
| 12 | 引擎 / 模型 / 适配器 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 13 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 14 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 05a7c1aa4755ee86 |
| 15 | 类型检查通过 | `uv run mypy .` | 0 | pass | 69ac08eaf0fddd59 |
| 16 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 17 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. `chunk_packets` 边界：30/31 个 → 2 批；0 个 → 0 批；`size=1` → 每批 1 个；顺序与输入一致
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 合并去重：两批含同 symbol → 只留第一条；`problems` 按批序串接
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 分批调用次数 = `ceil(n / batch)`（替身 client 计数）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 单批失败不崩：其余批条目仍在，`problems` 含该批 error
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 全批失败 → 退出码 1（三层全失败口径）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. `--overview-batch 0` / `201` → 退出码 2
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. `--mode full --dry-run --json` 含 `overview_batches` 且 `overview_bytes == 各批字节之和`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. 读数写入本卡 §7（`overview_batches=` / 逐批字节 / 合并条数）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. `focus` 模式零行为变更（既有 `ai_report` 测试全绿）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 11. 9-31 / 9-34 交付物零改动（`deepseek.py` / `market_packet.py` / `email_digest.py` / `monitor.py` / `thresholds.py`）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 12. 引擎 / 模型 / 适配器 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 13. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 14. 格式检查通过
- exit: 0
- sha256: 05a7c1aa4755ee86ebaef2e0daedf8d57937c7b05b779e62ceae98ffc8ebaf32
- 524 files already formatted

### 15. 类型检查通过
- exit: 0
- sha256: 69ac08eaf0fddd59d1205df043da3d1ebee09c30c44e6920e93ee734a1473881
- Success: no issues found in 293 source files

### 16. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 17. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
