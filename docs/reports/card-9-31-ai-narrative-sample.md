# 卡 9-31 样例 · DeepSeek 叙事层（dry-run 结构 + 真实一轮）

- **日期**：2026-12-21
- **模型**：`deepseek-chat`（`temperature=0.2`、`max_tokens=2048`、`timeout_s=60`、`attempts=2`）
- **prompt 版本**：`prompt v1`（`ai_narrative.PROMPT_VERSION`）
- **输入**：`data/packets/`（9-30 产物，230 份 packet；本地日线缓存 `data/bars/` 里 3 个品种有数据：BTCUSDT / NVDA / RB；`ten_layer` 全缺）
- **API key**：只从环境变量 `DEEPSEEK_API_KEY` 读，不入库、不出现在本报告/日志/产物里

---

## A. `--dry-run --json` 读数（不读 key、不调 API、不写 `data/ai`）

```json
{
  "dry_run": true,
  "model": "deepseek-chat",
  "prompt_version": 1,
  "packets": 230,
  "overview_bytes": 56608,
  "focus_calls": 3,
  "focus": [
    {"asset": "crypto", "items": 1, "bytes": 2038},
    {"asset": "us", "items": 1, "bytes": 1989},
    {"asset": "commodity", "items": 1, "bytes": 1984}
  ],
  "summary_bytes": 699
}
```

- 概览层 1 次调用吃 **230 行 compact**（56.6 KB）；重点层按资产各 1 次（候选 3 个 → 3 组，每组 1 个）；
  跨品种层只吃摘要（699 B 空摘要口径）；`summary_bytes` 用空摘要算基线，真实一轮按概览+重点摘要拼。

---

## B. 真实一轮（`--focus-limit 12 --max-symbols 20`，`real_rc=0`）

> 说明：`--max-symbols 20` 只截断**概览层**送的品种数（见下面 §C 的原因）；`packets` 仍报 230。
> 产物在 `data/ai/2026-12-21.json` + `.md`（已 gitignore），下面是 `render_markdown` 的逐字输出。

```markdown
# DeepSeek 叙事 · 2026-12-21

- 生成时间（UTC）：2026-12-21T12:20:34Z
- 模型：deepseek-chat · prompt v1 · 输入包：230
- 说明：AI 只在 packet 数据内叙事；程序判定（decision / gate / tier）未被改写。

## 一、概览

| symbol | verdict | priority | 一句话 |
|---|---|---|---|
| BTCUSDT | 不确定 | 1 | K线OK但ten_layer缺失，tier/decision/gate均MISSING |
| ETHUSDT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| BNBUSDT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| XRPUSDT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| SOLUSDT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| TRXUSDT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| HYPEUSDT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| ZECUSDT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| LINKUSDT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| ADAUSDT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| AAPL | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| GOOGL | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| GOOG | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| NVDA | 不确定 | 1 | K线GAPS=15、stale=3且ten_layer缺失，tier/decision/gate均MISSING |
| MSFT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| AMZN | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| SPCX | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| ANT | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| AVGO | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |
| META | 不确定 | 2 | bars与ten_layer均缺失，无价格数据 |

## 二、重点

### crypto

#### BTCUSDT · 不确定 · 置信度 0.35
- thesis：末5日自42507低点连续反弹至47076后回落收46442.97，但区间跌幅-42.96%、均价量能萎缩，ten_layer缺失，方向证据不足。
- trigger：站稳47478上方或跌破45712
- invalidation：跌破42507或升破47478
- levels：入场 - / 止损 - / 目标 -
- missing_ack：ten_layer

### us

#### NVDA · 偏多 · 置信度 0.45
- thesis：末5日自118.25低点反弹，连两日放量收高至141.22，接近区间高点；但bars_status为GAPS且ten_layer缺失，趋势确认不足。
- trigger：站稳137.77上方并延续放量上攻
- invalidation：跌破123.28或失守118.25低点
- levels：入场 137.77 / 止损 123.28 / 目标 141.72
- missing_ack：ten_layer

### commodity

#### RB · 偏空 · 置信度 0.55
- thesis：末5日自2961回落至2947，当日跌4.81%收于区间低位，距周期低点2930仅17点，量能未放大，结构偏弱。
- trigger：收盘跌破2930则下行延续；反弹站上2973方可转强。
- invalidation：收盘站上2973（近两日高点）则空头失效。
- levels：入场 - / 止损 2973 / 目标 2930
- missing_ack：ten_layer

## 三、跨品种观察

- 20个品种verdict均为不确定，无任何品种给出明确方向结论。
- 除BTCUSDT与NVDA外，其余品种bars与ten_layer均缺失，无价格数据。
- ten_layer在全部品种中均缺失，tier/decision/gate均MISSING。
- 重点品种中仅NVDA偏多、RB偏空，但两者均因数据缺失而趋势确认不足。
- BTCUSDT与NVDA为priority 1，其余品种为priority 2，关注度集中于两者。

## 四、校验问题（0）

（无）

## 五、口径与免责

- AI 只在 packet 数据内叙事，不构成买卖建议；程序判定（decision / gate_status / tier）未被改写。
- 价位只允许引用 packet 里出现过的数字（硬校验；违规条目已降级为「不确定」）。
- 缺失层必须原样声明（MISSING / data_gaps），不脑补。
```

---

## C. 230 个品种全量一跑的真实发现（`--focus-limit 12`，不带 `--max-symbols`）

`overview` 层 **回复被 2048 token 上限截断**（`finish_reason=length`、`completion_tokens=2048`、`content` 6108 字符，
在某个 `{"symbol":"ANET"...` 中途断掉）→ `parse_reply` 报
`SnapshotValidationError: ai_narrative.reply: 回复不是合法 JSON` → 概览层记 `error`（不崩整轮，退出码仍 0）：

| 层 | 结果 |
|---|---|
| 概览（1 次，230 行） | ❌ `error = "SnapshotValidationError: ai_narrative.reply: 回复不是合法 JSON"`（**回复截断**） |
| 重点（3 组：crypto/us/commodity，各 1 个候选） | ✅ 3 组均成功 |
| 跨品种（1 次） | ✅ 4 条观察 |

> 诊断（单独直连复现）：`status=200 finish_reason=length len=6108`，`prompt_tokens=15638`、`completion_tokens=2048`。
> 230 条 item（每条含中文一句话 + `missing_ack`）≈ 2048 token 装不下——这是**本卡 D1（`max_tokens=2048`）+
> D7（概览 1 次调用）在 230 品种规模下的容量边界**，不是解析 bug。
>
> **本卡不改 D1/D7**（属规格变更，留待用户拍板）；可行修法（下一张卡做）：① 概览分批（如 `--overview-batch 40`，
> 230 → 6 次调用，成本仍很低，DeepSeek 命中 prompt cache）；② 或把概览层 `max_tokens` 提到 4096/8192。
> 在修好之前，全量跑请用 `--max-symbols 20`（本轮实测可装下 20 条）；`--max-symbols` 只影响概览层送多少个品种。

## D. 真实一轮暴露并修掉的一个校验缺陷（数值字符串）

首轮（修复前）`problems` 里出现 3 条：

```
focus: NVDA levels.entry 不在事实价位集合（'137.77'）→ 降级「不确定」
focus: NVDA levels.stop 不在事实价位集合（'123.28'）→ 降级「不确定」
focus: NVDA levels.target 不在事实价位集合（'141.72'）→ 降级「不确定」
```

核对 `data/packets/us/NVDA.json` 末 3 根 tail：`2026-12-17 close=137.77`、`2026-12-16 close=123.28`、
`2026-12-18 high=141.72` —— **模型引用的都是真实价位**，只是 DeepSeek 把它们回成了 **JSON 字符串**
（`"137.77"`），而 `_number` 当时只认 `int/float` → 被误判为「价位幻觉」降级。

修法：`_number` 对**数值字符串**按 `float` 解析（空串/非数值仍返回 `None`），解析后照旧走**事实价位集合**校验
（`141` / `"141"` / `"abc"` 依旧被拒）；新增单测 `test_validate_focus_accepts_numeric_strings_after_fact_check`
与 `test_validate_focus_degrades_hallucinated_price`（`"abc"` / `"141"`）。修后真实一轮 `problems == []`（见 §B）。

