<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-54-liquidation-stream-collector.md --write-evidence -->
# 证据 · card-9-54-liquidation-stream-collector

- card: docs/task-cards/card-9-54-liquidation-stream-collector.md
- card_sha256: 989d8835a66abefb4b5e7ec2ca2aa9254b397fe4c78fe936336d6e7116b33568
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 帧解析（对象/数组、忽略非 forceOrder、坏帧精确路径） | `uv run pytest tests/test_sources_binance_forceorder.py -q --no-cov -k parse_` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 流：到时限即停 / 断线重连退避 / 坏帧跳过告警 | `uv run pytest tests/test_sources_binance_forceorder.py -q --no-cov -k stream_` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 退避取档、超出沿用末档 | `uv run pytest tests/test_sources_binance_forceorder.py -q --no-cov -k backoff_` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 按天 append-only 落盘（不覆盖） | `uv run pytest tests/test_collect_liquidations.py -q --no-cov -k append_events` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 采集统计与 `--max-events` 上限 | `uv run pytest tests/test_collect_liquidations.py -q --no-cov -k collect_` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 入口/参数校验（坏参数退出码 2） | `uv run pytest tests/test_collect_liquidations.py -q --no-cov -k main_` | 0 | pass | 9ee9203ef08eee18 |
| 7 | `websockets` 已进依赖（D1=B，用户批准） | `uv run python -c "import pathlib,sys; t=pathlib.Path('pyproject.toml').read_text(encoding='utf-8'); sys.exit(0 if 'websockets' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 8 | `data/liquidations/` 已 gitignore | `uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/liquidations/' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 9 | 引擎 / 适配器 / 执行层 / 阈值零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/adapters/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py` | 0 | pass | e3b0c44298fc1c14 |
| 10 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 11 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 5261dfa569dd75f3 |
| 12 | 类型检查通过 | `uv run mypy .` | 0 | pass | f78bea536d470ec4 |
| 13 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 14 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 帧解析（对象/数组、忽略非 forceOrder、坏帧精确路径）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 流：到时限即停 / 断线重连退避 / 坏帧跳过告警
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 退避取档、超出沿用末档
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 按天 append-only 落盘（不覆盖）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 采集统计与 `--max-events` 上限
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 入口/参数校验（坏参数退出码 2）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. `websockets` 已进依赖（D1=B，用户批准）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. `data/liquidations/` 已 gitignore
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. 引擎 / 适配器 / 执行层 / 阈值零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 11. 格式检查通过
- exit: 0
- sha256: 5261dfa569dd75f30c56b369066f9bb5a3c96177ee42fc13bf0354f2042b0665
- 567 files already formatted

### 12. 类型检查通过
- exit: 0
- sha256: f78bea536d470ec42434377c3a01d4b0be09569a568c103bb7a8fa05e3684a0e
- Success: no issues found in 310 source files

### 13. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 14. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
