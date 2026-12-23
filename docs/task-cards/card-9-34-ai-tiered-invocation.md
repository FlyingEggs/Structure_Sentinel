# 卡 9-34 · AI 分级触发（只对「有必要的重点品种」调用 + 数据缺失不送 + 每日预算）

- **状态**：✅ 已完成（2026-12-22）
- **前置**：9-30（packets）、9-31（三层叙事层 + 硬校验）、9-32（池缩容 80；实测 80 条概览需 ~3300–4100 token）
- **预估**：1d

## 0. 背景（用户 2026-12-22 拍板的方向）

用户：「**能改成不用每次都全部调用，当有必要的品种 / 重点的品种、满足要求时调用**」。

现状的三个浪费（都是实测出来的，不是猜）：
1. **80 份 packet 里 77 份是「全缺」**（`bars=MISSING` 且 `ten_layer=MISSING`，因为没日线缓存 / 没接 9-17 日报）；
   这些行送进概览层，LLM 只能回「无数据」，却每条吃掉 **41–51 token** → 80 条 = 3289–4090 token，
   把 9-31 D1 的 `max_tokens=2048` 直接顶爆（40/60/80 三个规模点实测全 `finish_reason=length`）。
2. **每轮 5 次调用**（概览 1 + 重点按资产 3 + 跨品种 1），digest 每小时一封 → **80 次/天**，多数轮次输入的事实没变。
3. 「没数据的品种」与「有信号的重点品种」花同样的钱，而前者永远不值得调。

## 1. 目标（方案本体）

1. **确定性分档（零 token）**：新增 `ai_narrative.classify_packets(packets)`：
   - **送 AI（focus 档）** = 现有 9-31 `_is_focus` 口径（有 `ten_layer` 且 tier ∈ {TRADE, NEED_CONFIRM, WAIT}，
     或 `bars` 非 MISSING 且 `ten_layer` 缺）→ 再按 9-31 `select_focus` 排序，**上限 `FOCUS_LIMIT=12`**；
   - **跳过（skipped 档）** = `bars=MISSING` **且** `ten_layer=MISSING` → **不进任何 prompt**，只计数 + 名单；
   - `focus` 为空 → **零调用**（不读 key、不发请求；产物写 `called=0` 与 skipped 名单）。
2. **取消「AI 概览层」，改规则概览表（0 token）**：80 行 compact（symbol / asset / bars_status / last_close /
   change_pct / tier / decision / gate / data_gaps）由纯函数直接渲染进报告与邮件；**AI 只做两件事**：
   - **重点层**：所有重点候选**合并成 1 次调用**（不再按资产分 3 组）；
   - **跨品种层**：**仅当重点条目 ≥ 2** 时调用（0/1 条不调）。
   → 常规一天 **0–2 次调用**（原 5 次/轮 × 16 轮 = 80 次/天）；**不改 `max_tokens=2048`（9-31 D1 不动）**——
   重点 prompt ≤12 条，输出实测余量足够（无需 6144 那套）。
3. **按需触发（事件驱动）**：`ai_report.py` 默认「按需模式」：
   - `--mode focus`（**新默认**）：只要 `focus` 非空就调 1 次重点（+ 条件跨品种）；
   - `--mode full`（旧三层口径，保留兼容 9-31 的 `--max-symbols`）；
   - 9-33 的 digest 每轮先看当天缓存 `data/ai/<北京日期>.json` → 有就复用；没有且 `focus` 非空才调；
     `focus` 为空 → 写「今日无重点品种（N 个数据缺失），未调用 AI」。
4. **每日预算硬闸**：`data/ai/<北京日期>.state.json` 记 `calls` / `symbols` / `updated_at`；
   默认 **每天 ≤2 次调用、每品种每天 ≤1 次重点调用**（`DAILY_CALL_BUDGET=2`）；超预算跳过并记
   `skipped_budget`；`--ai-force` 强制（仍写 state）。
5. **校验口径不变**：价位幻觉 / `missing_ack` / 全缺乱判 → 降级「不确定」（直接复用 9-31 `validate_focus`）。
6. **前置接线（使用方式，不改代码）**：让「重点品种」有意义需要 packets 带 `ten_layer` →
   跑 `uv run python scripts/build_packets.py --watchlist-json data/state/latest.json`
   （9-17 日报 JSON，9-30 已有入口）；**没接时** focus 档 = 3 个有日线缓存的品种，AI 只对它们说话（符合「按需」）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/ai_narrative.py`：`classify_packets`、`render_table`（规则概览表，纯函数）、
      `build_focus_prompt` 支持**多资产合并**（单次调用的 payload 数组）、`DAILY_CALL_BUDGET` + 预算 state 纯函数
- [ ] `scripts/ai_report.py`：`--mode focus|full`（默认 focus）、预算 state 读写；`called` / `skipped` /
      `skipped_budget` 进产物；dry-run 打 `focus_items` / `skipped_items` / `calls_planned`
- [ ] `tests/test_services_ai_narrative.py`、`tests/test_ai_report.py`（新用例：全缺跳过、focus 为空零调用、
      合并 1 次调用、跨品种条件触发、预算超限、state 往返）
- [ ] `docs/reports/card-9-34-ai-tiered-sample.md`（新：常规一天的实际调用数与产物摘要）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-34 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改 `sources/deepseek.py` 的 `max_tokens=2048`**（9-31 D1 不动；本卡用「不送全缺 + 合并调用」解决容量）
- [ ] 不改 9-33 的邮件框架（只换 AI 段的数据源：规则表 + 重点 + 跨品种）；不改 9-17 `watchlist_report.py`
- [ ] 不改 `bars_pool.py` / `bars_provider.py` / `market_packet.py` / `build_packets.py` / `batch_bars.py`
- [ ] 不改 9-19/9-29 池与商品门槛；不改 `engine/**`、`models/**`、`services/adapters/**`、`services/thresholds.py`、
      `pyproject.toml`、`uv.lock`
- [ ] 不新增数据源、不做 RAG/多轮、不把 key 写进仓库/日志/产物/异常文案

## 4. 裁决 (Constraints)

- **D1｜分档定义（唯一事实来源在 `ai_narrative`）**：`focus` = `_is_focus` ∧ 排序取前 `FOCUS_LIMIT`；
  `skipped` = 其余（其中「全缺」单独计数）。**全缺品种永远不进 prompt**（9-31 D4-4 的「全缺必须判不确定」保留作兜底校验）。
- **D2｜调用预算**：常驻调用上限 = 1（重点，合并）+ 1（跨品种，条件：重点条目 ≥2）= **≤2 次/轮**；
  每天 ≤1 轮（承接 9-33 的北京日期缓存）→ **≤2 次/天**（原 80 次/天，**-97.5%**）。
- **D3｜零调用语义**：`focus` 为空 → 不读 key、不发请求；产物 `{"called": 0, "skipped": [...], "reason": "no_focus"}`；
  退出码 `0`（不是失败）。
- **D4｜兼容**：`--mode full` 保留 9-31 的三层口径（回归测试仍跑）；`--dry-run` 不调 API。
- **D5｜预算 state**：`{"version": 1, "day": "YYYY-MM-DD", "calls": n, "symbols": {"NVDA": "…Z"}}`；
  同日覆盖、跨日重置；坏 state → 视为空（不崩）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_services_ai_narrative.py tests/test_ai_report.py -q --no-cov -->
- [x] 全缺品种不进 prompt；focus 为空时零调用 <!-- check: uv run python -c "import sys; from structure_sentinel.services.ai_narrative import classify_packets; p=[{'symbol':'A','bars':{'status':'MISSING'},'ten_layer':'MISSING','data_gaps':['bars','ten_layer']}]; f,s=classify_packets(p); sys.exit(0 if len(f)==0 and len(s)==1 else 1)" -->
- [x] 预算常量 pin 为 2 次/天 <!-- check: uv run python -c "import sys; from structure_sentinel.services.ai_narrative import DAILY_CALL_BUDGET; sys.exit(0 if DAILY_CALL_BUDGET == 2 else 1)" -->
- [x] 常规日读数写入本卡 §7（focus 个数 / skipped 个数 / 实际调用次数） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-34-ai-tiered-invocation.md').read_text(encoding='utf-8'); sys.exit(0 if 'calls=' in t and 'skipped=' in t else 1)" -->
- [x] `sources/deepseek.py` / 9-30 交付物零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/sources/deepseek.py src/structure_sentinel/services/market_packet.py src/structure_sentinel/services/bars_pool.py scripts/build_packets.py scripts/batch_bars.py -->
- [x] 引擎 / 模型 / 适配器 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch62`（`ai_narrative.py`）复跑：survived = 0 或逐条记录等价（变异行不写 `check`、按惯例不勾）

## 6. 回退方案

`ai_report.py` 默认 `--mode` 改回 `full`；删 `classify_packets` / `render_table` / 预算 state 及对应测试；
删 `docs/reports/card-9-34-ai-tiered-sample.md`；README 去 9-34 行。

## 7. 读数与预算（2026-12-22 本机实测）

- **调用预算**：`focus` 非空 → calls=1（重点合并）+ [重点条目 ≥2 → +1（跨品种）]；每天 ≤1 轮 → **≤2 次/天**（原 80 次/天）。
- **`--dry-run --json`（按需模式）**：`packets=80`、`focus_items=3`、`skipped_items=77`、`calls_planned=2`、`focus_bytes=3750`。
- **真实一轮**（用户级 key，默认 focus）：`rc=0`、`called=2`（重点 1 + 跨品种 1）、`reason=null`、
  `focus_items=3`（BTCUSDT / NVDA / RB）、`focus_error=null`、`summary_observations=5`、`summary_error=null`、
  `skipped=77`、`skipped_budget=[]`、`problems=0`、`table_rows=82`（2 表头 + 80 行规则表）；
  预算 state：`{"version":1,"day":"2026-12-22","calls":2,"symbols":{"BTCUSDT":…,"NVDA":…,"RB":…}}`。
  → **`calls=2`、`skipped=77`**（样例见 `docs/reports/card-9-34-ai-tiered-sample.md`）。
- **同日第二次**（不带 key）：`rc=0`、`called` 仍为 2、`reason=already_covered`、**不调 API、产物字节不变**（保护当天结果）。
- 接线后（`build_packets.py --watchlist-json data/state/latest.json`）：focus ⊆ 18 个注册表品种，skipped ≈ 62+。

### 7.1 接线后复测（2026-12-22 晚，用户「那就接，80 份数据补齐」）

- **日线补齐**：`batch_bars.py --workers 4` → **80/80 写入**（状态 `OK 10 / GAPS 70`、**errors 0**；`GAPS` 为 9-28 已记录的节假日缺线误报）。
- **出包**（`build_packets.py --watchlist-json data/state/latest.json`，池 80）：
  `written=80 / with_bars=80 / with_ten_layer=8`（`BTCUSDT`、`ETHUSDT`、`GOOGL`、`MSFT`、`NVDA`、`TSLA`、`M`、`RB`；`as_of=2026-12-22`）。
- **`--dry-run --json`（按需）**：`packets=80`、`focus_items=12`、`skipped_items=68`、`calls_planned=2`、`focus_bytes=12419`。
- **真实一轮**（用户级 key，默认 focus）：`rc=0`、`called=2`、`focus_items=12`、`focus_error=null`、`summary_observations=4`、
  `problems=0`、`skipped=68`、`table_rows=82`；重点 = `ETHUSDT`、`GOOGL`（ten_layer 的 WAIT）＋ 10 个仅有日线的品种
  （按 `|change_pct|` 排序：ANT、INTC、ZECUSDT、SOLUSDT、XRPUSDT、BNBUSDT、ADAUSDT、AG、LINKUSDT、CAT）。
  12 条重点的输出**仍在 `max_tokens=2048` 内**（`focus_error=null`）。
- 口径事实：6 个**有 ten_layer 但 tier=NO_TRADE/ERROR** 的品种（`BTCUSDT/MSFT/NVDA/TSLA/M/RB`）按 9-31 `_is_focus` 规则**不进重点**；
  仅有日线（ten_layer=MISSING）的品种按「bars 非 MISSING 且 ten_layer 缺」进重点（9-31 D3 原口径，本卡未改）。
- **变异 `batch62`**（`ai_narrative.py` + `deepseek.py`；`mutmut_scope.py --run batch62 --max-children 14`）：
  **1396 变异体 / 1388 killed / 2 timeout / survived = 6（全等价）**：
  - 9-31 已记录的 5 个（`build_overview_prompt__mutmut_5` / `build_focus_prompt__mutmut_5` / `build_summary_prompt__mutmut_24`
    = `ensure_ascii=None ≡ False`；`_parse_braced__mutmut_12` = `end<=start` 不可达；`validate_overview__mutmut_34` = `degraded=None ≡ False`）；
  - **本卡新增 1 个**：`build_focus_batch_prompt__mutmut_5`（同 `ensure_ascii=None ≡ False`）。
  - 2 个 timeout = `DeepseekClient.chat` 的计数递减被改成 `= 1` / `+= 1`（无限重试，同 9-31 §8.4）。

## 8. 拍板记录（2026-12-22）

用户已回复「批准 9-34（按默认：无 AI 概览改规则表 / 重点 TRADE+NEED_CONFIRM+WAIT 上限 12 / 每天 ≤2 次）」→ 三点均按默认采纳。

## 9. 修订记录

- 2026-12-22 实现：`classify_packets` / `render_table` / `build_focus_batch_prompt` / `CallBudget`（parse/dump/spend/allows）/
  `build_focus_result` / `render_markdown` 按需分支；`ai_report.py` 默认 `--mode focus`（`--mode full` 保留 9-31 口径）。
- 实现期补的一条保护：`reason == "already_covered"` 且当天产物已存在时**不重写文件**（否则同日重跑会把好结果盖成空重点）；
  已加单测 `test_focus_mode_second_run_keeps_existing_outputs`。
- 崩溃/坏 state 策略：坏 JSON / 跨日 / `calls` 为负或 bool → 视为当日空预算（不崩、不猜历史）。
- `dump_call_budget` 不设 `ensure_ascii`（状态纯 ASCII）——沿用 9-26 的经验，免得再留一类等价变异体。
- 变异清零期补的对抗测试（首轮 52 存活 → 6）：`build_focus_batch_prompt` 逐字 golden（含中文品种名，杀 `ensure_ascii` /
  分隔符 / 字面量）、`dump_call_budget` 逐字 golden（键名 + `indent` + `sort_keys`）、`build_focus_result` 全等金样、
  `_focus_mode_blocks` / `_focus_items_block` 的行级切片断言（空行被改成 `"XXXX"` 的 4 个）、`parse_call_budget`
  的 `calls=0` + symbols 用例（`< 0` vs `<= 0`）。
- `mix` 备注：`--dry-run` 的 `calls_planned` 与真实调用数一致（有候选 1，条目 ≥2 时 2）。
