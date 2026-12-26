<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-3-spot-scan-loop.md --write-evidence -->
# 证据 · card-8-3-spot-scan-loop

- card: docs/task-cards/card-8-3-spot-scan-loop.md
- card_sha256: 42073e0af715b18b75ac9c0aff418f6aa651489031038de700fbcb2232b44189
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 未收盘 K 线被丢弃：注入时钟下，正在形成的最后一根不参与判定（取到的是上一根已收盘 bar） | `uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "forming or closed"` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 循环模式：按 `--loop-hours` 轮询、`--max-rounds` 收敛、轮间 `sleep` 由替身记录、每轮有 `round=` 头 | `uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "loop"` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 状态记忆与告警：`WAIT_CONFIRMATION → TRADE` 标 `change=TO_TRADE` 并出 `# ALERT`；重复/新进/不变分别标 `-`/`NEW` | `uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "state or transition or alert"` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 循环模式单轮失败不中断；全部轮失败才 exit 2；单次模式错误仍 exit 2 | `uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "round_error or all_failed or single_error"` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 参数校验：`--loop-hours<0`、`--max-rounds<0`、循环 + `--json` 互斥、坏状态文件 → exit 2 | `uv run pytest tests/test_scan_spot_market.py -q --no-cov -k "reject or invalid or mutex"` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 8-2 既有 10 条用例**不改断言**仍全过（单次输出是超集） | `uv run pytest tests/test_scan_spot_market.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 7 | `src/` 与依赖零改动 | `git diff --quiet -- src/ pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 8 | 注册表只增不减（≥18；9-36/9-50 扩池后 91） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 9 | `.gitignore` 已忽略建议状态文件 | `uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/scan_watch.json' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |
| 10 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 11 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 88fcf1ef2ab6662e |
| 12 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 13 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 14 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 15 | 读数归档（含 `round=` / `change=` / `待观察池` / 两种定时命令 / `L6` 修复说明） | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/reports/card-8-3-scan-loop.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if all(k in t for k in ('round=','change=','待观察池','--loop-hours','--state','L6')) else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. 未收盘 K 线被丢弃：注入时钟下，正在形成的最后一根不参与判定（取到的是上一根已收盘 bar）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 循环模式：按 `--loop-hours` 轮询、`--max-rounds` 收敛、轮间 `sleep` 由替身记录、每轮有 `round=` 头
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 状态记忆与告警：`WAIT_CONFIRMATION → TRADE` 标 `change=TO_TRADE` 并出 `# ALERT`；重复/新进/不变分别标 `-`/`NEW`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 循环模式单轮失败不中断；全部轮失败才 exit 2；单次模式错误仍 exit 2
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 参数校验：`--loop-hours<0`、`--max-rounds<0`、循环 + `--json` 互斥、坏状态文件 → exit 2
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 8-2 既有 10 条用例**不改断言**仍全过（单次输出是超集）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. `src/` 与依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 8. 注册表只增不减（≥18；9-36/9-50 扩池后 91）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 9. `.gitignore` 已忽略建议状态文件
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

### 15. 读数归档（含 `round=` / `change=` / `待观察池` / 两种定时命令 / `L6` 修复说明）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
