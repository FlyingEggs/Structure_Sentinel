<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-19-commodity-universe.md --write-evidence -->
# 证据 · card-9-19-commodity-universe

- card: docs/task-cards/card-9-19-commodity-universe.md
- card_sha256: d9fa07860014c4ab9b0700feaa98b27760bfe1e15257f3fa46351d7fca389d02
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 纯函数 + 编排单测通过 | `uv run pytest tests/test_services_commodity_universe.py tests/test_commodity_universe.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用（不触网） | `uv run python scripts/commodity_universe.py --help` | 0 | pass | b414b7e31ea298e4 |
| 3 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 注册表与商品适配器未触碰 | `git diff --quiet -- src/structure_sentinel/services/adapters/commodity.py src/structure_sentinel/services/sources/sina_futures.py scripts/watchlist_report.py` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 09da391758d44b1c |
| 7 | 类型检查通过 | `uv run mypy .` | 0 | pass | 209c0c7a22d975c1 |
| 8 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 9 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 纯函数 + 编排单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用（不触网）
- exit: 0
- sha256: b414b7e31ea298e4e234cd26b4e9d2bf55e9ef7b18542b7e212e7fdca1f6f3fe
- usage: commodity_universe.py [-h] [--top TOP] [--window WINDOW]
- [--min-oi MIN_OI] [--min-volume MIN_VOLUME]
- [--sort {oi,volume}] [--sleep SLEEP] [--out OUT]

### 3. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 注册表与商品适配器未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 6. 格式检查通过
- exit: 0
- sha256: 09da391758d44b1c3b52daf773806064cc3d43c8860593d4b0406bfd64988102
- 421 files already formatted

### 7. 类型检查通过
- exit: 0
- sha256: 209c0c7a22d975c1ebf64298b985e532f84afe9731f031a61971500cf2d3f42b
- Success: no issues found in 247 source files

### 8. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 9. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
