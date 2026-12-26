<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-39-signal-credibility.md --write-evidence -->
# 证据 · card-9-39-signal-credibility

- card: docs/task-cards/card-9-39-signal-credibility.md
- card_sha256: 11f6a6915b1bff74c6b3cc5bb21c86f570b946795dc2ecd7d445376c6f2e248b
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_services_watchlist_report.py tests/test_watchlist_report.py tests/test_services_email_digest.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 评级矩阵（4 档 + 边界）：`capital` 缺 + L3 代理 → SPECULATIVE；缺 2 层 → LOW；缺 1 层 → MEDIUM；齐全 → HIGH | `uv run pytest tests/test_services_watchlist_report.py -q --no-cov -k credibility` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 引擎零改动（`confidence` 公式与数值不变） | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py` | 0 | pass | e3b0c44298fc1c14 |
| 4 | JSON 行含 `signal_credibility`（rating/missing/proxy_l3/factor/discounted_confidence） | `uv run pytest tests/test_services_watchlist_report.py -q --no-cov -k render_json_round_trip` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 邮件：提示行在点名之前；入场项带 `[RATING]` 后缀 | `uv run pytest tests/test_services_email_digest.py -q --no-cov -k subject_and_summary_verbatim` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 样例读数写入本卡 §7（当前 4 个 TRADE → 全部 SPECULATIVE） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-39-signal-credibility.md').read_text(encoding='utf-8'); sys.exit(0 if 'SPECULATIVE' in t and 'bnb' in t and '0.30' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 9-31 / 9-34 交付物零改动 | `git diff --quiet -- src/structure_sentinel/services/ai_narrative.py src/structure_sentinel/services/sources/deepseek.py scripts/ai_report.py` | 0 | pass | e3b0c44298fc1c14 |
| 8 | 依赖零改动 | `git diff --quiet -- pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 9 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 10 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 05a7c1aa4755ee86 |
| 11 | 类型检查通过 | `uv run mypy .` | 0 | pass | 69ac08eaf0fddd59 |
| 12 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 13 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 评级矩阵（4 档 + 边界）：`capital` 缺 + L3 代理 → SPECULATIVE；缺 2 层 → LOW；缺 1 层 → MEDIUM；齐全 → HIGH
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 引擎零改动（`confidence` 公式与数值不变）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. JSON 行含 `signal_credibility`（rating/missing/proxy_l3/factor/discounted_confidence）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 邮件：提示行在点名之前；入场项带 `[RATING]` 后缀
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 样例读数写入本卡 §7（当前 4 个 TRADE → 全部 SPECULATIVE）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 9-31 / 9-34 交付物零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 10. 格式检查通过
- exit: 0
- sha256: 05a7c1aa4755ee86ebaef2e0daedf8d57937c7b05b779e62ceae98ffc8ebaf32
- 524 files already formatted

### 11. 类型检查通过
- exit: 0
- sha256: 69ac08eaf0fddd59d1205df043da3d1ebee09c30c44e6920e93ee734a1473881
- Success: no issues found in 293 source files

### 12. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 13. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
