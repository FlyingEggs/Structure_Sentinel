# 卡 9-34 样例 · AI 分级触发（按需模式，2026-12-22）

- **命令**：`uv run python scripts/ai_report.py`（默认 `--mode focus`；真实 key 只在环境变量，不入库/不入报告）
- **输入**：`data/packets/`（9-32 缩容后的 80 份 packet；`ten_layer` 仍缺 → 重点候选 = 有日线的 3 个品种）

## A. `--dry-run --json`（不读 key、不调 API、不写盘）

```json
{
  "calls_planned": 2,
  "dry_run": true,
  "focus_bytes": 3750,
  "focus_items": 3,
  "mode": "focus",
  "model": "deepseek-chat",
  "packets": 80,
  "prompt_version": 1,
  "skipped_items": 77
}
```

- **送 AI**：3 个重点候选（`BTCUSDT` / `NVDA` / `RB`，各 1 条）；**跳过 77 个**（bars 与 ten_layer 全缺 → 不进 prompt）；
- `calls_planned = 2` = 重点层 1 次（合并 3 个资产类）+ 重点条目 ≥ 2 → 跨品种层 1 次。

## B. 真实一轮（`called=2`，`rc=0`）

- `mode=focus`、`called=2`、`reason=null`、`focus_items=3`、`focus_error=null`、`summary_observations=5`、
  `summary_error=null`、`skipped=77`、`skipped_budget=[]`、`problems=0`、`table_rows=82`（2 表头 + 80 行）。
- 预算 state（`data/ai/2026-12-22.state.json`，已 gitignore）：

```json
{
  "calls": 2,
  "day": "2026-12-22",
  "symbols": {
    "BTCUSDT": "2026-12-22T11:13:39Z",
    "NVDA": "2026-12-22T11:13:39Z",
    "RB": "2026-12-22T11:13:39Z"
  },
  "version": 1
}
```

- **同一天再跑**（`state` 已覆盖这 3 个品种）→ `called=0`、`reason=already_covered`、**不调 API、不重写产物**
  （留给 9-33 的日报缓存复用）。→ **每天 ≤1 轮 × ≤2 次 = ≤2 次/天**（卡 9-31 三层口径是 5 次/轮 × 16 轮 = 80 次/天）。

## C. 产物摘录（`data/ai/2026-12-22.md`，已 gitignore）

```markdown
# DeepSeek 叙事 · 2026-12-22

- 生成时间（UTC）：2026-12-22T11:13:39Z
- 模型：deepseek-chat · prompt v1 · 输入包：80
- 说明：AI 只在 packet 数据内叙事；程序判定（decision / gate / tier）未被改写。

## 一、全品种规则概览（0 token，确定性）

| symbol | asset | bars | last_close | change_pct | tier | decision | gate | data_gaps |
|---|---|---|---|---|---|---|---|---|
| BTCUSDT | crypto | OK | 46443 | -42.956 | MISSING | MISSING | MISSING | ten_layer |
| ETHUSDT | crypto | MISSING | - | - | MISSING | MISSING | MISSING | bars, ten_layer |
…（80 行，全部由 packet 直接渲染，0 token）
| CU | commodity | MISSING | - | - | MISSING | MISSING | MISSING | bars, ten_layer |

- AI 调用：2 次（预算 ≤2 次/天） · 未送 AI（数据缺失）：77 个

## 二、重点（AI 叙事）

#### BTCUSDT · 不确定 · 置信度 0.35
- thesis：区间跌幅-42.96%，末5日自44038反弹至47076后回落收46442.97，量能萎缩；ten_layer缺失，方向依据不足。
- trigger：站稳47478上方或跌破45712下方再定方向
- invalidation：跌破43817.8则反弹结构失效
- levels：入场 - / 止损 - / 目标 -
- missing_ack：ten_layer

#### NVDA · 偏多 · 置信度 0.4
- thesis：末5日自118.25低点连续反弹至141.22，量能放大；但bars_status为STALE，数据时效存疑。
…

#### RB · 中性 · 置信度 0.3
…

## 三、跨品种观察

- BTCUSDT与RB均呈区间下跌后窄幅整理，方向依据不足或中性。
- NVDA为唯一偏多品种，末5日连续反弹且量能放大，与另两者分化。
…（共 5 条）

## 四、校验问题（0）

（无）
```

## D. 说明与口径

- **取消 AI 概览**：全品种一览改由 `ai_narrative.render_table` 渲染（0 token、零幻觉）；AI 只对重点候选叙事。
- **全缺不进 prompt**：`classify_packets` 分档（`focus` / `skipped`）；`focus` 为空 → **零调用**（不读 key、退出码 0）。
- **预算硬闸**：`DAILY_CALL_BUDGET=2`（重点 1 + 跨品种条件 1）；`data/ai/<北京日期>.state.json` 记 `calls` / `symbols`；
  同日跨品种已送过的不重送；超预算 → `reason=budget_exhausted` + `skipped_budget`。
- **兼容**：`--mode full` 保留 9-31 的三层口径（回归测试仍跑）。
- **前置**：`ten_layer` 还没接（要跑 `build_packets.py --watchlist-json data/state/latest.json`），
  所以现在的「重点」= 3 个有日线的品种；接上之后 focus ⊆ 18 个注册表里 tier ∈ TRADE/NEED_CONFIRM/WAIT 的品种。
