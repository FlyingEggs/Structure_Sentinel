<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-38-runtime-state-and-digest-slot.md --write-evidence -->
# 证据 · card-9-38-runtime-state-and-digest-slot

- card: docs/task-cards/card-9-38-runtime-state-and-digest-slot.md
- card_sha256: 86d1a19e96efff35c6ae25b4492d1352ab27f5aa9f30c9148f690a230fb86dec
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_monitor.py tests/test_services_email_digest.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 慢报告仍记本轮 slot（新增用例断言 `slot` 非 `None` 且等于本轮开始时刻的 slot） | `uv run pytest tests/test_monitor.py -q --no-cov -k slot_uses_round_start` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 既有 `should_fire` / `slot_of` / `next_slot` 用例全绿（口径未动） | `uv run pytest tests/test_services_email_digest.py -q --no-cov -k "should_fire or slot"` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `data/state/*.json` 已 gitignore（且 `README.md` 仍入库） | `uv run python -c "import pathlib,subprocess,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); r=subprocess.run(['git','check-ignore','-q','data/state/latest.json']); ok='data/state/*.json' in t and r.returncode==0; sys.exit(0 if ok else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 读数写入本卡 §7（慢报告用例 + `git check-ignore` + 说明未真发信） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-38-runtime-state-and-digest-slot.md').read_text(encoding='utf-8'); sys.exit(0 if 'slot_uses_round_start' in t and 'check-ignore' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 上游交付物零改动 | `git diff --quiet -- src/structure_sentinel/services/email_digest.py src/structure_sentinel/services/alerting.py scripts/daily_refresh.py scripts/watchlist_report.py` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 引擎 / 模型 / 适配器 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 65315537b55cee3d |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | a8a48b66f47b1a50 |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 慢报告仍记本轮 slot（新增用例断言 `slot` 非 `None` 且等于本轮开始时刻的 slot）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 既有 `should_fire` / `slot_of` / `next_slot` 用例全绿（口径未动）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `data/state/*.json` 已 gitignore（且 `README.md` 仍入库）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 读数写入本卡 §7（慢报告用例 + `git check-ignore` + 说明未真发信）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 上游交付物零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 引擎 / 模型 / 适配器 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: 65315537b55cee3d4ef88a6f5be31c1cc60805f6730f1ef7ed5f4fb124690db7
- 510 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: a8a48b66f47b1a50c5b385b5298f3adb556bf03d4a107d1a45172a1e15194120
- Success: no issues found in 291 source files

### 11. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 12. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
