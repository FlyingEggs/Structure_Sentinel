<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-25-eastmoney-inventory.md --write-evidence -->
# 证据 · card-9-25-eastmoney-inventory

- card: docs/task-cards/card-9-25-eastmoney-inventory.md
- card_sha256: 42e508e8416bf9ff470d2e98b3b7b6add93ce826f54e6b6351b0f8f34552b160
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 源与脚本单测通过 | `uv run pytest tests/test_sources_eastmoney_inventory.py tests/test_commodity_inventory.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用（不触网） | `uv run python scripts/commodity_inventory.py --help` | 0 | pass | 461b400182811861 |
| 3 | 真实读数写入本卡 §7 且样例已归档 | `uv run python -c "import pathlib,sys; c=pathlib.Path('docs/task-cards/card-9-25-eastmoney-inventory.md').read_text(encoding='utf-8'); r=pathlib.Path('docs/reports/card-9-25-inventory-2026-12-20.md'); sys.exit(0 if 'eastmoney_inventory' in c and c.count('warrant=') >= 2 and r.exists() else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 适配器 / 占位源未触碰 | `git diff --quiet -- src/structure_sentinel/services/adapters/ src/structure_sentinel/services/sources/exchange.py src/structure_sentinel/services/sources/eastmoney.py` | 0 | pass | e3b0c44298fc1c14 |
| 5 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 6 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 7 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 81b87549610bb1a0 |
| 8 | 类型检查通过 | `uv run mypy .` | 0 | pass | 8727ab3ed2827676 |
| 9 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 10 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 源与脚本单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用（不触网）
- exit: 0
- sha256: 461b4001828118615be83a200f0119ff300e3c0ddadb7a299aae32d2496ed00f
- usage: commodity_inventory.py [-h] [--products PRODUCTS] [--days DAYS]
- [--out OUT] [--json]
- ��Ʒ��棨�ֵ������������ƿ�汨�� �� �� N �ղֵ��� / ����

### 3. 真实读数写入本卡 §7 且样例已归档
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 适配器 / 占位源未触碰
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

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
