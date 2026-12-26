<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-59-deepseek-web-search-bias.md --write-evidence -->
# 证据 · card-9-59-deepseek-web-search-bias

- card: docs/task-cards/card-9-59-deepseek-web-search-bias.md
- card_sha256: 115a773133718a34e9d0ee302e5f7805702bb1338c9f287f309ec59b0b639546
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 客户端：payload 含 `tools` / `thinking`、开网搜不传 `temperature`、`annotations` → `citations`、`usage.server_tool_use` → `searches` | `uv run pytest tests/test_sources_deepseek.py -q --no-cov -k "web_search or annotations or thinking or temperature"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 客户端：缺 `annotations` / 缺 `usage` 不崩（空引用、0 次）；`chat()` 仍返回 `str` | `uv run pytest tests/test_sources_deepseek.py -q --no-cov -k "chat_returns_text or missing_annotations or missing_usage"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | AI 输出新字段：`bias` / `bias_basis` / `trigger_structure` / `suggested_tier` / `evidence` 解析 + 非法降级 | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k "bias or evidence or suggested_tier or trigger_structure"` | 0 | pass | 9ee9203ef08eee18 |
| 4 | prompt 常量更新（联网带 URL + **仍不改判定**） | `uv run pytest tests/test_services_ai_narrative.py -q --no-cov -k prompt_constants_are_pinned` | 0 | pass | 9ee9203ef08eee18 |
| 5 | digest：新字段有值才打印（缺省 AI 段逐字不变） | `uv run pytest tests/test_services_email_digest.py -q --no-cov -k ai_block` | 0 | pass | 9ee9203ef08eee18 |
| 6 | packet：`flow` / `fragility` 进行 JSON 与 packet（缺 → `null`） | `uv run pytest tests/test_services_market_packet.py tests/test_services_watchlist_report.py -q --no-cov -k "flow or fragility"` | 0 | pass | 9ee9203ef08eee18 |
| 7 | `ai_report`：`--no-web` 生效、产物含 `searches` / `citations` | `uv run pytest tests/test_ai_report.py -q --no-cov -k "no_web or citations"` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 程序判定零改动（`tier_of` / decision / gate 未触碰） | `uv run python -c "import subprocess,sys; d=subprocess.run(['git','diff','-U0','--','src/structure_sentinel/services/watchlist_report.py','src/structure_sentinel/services/alerting.py','src/structure_sentinel/models/analysis.py','src/structure_sentinel/app/decision.py'],capture_output=True,text=True,encoding='utf-8').stdout; sys.exit(1 if ('def tier_of' in d or 'decision=' in d or 'gate_status=' in d) else 0)"` | 0 | pass | e3b0c44298fc1c14 |
| 9 | 引擎 / 执行 / 阈值 / 证据 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 10 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 11 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 4a481932a8f6df1a |
| 12 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 13 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 14 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 客户端：payload 含 `tools` / `thinking`、开网搜不传 `temperature`、`annotations` → `citations`、`usage.server_tool_use` → `searches`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 客户端：缺 `annotations` / 缺 `usage` 不崩（空引用、0 次）；`chat()` 仍返回 `str`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. AI 输出新字段：`bias` / `bias_basis` / `trigger_structure` / `suggested_tier` / `evidence` 解析 + 非法降级
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. prompt 常量更新（联网带 URL + **仍不改判定**）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. digest：新字段有值才打印（缺省 AI 段逐字不变）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. packet：`flow` / `fragility` 进行 JSON 与 packet（缺 → `null`）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. `ai_report`：`--no-web` 生效、产物含 `searches` / `citations`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 程序判定零改动（`tier_of` / decision / gate 未触碰）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. 引擎 / 执行 / 阈值 / 证据 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 11. 格式检查通过
- exit: 0
- sha256: 4a481932a8f6df1a560de2b898883d4bd3c434a44b32f2025ed2c22bdb227b12
- 592 files already formatted

### 12. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

### 13. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 14. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
