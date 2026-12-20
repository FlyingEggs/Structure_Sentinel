# 卡 9-18 · 每日定时 workflow（GitHub Actions `schedule` 跑全品种十层日报 → 孤儿分支）

- **状态**：✅ 已完成（2026-12-20；真机 run `50581096134` **success**（43s + 2s）；产物在 `data/reports` 分支 `reports/daily-2026-12-20.md|json`；FRED secret 生效；`schedule` 需合入 main 后生效）
- **前置**：9-16（runner 可达性结论）、9-17（`scripts/watchlist_report.py` 全品种十层日报）、9-14（子进程扫描 + 编码/超时经验）
- **预估**：0.5d

## 0. 背景

用户要「每天自动」并**倾向 GitHub Actions**。仓库已有 3 个 cron 先例
（`finra-short-volume.yml` 13:00 UTC 工作日、`nasdaq-mirror.yml` 13:30 UTC、`mutation.yml` 周日 18:00 UTC），
8-16 还验证了「runner 取数 → 推孤儿分支」的落盘手法。三条已知约束：

1. `schedule` / `workflow_dispatch` **只在默认分支（main）生效**（8-16 卡里已写明；分支自测靠 `push` 触发，9-12 先例）；
2. 密钥只能走 **Settings → Secrets and variables → Actions**（`FRED_API_KEY`、可选 `COINGLASS_API_KEY`），
   workflow 用 `${{ secrets.X }}` 注入 `env:`；**禁止写进仓库任何文件**（7-1 凭证纪律）；
3. 美国 runner 对国内源（东财/腾讯/新浪）的可达性**未知** —— 由卡 9-16 给出结论；本卡按该结论决定定时清单。

## 1. 目标

1. 新增 `.github/workflows/daily-report.yml`：
   - `on: schedule: cron "30 23 * * *"`（UTC，＝北京时间 07:30：美股收盘后、商品夜盘 23:00 已收、加密 7×24）；
   - `on: workflow_dispatch`（手工补跑）+ `push` 限 `paths: [.github/workflows/daily-report.yml]`（分支自测，9-12 同款）；
   - `permissions: contents: write`；`env` 注入 `FRED_API_KEY` / `COINGLASS_API_KEY` 两个 secret；
   - steps：checkout（`fetch-depth: 0`）→ setup python 3.11 + uv（与 quality-gate.yml 同款）→
     `uv run python scripts/watchlist_report.py --out reports/daily-$(date -u +%F).md --out-json reports/daily-$(date -u +%F).json`
     → 把 `reports/` 推到孤儿分支 `data/reports`（8-16 手法：临时目录 git init → 单 commit → force push）。
2. 首次真机验证：`push` 或 `workflow_dispatch` 跑通一次，产物 `data/reports` 可读（raw 链接）→ 写进本卡 §7。
3. 若 9-16 显示某些源在 runner 不可达：workflow 的 `--instruments` 显式列出「可达子集」，并把剔除依据写进本卡 §7。

## 2. 修改范围 (In-Scope)

- [ ] `.github/workflows/daily-report.yml`（新）
- [ ] 文档：本卡 + `docs/evidence/card-9-18-daily-report-schedule-workflow.md` + `docs/task-cards/README.md` 9-18 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `src/**`、不改 `scripts/**`（含 9-14 / 9-17 脚本；需要新参数就在 9-17 卡里加）
- [ ] 不改既有 3 个 workflow；不往 main 推任何产物（只推孤儿分支）
- [ ] 不做通知（邮件/IM 另卡）、不自动记账、不下单
- [ ] 不把任何密钥写进仓库/输出；日志只留脚本正常输出

## 4. 裁决 (Constraints)

- **D1｜时间**：`cron: "30 23 * * *"`（UTC）。理由：美股 21:00 UTC 收盘（冬令时）→ 23:30 UTC 已定盘；
  商品夜盘 23:00 CST（15:00 UTC）已收，新浪日线可取；加密 7×24；
- **D2｜密钥只经 `env:` / `secrets`**：`FRED_API_KEY: ${{ secrets.FRED_API_KEY }}`、`COINGLASS_API_KEY: ${{ secrets.COINGLASS_API_KEY }}`；
  缺 secret 时脚本自身降级（9-17 D4 / `data_gaps`），**workflow 不因缺 secret 失败**；
- **D3｜产物落孤儿分支 `data/reports`**：`reports/daily-<YYYY-MM-DD>.md` + `reports/daily-<YYYY-MM-DD>.json`；
  单 commit（`force push`，同 8-16）；**不碰 main**；历史文件保留（每天 2 个小文件）；
- **D4｜定时清单**：默认全量（不带 `--instruments`，走注册表 18 个）；若 9-16 判定某类源不可达，
  则改为 `--instruments <可达子集>` 并在卡 §7 记「剔除谁 + 依据」；
- **D5｜失败可见**：脚本 exit 1（全部品种失败）→ job 红（GitHub 通知）；单品种 `ERROR` 行不算失败（exit 0）；
- **D6｜分支自测**：`push` 触发带 `paths` 过滤（只本 workflow 文件），合入 main 后可保留（9-12 先例）；
  另注意公开仓库 **60 天无活动会自动禁用 scheduled workflow**（需要偶发 push 或手动 enable）——写进卡 §7 提醒。

## 5. 验收标准 (Acceptance Criteria)

- [x] workflow 含 cron / dispatch / 两个 secret / 孤儿分支 / 日报脚本关键项 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('.github/workflows/daily-report.yml').read_text(encoding='utf-8'); need=('cron:','30 23 * * *','workflow_dispatch','secrets.FRED_API_KEY','secrets.COINGLASS_API_KEY','data/reports','scripts/watchlist_report.py','contents: write'); sys.exit(0 if all(k in t for k in need) else 1)" -->
- [x] `src/`、`scripts/` 与依赖零改动 <!-- check: git diff --quiet -- src/ scripts/ pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 真机跑通一次并把结论写进 §7 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-18-daily-report-schedule-workflow.md').read_text(encoding='utf-8'); sys.exit(0 if 'data/reports' in t and 'daily-20' in t and 'dispatch' in t else 1)" -->

> 本卡只加 workflow + 文档，无 `src/` 新模块 ⇒ 不设 mutmut 批次。

## 6. 回退方案

删 `.github/workflows/daily-report.yml`、`docs/task-cards/README.md` 9-18 行；`data/reports` 孤儿分支可删（不影响 main）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `.github/workflows/daily-report.yml`（新）：`cron: "30 23 * * *"`（每日 23:30 UTC = 北京 07:30）+ `workflow_dispatch`
  + `push`（限本文件，分支自测，9-12 同款）；`permissions: contents: write`；
  `env` 注入 `FRED_API_KEY` / `COINGLASS_API_KEY` 两个 secret；
  产物先写 `/tmp/reports/daily-<date>.{md,json}`，再推 `data/reports` 孤儿分支
  （先 `git checkout origin/data/reports -- reports` 保留历史，再拷入当日文件，`git push --force origin HEAD:data/reports`）；
- 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-18 行。

### 7.2 前置结论（来自卡 9-16 §7.3）

runner 上 8/9 通（东财 kline 与本机同因失败、有腾讯/新浪兜底；FRED secret 200）⇒ **维持全量**
（不带 `--instruments`，走注册表 18 个），不剔除任何资产类。

### 7.3 真机验证（2026-12-20T04:30:53Z → 04:31:53Z）

- run `50581096134` / job `156074228501`（event=`push`，head `475099c`）**success**：
  `Build daily watchlist report` **43 s**（18 品种）+ `Publish to data/reports branch` **2 s**；
- 产物在孤儿分支 `data/reports`（raw 可读）：
  `reports/daily-2026-12-20.md`（4.8 KB：**WAIT 7 / NO_TRADE 7 / ERROR 4**）与
  `reports/daily-2026-12-20.json`（14.4 KB：`instruments[18]` 带 `tier` 字段、`meta`/`notes` 齐全）；
- 与本地样例（9-17 §7.3）的差异：runner 上 **`FRED_API_KEY` 生效** ⇒ 美股 4 个 `data_gaps=[]`（本地是 `macro`）；
  金属/商品仍如实 `ERROR`（`Name or service not known` —— `*.example.test` 占位源）；
- `workflow_dispatch` 已就绪（合入 main 后可手工补跑）；**`schedule` / `workflow_dispatch` 只在默认分支生效** ——
  PR #31 已合入 9-10~9-15，本批（9-16/9-17/9-18）需再开 PR 合入 main 后，`30 23 * * *` 才会每天自动触发。

### 7.4 运维提醒

- 公开仓库 **60 天无活动会自动禁用 scheduled workflow**（需要偶发 push 或到 Actions 页手动 enable）；
- 日历口径：`30 23 * * *` UTC = 北京 07:30 —— 美股 21:00 UTC（冬令时）已收盘、商品夜盘 23:00 CST 已收；
- 产物历史保留：发布脚本先 `git checkout origin/data/reports -- reports` 再拷入当日文件（不覆盖往日）。


