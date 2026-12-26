<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-4-crypto10-us100-scan.md --write-evidence -->
# 证据 · card-8-4-crypto10-us100-scan

- card: docs/task-cards/card-8-4-crypto10-us100-scan.md
- card_sha256: c7841c68d2eca9fbf3c397b3766e0c340e8a41e2226e9052cc8afa793b691012
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 排名：分页合并、按市值降序、坏行跳过、`--top` 截断 | `uv run pytest tests/test_sources_eastmoney_us.py -q --no-cov -k "rank or page or top"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 日线：列序正确、`secid` 拼装、`beg` 推算、取最近 count 根、坏 payload → DataSourceError | `uv run pytest tests/test_sources_eastmoney_us.py -q --no-cov -k "kline or daily or secid or beg or bad"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 客户端重试/缓存与既有基类契约不破 | `uv run pytest tests/test_sources_eastmoney_us.py tests/test_sources_base.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | `us_params` 行为与 4-5 一致（模板/注册表/JSON 不变） | `uv run pytest tests/test_adapters_us_stock.py tests/test_instrument_params_snapshot.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 扫描脚本：单 symbol 失败不中断、`ERROR` 行、`--json` 字段齐全、`--bars<200` 拒绝 | `uv run pytest tests/test_scan_us_market.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 美股轮询：`--loop-hours`/`--max-rounds`/`--state` + `change`/`# ALERT` + 单轮失败不中断 + 参数/状态校验 | `uv run pytest tests/test_scan_us_market.py -q --no-cov -k "loop or state or change or alert or reject"` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 腾讯备选源：列序/后缀/回退/坏行/重试 | `uv run pytest tests/test_sources_tencent_us.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 8 | 降级契约：auto 失败降级腾讯、`--bars-source tencent` 不打东财 kline、eastmoney 不降级、双源失败写清两因 | `uv run pytest tests/test_scan_us_market.py -q --no-cov -k "fallback or bars_source or dual_source"` | 0 | pass | 9ee9203ef08eee18 |
| 9 | `.gitignore` 已忽略建议的美股状态文件 | `uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/scan_watch_us.json' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 10 | 引擎/模型/执行层/依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/execution/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 11 | 注册表只增不减（≥18；9-36/9-50 扩池后 91） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 12 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 13 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 88fcf1ef2ab6662e |
| 14 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 15 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 16 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 17 | 报告归档：币圈 Top-10 + 美股 Top-100（≥110 行 `decision=`）+ 东财探测结论 + 待观察池声明 | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-8-4-crypto10-us100-scan.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if t.count('decision=') >= 110 and '待观察池' in t and 'push2.eastmoney.com' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 排名：分页合并、按市值降序、坏行跳过、`--top` 截断
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 日线：列序正确、`secid` 拼装、`beg` 推算、取最近 count 根、坏 payload → DataSourceError
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 客户端重试/缓存与既有基类契约不破
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. `us_params` 行为与 4-5 一致（模板/注册表/JSON 不变）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 扫描脚本：单 symbol 失败不中断、`ERROR` 行、`--json` 字段齐全、`--bars<200` 拒绝
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 美股轮询：`--loop-hours`/`--max-rounds`/`--state` + `change`/`# ALERT` + 单轮失败不中断 + 参数/状态校验
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 腾讯备选源：列序/后缀/回退/坏行/重试
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. 降级契约：auto 失败降级腾讯、`--bars-source tencent` 不打东财 kline、eastmoney 不降级、双源失败写清两因
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. `.gitignore` 已忽略建议的美股状态文件
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. 引擎/模型/执行层/依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 11. 注册表只增不减（≥18；9-36/9-50 扩池后 91）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 12. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 13. 格式检查通过
- exit: 0
- sha256: 88fcf1ef2ab6662e639aade59d9fb0d6cd0f051b05d641f178276bb12fd5fb57
- 589 files already formatted

### 14. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

### 15. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 16. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 17. 报告归档：币圈 Top-10 + 美股 Top-100（≥110 行 `decision=`）+ 东财探测结论 + 待观察池声明
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
