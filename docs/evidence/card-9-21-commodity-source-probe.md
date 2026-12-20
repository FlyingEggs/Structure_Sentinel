<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-21-commodity-source-probe.md --write-evidence -->
# 证据 · card-9-21-commodity-source-probe

- card: docs/task-cards/card-9-21-commodity-source-probe.md
- card_sha256: ca23d344023bda3721a0d91b7d791a593d8dea0e04357fdca399a7f5f23c61e8
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 探测脚本单测通过 | `uv run pytest tests/test_probe_commodity_sources.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 脚本 `--help` 可用 | `uv run python scripts/probe_commodity_sources.py --help` | 0 | pass | 9dd8586075e3a0a0 |
| 3 | `src/**` 与依赖零改动 | `git diff --quiet -- src/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 4 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 5 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 5732e00444e6d02d |
| 6 | 类型检查通过 | `uv run mypy .` | 0 | pass | 9e6e68183f65cfc5 |
| 7 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 8 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 9 | 6 类源的探测结论写入本卡 §7（每源带 elapsed_ms） | `uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-21-commodity-source-probe.md').read_text(encoding='utf-8'); need=('sina_quote','eastmoney_seats','exchange_rank','warehouse_receipt','multi_month','eastmoney_kline'); sys.exit(0 if all(k in t for k in need) and t.count('elapsed_ms=') >= 6 else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 探测脚本单测通过
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 脚本 `--help` 可用
- exit: 0
- sha256: 9dd8586075e3a0a0e19202ad090b47ebeca8da210e0b2f24a78c4b0e3970add6
- usage: probe_commodity_sources.py [-h] [--out OUT]
- ��Ʒ�ڻ���Դ̽�⣨6 ���ѡԴ��һ�� GET��
- options:

### 3. `src/**` 与依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 4. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 5. 格式检查通过
- exit: 0
- sha256: 5732e00444e6d02dc170711b957be0614e20bdbb8ef641f016e2ac470a6c8527
- 426 files already formatted

### 6. 类型检查通过
- exit: 0
- sha256: 9e6e68183f65cfc55361bda6100beb365cfa7d22138c2bdb9c91f8c7e4be2bf8
- Success: no issues found in 249 source files

### 7. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 8. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. 6 类源的探测结论写入本卡 §7（每源带 elapsed_ms）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
