# 卡 9-22 · 实时监控守护 + 邮件 SMTP 提醒（本机常驻进程）

- **状态**：✅ 已完成（2026-12-20；`services/alerting.py` 157 stmts / 50 branches **100%** + `scripts/monitor.py`（单轮/循环/SMTP/退出码，33 例）；样例 `docs/reports/card-9-22-monitor-sample.md`；全量 3265 passed / 99.64%；`batch53` 见 §8.4）
- **前置**：9-17（`scripts/watchlist_report.py --out-json`）、9-18（每日总结 workflow）、8-3（状态跃迁/ALERT 先例）
- **预估**：1–1.5d

## 0. 背景（用户 2026-12-20 的诉求）

> 定时任务，我想要的是实时监控，不是每天跑一次，1 天可以有个总结。但是一旦有行情触发的时候，需要实时提醒。

现状：卡 9-18 只做「每天 23:30 UTC 一份总结」；**没有任何通知通道**（全仓搜 telegram/smtp/webhook/notify = 0；
架构卡 4-11 §16 把 Telegram/邮件通道标为「延后」）；也没有常驻监控进程。
用户已选定：**本机常驻进程 + 邮件 SMTP**（GitHub Actions cron 最小 5 分钟且会延迟，不合「实时提醒」）。
每日总结继续留在 9-18（不动）。

## 1. 目标

1. 新增 `src/structure_sentinel/services/alerting.py`（**纯函数、零 I/O**）：
   - `AlertEvent`（instrument / asset_class / symbol / tier / prev_tier / decision / direction / entry / stop_loss / take_profit /
     reward_risk / risk_pct / reward_pct / gate_status / gate_reason）；
   - `tier_alerts(prev: Mapping[str, str], rows, *, now, cooldown_minutes, last_alert_at: Mapping[str, str]) -> tuple[AlertEvent, ...]`：
     **只在 tier 跃迁到 `TRADE` / `NEED_CONFIRM` 且不在冷却期时**返回事件（去重）；
   - `render_email(events, *, generated_at) -> EmailMessage-like (subject, body)`：一封邮件汇总多条事件；
2. 新增 `scripts/monitor.py`（本机常驻）：
   - 每轮：**子进程**跑 `scripts/watchlist_report.py --out-json <state>/latest.json`（9-17 现成产物，不 import 其内部函数、
     不改它）→ 读 JSON → 调 `tier_alerts` → 有事件就发邮件 → 写 `monitor_state.json`（每品种上次 tier / 上次提醒时间）→ sleep；
   - 参数：`--interval 180`（秒，默认 3 分钟）、`--cooldown-minutes 120`、`--state-dir data/state`、
     `--instruments`（透传给 watchlist，缺省=注册表全部）、`--once`（跑一轮退出）、`--max-rounds 0`（0=无限）、`--no-mail`（只打印，不发送）；
   - SMTP 配置**只从环境变量读**：`SMTP_HOST`、`SMTP_PORT`（默认 465，SSL）、`SMTP_USER`、`SMTP_PASSWORD`、
     `SMTP_FROM`（默认=SMTP_USER）、`MAIL_TO`（逗号分隔）；`--no-mail` 时完全不读也不连；**日志/异常里永不打印密码**；
   - 发送失败：`logging.warning` + **不更新 `last_alert_at`**（下轮重试，不丢事件）；单轮失败不退出循环。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/alerting.py`（新，纯函数）：`AlertEvent` / `ALERT_TIERS` /
  `tier_alerts` / `render_email` / `parse_state` / `dump_state`
- [ ] `scripts/monitor.py`（新）：`run_cycle(...)` / `main(argv, *, run_report=…, sender=…, clock=…, sleep=…)` /
  `send_mail(host, port, user, password, sender, recipients, subject, body)`（`smtplib.SMTP_SSL`）
- [ ] `tests/test_services_alerting.py`（新）：跃迁判定（首次/转档/未变）、冷却、ERROR/WAIT/NO_TRADE 不提醒、
  邮件渲染逐字、state 读写往返
- [ ] `tests/test_monitor.py`（新）：注入 fake `run_report`/`sender`/`clock`/`sleep` → 单轮、`--once`、
  `--max-rounds`、`--no-mail`、发送失败保留事件、坏 JSON/子进程失败不崩、退出码
- [ ] `scripts/mutmut_scope.py`：新增 `batch53`
- [ ] 文档：本卡 + 证据 + README 9-22 行 + 样例 `docs/reports/card-9-22-monitor-sample.md`（一次模拟触发的邮件正文）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `scripts/watchlist_report.py` / `services/watchlist_report.py`（**只子进程调用**）
- [ ] 不改 9-18 的 `.github/workflows/daily-report.yml`；不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`
- [ ] 不做 Telegram/桌面通知（用户已选 SMTP）；不做下单/记账；不改默认阈值
- [ ] 不把任何邮箱/授权码写进仓库（只读环境变量）；不把 `monitor_state.json` 提交入库（`data/state` 属运行态）

## 4. 裁决 (Constraints)

- **D1｜提醒只对「跃迁」**：`new_tier ∈ {TRADE, NEED_CONFIRM}` 且（`prev_tier != new_tier` 或首次）才产生事件；
  `WAIT / NO_TRADE / ERROR` **永不**触发提醒（只更新 state 供下次比较）；同一品种同一 tier 在 `cooldown_minutes` 内不重复；
- **D2｜冷却时间以 ISO8601 存 state**：`last_alert_at[instrument] = now.isoformat()`；时间不可解析 → 视为可提醒（不静默吞）；
- **D3｜邮件内容自包含**：标题 `[Structure_Sentinel] 触发提醒 {n} 条 · {instrument(s)}`；正文逐条列出
  tier/决策/方向/入场·止损·目标/R:R/风险幅度%/目标幅度%/闸门/缺失层/备注 + 固定免责（复用 9-17 `WATCHLIST_NOTES`）；
- **D4｜SMTP**：`SMTP_SSL(host, port)` + `login(user, password)` + `sendmail(from, [to...], msg)`；`timeout=30s`；
  密码只经环境变量，异常文案**不得**含密码（用 `type(exc).__name__` 兜底）；`MAIL_TO` 为空 → 视为配置错误（`--no-mail` 除外）；
- **D5｜状态文件**：`<state-dir>/monitor_state.json`：`{"version": 1, "tiers": {instrument: tier}, "last_alert_at": {instrument: iso}}`；
  原子写（临时文件 + replace）；坏 JSON → warning 后当作空态（不崩溃，不猜历史）；
- **D6｜退出码**：`0` 正常（`--once` / `--max-rounds` 跑完或中断）；`1` 全部轮失败；`2` 参数非法（含 `--no-mail` 之外缺 `SMTP_HOST`/`MAIL_TO`）；
- **D7｜`--no-mail` 必须可用**：只把一个周期的事件打到 stdout（用于本机冒烟/单测），不读 SMTP 环境变量、不发信。

## 5. 验收标准 (Acceptance Criteria)

- [x] 提醒判定 / 邮件渲染 / 监控编排单测通过 <!-- check: uv run pytest tests/test_services_alerting.py tests/test_monitor.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/monitor.py --help -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 9-17 日报脚本与 9-18 workflow 未触碰 <!-- check: git diff --quiet -- scripts/watchlist_report.py src/structure_sentinel/services/watchlist_report.py .github/workflows/daily-report.yml -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch53`：待回填（见 §8.4；变异不写 `check`，按惯例不勾）

## 6. 回退方案

删 `services/alerting.py`、`scripts/monitor.py`、两个测试文件与样例报告；`mutmut_scope.py` 去 `batch53`；
`docs/task-cards/README.md` 去 9-22 行。

## 7. 使用方式（本卡交付后，供用户设置）

1. 环境变量（PowerShell 示例，值放你自己的用户环境变量，**不入库**）：
   `SMTP_HOST` / `SMTP_PORT`(465) / `SMTP_USER` / `SMTP_PASSWORD`（邮箱授权码）/ `MAIL_TO`（可用 `,` 分隔多个）；
2. 冒烟：`uv run python scripts/monitor.py --once --no-mail`（只跑一轮、打印事件、不发信）；
3. 常驻：`uv run python scripts/monitor.py --interval 180`（交易时段每 3 分钟一轮；闭市时各行由闸门标 `OUTSIDE_TRADING_HOURS`，不触发提醒）；
4. 每日总结继续由 9-18 的 GitHub Actions（23:30 UTC）出。

## 8. 修订记录与验收数据（实现期）

### 8.1 改动清单

- `src/structure_sentinel/services/alerting.py`（新，纯函数）：`MonitorRow` / `AlertEvent` / `ALERT_TIERS` /
  `parse_rows` / `tier_alerts` / `updated_state` / `render_email` / `parse_state` / `dump_state`；
- `scripts/monitor.py`（新）：`main(argv, *, run=…, send=…, clock=…, sleep=…, env=…)`、`run_cycle`、
  `run_report`（**子进程**跑 9-17 `watchlist_report.py --out-json`）、`smtp_config` / `send_mail`（`smtplib.SMTP_SSL`）/
  `SmtpConfig` / `ConfigError`；
- 测试：`tests/test_services_alerting.py`（**102 例**）+ `tests/test_monitor.py`（**33 例**）；
- `scripts/mutmut_scope.py`：新增 `batch53`；
- 文档：本卡 + `docs/evidence/card-9-22-realtime-monitor-email.md` + `docs/task-cards/README.md` 9-22 行 +
  `docs/reports/card-9-22-monitor-sample.md`。

### 8.2 验证数据

- 子集：`uv run pytest tests/test_services_alerting.py tests/test_monitor.py -q --no-cov` → **135 passed**；
- 全量：`uv run pytest -q` → **3265 passed / 分支覆盖 99.64%**；`services/alerting.py` **100%**（157 stmts / 50 branches）；
- `ruff check .` 0 error / `ruff format --check .` 通过 / `mypy .` 0 issue（247 files）/ `lint-imports` 11 kept；
- `uv run python scripts/monitor.py --help` → 可用（不触网）。

### 8.3 样例（`docs/reports/card-9-22-monitor-sample.md`）

- 模拟一次跃迁（`nvda` 首次 → `TRADE`）的邮件标题 / 正文逐字列出，与
  `tests/test_services_alerting.py::test_render_email_subject_and_body_verbatim` 同源（不连 SMTP、不发信）；
- `--no-mail` 一行输出 `[no-mail] [Structure_Sentinel] 触发提醒 1 条 · nvda`；
- 两轮复现「发信失败 → 次轮重发成功」见 `tests/test_monitor.py::test_run_cycle_mail_failure_keeps_event_for_next_round`。

### 8.4 变异 `batch53`（`services/alerting.py`）

- **首轮**：**320 变异体 / 279 killed / survived = 41**（39 个测试缺口 + 2 个等价）：
  - `detail` 文案未逐字断言（`parse_rows` / `_row` / `_text` / `_number` / `_texts` / `tier_alerts` 的每处
    `SnapshotValidationError`：`None` / `"XX…XX"` / 大小写翻转）→ 全部补 `excinfo.value.detail == …`；
  - `x__row__mutmut_80/95`：`error=error` 被替换成默认 `None` → 新增 `test_parse_rows_preserves_error_text`；
  - `x_tier_alerts__mutmut_1`：默认 `cooldown_minutes=0` → `1` → 新增 `test_tier_alerts_default_cooldown_is_disabled`；
  - `x_tier_alerts__mutmut_18/22/33`：`continue` → `break` → 三条「前面被跳过的行不能让循环提前结束」用例；
  - `x_tier_alerts__mutmut_24/25`：`cooldown_minutes > 0` → `>= 0` / `> 1` → 「0 分钟连未来时间戳也不压制」+
    「1 分钟冷却压住 30 秒前的提醒」；
  - `x__in_cooldown__mutmut_10`：`<` → `<=` → `test_tier_alerts_cooldown_boundary_is_exclusive`（正好等于冷却时长 → 已出冷却）；
  - `x__join__mutmut_4`：`", "` → `"XX, XX"` → `test_render_email_joins_multiple_gaps_and_notes`（多条缺口 / 备注）。
- **补测后复跑**：**320 变异体 / 318 killed / survived = 2**（`x_dump_state__mutmut_11` `ensure_ascii=False` → `None`
  等价；`x_updated_state__mutmut_7` `pop(x, None)` → `pop(x)` 等价）→ 按「等价变异体改结构」把 `updated_state` 改成
  `pending_instruments` 集合过滤 + 回填旧 tier，该变异体不再存在。
- **再复跑**（清 `mutants/`）：**317 变异体 / 316 killed / survived = 1**（仅 `ensure_ascii=None` 等价；
  同 9-14 §7.5 / 9-17 §7.5 / 9-19 §7.4 / 9-20 §7.4 前例）。

结论：本卡新代码**非等价幸存 = 0**。

### 8.5 实现期修正

1. **发信失败必须保得住事件（D / §1）**：原实现无论送达与否都把本轮 tier 写回 state，下一轮 `tier_alerts` 会因
   「同 tier」判未跃迁 ⇒ 事件被静默吞掉，与「不更新 `last_alert_at`（下轮重试，不丢事件）」矛盾。
   修法：`updated_state(prev_tiers, rows, events, *, now, last_alert_at=None, pending=())` —— 未送达事件
   **保留旧 tier**（首次跃迁则删键），下轮仍算跃迁；`run_cycle` 传入 `pending`。
   补 3 条 `updated_state` 用例 + `test_run_cycle_mail_failure_keeps_event_for_next_round`（两轮）。
2. **纯空白 `SMTP_PASSWORD` 视为缺项**：`password.strip()` 只用于缺项判定，真实密码**逐字保留**
   （`test_smtp_config_keeps_password_verbatim`）。
3. `PLR0913`：`run_cycle`（7 参数）/ `main`（6 参数）/ `updated_state`（6 参数）按仓库先例加
   `# noqa: PLR0913  # reason: …`（注入依赖便于单测逐项替身）。
