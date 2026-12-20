# 卡 9-26 · 十层分析定时邮件（工作日 08:50 起每小时、0 点后停；本机常驻）

- **状态**：✅ 已完成（2026-12-20；`services/email_digest.py` 155 stmts / 42 branches **100%** + `scripts/monitor.py --digest`（工作日 08:50 起每小时、0 点后停）；样例 `docs/reports/card-9-26-digest-sample.md`；全量 **3629 passed / 99.62%**；`batch57` 361:0）
- **前置**：9-17（`scripts/watchlist_report.py --out-json` 十层日报）、9-22（`scripts/monitor.py` + SMTP 先例）、9-15（波段命中）
- **预估**：0.5–1d

## 0. 背景（用户 2026-12-20 的诉求）

> 就是提示系统，我人工来判断。不说什么波段行情了，就 10 层品种分析的情况，邮件发给我吧。
> 实时的选 B（本机 monitor），频率时段：周一至周五早上 8 点 50 分析一波发一波邮件，
> 此后每隔 1 个小时分析一波发送一波邮件。晚上 12 点后停止。

现状（9-22 / 9-18 交付后）：

- `scripts/monitor.py` 只在 **tier 跃迁到 `TRADE` / `NEED_CONFIRM`** 时发信；`WAIT / NO_TRADE / ERROR` 一律不发 →
  「18 个品种全是 WAIT」的那天，邮箱是空的；
- 9-18 的 `.github/workflows/daily-report.yml` 只是把 `daily-*.md/json` 推到 `data/reports` 分支，**不发邮件**；
- 所以「按时段把十层分析发到邮箱」目前做不到 → 本卡补上（**用户已选 B：本机常驻，不动 workflow**）。

## 1. 目标

1. 新增 `src/structure_sentinel/services/email_digest.py`（**纯函数、零 I/O**）：
   - `parse_report(payload)`：9-17 `--out-json` 的 JSON → `InstrumentRow` 元组（**不重算任何指标**；坏形状报错）；
   - `tier_counts(rows)`：五档有序计数（`TRADE / NEED_CONFIRM / WAIT / NO_TRADE / ERROR`）；
   - `render_digest(rows, *, now)`：`(subject, body)` —— 概览 + 重点档逐条 + 其余一行 + `WATCHLIST_NOTES` 免责；
   - 时段调度：`slot_of(now)` / `next_slot(now)` / `should_fire(now, last_slot)` + `parse_digest_state` / `dump_digest_state`；
2. `scripts/monitor.py` 扩展 `--digest`（**不新建脚本**）：每轮 = 子进程跑 9-17 日报 → `parse_report` →
   `render_digest` → `send_mail`；调度按下方 D1；同一 slot 只发一次（`<state-dir>/digest_state.json`）；
3. 把时段口径写进 §7（怎么设邮箱、怎么常驻、怎么自测）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/email_digest.py`（新，纯函数）：`CST`（UTC+8）/ `SLOT_MINUTE` / `FIRST_SLOT_HOUR` /
  `LAST_SLOT_HOUR` / `ACTIVE_WEEKDAYS` / `TIERS` / `parse_report` / `tier_counts` / `render_digest` /
  `slot_of` / `next_slot` / `should_fire` / `parse_digest_state` / `dump_digest_state`
- [ ] `scripts/monitor.py`（改）：`--digest` 开关 + `run_digest_round(...)` + `_digest_main(...)` +
  `DIGEST_STATE_FILE` / `_read_last_slot` / `_write_last_slot`（**默认模式（tier 跃迁）逐字不变**）
- [ ] `tests/test_services_email_digest.py`（新）：`parse_report` 正常 / 坏形状、`tier_counts`、`render_digest` 逐字、
  `slot_of` / `next_slot` / `should_fire` 时段边界、`digest_state` 往返；
- [ ] `tests/test_monitor.py`（扩）：`--digest --once --no-mail` 冒烟、缺 SMTP env 退出码 2、
  发送成功记 slot / 同 slot 不重发 / 睡到下一 slot、子进程失败 / 坏 JSON / 发信失败都不记 slot；
- [ ] `scripts/mutmut_scope.py`：新增 `batch57`（`email_digest.py` + 两个测试文件）；
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-26 行 + 样例 `docs/reports/card-9-26-digest-sample.md`。

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `.github/workflows/daily-report.yml`（用户选 B：本机常驻，不上 Actions）；不改 `scripts/watchlist_report.py`、
  `services/watchlist_report.py`、`services/alerting.py`（**tier 跃迁提醒逐字不变**）；
- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`；
- [ ] 不做波段命中触发（用户明确「不说什么波段行情了」；波段命中只作为报告里的一行文字）；
- [ ] 不做 HTML 邮件 / 附件 / 重试队列 / 多收件人分批；不新增凭据（复用 9-22 的 6 个环境变量）；
- [ ] 不把任何邮箱/授权码/状态文件写进仓库（`data/state/*.json` 属运行态）。

## 4. 裁决 (Constraints)

- **D1｜时段（UTC+8）**：**周一至周五**；**08:50 起每小时整点的 50 分** → 08:50、09:50、…、23:50（每天 **16** 个 slot）；
  00:00–08:49 与周六/周日不发。时区固定 `timezone(timedelta(hours=8))`（中国无夏令时；**不用 `zoneinfo`**，
  Windows 缺 tzdata 会炸）；
- **D2｜`slot_of(now)`**：now 落在某个 slot 的**同一分钟** → 返回该 slot 起点（秒=0、CST）；否则 `None`；
  `next_slot(now)` = **严格晚于** now 的下一个 slot 起点（周五 23:50 之后 = 下周一 08:50）；
  `should_fire(now, last_slot)` = `slot_of(now)` 非空且 `slot.isoformat() != last_slot`；
- **D3｜输入解析**：`parse_report` 读 9-17 `--out-json` 的 `instruments[]` 折成 `InstrumentRow`（**复用 9-17 的数据结构**，
  不落盘、不重算）；`instrument` 必须是非空字符串，`asset_class` / `symbol` / `decision` / `direction` /
  `gate_status` / `gate_reason` 缺 → `-`，数值缺 → `None`，list 缺 → `()`；形状错 → `SnapshotValidationError`（不静默跳过）；
  **tier 不信 JSON 里的 `tier` 字段**，一律用 9-17 `tier_of(row)` 重算（唯一事实来源）；
- **D4｜邮件口径**：标题 `[Structure_Sentinel] 十层分析 {北京 YYYY-MM-DD HH:MM}（北京）· TRADE a / NEED_CONFIRM b / WAIT c /
  NO_TRADE d / ERROR e`；正文 = 概览 + 重点档（`TRADE` / `NEED_CONFIRM` / `WAIT`）逐条（理由 / 价位 / R:R 与幅度 /
  仓位·杠杆·置信度 / 闸门 / 缺失层 / 波段命中 / 备注）+ 其余（`NO_TRADE` / `ERROR`）一行 + 固定免责 `WATCHLIST_NOTES`；
  纯文本、单封；标题与正文都带北京时间与 UTC 生成时间；
- **D5｜调度与去重（`--digest`）**：每轮跑完且**发送成功**才写 `digest_state.json`（`{"version": 1, "last_slot": iso}`，
  原子写）；同一 slot 不重发（进程重启也不重发）；成功后 **sleep 到 `next_slot`**；失败（子进程失败 / 坏 JSON / 发信失败）
  **不记 slot**，短睡 `--interval` 秒后重试（醒来仍在窗口内就立刻重试，已过窗口就等下一 slot）；
- **D6｜`--once` / `--no-mail` / 退出码**：`--once` 立刻跑一轮（**不看时间窗**，冒烟用）；`--max-rounds N` = 发满 N 封后退出；
  `--no-mail` 只把 `[no-mail] {subject}` 打到 stdout、不读 SMTP 环境变量、不写 slot；退出码沿用 9-22：
  `0` 正常 / `1` 全部轮失败 / `2` 参数或 SMTP 配置非法；
- **D7｜SMTP 逐字复用 9-22**：`monitor.smtp_config` / `send_mail`（`SMTP_SSL` 465、`timeout=30s`、密码只在内存、
  日志/异常 `type(exc).__name__` 兜底不打印密码）；**默认模式（无 `--digest`）行为逐字不变**。

## 5. 验收标准 (Acceptance Criteria)

- [x] 纯函数层 + 监控编排单测通过 <!-- check: uv run pytest tests/test_services_email_digest.py tests/test_monitor.py -q --no-cov -->
- [x] 脚本 `--help` 含 `--digest` <!-- check: uv run python -c "import os,subprocess,sys; env={**os.environ,'PYTHONIOENCODING':'utf-8'}; out=subprocess.run([sys.executable,'scripts/monitor.py','--help'],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env).stdout; sys.exit(0 if '--digest' in out else 1)" -->
- [x] 时段/样例写入本卡 §8 且样例已归档 <!-- check: uv run python -c "import pathlib,sys; c=pathlib.Path('docs/task-cards/card-9-26-daily-digest-email.md').read_text(encoding='utf-8'); r=pathlib.Path('docs/reports/card-9-26-digest-sample.md'); sys.exit(0 if '--digest' in c and '08:50' in c and r.exists() else 1)" -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 9-22 的跃迁提醒与 9-17/9-18 未触碰 <!-- check: git diff --quiet -- src/structure_sentinel/services/alerting.py scripts/watchlist_report.py src/structure_sentinel/services/watchlist_report.py .github/workflows/daily-report.yml -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch57`：survived = 0（或全部等价并逐条记录；变异不写 `check`，按惯例不勾）

## 6. 回退方案

删 `services/email_digest.py`、`tests/test_services_email_digest.py` 与样例报告；`scripts/monitor.py` 去掉 `--digest` 分支与
`run_digest_round` / `_digest_main` / `DIGEST_STATE_FILE`；`tests/test_monitor.py` 去掉对应用例；
`mutmut_scope.py` 去 `batch57`；`docs/task-cards/README.md` 去 9-26 行。

## 7. 使用方式（本卡交付后，供用户设置）

1. 环境变量（同 9-22；**不入库**，写进自己的用户环境变量后新开终端）：
   `SMTP_HOST`（如 `smtp.qq.com`）/ `SMTP_PORT`（465，SSL）/ `SMTP_USER` / `SMTP_PASSWORD`（授权码）/
   `SMTP_FROM`（缺省 = `SMTP_USER`）/ `MAIL_TO`（可 `,` 分隔多个）；
2. 冒烟（不发信、不看时间窗）：`uv run python scripts/monitor.py --digest --once --no-mail`
   → 打印 `[no-mail] [Structure_Sentinel] 十层分析 …`；
3. 发一封试水（真实发信）：`uv run python scripts/monitor.py --digest --once`；
4. 常驻（工作日 08:50–23:50 每小时一封，0 点后不发）：
   `uv run python scripts/monitor.py --digest`（可配合 Windows 任务计划程序：登录时启动 / 失败重启）；
5. 关掉终端即停；状态在 `data/state/digest_state.json`（同一 slot 不重发），删掉它等于「允许本 slot 重发」。

## 8. 修订记录与验收数据（实现期）

### 8.1 改动清单

- `src/structure_sentinel/services/email_digest.py`（新，纯函数）：`CST_OFFSET` / `CST` / `SLOT_MINUTE` /
  `FIRST_SLOT_HOUR` / `LAST_SLOT_HOUR` / `ACTIVE_WEEKDAYS` / `TIERS` / `parse_report` / `tier_counts` /
  `render_digest` / `slot_of` / `next_slot` / `should_fire` / `parse_digest_state` / `dump_digest_state`，
  内部 `_beijing(now)` = `astimezone(UTC) + 8h`（**固定偏移，不依赖机器本地时区**）；
- `scripts/monitor.py`（改）：`--digest` + `run_digest_round(...)` + `_digest_main(...)` + `DIGEST_STATE_FILE` /
  `_read_last_slot` / `_write_last_slot` / `_seconds_until_next_slot`（**默认 tier 跃迁模式逐字不变**）；
- 测试：`tests/test_services_email_digest.py`（**105 例**）、`tests/test_monitor.py`（33 → **45 例**）；
- `scripts/mutmut_scope.py`：新增 `batch57`（`email_digest.py` + 两个测试文件）；
- 文档：本卡 + `docs/evidence/card-9-26-daily-digest-email.md` + `docs/task-cards/README.md` 9-26 行 +
  样例 `docs/reports/card-9-26-digest-sample.md`。

### 8.2 验证数据

- 子集：`uv run pytest tests/test_services_email_digest.py tests/test_monitor.py -q --no-cov` → **150 passed**；
- 全量：`uv run pytest -q --cov-report=json` → **3629 passed / 99.62%**（分支门槛 97%）；
  `services/email_digest.py` **100%**（155 stmts / 42 branches）；
- `uv run ruff check .` → All checks passed；`uv run ruff format --check .` → 450 files already formatted；
  `uv run mypy .` → Success: no issues found in 263 source files；
  `uv run lint-imports` → 116 files / 369 dependencies / 11 contracts kept / 0 broken；
  `scripts/coverage_guard.py`（逐文件 ≥90%）与 `scripts/diff_coverage.py`（改动行 ≥95%）均退出码 0。

### 8.3 样例与冒烟

- 样例：`docs/reports/card-9-26-digest-sample.md`（标题 + 正文逐字；时段口径表）；
- `uv run python scripts/monitor.py --digest --once --no-mail` →
  `[no-mail] [Structure_Sentinel] 十层分析 2026-12-21 08:50（北京）· TRADE 1 / NEED_CONFIRM 0 / WAIT 0 / NO_TRADE 0 / ERROR 0`；
- 时段（北京）：周一至周五 `08:50 / 09:50 / … / 23:50`（16 个 slot）；`00:00–08:49` 与周末不发；
  同一 slot 只发一次（`data/state/digest_state.json`）；发信/取数失败不记 slot，短睡 `--interval` 后重试。

### 8.4 变异 `batch57`（`services/email_digest.py` + 两个测试文件）

- **第 1 跑**：361 变异体 / **survived = 15**（另 2 个 timeout）：
  - `astimezone(CST)` → `astimezone(None)`（4 个）：`None` = 机器本地时区，**本机正好 UTC+8** 才“等价”
    → 改成 `_beijing(now) = astimezone(UTC) + 8h`（固定偏移，换机器也一样）；
  - `_price(None)` / `_pct(None)` 的 `DASH if …` 被改成恒取 else（2 个）→ 补「重点档数值全缺 → 全渲染 `-`」用例；
  - `replace(second=0, microsecond=0)` 丢 `microsecond`（2 个）→ 补带微秒的 `slot_of` / `next_slot` 用例；
  - `dump_digest_state` 的 `indent` / `sort_keys` / 丢参（6 个）→ 逐字断言 JSON 文本；
  - timeout（2 个）：`next_slot` 的 `minute=SLOT_MINUTE` 被丢 / `_is_slot_start` 的 `minute !=` 反转 → 死循环，
    15s 超时判死（**不是幸存**）。
- **第 2 跑**：364 变异体 / **survived = 3**（另 1 timeout）：全是 `ensure_ascii` 的等价体
  （状态里只有 ASCII 的 ISO 时间戳：`None` / 丢参 / `True` 输出逐字节相同）→ 实现里**不设** `ensure_ascii`，
  直接去掉这 3 个永远等价的变异体（不再写“等价豁免”）；
- **第 3 跑**：361 变异体 / **survived = 0**（1 timeout：`minute=SLOT_MINUTE` 被丢导致死循环，超时判死）。

结论：本卡新代码**非等价幸存 = 0**。

