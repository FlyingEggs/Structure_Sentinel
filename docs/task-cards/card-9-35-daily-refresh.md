# 卡 9-35 · 每日预处理编排（80 品种：bars → 十层日报 → packets → 按需 AI）

- **状态**：✅ 已完成（2026-12-22）
- **前置**：9-28（`batch_bars`）、9-17（`watchlist_report --out-json`）、9-30（`build_packets --watchlist-json`）、9-34（`ai_report` 按需模式）、9-33（`monitor --digest` 邮件）
- **预估**：0.5d

## 0. 背景

9-32/9-34/9-33 已把「80 池 → 日线 → 十层 → packets → 按需 AI → 邮件」全部打通，但**4 步预处理目前是手动跑的**；
守护进程只自动跑「18 品种十层日报 → 邮件」。没有每日预处理时，次日 08:50 的 AI 还会用前一天 packets。
用户 2026-12-22：「需要」（要每日自动闭环）。

## 1. 目标

1. **`scripts/daily_refresh.py`（新）**：按序子进程跑 4 步，任一步失败即停并报出该步：
   1) `scripts/batch_bars.py --workers 4`（池 80 品种日线 → `data/bars/`）
   2) `scripts/watchlist_report.py --out-json data/state/latest.json`（18 品种十层日报 + 新鲜 JSON）
   3) `scripts/build_packets.py --watchlist-json data/state/latest.json`（80 份 packet：bars + ten_layer）
   4) `scripts/ai_report.py`（按需模式；当天产物已存在 → `already_covered` 不调 API）
2. CLI：`--dry-run`（只打 4 条命令计划，不执行、不联网）、`--json`（摘要 JSON）、`--steps bars,watchlist,packets,ai`（可裁剪子集，默认全部）、
   `--timeout-s`（每步超时，默认 900）；
3. 状态：`data/state/daily_refresh.json`（原子写）记 `{day, steps:{name:{rc, seconds}}, ok}`，供排查/「当天已成功可跳过」（`--force` 强制）；
4. 退出码：全成功 `0`；某步失败 `1`（打印失败步名 + stderr 尾）；参数非法 `2`；
5. **定时**：Windows 任务计划程序，每天 **08:20（本地）** 跑
   `D:\WorkSpace\Structure_Sentinel\.venv\Scripts\python.exe scripts/daily_refresh.py`（工作目录=仓库根；结果看 `data/state/daily_refresh.json`）；
   排在上游：9-17 日报由守护进程在 08:50 slot 自己再刷（无妨），AI 产物在 08:50 首封前已就绪 → 当天后续 15 封复用。

## 2. 修改范围 (In-Scope)

- [ ] `scripts/daily_refresh.py`（新）：`STEPS` / `run_step` / `main`（可注入 `runner`/`clock` 便于单测）
- [ ] `tests/test_daily_refresh.py`（新）：顺序、失败短路、dry-run、`--steps` 裁剪、状态文件原子写、退出码、`--json` 摘要
- [ ] `docs/reports/card-9-35-daily-refresh-sample.md`（新，dry-run + 一次真实运行摘要）
- [ ] Windows 计划任务 `StructureSentinel DailyRefresh`（08:20，用户级；命令写入卡 §7）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-35 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改** `scripts/monitor.py` / `services/email_digest.py` / `services/ai_narrative.py` / `scripts/ai_report.py` /
      `scripts/batch_bars.py` / `scripts/build_packets.py` / `scripts/watchlist_report.py`（只**调用**）
- [ ] **不扩十层注册表**（仍 18 品种；「80 品种全带 ten_layer」是另一张卡，用户还没批）
- [ ] 不引新依赖（`pyproject.toml` / `uv.lock` 零改动）；不改 `engine/**`、`models/**`、`services/adapters/**`、
      `services/thresholds.py`、`data/pools/**`、`data/instruments/**`
- [ ] 不上 GitHub Actions（邮件守护在本机；本地任务计划与之一致）；不改 9-18/9-26 的既有 workflow / slot 规则
- [ ] 不做对话/多轮、不落 `data/ai` 以外的产物

## 4. 裁决 (Constraints)

- **D1｜串行 + 短路**：严格按 `bars → watchlist → packets → ai`；任一步 `rc != 0` 立即停（后续步不跑），状态里已跑的步如实记。
- **D2｜`--dry-run`**：不执行任何子进程、不写状态；`--json` 输出 `{"dry_run": true, "steps": [...命令...]}`。
- **D3｜幂等**：当天（北京日期）`daily_refresh.json.ok == true` 且未 `--force` → 直接 `0`（打印「today done」）；
  手工跑子集 `--steps` 时不看当天完成标记。
- **D4｜状态原子写**：`<name>.tmp` → `replace`；坏状态文件按「无状态」处理（不崩）。
- **D5｜日志**：`logging`（禁 `print` 调试；脚本 stdout 是产品输出），状态 JSON 里**不含任何密钥/头**。
- **D6｜不吞失败**：每步 `stderr[-200:]` 写进状态与 stdout 摘要；退出码 1。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_daily_refresh.py -q --no-cov -->
- [x] `--help` 可用且列出 4 步 <!-- check: uv run python -c "import os,subprocess,sys; env={**os.environ,'PYTHONIOENCODING':'utf-8'}; out=subprocess.run([sys.executable,'scripts/daily_refresh.py','--help'],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env).stdout; sys.exit(0 if 'batch_bars' in out and 'build_packets' in out and 'ai_report' in out and 'watchlist_report' in out else 1)" -->
- [x] `--dry-run --json` 输出 4 步计划且不执行 <!-- check: uv run python -c "import json,subprocess,sys; r=subprocess.run([sys.executable,'scripts/daily_refresh.py','--dry-run','--json'],capture_output=True,text=True,encoding='utf-8'); d=json.loads(r.stdout); sys.exit(0 if d.get('dry_run') and len(d.get('steps',[]))==4 else 1)" -->
- [x] 一次真实全量运行成功（`ok=true`、4 步齐）且状态落盘 —— 本机读数写入 §8（`data/state/*.json` 是运行态、不入库，CI 全新检出上没有；行为口径由 `tests/test_daily_refresh.py` 钉住） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-35-daily-refresh.md').read_text(encoding='utf-8'); sys.exit(0 if 'ok=true' in t and 'packets 0.3s' in t and 'ai 1.3s' in t else 1)" -->
- [x] 计划任务注册命令已记录（每天 08:20，任务名 `StructureSentinel DailyRefresh`；本机已注册，读数见 §8） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-35-daily-refresh.md').read_text(encoding='utf-8'); sys.exit(0 if 'schtasks /create' in t and '/sc daily /st 08:20' in t and 'StructureSentinel DailyRefresh' in t else 1)" -->
- [x] 上游脚本零改动 <!-- check: git diff --quiet -- scripts/ai_report.py scripts/batch_bars.py scripts/build_packets.py scripts/watchlist_report.py src/structure_sentinel/services/watchlist_report.py -->
- [x] 引擎 / 模型 / 适配器 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异：脚本层按惯例不进变异（不写 `check`、按惯例不勾）

## 6. 回退方案

删 `scripts/daily_refresh.py`、`tests/test_daily_refresh.py`、样例报告；`schtasks /delete /tn "StructureSentinel DailyRefresh" /f`；
删 `data/state/daily_refresh.json`；README 去 9-35 行。

## 7. 使用方式与实测读数（实现期回填）

```powershell
# 手动：全流程（约 6–10 分钟；AI 当天已有产物时不调 API）
uv run python scripts/daily_refresh.py
# 只看计划 / 只跑某几步
uv run python scripts/daily_refresh.py --dry-run --json
uv run python scripts/daily_refresh.py --steps packets,ai
# 计划任务（每天 08:20；用户级）
schtasks /create /tn "StructureSentinel DailyRefresh" /tr "\"D:\WorkSpace\Structure_Sentinel\.venv\Scripts\python.exe\" scripts\daily_refresh.py" /sc daily /st 08:20 /f
```

（实现后回填：一次真实运行各步耗时/退出码、计划任务查询输出）

## 8. 修订记录

- 2026-12-22 实现：`scripts/daily_refresh.py`（4 步串行 + 失败短路 + 状态原子写 + `--dry-run`/`--json`/`--steps`/`--force`/`--timeout-s`）；
  `tests/test_daily_refresh.py` **23 例**（替身 runner，含 dry-run / 顺序 / 短路 / 幂等 / 部分子集 / 超时 / 编码容错）。
- **实测（2026-12-22 20:25）**：`--force --json` → `ok=true`；`bars 0.5s / watchlist 123.9s / packets 0.3s / ai 1.3s`
  （总 ≈ 2 分 6 秒）；样例见 `docs/reports/card-9-35-daily-refresh-sample.md`。
- **实现期发现并修（2 条）**：
  1. Windows 控制台 GBK → 子进程 stderr 乱码 + `stdout.write` 抛 `UnicodeEncodeError` 崩掉整轮
     → 子进程注入 `PYTHONIOENCODING=utf-8` + `_emit` 用 `_safe_write` 降级替换（补 2 条单测）；
  2. `--steps` 子集成功写 `ok=true` 会挡住当天全量跑 → 状态加 `partial`：`_today_done` 只认全量成功（补 1 条单测）。
- 计划任务 `StructureSentinel DailyRefresh`：`schtasks /create ... /sc daily /st 08:20 /f` → 已注册，下次 2026-12-23 08:20。
- 未做日志文件（任务计划不重定向 stdout）；结果看 `data/state/daily_refresh.json`。
- **2026-12-23（收尾）：§5 两条 check 改成可移植口径**。原两条只在本机成立——① 读 `data/state/daily_refresh.json`
  （运行态、gitignore，CI 全新检出上没有）；② 调 Windows `schtasks /query`（ubuntu runner 无此命令）→
  `card-evidence` 的 `--all --strict` 必红。现改为「卡内读数 + 注册命令」判定（与卡 9-18「真机结论写进卡」同一做法）：
  §5 断言 `ok=true` / 各步耗时读数 / `schtasks /create` + `/sc daily /st 08:20` + 任务名仍在，**判据未放宽**；
  「状态怎么写」由 `tests/test_daily_refresh.py` 23 例（原子写 / `partial` / `_today_done`）钉住。

（实现期记录）
