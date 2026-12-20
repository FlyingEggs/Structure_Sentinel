<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-20-seasonality.md --write-evidence -->
# 证据 · card-9-20-seasonality

- card: docs/task-cards/card-9-20-seasonality.md
- card_sha256: 733115149612c49b9e63f4458e1e4410078e715410f2cfb1bcbf26207a7ffba9
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 纯函数 + 编排单测通过 | `uv run pytest tests/test_services_seasonality.py tests/test_seasonality_report.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用（不触网） | `uv run python scripts/seasonality_report.py --help` | 0 | pass | f2a4daeef56b1f54 |
| 3 | 引擎 / 模型 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 4 | 未把季节性接入引擎/日报（只读断言） | `git diff --quiet -- src/structure_sentinel/engine/ scripts/watchlist_report.py src/structure_sentinel/services/watchlist_report.py` | 0 | pass | e3b0c44298fc1c14 |
| 5 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 6 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 8205592a69e8c074 |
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
- sha256: f2a4daeef56b1f547553f5058c193b123e33b1316909cff26dbe7213cbaccae3
- usage: seasonality_report.py [-h] [--symbols SYMBOLS] [--bars BARS]
- [--out OUT] [--json]
- ��Ʒ������ͳ�ƣ��·�ЧӦ���¾����� / ʤ�� / ��������

### 3. 引擎 / 模型 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. 未把季节性接入引擎/日报（只读断言）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 5. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 6. 格式检查通过
- exit: 0
- sha256: 8205592a69e8c07467cef3bbfc56945e519d6696fd88289021453cf1af703a5e
- 422 files already formatted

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
