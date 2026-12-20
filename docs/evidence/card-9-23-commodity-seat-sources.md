<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-23-commodity-seat-sources.md --write-evidence -->
# 证据 · card-9-23-commodity-seat-sources

- card: docs/task-cards/card-9-23-commodity-seat-sources.md
- card_sha256: d2cfe85476c10c6f4429446b3dcd78cba20fd01e1a5c7498497d043e21d41bb5
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 两源单测通过 | `uv run pytest tests/test_sources_sina_positions.py tests/test_sources_shfe.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 真实读数写入本卡 §7（两源各一次 200） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-23-commodity-seat-sources.md').read_text(encoding='utf-8'); sys.exit(0 if t.count('status=200') >= 2 and 'sina_positions' in t and 'shfe' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 3 | 适配器与两个占位源未触碰 | `git diff --quiet -- src/structure_sentinel/services/adapters/commodity.py src/structure_sentinel/services/sources/eastmoney.py src/structure_sentinel/services/sources/exchange.py` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 卡 9-21 已修订且证据新鲜 | `uv run python scripts/card_check.py --card docs/task-cards/card-9-21-commodity-source-probe.md --evidence-only` | 0 | pass | d7c580ae222aa501 |
| 6 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 7 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 81b87549610bb1a0 |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | 8727ab3ed2827676 |
| 9 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 10 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 两源单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 真实读数写入本卡 §7（两源各一次 200）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 3. 适配器与两个占位源未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 卡 9-21 已修订且证据新鲜
- exit: 0
- sha256: d7c580ae222aa501044110cc2867d82c23d2d6fe99fbae92428cd04e4e740b89
- [docs/task-cards/card-9-21-commodity-source-probe.md] code=0 checks=0 problems=0

### 6. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 7. 格式检查通过
- exit: 0
- sha256: 81b87549610bb1a0f3dc00ca6bf7f6461e6271858f738a2b3c861a4cfcde7ef7
- 446 files already formatted

### 8. 类型检查通过
- exit: 0
- sha256: 8727ab3ed282767692bfbd4d39d447b355619e6de7c38b6ed7032b0101b02341
- Success: no issues found in 261 source files

### 9. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 10. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
