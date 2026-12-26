<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-8-fuel-type-annotation-panel.md --write-evidence -->
# 证据 · card-8-8-fuel-type-annotation-panel

- card: docs/task-cards/card-8-8-fuel-type-annotation-panel.md
- card_sha256: b06eb837088b16dc7c6e96671213b49ae5c1da65cd8e63b12f0c745dabecb0f5
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | adapter 标注：us_stock→`GAMMA_HEDGE`、seat_zone（metal+commodity）→`SEAT_SQUEEZE`、coinglass→`FORCED_LIQUIDATION` | `uv run pytest tests/test_adapters_us_stock.py tests/test_adapters_parsing.py tests/test_adapters_internals.py tests/test_sources_contracts.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 代理不冒充：volume_profile / 快照 zone 仍 `UNKNOWN` | `uv run pytest tests/test_sources_volume_profile.py tests/test_fuel_type_contract.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | panel：新行精确列表 + 禁词为空 + JSON 可解析 | `uv run pytest tests/test_panel.py tests/test_panel_render.py tests/test_panel_edges.py tests/test_panel_wiring.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 扫描 / 回测 / 决策链不受影响 | `uv run pytest tests/test_scan_us_market.py tests/test_adapters_market_data.py tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 本卡未改 engine/models/thresholds/pyproject（前卡 8-6/8-7 的未提交改动仍在工作区 ⇒ 机读断言收敛为不可变产物 `uv.lock` 零改动，其余见 §7.1 改动清单） | `git diff --quiet -- uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 注册表只增不减（≥18；9-36/9-50 扩池后 91） | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 88fcf1ef2ab6662e |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 11 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |
| 12 | GEX 阻塞卡已登记且带实测证据 | `uv run python -c "import pathlib,sys; p=pathlib.Path('docs/task-cards/card-8-8b-gex-real-source.md'); t=p.read_text(encoding='utf-8') if p.exists() else ''; sys.exit(0 if 'BLOCKED' in t and '403' in t and 'cdn.cboe.com' in t else 1)"` | 0 | pass | e3b0c44298fc1c14 |

## 输出摘要

### 1. adapter 标注：us_stock→`GAMMA_HEDGE`、seat_zone（metal+commodity）→`SEAT_SQUEEZE`、coinglass→`FORCED_LIQUIDATION`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 代理不冒充：volume_profile / 快照 zone 仍 `UNKNOWN`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. panel：新行精确列表 + 禁词为空 + JSON 可解析
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 扫描 / 回测 / 决策链不受影响
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 本卡未改 engine/models/thresholds/pyproject（前卡 8-6/8-7 的未提交改动仍在工作区 ⇒ 机读断言收敛为不可变产物 `uv.lock` 零改动，其余见 §7.1 改动清单）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 6. 注册表只增不减（≥18；9-36/9-50 扩池后 91）
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: 88fcf1ef2ab6662e639aade59d9fb0d6cd0f051b05d641f178276bb12fd5fb57
- 589 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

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

### 12. GEX 阻塞卡已登记且带实测证据
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
