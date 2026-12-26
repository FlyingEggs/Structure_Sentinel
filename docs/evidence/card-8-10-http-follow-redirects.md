<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-10-http-follow-redirects.md --write-evidence -->
# 证据 · card-8-10-http-follow-redirects

- card: docs/task-cards/card-8-10-http-follow-redirects.md
- card_sha256: d0e53cc438414baf00f506873aea3efac3b3605692c7846417c223274c4c97cf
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
| 7 | 注册表只增不减（≥18；9-36/9-50 扩池后 91） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 88fcf1ef2ab6662e |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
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

### 7. 注册表只增不减（≥18；9-36/9-50 扩池后 91）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 9. 格式检查通过
- exit: 0
- sha256: 88fcf1ef2ab6662e639aade59d9fb0d6cd0f051b05d641f178276bb12fd5fb57
- 589 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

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
