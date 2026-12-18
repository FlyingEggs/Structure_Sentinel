<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-5-us-market-verification.md --write-evidence -->
# 证据 · card-8-5-us-market-verification

- card: docs/task-cards/card-8-5-us-market-verification.md
- card_sha256: 507e88afc31bafdae8b9c8099b8e5a68e731d08aafb56c081dbeb1c832cc3c5c
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | SEC 主数据：代码表解析/坏行跳过/坏 payload、股本帧解析、`period` 校验、重试与缓存 | `uv run pytest tests/test_sources_sec_edgar.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 新浪日线：字段映射/`BRK_A→BRK.A`/取末 N 根/空数组/坏行与坏 payload/重试缓存 | `uv run pytest tests/test_sources_sina_us.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | HTTP 端口扩展不破既有契约（数组允许、错误收敛一致） | `uv run pytest tests/test_http_transport.py tests/test_sources_base.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | SEC 校验四态 + `--verify off` + SEC 失败降级 | `uv run pytest tests/test_scan_us_market.py -q --no-cov -k "verify"` | 0 | pass | 9ee9203ef08eee18 |
| 5 | CIK 去重 + 多源回退（107 跳过腾讯、空日线降级、失败文案逐源） | `uv run pytest tests/test_scan_us_market.py -q --no-cov -k "dedupe or fallback or bars_source or dual_source or multi_source or auto_"` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 8-4 既有行为不变（东财/腾讯/轮询/告警全过） | `uv run pytest tests/test_scan_us_market.py tests/test_sources_eastmoney_us.py tests/test_sources_tencent_us.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 引擎/模型/执行层/依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/execution/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | 注册表未扩容（仍 18 个） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 9 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 10 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 109e39bee607c679 |
| 11 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a14367c6f470280 |
| 12 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 13 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 14 | 报告归档（≥20 行 `verify=` + 待观察池 + `company_tickers_exchange` + 三个数据源结论） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-8-5-us-market-verification.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if t.count('verify=') >= 20 and '待观察池' in t and 'company_tickers_exchange' in t and 'US_MinKService' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. SEC 主数据：代码表解析/坏行跳过/坏 payload、股本帧解析、`period` 校验、重试与缓存
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 新浪日线：字段映射/`BRK_A→BRK.A`/取末 N 根/空数组/坏行与坏 payload/重试缓存
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. HTTP 端口扩展不破既有契约（数组允许、错误收敛一致）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. SEC 校验四态 + `--verify off` + SEC 失败降级
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. CIK 去重 + 多源回退（107 跳过腾讯、空日线降级、失败文案逐源）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 8-4 既有行为不变（东财/腾讯/轮询/告警全过）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 引擎/模型/执行层/依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. 注册表未扩容（仍 18 个）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 10. 格式检查通过
- exit: 0
- sha256: 109e39bee607c6792968ae53ffb1567b7edf855541840bc42742b16f373b75e9
- 294 files already formatted

### 11. 类型检查通过
- exit: 0
- sha256: 0a14367c6f470280d5c176c44797143e9056fb5c53aa05f4ccad42a6429f273c
- Success: no issues found in 192 source files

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

### 14. 报告归档（≥20 行 `verify=` + 待观察池 + `company_tickers_exchange` + 三个数据源结论）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
