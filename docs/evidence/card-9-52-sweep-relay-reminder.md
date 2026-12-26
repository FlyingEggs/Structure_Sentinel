<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-52-sweep-relay-reminder.md --write-evidence -->
# 证据 · card-9-52-sweep-relay-reminder

- card: docs/task-cards/card-9-52-sweep-relay-reminder.md
- card_sha256: 9f538843f09755785b0b18fd1ef710eb832a9c33fa73840e65199cc68c99682a
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 三态：三项齐且都支持 → `RELAY_CONFIRMED` | `uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k confirmed_when_oi_cvd_and_volume_all_support` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 三态：任一项不支持 → `RELAY_MISSING` | `uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k missing_when_volume_contracts` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 三态：任一维度缺 → `RELAY_UNKNOWN`（缺哪个如实暴露） | `uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k any_missing_dimension_gives_unknown` | 0 | pass | 9ee9203ef08eee18 |
| 4 | CVD 代理方向按扫荡侧判定（上方看买盘 / 下方看卖盘，1.0 中性） | `uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k cvd_side_must_match` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 量能窗口不足 → `None`（不拿残样本凑） | `uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k volume_ratio` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 候选卡三要素（候选 / 三态 / 9-51 无统计优势） | `uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k render_reminder_carries_the_three_mandatory_elements` | 0 | pass | 9ee9203ef08eee18 |
| 7 | D4：代理口径默认打开衰减（48 根）+ 可显式关 | `uv run pytest tests/test_sources_volume_profile.py -q --no-cov -k decay` | 0 | pass | 9ee9203ef08eee18 |
| 8 | CLI：只取近期扫荡 / 一品种一次资金面 / 无事件明说 / 坏参数退出码 2 | `uv run pytest tests/test_sweep_reminder.py -q --no-cov` | 0 | pass | 9ee9203ef08eee18 |
| 9 | 引擎 / 闸门 / 阈值 / 依赖零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 10 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 11 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 8dad08f138457285 |
| 12 | 类型检查通过 | `uv run mypy .` | 0 | pass | 995acc719a32df53 |
| 13 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 14 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 三态：三项齐且都支持 → `RELAY_CONFIRMED`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 三态：任一项不支持 → `RELAY_MISSING`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 三态：任一维度缺 → `RELAY_UNKNOWN`（缺哪个如实暴露）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. CVD 代理方向按扫荡侧判定（上方看买盘 / 下方看卖盘，1.0 中性）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 量能窗口不足 → `None`（不拿残样本凑）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 候选卡三要素（候选 / 三态 / 9-51 无统计优势）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. D4：代理口径默认打开衰减（48 根）+ 可显式关
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. CLI：只取近期扫荡 / 一品种一次资金面 / 无事件明说 / 坏参数退出码 2
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. 引擎 / 闸门 / 阈值 / 依赖零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 10. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 11. 格式检查通过
- exit: 0
- sha256: 8dad08f1384572852f8af93a7d006d50394df272628438bcb0babb13b29dd03a
- 573 files already formatted

### 12. 类型检查通过
- exit: 0
- sha256: 995acc719a32df5352763d9303fb36ca1d4c6652f824851596e915ba4b70418e
- Success: no issues found in 314 source files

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
