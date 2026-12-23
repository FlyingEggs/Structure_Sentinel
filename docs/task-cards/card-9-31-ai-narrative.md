# 卡 9-31 · DeepSeek 叙事层（`packet.json` → AI 分析 → 结构化产物）

- **状态**：✅ 已完成（2026-12-21）
- **前置**：9-30（`data/packets/` 每品种 `packet.json` + `manifest.json`；`market_packet` 的 `MISSING` / `data_gaps` 口径）、9-17/9-27（决策 / 闸门 / `tier` / 逐层理由口径）、9-29（230 品种池）、9-26（邮件链路，**本卡不接**）
- **预估**：1d

## 0. 背景（架构第三段：AI 只做叙事，不做决策）

用户 2026-12-21 拍板的分工：**程序采集 + 标准化 → AI 在硬约束内叙事 → 人工决策**。

- 9-28 日线缓存、9-29 品种池、9-30 `packet.json` 已就位（每份 packet 带 `bars`（含末 60 根 + stats + 缺口）、`ten_layer` 投影、
  `data_gaps`（`bars` / `ten_layer` 缺失））；
- 本卡接 **DeepSeek**（OpenAI 兼容 `POST /chat/completions`）把 230 份 packet 变成「**结论速览 + 重点分析 + 跨品种总结**」；
- **红线**：AI 只在 packet 给的数据里说话——不许编价位、不许脑补缺失层、不许改程序 `decision`/`gate_status`；
  违反的条目**降级为「不确定」并记录问题**，不崩整轮；key 只从环境变量进、永不进日志；失败分层降级。

## 1. 目标

1. **`src/structure_sentinel/services/sources/deepseek.py`（新，数据源层）**：`DeepseekClient` + `HttpxPostTransport`
   （POST JSON、`Authorization: Bearer`、重试、错误消息**不含 key**）；
2. **`src/structure_sentinel/services/ai_narrative.py`（新，纯函数、零 I/O）**：
   紧凑行 `compact_row` / 重点筛选 `select_focus` / 三层 prompt（`build_overview_prompt` / `build_focus_prompt` /
   `build_summary_prompt`）/ 回复解析 `parse_reply` / **硬校验** `validate_*` / 人读 `render_markdown` / `build_result`；
3. **`scripts/ai_report.py`（新）**：读 `data/packets` → 三层调用 → 校验 → 写 `data/ai/<as_of>.json` + `.md`；
   `--dry-run`（**不调 API、不要 key**）只打/存 prompt 摘要；退出码 0/1/2；
4. **样例**：`docs/reports/card-9-31-ai-narrative-sample.md`（`--dry-run` 实际 prompt 结构；若用户提供 key 另附真实一轮输出，如实标注）；
5. **`.gitignore` 加 `data/ai/`**（运行时产物；样例走 docs）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/deepseek.py`（新）：`JsonPostTransport` Protocol / `HttpxPostTransport` /
  `DeepseekClient`（`DEFAULT_BASE_URL` / `CHAT_PATH` / `DEFAULT_MODEL` / `DEFAULT_ATTEMPTS` / `TIMEOUT_S`）
- [ ] `src/structure_sentinel/services/ai_narrative.py`（新）：`PROMPT_VERSION` / `VERDICTS` / `FOCUS_LIMIT` / `TAIL_ROWS` /
  `compact_row` / `select_focus` / 三个 `build_*_prompt` / `parse_reply` / `validate_overview` / `validate_focus` /
  `validate_summary` / `render_markdown` / `build_result`
- [ ] `scripts/ai_report.py`（新）：`--packets-dir` / `--out-dir` / `--out` / `--model` / `--api-base` / `--focus-limit` /
  `--max-symbols` / `--dry-run` / `--json`；key 读 `DEEPSEEK_API_KEY`
- [ ] `tests/test_sources_deepseek.py`、`tests/test_services_ai_narrative.py`、`tests/test_ai_report.py`（新）
- [ ] `docs/reports/card-9-31-ai-narrative-sample.md`（新）
- [ ] `.gitignore`：加 `data/ai/`
- [ ] `scripts/mutmut_scope.py`：新增 `batch62`（`sources/deepseek.py` + `services/ai_narrative.py` + 其单测；脚本层按惯例不进变异）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-31 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不接进 9-26 邮件**（把 AI 段塞进 `email_digest` / `monitor --digest` 是 9-32 的事；本卡产物落 `data/ai/`，供 9-32 直接读）
- [ ] **不引新依赖**：只用已声明的 `httpx`（**不装 `openai` 包**）；`pyproject.toml` / `uv.lock` 零改动
- [ ] 不改 9-28 / 9-29 / 9-30 交付物：`bars_pool.py` / `bars_provider.py` / `pool_registry.py` / `sources/crypto_universe.py` /
  `market_packet.py` / `scripts/batch_bars.py` / `scripts/build_pool.py` / `scripts/build_packets.py`（只读它们的产物）
- [ ] 不改 `engine/**`、`models/**`、`services/adapters/**`、`services/thresholds.py`、`services/watchlist_report.py`、
  其它既有脚本、`data/instruments/**`
- [ ] **AI 不改程序结论**：不重算十层、不外发任何 `decision`/`gate_status` 改写；不做自动下单；
  **不抓新数据**（只吃 packet）
- [ ] 不做对话/多轮记忆、不做 RAG、不落向量库；不把任何 key 写进仓库/日志/异常文案
- [ ] 不做定时调度（按需跑；邮件定时是 9-26/9-32）

## 4. 裁决 (Constraints)

- **D1｜模型与端点**：`POST {api_base}/chat/completions`，`api_base` 默认 `https://api.deepseek.com`，`model` 默认 `deepseek-chat`；
  头 `Authorization: Bearer <DEEPSEEK_API_KEY>` + `Content-Type: application/json`；
  `temperature=0.2`、`max_tokens=2048`（每层）、`timeout_s=60`、`attempts=2`（仅对 `DataSourceError` 重试）。
  响应取 `choices[0].message.content`（缺 / 非串 / 空串 → `DataSourceError`）；**异常消息截断 120 字符、绝不含请求头**。
- **D2｜三层输入 / 输出（写死 JSON 键，prompt 里逐条声明）**：
  - **概览（1 次调用，覆盖全部，`--max-symbols` 截断）**：输入每品种一行紧凑事实（`compact_row`：
    `asset/symbol/bars_status/last_close/change_pct/gaps/stale/tier/decision/gate/data_gaps`）；
    输出 `{"items":[{"symbol","verdict","one_liner","priority"}],"missing_ack":[...]}`；`verdict ∈ VERDICTS`、`priority ∈ 1..5`。
  - **重点（按资产分组各 1 次，候选 ≤ `--focus-limit` 默认 12）**：输入该组 packet 的 `stats` + `tail` 末 `TAIL_ROWS=5` 根 +
    `ten_layer` 白名单要点 + `data_gaps`；输出 `{"items":[{"symbol","verdict","thesis","trigger","invalidation",
    "levels":{"entry","stop","target"},"confidence","missing_ack"}]}`。
  - **跨品种（1 次）**：输入 = 概览 + 重点的**摘要**（不吃原始 bars）；输出 `{"observations":["...",...]}`（3–5 条）。
- **D3｜重点候选 `select_focus`（确定性）**：候选 = `ten_layer` 存在且 `tier ∈ {TRADE, NEED_CONFIRM, WAIT}`，
  或 `bars` 非 `MISSING` 且 `ten_layer` 为 `MISSING`；排序 = 「有 ten_layer 优先 → `|change_pct|` 大优先 → `symbol` 升序」；取前 `limit`。
- **D4｜硬校验（违反 → 该条降级 `verdict="不确定"` 并把原因记进 `problems`，不抛崩整轮）**：
  1. 未知 symbol 丢弃；重复 symbol 只留第一条；
  2. `verdict ∈ VERDICTS`（`偏多 / 偏空 / 中性 / 不确定`）；`priority ∈ 1..5`；
  3. **价位幻觉**：`levels` 的 `entry/stop/target` 若非空，数值必须落在该 packet 的**价位集合**里
     （`tail` 全部 `open/high/low/close` + `ten_layer` 的 `entry/stop_loss/take_profit`；相对容差 `1e-6`），否则降级；
  4. **缺失层**：packet 的 `data_gaps` 每个名字都必须出现在该条的 `missing_ack` 里，否则降级；
     对「**bars 与 ten_layer 全缺**」的品种，`verdict` 必须是 `不确定` 且 `levels` 必须为空，否则降级；
  5. 重点层的 `confidence` 必须在 `[0, 1]`（缺 → `None`）。
- **D5｜失败与退出码**：单层/单组调用或解析失败 → 该层记 `error`（含异常类名），其余层继续；三层全失败 → 1；
  参数 / 输入非法（packets 目录或 manifest 读不了）→ 2；**`DEEPSEEK_API_KEY` 缺失**（非 `--dry-run`）→ 2 并提示变量名；
  `--dry-run` 不需要 key、不调 API、**不写** `data/ai`（只把 prompt 摘要打 stdout 或 `--json`）。
- **D6｜产物**：`data/ai/<as_of>.json`（`build_result`：`{version, generated_at, model, prompt_version, packets, overview,
  focus, summary, problems}`）+ `data/ai/<as_of>.md`（`render_markdown`）；原子写 + 末尾换行；`data/ai/` 进 `.gitignore`；
  `--out-dir` / `--out` 可覆盖。
- **D7｜成本控制**：概览 compact 行（每品种 1 行）；重点 ≤ `--focus-limit` 且按资产分组；summary 只吃摘要——
  230 个品种时总调用 ≤ 1 + 3（资产类）+ 1 = **5 次**（dry-run 里把每层 message 字节数打出来）。
- **D8｜key 卫生**：只从 `os.environ["DEEPSEEK_API_KEY"]` 读；只进请求头；日志、异常、产物、prompt 里**永不出现**；
  `--dry-run` 不读 key。
- **D9｜`render_markdown`（人读）**：`# DeepSeek 叙事 · <as_of>` + 概览表（symbol/verdict/priority/一句话）+
  重点逐条（thesis/trigger/invalidation/levels/confidence）+
  跨品种 3–5 条 + 校验问题（无 → `（无）`）+ 口径与免责（含「AI 只在 packet 数据内叙事，不构成买卖建议；程序判定未被改写」）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_sources_deepseek.py tests/test_services_ai_narrative.py tests/test_ai_report.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/ai_report.py --help -->
- [x] `--dry-run` 端到端：先出包再 dry-run（不读 key、不调 API） <!-- check: uv run python -c "import subprocess,sys; a=subprocess.run([sys.executable,'scripts/build_packets.py'],capture_output=True); b=subprocess.run([sys.executable,'scripts/ai_report.py','--dry-run','--json'],capture_output=True); sys.exit(0 if a.returncode==0 and b.returncode==0 and b.stdout else 1)" -->
- [x] 缺 `DEEPSEEK_API_KEY`（非 dry-run）→ 退出码 2 且提示变量名 <!-- check: uv run python -c "import os,subprocess,sys; env={k:v for k,v in os.environ.items() if k!='DEEPSEEK_API_KEY'}; r=subprocess.run([sys.executable,'scripts/ai_report.py'],env=env,capture_output=True,text=True); sys.exit(0 if r.returncode==2 and 'DEEPSEEK_API_KEY' in (r.stderr or '') else 1)" -->
- [x] dry-run 读数写入本卡 §7（含 prompt 字节数与三层结构） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-31-ai-narrative.md').read_text(encoding='utf-8'); sys.exit(0 if 'overview_bytes=' in t and 'focus_calls=' in t else 1)" -->
- [x] `data/ai/` 已 gitignore <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/ai/' in t else 1)" -->
- [x] 9-28 / 9-29 / 9-30 交付物零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/bars_provider.py src/structure_sentinel/services/pool_registry.py src/structure_sentinel/services/sources/crypto_universe.py src/structure_sentinel/services/market_packet.py scripts/batch_bars.py scripts/build_pool.py scripts/build_packets.py -->
- [x] 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/watchlist_report.py pyproject.toml uv.lock -->
- [x] 其它既有脚本与注册表未触碰 <!-- check: git diff --quiet -- scripts/watchlist_report.py scripts/monitor.py scripts/scan_spot_market.py scripts/scan_us_market.py scripts/commodity_universe.py scripts/commodity_inventory.py scripts/daily_report.py data/instruments/ -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch62`：survived = 0（或全部等价并逐条记录；变异行不写 `check`、按惯例不勾）
  — 实际：1118 变异体 / 1111 killed / 2 timeout / **survived = 5（全等价，逐条记录）**，见 §8.4

## 6. 回退方案

删 `services/sources/deepseek.py`、`services/ai_narrative.py`、`scripts/ai_report.py`、三个新测试、样例报告、`data/ai/`；
`.gitignore` 去 `data/ai/`；`mutmut_scope.py` 去 `batch62`；README 去 9-31 行。

## 7. 使用方式（交付后）

```powershell
# 1) 不需要 key：看三层 prompt（不调 API、不落 data/ai）
uv run python scripts/build_packets.py
uv run python scripts/ai_report.py --dry-run --json

# 2) 配 key 后真跑（三层：概览 1 + 重点按资产 + 跨品种 1）
setx DEEPSEEK_API_KEY "sk-..."    # 新开终端生效；只放本机环境变量，不入库
uv run python scripts/ai_report.py --focus-limit 12

# 3) 产物：data/ai/<as_of>.json + .md（gitignore）；9-32 再把 AI 段塞进邮件
```

## 8. 修订记录与验收数据（实现期）

### 8.1 验收数据（本机，2026-12-21；变异清零轮复跑 2026-12-22）

| 项 | 结果 |
|---|---|
| 新增单测 | `test_sources_deepseek.py` 21 例、`test_services_ai_narrative.py` **84** 例、`test_ai_report.py` 34 例 → **139 passed**（变异清零期由 118 补到 139） |
| 全量测试 | **4195 passed**，分支覆盖 **99.58%**（≥97%） |
| 新模块覆盖 | `services/ai_narrative.py` **100%**（353 stmts / 108 branches）、`services/sources/deepseek.py` **100%**（91 stmts / 20 branches）、`scripts/ai_report.py` **99%**（仅 Protocol 桩行 `59->exit` 与 `raise SystemExit(main())` 未跑） |
| ruff / format / mypy / lint-imports | 0 error / 489 files formatted / 288 files 0 issue / 11 contracts 0 broken |
| coverage_guard / diff_coverage | 125 文件全部 ≥90% / 改动行 **99.84%**（632 行覆盖 631） |
| `--dry-run --json`（不读 key、不写 `data/ai`） | `packets=230`、`overview_bytes=56608`、`focus_calls=3`（crypto 2038 / us 1989 / commodity 1984 B）、`summary_bytes=699` |
| 真实一轮（`--focus-limit 12 --max-symbols 20`，`real_rc=0`） | 概览 20 条 / 重点 3 组各 1 条 / 跨品种 5 条 / `problems=[]`；见 `docs/reports/card-9-31-ai-narrative-sample.md` §B |
| 变异 `batch62` | **1118 变异体 / 1111 killed / 2 timeout / survived = 5（全等价，已逐条记录）**；见 §8.4（清 `mutants/` 后全量重跑） |

### 8.2 真实一轮的两个发现（诚实记录）

1. **概览层 230 品种放不下 2048 token**：全量跑时 `finish_reason=length`（`completion_tokens=2048`、`content` 6108 字符）
   → `parse_reply` 报 `回复不是合法 JSON` → 概览层记 `error`，重点 3 组与跨品种正常（退出码 0，符合 D5 分层降级）。
   这是 **D1（`max_tokens=2048`）+ D7（概览 1 次调用）在 230 品种规模下的容量边界**；本卡**不改 D1/D7**（规格变更留待拍板），
   待办：概览分批（`--overview-batch`）或提高 `max_tokens`。修好前全量跑用 `--max-symbols 20`（实测可装下 20 条）。
2. **数值字符串误判**：DeepSeek 把真实价位回成字符串（`"137.77"` / `"123.28"` / `"141.72"`，核对 packet tail 全是真值），
   原 `_number` 只认 `int/float` → 被误判「价位幻觉」降级。已修：`_number` 对数值字符串按 `float` 解析后再走事实价位集合校验
   （`"abc"` / `"141"` 仍拒）；补 2 条单测。修后真实一轮 `problems == []`。

### 8.3 实现期裁决微调

- `_number` 接受数值字符串（见 §8.2-2）；`parse_reply` 先试整段 `json.loads`，失败再截 `{…}`——这样「回复是 JSON 数组」能被
  `回复 JSON 必须是对象` 接住（原实现该分支不可达）。
- `validate_overview` / `validate_focus` / `validate_summary` 返回值改为 `TypedDict`（`ItemsPayload` / `ObservationsPayload`），
  仅为类型收窄，运行期形状不变。
- `scripts/ai_report.py` 拆出 `_read_manifest` / `_load_row` / `_items` 三个小函数（`_load_packets` 圈复杂度 11→≤10，`C901`）。
- 真实一轮把一句「输入包：230」写进 md 元信息（`packets=len(packets)`）；`--max-symbols` 只截断概览层送多少个品种（不进元信息）。
- 变异清零期把 `DeepseekClient.chat` 的「`last` 记忆 + 末尾 `raise last if last is not None else …`」改成
  「`remaining` 计数 + `while True` + 原地 `raise`」：原写法的 `else` 分支**永不可达**（循环至少跑 1 次，
  未 `return` 必已由 `except` 赋值），是 3 个等价变异体的来源；重构后**重试语义不变**（仍抛最后一次的异常）。
  符合卡 5 §10.4 纪律：等价变异体优先「改结构让它可测」，不写假测试。

### 8.4 变异 `batch62`（`services/ai_narrative.py` + `services/sources/deepseek.py`）—— **清零**

清 `mutants/` 后全量重跑：`uv run python scripts/mutmut_scope.py --run batch62 --max-children 6`
→ **1118 变异体 / 1111 killed / 2 timeout / survived = 5**（2.82 mutations/s，约 6.6 分钟）。

首轮（2026-12-21，补测前）**survived = 57**。本轮按函数分组逐条看了 57 个存活体的 diff：
**52 个用行为断言补掉**（单测 118 → **139**），**5 个是等价变异体**（逐条记录如下），**2 个 timeout**。

**5 个等价变异体（逐条记录理由）**：

| 变异体 | 改动 | 等价理由 |
|---|---|---|
| `build_overview_prompt__mutmut_5` | `ensure_ascii=False` → `ensure_ascii=None` | `json.dumps` 里 `ensure_ascii` 按**真值**判断（`if self.ensure_ascii:`），`None` 与 `False` 行为逐字相同 |
| `build_focus_prompt__mutmut_5` | 同上 | 同上 |
| `build_summary_prompt__mutmut_24` | 同上 | 同上 |
| `_parse_braced__mutmut_12` | `end < start` → `end <= start` | `end == start` 要求同一字符既是 `{` 又是 `}`，不可达 |
| `validate_overview__mutmut_34` | `degraded = False` → `degraded = None` | `degraded` 只做真值判断（`if degraded` / `… if degraded else …`），`None` 与 `False` 等价 |

**2 个 timeout（mutmut 计入已检出）**：`DeepseekClient.chat__mutmut_43`（`remaining -= 1` → `remaining = 1`）与
`__mutmut_44`（→ `remaining += 1`）——重试计数不再递减 ⇒ 传输层持续失败时变成无限重试，被 mutmut 超时判为已检出。

**52 个可杀存活体 ↔ 补测对照（按函数）**：

- prompt JSON 编码（`build_focus_prompt__mutmut_8/10`，`ensure_ascii` 缺省/`True`）：新增 `test_focus_prompt_keeps_non_ascii_unescaped`（非 ASCII 品种名 + 中文 reasoning）；
- `_both_missing`（6 个）：`test_both_missing_checks_bars_status_and_ten_layer`（bars 无 `status` 键 / ten_layer 存在两种边界）；
- `_confidence`（2 个：闭区间 0 与 1）：`test_confidence_accepts_inclusive_bounds`（`@parametrize`）；
- `_levels`（3 个：`hallucinated` 初值 / `out[key] = ""` / `continue` → `break`）：`test_levels_helper_normalizes_and_flags_hallucination`；
- `_join`（6 个）：`test_join_helper_formats_items`（非空、单元素、空、`None`）；
- `_focus_key`（5 个：`has_ten` 1→2 与 symbol 排序键被改）：`test_focus_key_orders_ten_layer_first_and_breaks_ties_by_symbol`（含输入倒序的同幅度平局）；
- `compact_row` / `_focus_payload` 的 `bars_status` 缺省值（4 个）：`test_absent_bars_status_falls_back_to_missing`；
- `_parse_braced`（3 个：`rfind("{")` / `find("}")` / `end + 2`）：`test_parse_reply_handles_nested_object_and_trailing_char`；
- `_price_matches`（2 个：`<` 与容差倍数 2.0）：`test_price_matches_tolerance` 追加边界断言（`1e-6` 命中 `0.0`；`1.0 + 1.5e-6` 不命中 `1.0`）；
- `_overview_block` / `_focus_block`（3 个：占位块后多写 `"XXXX"`、`continue` → `break`）：`test_render_markdown_empty_sections_use_placeholder` 改成**逐字全等**，另加 `test_render_markdown_keeps_rendering_groups_after_empty_one`；
- `_focus_item`（8 个：止损 / `missing_ack` 取键被改）：同上用例断言 `- levels：入场 140 / 止损 132 / 目标 152` 与 `- missing_ack：bars, ten_layer`；
- `validate_overview` / `validate_focus` 重复条目 `continue` → `break`（2 个）与 `priority=True` 的 `and/or`（1 个）：
  `test_validate_overview_duplicate_does_not_stop_later_symbols`、`test_validate_focus_duplicate_does_not_stop_later_symbols`、
  `test_validate_overview_rejects_non_int_priority`（`@parametrize` True/False/2.5/`"1"`/None）；
- `validate_summary` 的 `>` → `>=`（1 个）：`test_validate_summary_accepts_exact_max_without_truncating`；
- `HttpxPostTransport.post_json` 的异常类名被换成 `NoneType`（1 个）：`test_httpx_transport_bad_json_and_non_object` 追加逐字消息断言（`…：JSONDecodeError`）；
- `DeepseekClient.chat` 的 3 个等价变异体（`last = ""` / `or True` / `DataSourceError(None)`）→ **改结构消除**（见 §8.3 末条）。

本卡其余验收项（Lint / 格式 / 类型 / 分层 / 全量测试 / 覆盖 / 真实一轮）全部已通过，见 §8.1。

