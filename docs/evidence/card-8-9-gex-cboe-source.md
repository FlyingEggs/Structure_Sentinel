<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-9-gex-cboe-source.md --write-evidence -->
# 证据 · card-8-9-gex-cboe-source

- card: docs/task-cards/card-8-9-gex-cboe-source.md
- card_sha256: d931b14d3e7e8f660291ccc551fbdf0e6b60daea28e5433fb9372c5236fd3c7e
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 真源客户端与归一化（URL/请求头/窗口/墙/份额/名义/翻转/比率/错误） | `uv run pytest tests/test_sources_gex.py tests/test_sources_clients.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 美股适配器经真源 fixture 端到端通过 | `uv run pytest tests/test_adapters_us_stock.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | GEX 不再指向占位域名 | `uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/sources/gex.py').read_text(encoding='utf-8'); sys.exit(0 if 'cdn.cboe.com' in t and 'example.test' not in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 未改适配器/ETF 占位/依赖（前卡未提交改动仍在工作区 ⇒ 机读断言收敛为未触碰文件 + 不可变产物） | `git diff --quiet -- src/structure_sentinel/services/sources/etf_flow.py uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 7 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 9b27b2e9c4c017db |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | 3c4d3c63f036fbc7 |
| 9 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 10 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 11 | 8-8b 已解除阻塞并归档（保留历史 BLOCKED/403 记录不动 8-8 证据） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/task-cards/card-8-8b-gex-real-source.md'); t=p.read_text(encoding='utf-8'); sys.exit(0 if '✅' in t and '403' in t and 'cdn.cboe.com' in t and '已解除' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 真源客户端与归一化（URL/请求头/窗口/墙/份额/名义/翻转/比率/错误）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 美股适配器经真源 fixture 端到端通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. GEX 不再指向占位域名
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 未改适配器/ETF 占位/依赖（前卡未提交改动仍在工作区 ⇒ 机读断言收敛为未触碰文件 + 不可变产物）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 7. 格式检查通过
- exit: 0
- sha256: 9b27b2e9c4c017dbef651312be3fd90ad556388959fb81f6ee0c639d4650bf7f
- 306 files already formatted

### 8. 类型检查通过
- exit: 0
- sha256: 3c4d3c63f036fbc730d016edc33bb851e1ea95e18d97d421f1414cf0819bb74c
- Success: no issues found in 196 source files

### 9. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 10. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 11. 8-8b 已解除阻塞并归档（保留历史 BLOCKED/403 记录不动 8-8 证据）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
