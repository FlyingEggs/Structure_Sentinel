# 卡 9-55 · 扫荡候选卡接线：monitor 观察提醒 + digest 观察段（**只加展示**）

- **状态**：✅ 已完成（2026-12-25 实现 + 证据；用户「批准：按卡里 D1–D6 全量开工」＝D1–D6 全部拍板；
  读数见 §7，`monitor` 观察提醒为**独立一封**邮件 + 取数门 + 逐卡冷却，digest 只在有候选时加「三、观察」段）
- **前置**：9-52（`sweep_relay` 三态 + `render_reminder`）、9-22（monitor 冷却）、9-26/9-33（digest）、9-50（默认范围 52，其中币圈 10）
- **预估**：0.5–0.75d

## 0. 背景（为什么单独一卡）

9-52 已交付 `services/sweep_relay.py`（三态 + 候选卡渲染）与 `scripts/sweep_reminder.py`（可运行入口）；
把它们塞进 **9-22 monitor** 与 **9-26 digest** 还需要：这两处现在**只吃 `latest.json` 的行**
（`run_cycle` 读 `run_report` 的输出、`render_digest` 读 `InstrumentRow`），**没有 K 线与资金面**。
要在「观察区」放候选卡，就得给它们**逐品种取 bars + `free_funding()`**（新增注入点 + 渲染层契约测试）。

细化时发现原卡 D2 有个**先有鸡还是先有蛋**：「最近 10 根内有扫荡」要**先取到 bars 才知道**，
所以取数前只能换别的口径划候选池 ⇒ 见 D2（改为「币圈 10 + tier 优先级排序 + 截断」）。

## 1. 目标

1. `services/sweep_observe.py`（新，组装层）：把 9-52 脚本里那套「近期扫荡 → 三态 → 候选卡」收敛成**可注入、可单测**的一层
   （预算选择 / 取 bars / 取资金面 / 冷却过滤 / 状态读写 / 渲染），**只调用 `sweep_relay.render_reminder`，不新写文案**；
2. `scripts/monitor.py`：`run_observe_round` 增**观察提醒**（独立一封观察邮件 + 取数门 + 逐卡冷却）+ `--no-observe`；
   `main` 主循环每轮接上它（**不改 `run_cycle` 的既有返回契约**）；
3. `scripts/monitor.py`：`run_digest_round` 增**观察段**（候选卡行传给 `render_digest`）；
4. `services/email_digest.py`：`render_digest(..., observe=None)` 增「观察」段；**不传 `observe` 时输出与今天逐字相同**（既有金标零改动）；
5. 文案硬约束不变（D3）：候选 / 三态 / 9-51 无统计优势；
6. 不做：不进 `decision/gate/tier`；不发「立即入场」；不改 `engine/**`、不改阈值、不加依赖。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sweep_observe.py`（新）：`ObserveCard` / `ObserveSource` / `DEFAULT_SOURCE` /
      `candidate_instruments` / `collect_cards` / `due_cards` / `render_block` / `compose_email` /
      `parse_observe_state` / `dump_observe_state` / `stamp_cards` + 默认取数 `load_bars` / `funding_of`（口径同 9-52）
- [ ] `src/structure_sentinel/services/alerting.py`（**仅公开化**）：`_in_cooldown` → `in_cooldown`（口径零改动；观察卡与 tier 提醒共用一份冷却判定）
- [ ] `scripts/monitor.py`：`run_observe_round` + `main` 接线 + `--no-observe` + `run_digest_round` 观察段（注入 `source` 便于单测）
- [ ] `src/structure_sentinel/services/email_digest.py`：`render_digest(..., observe=None)` + `render_ai_block(..., heading=...)`（默认值不变）
- [ ] 测试：`tests/test_services_sweep_observe.py`（新，约 14 例）/ `tests/test_monitor.py`（约 +8 例；约 13 处 `main` / `run_digest_round` 调用补注入 fake `source`）/ `tests/test_services_email_digest.py`（约 +3 例；既有金标零改动）
- [ ] 本卡 + 证据 + README + 真网读数

> 以上即本轮实际改动范围（完成情况由 §5 机读 check 判定；strict 规则下 §2 不勾 `[x]`）。

## 3. 非任务范围 — 绝对不要碰

- [ ] 不改 `engine/**`、`execution/**`、`services/thresholds.py`、`services/evidence.py`、`pyproject.toml`、`uv.lock`
- [ ] 不改 9-52 的三态口径与文案（只调用 `render_reminder`）；**不改 `scripts/sweep_reminder.py` 与 `services/sweep_relay.py`**
- [ ] 不改 `services/alerting.py` 里 `tier_alerts` / `updated_state` / `render_email` 的**行为**（只把 `_in_cooldown` 提为公开）
- [ ] 不加依赖、不接付费源、不加自动重试、不动 `data/instruments`、不改 `run_cycle` 的返回契约

## 4. 裁决（待批准时确认）

- **D1｜只加展示**：观察卡不改变 tier / decision / gate / `TradePlan`；monitor 侧取数或发信失败只写日志，**不翻转退出码**；
- **D2｜请求预算**：`OBSERVE_TOP_N = 10`；候选池 = rows 里 `instrument ∈ universe.CRYPTO_UNIVERSE`（9-50 默认范围的币圈 10 个——
  只有它们同时具备 Binance K 线与免费资金面，9-52 口径）；按 tier 优先级 `TRADE → NEED_CONFIRM → WAIT → NO_TRADE → ERROR`
  稳定排序后截断到 10；**取到 bars 才取资金面**（无近期扫荡的品种不花资金面请求）；
- **D3｜冷却**：逐卡口径 = 同一 `品种|kind|side` 在 `--cooldown-minutes`（复用 9-22 那个参数）内只提醒一次，判定直接调 `alerting.in_cooldown`；
  另设**取数门**：`observe_state.json` 的 `last_sent_at` 距 `now` < cooldown → 本轮**不取数也不发信**（把每轮 ≤20 次请求压到「每 cooldown 一轮」）；
- **D4｜digest 观察段**：`render_digest(..., observe=lines)`；`observe=None`（未传）→ 正文与今天**逐字相同**（既有金标零改动）；
  有候选时插入「三、观察（扫荡候选，只观察，不是入场信号）」，其后顺延为 四、AI 叙事 / 五、口径与免责；
  digest 不做逐卡冷却（1 小时 1 封、按 slot 去重）；**无候选时不加段**（旧邮件逐字不变）；
- **D5｜monitor 观察提醒 = 独立一封邮件**：subject `[Structure_Sentinel] 观察提醒 N 条（只观察，不是入场信号）`；
  `--no-mail` 只打印 subject 并照旧写状态（与 9-22 同口径）；发信失败**不写状态**（下轮重试）；`--no-observe` 关掉整块（不取数、不发信、不写状态）；
- **D6｜状态文件**：`<state>/observe_state.json`（`{"version":1,"last_sent_at":"…","cards":{"btc|swing_sweep|above":"…"}}`，`sort_keys=True`）；
  坏 JSON / 坏形状 → 空态（不崩、不猜历史）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 预算：候选按 tier 优先级排序 + 截断 `OBSERVE_TOP_N` + 非币圈剔除 <!-- check: uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k candidates_rank_by_tier_and_respect_budget -->
- [x] 无近期扫荡 → 不取资金面、不出卡 <!-- check: uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k skips_instruments_without_recent_sweep -->
- [x] 一品种只取一次资金面快照；三态来自 9-52 `evaluate_relay` <!-- check: uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k one_funding_snapshot_per_instrument -->
- [x] 冷却：同 `品种|kind|side` 冷却期内不重复（边界：正好等于冷却时长 = 已出冷却） <!-- check: uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k cooldown -->
- [x] 候选卡三要素（候选 / 三态 / 9-51 无统计优势）原样来自 `render_reminder` <!-- check: uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k render_block_prints_three_lines_per_card -->
- [x] 观察邮件含三要素 + 免责 <!-- check: uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k email_carries_three_mandatory_elements -->
- [x] 状态读写往返；坏文本 → 空态 <!-- check: uv run pytest tests/test_services_sweep_observe.py -q --no-cov -k state_round_trips_and_ignores_corrupt_text -->
- [x] monitor：取数门在冷却期内 → 不取数、不发信 <!-- check: uv run pytest tests/test_monitor.py -q --no-cov -k observe_round_gate_blocks_refetch -->
- [x] monitor：首轮发一封 → 写状态；无候选不发信但刷新门；发信失败不写状态（下轮重试） <!-- check: uv run pytest tests/test_monitor.py -q --no-cov -k observe_round_sends_and_cools_down -->
- [x] monitor：`--no-observe` 整块不跑；主循环每轮接上观察提醒；退出码语义不变 <!-- check: uv run pytest tests/test_monitor.py -q --no-cov -k no_observe_flag_skips_observe_round -->
- [x] digest：有候选时「三、观察」插入且后续段顺延（未传 `observe` 的既有金标逐字不变） <!-- check: uv run pytest tests/test_services_email_digest.py -q --no-cov -k observe -->
- [x] digest：`run_digest_round` 把观察段传进 `render_digest`（注入 fake source） <!-- check: uv run pytest tests/test_monitor.py -q --no-cov -k digest_round_passes_observe_section -->
- [x] 引擎 / 闸门 / 阈值 / 依赖 / 9-52 交付物零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py src/structure_sentinel/services/sweep_relay.py scripts/sweep_reminder.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

删 `services/sweep_observe.py`、monitor 的 `run_observe_round` 接线与 `--no-observe`、`email_digest` 的 `observe` 参数；
`alerting.in_cooldown` 只是改名（回退改回 `_in_cooldown`）；引擎零改动，回退无副作用。

## 7. 读数（实现期回填）

### 7.1 真网一轮（2026-12-25 本机；`data/state/latest.json` 52 行 → 币圈 10）

`services/sweep_observe.collect_cards(DEFAULT_SOURCE)`（Binance 1h K 线 300 根 + 9-41 免费资金面）：

| 指标 | 读数 |
|---|---|
| 日报行 / 币圈行 | 52 / **10**（预算上限 `OBSERVE_TOP_N = 10`，默认范围被全覆盖） |
| 候选卡 / 候选条数 | **10 张 / 124 条**（btc、eth、ada、bnb、xrp、sol、trx、hype、zec、link） |
| 三态分布 | `RELAY_MISSING` 87 / `RELAY_UNKNOWN` 36 / **`RELAY_CONFIRMED` 1**（trx 下方扫荡：OI 支持 · CVD 支持 · 量能 ×1.76） |
| 取数耗时 | **108–134 s**（三轮实测 134.3 / 109.7 / 108.1 s；10 ×（1 次 K 线 + 1 次资金面）） |
| 请求口径 | 每轮 ≤ 10 次 bars + ≤ 10 次资金面（**取到 bars 才取资金面**） |

- 10 张卡全部带 **9-51 脚注**（「扫荡→反转无统计优势」）；`CONFIRMED` 也只是「有接力迹象」，不是入场；
- ⚠️ 单轮取数 ≈ 2 分钟 ⇒ 取数门（`observe_state.json` 的 `last_sent_at` + `--cooldown-minutes`，默认 120）
  把频次压到「每 cooldown 一轮」；彻底关掉用 `--no-observe`（digest 侧同一开关）；
- 样例（真实 `render_digest(rows, observe=…)` 输出）：`docs/reports/card-9-55-digest-sample.md` ——
  段序实测 `一、总结 → 二、逐品种详情 → 三、观察（扫荡候选，只观察，不是入场信号） → 四、AI 叙事 → 五、口径与免责`。

### 7.2 门禁读数（2026-12-25 本机）

- 新增单测 **35 例**：`tests/test_services_sweep_observe.py` 20 / `tests/test_monitor.py` +12 / `tests/test_services_email_digest.py` +3；
  既有 digest 金标与 9-22 monitor 用例**零改动**（新用例自带 fake `source` 注入）；
- 全量 **4698 passed**、分支覆盖 **99.25%**（≥97%）；逐文件 `coverage_guard` 134 个全 ≥90%；
  改动行 `diff_coverage --base origin/main` **99.00%**（≥95%）；
- ruff / format / mypy / lint-imports（11 contracts，0 broken）全 0；
- 证据：`docs/evidence/card-9-55-sweep-reminder-wiring.md`。

## 8. 修订记录

- 2026-12-25 立项（由卡 9-52 §8 修订 1 拆出）：只加展示、带预算上限与冷却；开卡待批准。
- 2026-12-25 开工前细化（仍待批准）：补 `sweep_observe.py` 组装层；D2 改为「币圈 10 + tier 排序 + 截断」并说明「最近 10 根内有扫荡」需先取 bars；
  补 D4/D5/D6 与机读 check；明确 monitor 观察提醒为**独立一封**邮件、digest 只在有候选时加段。
- 2026-12-25 实现（用户批准 D1–D6）：`services/sweep_observe.py`（新，20 例单测）+ `alerting.in_cooldown` 公开化 +
  `monitor.run_observe_round` / `_observe_after_cycle` / `--no-observe` + `run_digest_round(observe_enabled=…)` +
  `render_digest(..., observe=…)` / `render_ai_block(..., heading=…)`；**实现期一处收窄**：`render_digest` 的观察段按
  **真值**判定（`observe=()` 也当「无候选」，不产生空标题段），与 D4「无候选不加段」一致；
  另 `load_bars` / `funding_of` 落在 `sweep_observe`（9-52 脚本口径的同一实现，独立于 `scripts/sweep_reminder.py`，不动它的 8 例测试）。
