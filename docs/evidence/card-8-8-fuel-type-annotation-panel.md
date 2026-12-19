<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-8-8-fuel-type-annotation-panel.md --write-evidence -->
# 证据 · card-8-8-fuel-type-annotation-panel

- card: docs/task-cards/card-8-8-fuel-type-annotation-panel.md
- card_sha256: 3ed2bb25ac71b2326c9823ba2745e1cf47913b0eaa8a32e08630c405d031aed0
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | adapter 标注：us_stock→`GAMMA_HEDGE`、seat_zone（metal+commodity）→`SEAT_SQUEEZE`、coinglass→`FORCED_LIQUIDATION` | `uv run pytest tests/test_adapters_us_stock.py tests/test_adapters_parsing.py tests/test_adapters_internals.py tests/test_sources_contracts.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 代理不冒充：volume_profile / 快照 zone 仍 `UNKNOWN` | `uv run pytest tests/test_sources_volume_profile.py tests/test_fuel_type_contract.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 3 | panel：新行精确列表 + 禁词为空 + JSON 可解析 | `uv run pytest tests/test_panel.py tests/test_panel_render.py tests/test_panel_edges.py tests/test_panel_wiring.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 扫描 / 回测 / 决策链不受影响 | `uv run pytest tests/test_scan_us_market.py tests/test_adapters_market_data.py tests/test_decision.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 本卡未改 engine/models/thresholds/pyproject（前卡 8-6/8-7 的未提交改动仍在工作区 ⇒ 机读断言收敛为不可变产物 `uv.lock` 零改动，其余见 §7.1 改动清单） | `git diff --quiet -- uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 6 | 注册表仍 18 | `uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()"` | 0 | pass | e3b0c44298fc1c14 |
| 7 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 8 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 351ec1f7fc363592 |
| 9 | 类型检查通过 | `uv run mypy .` | 0 | pass | c981efc4aa1b5af5 |
| 10 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | 8b161b7c7197344b |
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

### 6. 注册表仍 18
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 7. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 8. 格式检查通过
- exit: 0
- sha256: 351ec1f7fc36359249adad24c3743e61ac9b99c16e9d122f54c403981a29839a
- 304 files already formatted

### 9. 类型检查通过
- exit: 0
- sha256: c981efc4aa1b5af52c50cd05fb68c73524660634769d5d5c34ae4bc1f167cd8d
- Success: no issues found in 195 source files

### 10. 分层契约 0 broken
- exit: 0
- sha256: 8b161b7c7197344bc013968c3b3290e845129de5547550c57023367bd35d885d
- ╔══╗─────────▶╔╗ ╔╗      ╔╗◀───┐
- ╚╣╠╝◀─────┐  ╔╝╚╗║║────▶╔╝╚╗   │
- ║║   ╔══╦══╦╩╗╔╝║║  ╔╦═╩╗╔╝╔═╦══╗

### 11. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 12. GEX 阻塞卡已登记且带实测证据
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
