<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-31-ai-narrative.md --write-evidence -->
# 证据 · card-9-31-ai-narrative

- card: docs/task-cards/card-9-31-ai-narrative.md
- card_sha256: fd6428ff81d8416cc50465e222bb76f742c3e7363452f0900fd603567237563b
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 单测通过 | `uv run pytest tests/test_sources_deepseek.py tests/test_services_ai_narrative.py tests/test_ai_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用（不触网） | `uv run python scripts/ai_report.py --help` | 0 | pass | 36649fbf8e03f087 |
| 3 | `--dry-run` 端到端：先出包再 dry-run（不读 key、不调 API） | `uv run python -c "import subprocess,sys; a=subprocess.run([sys.executable,'scripts/build_packets.py'],capture_output=True); b=subprocess.run([sys.executable,'scripts/ai_report.py','--dry-run','--json'],capture_output=True); sys.exit(0 if a.returncode==0 and b.returncode==0 and b.stdout else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 缺 `DEEPSEEK_API_KEY`（非 dry-run）→ 退出码 2 且提示变量名（口径回填：改跑单测 `missing_key_exits_2` —— CLI 子进程版依赖本地 `data/packets`，CI 干净检出必红） | `uv run pytest tests/test_ai_report.py -q --no-cov -k missing_key_exits_2` | 0 | pass | 9ee9203ef08eee18 |
| 5 | dry-run 读数写入本卡 §7（含 prompt 字节数与三层结构） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-31-ai-narrative.md').read_text(encoding='utf-8'); sys.exit(0 if 'overview_bytes=' in t and 'focus_calls=' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 6 | `data/ai/` 已 gitignore | `uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/ai/' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | 9-28 / 9-29 / 9-30 交付物零改动 | `git diff --quiet -- src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/bars_provider.py src/structure_sentinel/services/pool_registry.py src/structure_sentinel/services/sources/crypto_universe.py src/structure_sentinel/services/market_packet.py scripts/batch_bars.py scripts/build_pool.py scripts/build_packets.py` | 0 | pass | e3b0c44298fc1c14 |
| 8 | 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/watchlist_report.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 9 | 其它既有脚本与注册表未触碰 | `git diff --quiet -- scripts/watchlist_report.py scripts/monitor.py scripts/scan_spot_market.py scripts/scan_us_market.py scripts/commodity_universe.py scripts/commodity_inventory.py scripts/daily_report.py data/instruments/` | 0 | pass | e3b0c44298fc1c14 |
| 10 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 11 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 88fcf1ef2ab6662e |
| 12 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 13 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 14 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用（不触网）
- exit: 0
- sha256: 36649fbf8e03f087bda08ee74173c9fc35563e39f475bfa713f394401e84d348
- usage: ai_report.py [-h] [--packets-dir PACKETS_DIR] [--out-dir OUT_DIR]
- [--out OUT] [--model MODEL] [--api-base API_BASE]
- [--focus-limit FOCUS_LIMIT] [--max-symbols MAX_SYMBOLS]

### 3. `--dry-run` 端到端：先出包再 dry-run（不读 key、不调 API）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 缺 `DEEPSEEK_API_KEY`（非 dry-run）→ 退出码 2 且提示变量名（口径回填：改跑单测 `missing_key_exits_2` —— CLI 子进程版依赖本地 `data/packets`，CI 干净检出必红）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. dry-run 读数写入本卡 §7（含 prompt 字节数与三层结构）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. `data/ai/` 已 gitignore
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. 9-28 / 9-29 / 9-30 交付物零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. 其它既有脚本与注册表未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 11. 格式检查通过
- exit: 0
- sha256: 88fcf1ef2ab6662e639aade59d9fb0d6cd0f051b05d641f178276bb12fd5fb57
- 589 files already formatted

### 12. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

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
