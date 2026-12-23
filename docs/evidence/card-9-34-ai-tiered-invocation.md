<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-34-ai-tiered-invocation.md --write-evidence -->
# 证据 · card-9-34-ai-tiered-invocation

- card: docs/task-cards/card-9-34-ai-tiered-invocation.md
- card_sha256: ba0eab9b00ce19e735a674baa5379cddd0c9748cd4833d134d7f2f399853d307
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_services_ai_narrative.py tests/test_ai_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 全缺品种不进 prompt；focus 为空时零调用 | `uv run python -c "import sys; from structure_sentinel.services.ai_narrative import classify_packets; p=[{'symbol':'A','bars':{'status':'MISSING'},'ten_layer':'MISSING','data_gaps':['bars','ten_layer']}]; f,s=classify_packets(p); sys.exit(0 if len(f)==0 and len(s)==1 else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | 预算常量 pin 为 2 次/天 | `uv run python -c "import sys; from structure_sentinel.services.ai_narrative import DAILY_CALL_BUDGET; sys.exit(0 if DAILY_CALL_BUDGET == 2 else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 常规日读数写入本卡 §7（focus 个数 / skipped 个数 / 实际调用次数） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-34-ai-tiered-invocation.md').read_text(encoding='utf-8'); sys.exit(0 if 'calls=' in t and 'skipped=' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | `sources/deepseek.py` / 9-30 交付物零改动 | `git diff --quiet -- src/structure_sentinel/services/sources/deepseek.py src/structure_sentinel/services/market_packet.py src/structure_sentinel/services/bars_pool.py scripts/build_packets.py scripts/batch_bars.py` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 引擎 / 模型 / 适配器 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 893eeb9c31a72b84 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | bc9c7440d4ff3511 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 全缺品种不进 prompt；focus 为空时零调用
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. 预算常量 pin 为 2 次/天
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 常规日读数写入本卡 §7（focus 个数 / skipped 个数 / 实际调用次数）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. `sources/deepseek.py` / 9-30 交付物零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 引擎 / 模型 / 适配器 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: 893eeb9c31a72b84e590664c1c7f40498a6854fb7abcc2d9dec1a54ee7be1ce2
- 498 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: bc9c7440d4ff3511e500c331ca44e13cf127382dd033fb4d4949602404fc7863
- Success: no issues found in 288 source files

### 10. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 11. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
