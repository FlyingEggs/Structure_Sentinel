# 卡 9-33 · 邮件汇总改版（先总结 → 逐品种详情 → 虚线分隔）+ AI 叙事段接入 + AI 调用降频

- **状态**：✅ 已完成（2026-12-22）
- **前置**：9-26（digest 邮件骨架）、9-27（逐层留痕 + 参考模型）、9-31（AI 叙事产物 `data/ai/<as_of>.json`）、9-32（池缩容）、**9-34（AI 分级触发：规则概览表 + 重点 + 跨品种 + skipped 计数）**
- **预估**：1d

## 0. 背景（用户 2026-12-22 拍板）

1. 邮件要点：**先说总结**（多少品种满足入场、多少待观察、分别是哪些）→ 下面**逐品种分析详情**，**品种之间用虚线隔开**；
2. 把 9-31 的 AI 叙事段接进这封邮件（9-31 §3 明写「接进邮件是 9-32/后续」的事）；
3. **降低 AI 调用频率**：现在 digest 每小时一封（16 轮/工作日）× 每轮 5 次调用 = 80 次/天 → 改**每自然日最多 1 轮**（≤5 次/天）。

> 用户 2026-12-22 二次确认：
> - 「邮件里的品种范围」这条**先不动** → 邮件的十层逐品种分析**仍是 9-17 注册表 18 个**（AI 段覆盖池 80 个，两者数量不同是预期）；
> - 「AI 调用频率」按**做波段**的实际节奏定 → 采 **§4-D4 / §7 的推荐：每交易日 1 次 @ 北京 08:50**。

## 1. 目标

1. `email_digest.render_digest` 改版（纯函数）：
   - **一、总结**：「入场（TRADE）N 个：a、b…」「待观察（NEED_CONFIRM / WAIT）M 个：…」+ `不满足（NO_TRADE）K 个` / `异常（ERROR）J 个` 计数；
   - **二、逐品种详情**：按 tier 顺序（TRADE → NEED_CONFIRM → WAIT → NO_TRADE → ERROR）逐品种一块（沿用 9-26/9-27 的卡片字段），
     **块与块之间用虚线 `- - - - - - - - - - - - - - - - - - - -`（40 个字符）分隔**；
   - **三、AI 叙事（DeepSeek）**：只**读** `data/ai/<北京日期>.json`——概览（按 priority 取前 10 条）+ 重点逐条（verdict/thesis/trigger/
     invalidation/levels/confidence）+ 跨品种 3–5 条 + 校验问题条数；缺失/坏文件 → 一行说明，**不阻断发信**；
   - **四、口径与免责**：沿用 9-17 `WATCHLIST_NOTES` + `MODEL_DISCLAIMER` + 新增一句「AI 只在 packet 数据内叙事」。
2. `scripts/monitor.py --digest`：每轮先看 `data/ai/<北京日期>.json` 在不在——**在就复用，不在才子进程调一次
   `scripts/ai_report.py --out data/ai/<北京日期>.json`**；`--ai-force` 强制重跑；`--no-ai` 关闭整段（不调用、不读）。
3. 单测 + 样例（`docs/reports/card-9-33-digest-sample.md`）+ 复跑变异 `batch57`（`email_digest.py`）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/email_digest.py`：`DIGEST_SEPARATOR` / `ENTRY_TIER` / `WATCH_TIERS`、
      `render_summary_block`、`render_ai_block`、`parse_ai_result`、`render_digest(rows, *, now, ai=None)` 重排
- [ ] `scripts/monitor.py`：`run_digest_round` 增 `ai_path` / `ai_run` 注入 + 当天缓存判断；`--no-ai` / `--ai-force` 参数
- [ ] `tests/test_services_email_digest.py`、`tests/test_monitor.py`：总结计数与点名、虚线分隔、AI 段渲染、缓存命中不调用、
      坏 AI 文件/无 key 不阻断发信
- [ ] `docs/reports/card-9-33-digest-sample.md`（新，含总结 / 虚线 / AI 段）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-33 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不扩十层扫描范围**：邮件里「品种」仍是 9-17 注册表（`watchlist_report.py` 的 18 个），**不把池 80 塞进十层扫描**
- [ ] 不改 9-31 交付物：`ai_narrative.py` / `sources/deepseek.py` / `scripts/ai_report.py`（只**读**产物 / 调它的 CLI）
- [ ] 不改 9-22 `alerting.py`（tier 跃迁提醒）与 `send_mail` / `smtp_config`；不改发送时段（仍 08:50–23:50 每小时）与 `should_fire` 去重
- [ ] 不改 `engine/**`、`models/**`、`services/adapters/**`、`services/thresholds.py`、`pyproject.toml`、`uv.lock`
- [ ] 不改 9-17 `watchlist_report.py` / `services/watchlist_report.py`（`tier_of` 仍是唯一事实来源）
- [ ] 不做 AI 对话/多轮/RAG；不把 key 写进仓库/日志/邮件/异常文案

## 4. 裁决 (Constraints)

- **D1｜口径（写死）**：「**入场**」= `tier_of(row) == TRADE`；「**待观察**」= `NEED_CONFIRM` **或** `WAIT`；
  `NO_TRADE` / `ERROR` 在总结里只给数字。总结点名时按 tier 顺序 + 注册表顺序，符号用 `instrument（asset_class · symbol）`。
- **D2｜虚线**：`DIGEST_SEPARATOR = "- " * 20`（去掉尾空格后 39 字符，视觉即 40 列虚线）；**只在品种详情块之间**出现（块前不加、最后一块后不加）。
- **D3｜AI 段内容（按 9-34 口径）**：**规则概览表**（全品种一行：symbol / tier / decision / last_close / change_pct /
  data_gaps，0 token，确定性）+ **重点**（按 `focus.items` 逐条 6 行：verdict / thesis / trigger / invalidation /
  levels / confidence）+ **跨品种**（逐条）+ **跳过计数**（「N 个品种数据缺失，未送 AI」）+ 校验问题条数（+ 前 3 条）；
  `called=0` 时写「今日无重点品种，AI 未调用」。
- **D4｜降频（核心，用户 2026-12-22 定调「做波段」）**：缓存键 = **北京日期**（`data/ai/<YYYY-MM-DD>.json`）；
  digest 每轮先查文件存在 → **存在即复用、不调 API**；不存在才调一次 `ai_report.py`（内部 1 概览 + ≤3 重点 + 1 跨品种 = **≤5 次**）；
  `--ai-force` 强制重跑。**推荐频率 = 每个交易日 1 次，落在北京 08:50 的首封 digest**（理由见 §7）：
  此时美股日线（北京 05:00 收完，冬令时）、商品夜盘（约 02:30 收）、加密日线（UTC 00:00 = 北京 08:00 切日）**都齐**；
  当天其余 15 封邮件复用同一份产物 → **每天 ≤1 轮 ≤5 次**（原 80 次/天，**-94%**）。周末不生成（digest 本就只工作日发）。
- **D5｜失败语义**：AI 调用失败 / 无 `DEEPSEEK_API_KEY` / 产物坏 → AI 段写一行原因（含异常类名，不含 key），
  **十层邮件照发、slot 照记**（退出码语义不变）；`--no-ai` 时整段显示「（AI 叙事已关闭）」。
- **D6｜开关默认**：`--digest` 默认**尝试** AI（有 key 才调）；无 key 时 AI 段写「未配置 DEEPSEEK_API_KEY（跳过）」，不报错。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_services_email_digest.py tests/test_monitor.py -q --no-cov -->
- [x] `--help` 含 `--no-ai` / `--ai-force` <!-- check: uv run python -c "import os,subprocess,sys; env={**os.environ,'PYTHONIOENCODING':'utf-8'}; out=subprocess.run([sys.executable,'scripts/monitor.py','--help'],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env).stdout; sys.exit(0 if '--no-ai' in out and '--ai-force' in out else 1)" -->
- [x] 样例归档：先总结、再逐品种、虚线分隔、含 AI 段 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-33-digest-sample.md').read_text(encoding='utf-8'); sys.exit(0 if '- - - - -' in t and t.index('一、总结') < t.index('二、逐品种') < t.index('三、AI 叙事') else 1)" -->
- [x] 降频口径写进本卡 §7（每天 ≤1 轮 ≤5 次） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-33-digest-summary-ai-throttle.md').read_text(encoding='utf-8'); sys.exit(0 if '每天 ≤1 轮' in t and '≤5 次' in t else 1)" -->
- [x] 9-31 / 9-17 / 9-22 交付物零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/ai_narrative.py src/structure_sentinel/services/sources/deepseek.py src/structure_sentinel/services/alerting.py src/structure_sentinel/services/watchlist_report.py scripts/watchlist_report.py scripts/ai_report.py -->
- [x] 引擎 / 模型 / 适配器 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch57`（`email_digest.py`）复跑：survived = 0 或逐条记录等价（变异行不写 `check`、按惯例不勾）

## 6. 回退方案

`email_digest.py` 回退 `render_digest` 旧签名；`monitor.py` 去 `--no-ai` / `--ai-force` 与 `ai_*` 注入；
删 `docs/reports/card-9-33-digest-sample.md`；删本卡与证据；README 去 9-33 行。

## 7. 预算与实测读数（实现期回填）

- **频率推荐（用户做波段 → 日线级别）**：**每交易日 1 次，北京 08:50**。依据：
  - 波段口径（9-15 波段 setup：趋势回调 / 唐奇安突破 / RSI2 / 压缩突破）吃的是**日线**；9-28 日线缓存也是按天更新；
  - 08:50 之前三块日线都收完：美股（北京 05:00，冬令时）、商品夜盘（约 02:30）、加密（UTC 00:00 = 北京 08:00 切日）；
  - 盘中每小时重跑只是把**同一份日线**重述 15 遍，结论会漂、还会把「没变的事实」包装成「新变化」；
  - 成本只是次要因素（一轮 ≈ 概览 80 行 + 3 组重点 + 跨品种，粗估 1–2 万 input / 3–4 千 output token，≈ 几分钱/天）。
  - 盘中真出信号时由 9-22 跃迁提醒负责（不调 AI）；要临时重算用 `--ai-force`（人工或后续卡接跃迁）。
- **AI 调用预算**：每天 ≤1 轮、每轮 ≤5 次（概览 1 + 重点按资产 ≤3 + 跨品种 1）→ 相对现行 **80 次/天降到 ≤5 次/天**；
  缓存键 = 北京日期，文件 `data/ai/<YYYY-MM-DD>.json` 存在即复用（`--ai-force` 例外）。
- 实测：digest 一轮（真实 key / 无 key 两种）读数见下（实现期回填）。

### 7.1 实现读数（2026-12-22 本机）

- **样例**：`docs/reports/card-9-33-digest-sample.md`（真实 `data/state/latest.json` 18 品种 + `data/ai/2026-12-22.json`）：
  主题 `[Structure_Sentinel] 十层分析 2026-12-22 08:50（北京）· TRADE 0 / NEED_CONFIRM 0 / WAIT 5 / NO_TRADE 9 / ERROR 4`；
  正文 = 一、总结（`入场 0 个：（无）`、`待观察 5 个：aapl_b / btc / eth / googl / tsla_b`）→ 二、逐品种详情
  （按 tier 排序、块间 `- - - - …` 虚线，共 17 条分隔）→ 三、AI 叙事（`AI 调用：2 次 · 未送 AI：77 个`、规则表 + 3 重点 + 5 观察 + 校验问题 0 条）→ 四、口径与免责。
- **降频实测**：当天 `data/ai/2026-12-22.json` 已在 → digest 轮**不调 ai_report**（单测 `test_digest_ai_cached_result_is_reused_without_calls`）；
  不在 + 配了 `DEEPSEEK_API_KEY` → 调 1 次（`ai_report --out <ai-dir>/<北京日期>.json`，内部按 9-34 ≤2 次）；
  `--ai-force` 强制重跑；`--no-ai` 整段关闭 → **每交易日 ≤1 轮 × ≤2 次 = ≤2 次/天**（9-31 三层口径为 80 次/天）。
- **失败不阻断**：无 key / 跑失败 / 产物坏（坏 JSON、非对象）都只写一行状态，**十层邮件照发、slot 照记**（5 个单测覆盖）。

### 7.2 接线后复跑（2026-12-22 晚）

- 9-17 日报刷新（19:52，`TRADE 1 / NEED_CONFIRM 0 / WAIT 7 / NO_TRADE 6 / ERROR 4`）+ 9-34 接线后重跑
  （`called=2`、重点 12、skipped 68）→ 用新产物重渲染样例：`docs/reports/card-9-33-digest-sample.md`
  （入场 `msft_b（CRYPTO · MSFTBUSDT）`；待观察 7 个点名；18 块 / 17 条虚线；AI 段 `AI 调用：2 次 · 未送 AI：68 个` + 重点 12 条）。
- **变异 `batch57`**（`email_digest.py`；`mutmut_scope.py --run batch57 --max-children 14`）：
  **714 变异体 / 713 killed / 1 timeout / survived = 0**（9-26 时为 361 个；本卡新增 ~350 个）。
  首轮 63 survived → 逐条补对抗测试后清零：恢复「整封正文逐字 golden」覆盖 `_card` / `_model_text` / `_pct` / `_price` / `_fraction_pct`；
  `render_ai_block` 改成**整列表全等**（含空行与标题字面量）；`_model` 参数化补全 7 个字段
  （`breakeven_win_rate` / `risk_probability` / `expectancy_r` / `expectancy_pct` 之前没测）；
  `_name_list` 加多品种分隔符用例；`_ai_map` / `_ai_text` 加非映射 / 非字符串输入；`_detail_key` 去掉不可达的「未知档」分支。

## 8. 修订记录

- 2026-12-22 实现：`email_digest` 增 `render_summary_block` / `_detail_blocks` / `render_ai_block` / `parse_ai_result` /
  `local_day` / `DIGEST_SEPARATOR` / `AI_NOTES`；`render_digest(rows, *, now, ai=None, ai_status=None)`；
  `monitor` 增 `run_ai_report` / `_load_ai` / `_ai_section`，`run_digest_round` / `_digest_main` / `main` 增
  `ai_dir` / `ai_enabled` / `ai_force` / `ai_run` / `env`（全部带默认值，旧调用不用改）。
- 由 9-34 取代的旧口径：AI **概览层不再调**（改规则概览表 `table` 段）；重点按 `focus.items` 渲染。
- 失败文案（写进邮件，**不含 key**）：「（AI 叙事已关闭：--no-ai）」「（未配置 DEEPSEEK_API_KEY，跳过 AI 叙事）」
  「（AI 生成失败：exit=N）」「（AI 产物读不了：JSONDecodeError）」「（AI 产物不是 JSON 对象）」。
- 邮件仍只覆盖 9-17 注册表 18 个品种（用户「先不动」）；AI 段覆盖池 80（9-34 产物）。
- 旧的 `_focus` / `_rest` / `_blocks` / `_rest_lines` / `_rest_line` 删除（被总结 + 详情块取代）。
