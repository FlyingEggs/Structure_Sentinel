<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-10-http-follow-redirects.md --write-evidence -->
# 证据 · card-8-10-http-follow-redirects

- card: docs/task-cards/card-8-10-http-follow-redirects.md
- card_sha256: b7eaca540de606718bddf0bb3d3c9aca2360bebd52d322978472cf9f024c247f
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 重定向跟随（MockTransport 307→200 + 默认客户端属性）与既有传输用例全过 | `uv run pytest tests/test_http_transport.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | GEX 归一化（字母数字根/别名根过滤/`symbol` 校验）与客户端用例通过 | `uv run pytest tests/test_sources_gex.py tests/test_sources_clients.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 美股适配器端到端契约不变 | `uv run pytest tests/test_adapters_us_stock.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 传输层确实开启重定向（源码断言） | `uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/sources/http.py').read_text(encoding='utf-8'); sys.exit(0 if 'follow_redirects=True' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | GEX 仍指向 CBOE 真源且无占位域名 | `uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/sources/gex.py').read_text(encoding='utf-8'); sys.exit(0 if 'cdn.cboe.com' in t and 'example.test' not in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 未改 ETF 占位/依赖 | `git diff --quiet -- src/structure_sentinel/services/sources/etf_flow.py uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | b6d7bdb57fe7801c |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | 3c4d3c63f036fbc7 |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 重定向跟随（MockTransport 307→200 + 默认客户端属性）与既有传输用例全过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. GEX 归一化（字母数字根/别名根过滤/`symbol` 校验）与客户端用例通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 美股适配器端到端契约不变
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 传输层确实开启重定向（源码断言）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. GEX 仍指向 CBOE 真源且无占位域名
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 未改 ETF 占位/依赖
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: b6d7bdb57fe7801cf6c7372a550190abd7cb3879658f484b87dfb9496aa8e37a
- 309 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: 3c4d3c63f036fbc730d016edc33bb851e1ea95e18d97d421f1414cf0819bb74c
- Success: no issues found in 196 source files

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
