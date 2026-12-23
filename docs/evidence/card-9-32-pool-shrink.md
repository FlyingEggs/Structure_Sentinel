<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-32-pool-shrink.md --write-evidence -->
# 证据 · card-9-32-pool-shrink

- card: docs/task-cards/card-9-32-pool-shrink.md
- card_sha256: 91cf0917d404c2df4ebda86816d982c228fafe418b60dfe2861c91092c4edf94
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_services_pool_registry.py tests/test_build_pool.py tests/test_build_packets.py tests/test_ai_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 默认值 pin 为 50 | `uv run python -c "import sys; from structure_sentinel.services.pool_registry import DEFAULT_COMMODITY_TOP, DEFAULT_CRYPTO_TOP, DEFAULT_US_TOP; sys.exit(0 if (DEFAULT_CRYPTO_TOP, DEFAULT_US_TOP, DEFAULT_COMMODITY_TOP) == (10, 50, 20) else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | 真实池入库为 10 / 50 / 20 且通过 9-28 契约 | `uv run python -c "import json,pathlib,sys; from structure_sentinel.services.bars_pool import parse_pool; p=json.loads(pathlib.Path('data/pools/watchlist.json').read_text(encoding='utf-8')); a=p['assets']; ok=len(a['crypto'])==10 and len(a['us'])==50 and len(a['commodity'])==20 and len(parse_pool(p))==80; sys.exit(0 if ok else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 重出包为 80 份 | `uv run python -c "import json,pathlib,sys; m=json.loads(pathlib.Path('data/packets/manifest.json').read_text(encoding='utf-8')); sys.exit(0 if m['pool_size']==80 and m['written']==80 else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 5 | `--dry-run` 复核概览容量（packets=80 且字节数已记录） | `uv run python -c "import json,pathlib,subprocess,sys; r=subprocess.run([sys.executable,'scripts/ai_report.py','--dry-run','--json'],capture_output=True,text=True,encoding='utf-8'); d=json.loads(r.stdout); c=pathlib.Path('docs/task-cards/card-9-32-pool-shrink.md').read_text(encoding='utf-8'); sys.exit(0 if d['packets']==80 and d['overview_bytes']>0 and 'overview_bytes=' in c else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 9-28 / 9-30 / 9-31 交付物零改动 | `git diff --quiet -- src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/bars_provider.py src/structure_sentinel/services/market_packet.py src/structure_sentinel/services/ai_narrative.py src/structure_sentinel/services/sources/deepseek.py scripts/batch_bars.py scripts/build_packets.py scripts/ai_report.py` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 引擎 / 模型 / 适配器 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 9 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | fcf4171710460306 |
| 10 | 类型检查通过 | `uv run mypy .` | 0 | pass | bc9c7440d4ff3511 |
| 11 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 12 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 默认值 pin 为 50
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. 真实池入库为 10 / 50 / 20 且通过 9-28 契约
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 重出包为 80 份
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. `--dry-run` 复核概览容量（packets=80 且字节数已记录）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 9-28 / 9-30 / 9-31 交付物零改动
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
- sha256: fcf41717104603063f39cdab6a5eb2fa264cee132e35817fcc0a2da99d58a631
- 493 files already formatted

### 10. 类型检查通过
- exit: 0
- sha256: bc9c7440d4ff3511e500c331ca44e13cf127382dd033fb4d4949602404fc7863
- Success: no issues found in 288 source files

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
