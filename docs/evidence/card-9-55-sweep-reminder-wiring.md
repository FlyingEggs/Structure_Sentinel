<!-- generated: do not edit by hand; run: uv run python scripts/card_check.py --card docs/task-cards/card-9-55-sweep-reminder-wiring.md --write-evidence -->
# 证据 · card-9-55-sweep-reminder-wiring

- card: docs/task-cards/card-9-55-sweep-reminder-wiring.md
- card_sha256: 55c6f221c84750782a267c0247f6b654c4621ef51c4a6c7595cd2ab0cc8f8cf8
- tool_version: 1
- result: pass

| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |
|---|---|---|---|---|---|
| 1 | 预算：候选按 tier 优先级排序 + 截断 `OBSERVE_TOP_N` + 非币圈剔除 | `uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k candidates_rank_by_tier_and_respect_budget` | 0 | pass | 9ee9203ef08eee18 |
| 2 | 无近期扫荡 → 不取资金面、不出卡 | `uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k skips_instruments_without_recent_sweep` | 0 | pass | 9ee9203ef08eee18 |
| 3 | 一品种只取一次资金面快照；三态来自 9-52 `evaluate_relay` | `uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k one_funding_snapshot_per_instrument` | 0 | pass | 9ee9203ef08eee18 |
| 4 | 冷却：同 `品种\|kind\|side` 冷却期内不重复（边界：正好等于冷却时长 = 已出冷却） | `uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k cooldown` | 0 | pass | 9ee9203ef08eee18 |
| 5 | 候选卡三要素（候选 / 三态 / 9-51 无统计优势）原样来自 `render_reminder` | `uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k render_block_prints_three_lines_per_card` | 0 | pass | 9ee9203ef08eee18 |
| 6 | 观察邮件含三要素 + 免责 | `uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k email_carries_three_mandatory_elements` | 0 | pass | 9ee9203ef08eee18 |
| 7 | 状态读写往返；坏文本 → 空态 | `uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k state_round_trips_and_ignores_corrupt_text` | 0 | pass | 9ee9203ef08eee18 |
| 8 | monitor：取数门在冷却期内 → 不取数、不发信 | `uv run pytest tests/test_monitor.py -q --no-cov -k observe_round_gate_blocks_refetch` | 0 | pass | 9ee9203ef08eee18 |
| 9 | monitor：首轮发一封 → 写状态；无候选不发信但刷新门；发信失败不写状态（下轮重试） | `uv run pytest tests/test_monitor.py -q --no-cov -k observe_round_sends_and_cools_down` | 0 | pass | 9ee9203ef08eee18 |
| 10 | monitor：`--no-observe` 整块不跑；主循环每轮接上观察提醒；退出码语义不变 | `uv run pytest tests/test_monitor.py -q --no-cov -k no_observe_flag_skips_observe_round` | 0 | pass | 9ee9203ef08eee18 |
| 11 | digest：有候选时「三、观察」插入且后续段顺延（未传 `observe` 的既有金标逐字不变） | `uv run pytest tests/test_services_email_digest.py -q --no-cov -k observe` | 0 | pass | 9ee9203ef08eee18 |
| 12 | digest：`run_digest_round` 把观察段传进 `render_digest`（注入 fake source） | `uv run pytest tests/test_monitor.py -q --no-cov -k digest_round_passes_observe_section` | 0 | pass | 9ee9203ef08eee18 |
| 13 | 引擎 / 闸门 / 阈值 / 依赖 / 9-52 交付物零改动 | `git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py src/structure_sentinel/services/sweep_relay.py scripts/sweep_reminder.py pyproject.toml uv.lock` | 0 | pass | e3b0c44298fc1c14 |
| 14 | Lint 0 error | `uv run ruff check .` | 0 | pass | f0d0b1081d9d3ebb |
| 15 | 格式检查通过 | `uv run ruff format --check .` | 0 | pass | 8e30a25e79cb3e07 |
| 16 | 类型检查通过 | `uv run mypy .` | 0 | pass | 0a4eb2ba4018559f |
| 17 | 分层契约 0 broken | `uv run lint-imports` | 0 | pass | ff9f35f64544cec2 |
| 18 | 全量测试通过（分支覆盖 ≥97%） | `uv run pytest -q` | 0 | pass | 9ee9203ef08eee18 |

## 输出摘要

### 1. 预算：候选按 tier 优先级排序 + 截断 `OBSERVE_TOP_N` + 非币圈剔除
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 2. 无近期扫荡 → 不取资金面、不出卡
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 3. 一品种只取一次资金面快照；三态来自 9-52 `evaluate_relay`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 4. 冷却：同 `品种|kind|side` 冷却期内不重复（边界：正好等于冷却时长 = 已出冷却）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 5. 候选卡三要素（候选 / 三态 / 9-51 无统计优势）原样来自 `render_reminder`
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 6. 观察邮件含三要素 + 免责
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 7. 状态读写往返；坏文本 → 空态
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 8. monitor：取数门在冷却期内 → 不取数、不发信
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 9. monitor：首轮发一封 → 写状态；无候选不发信但刷新门；发信失败不写状态（下轮重试）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 10. monitor：`--no-observe` 整块不跑；主循环每轮接上观察提醒；退出码语义不变
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 11. digest：有候选时「三、观察」插入且后续段顺延（未传 `observe` 的既有金标逐字不变）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 12. digest：`run_digest_round` 把观察段传进 `render_digest`（注入 fake source）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>

### 13. 引擎 / 闸门 / 阈值 / 依赖 / 9-52 交付物零改动
- exit: 0
- sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855

### 14. Lint 0 error
- exit: 0
- sha256: f0d0b1081d9d3ebb26c4c93543053ecdc0a58998f22c071dc4ddb26021b57645
- All checks passed!

### 15. 格式检查通过
- exit: 0
- sha256: 8e30a25e79cb3e07a557e826e032788cc209c87cd8841b3b037c4762e4d866ef
- 588 files already formatted

### 16. 类型检查通过
- exit: 0
- sha256: 0a4eb2ba4018559f8e4bab57cacd04d375055775465466b374169ce552077cc5
- Success: no issues found in 320 source files

### 17. 分层契约 0 broken
- exit: 0
- sha256: ff9f35f64544cec27f0e2afed4752f9cc9b41a53a7508f1ece822225383f5414
- =============
- Import Linter
- =============

### 18. 全量测试通过（分支覆盖 ≥97%）
- exit: 0
- sha256: 9ee9203ef08eee1898aefd8e055159c9b05d85b9b622f41a46ff38c7c6ca8e64
- ============================= test session starts =============================
- platform win32 -- Python 3.11.18, pytest-9.2.0, pluggy-1.7.0
- rootdir: <root>
