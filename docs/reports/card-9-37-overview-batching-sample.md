# 卡 9-37 样例 · 概览层分批（`--mode full`，2026-12-23）

- **命令**：`uv run python scripts/ai_report.py --mode full --dry-run --json`（不读 key、不调 API、不写 `data/ai`）
- **输入**：`data/packets/`（9-32 缩容后的 **80** 份 packet；`ten_layer` 覆盖 16 个）
- **批大小**：`OVERVIEW_BATCH_SIZE = 30`（`--overview-batch` 可覆盖，`1..200`）

## A. `--mode full --dry-run --json`

```json
{
  "dry_run": true,
  "model": "deepseek-chat",
  "prompt_version": 1,
  "packets": 80,
  "overview_bytes": 21966,
  "overview_batches": 3,
  "overview_chunks": [
    {"batch": 1, "items": 30, "bytes": 8044},
    {"batch": 2, "items": 30, "bytes": 8123},
    {"batch": 3, "items": 20, "bytes": 5799}
  ],
  "focus_calls": 3,
  "focus": [
    {"asset": "crypto", "items": 7, "bytes": 12314},
    {"asset": "us", "items": 4, "bytes": 5698},
    {"asset": "commodity", "items": 1, "bytes": 2005}
  ],
  "summary_bytes": 699
}
```

- `overview_bytes` = 各批之和（8044 + 8123 + 5799 = **21966**；单批口径改为 0 的旧风险：整份 80 条一次性送 → 需 ≥4096 token 输出，见卡 9-32 §7）。
- 调用数（`--mode full`，80 品种）：概览 **3** 批 + 重点按资产 **3** 组 + 跨品种 **1** = **7 次**
  （9-31 原口径是 1 + 3 + 1 = 5 次，但概览在 2048 token 下必被截断 → 记 `error`、整层作废）。
- 每批 30 条 ≈ 8044–8123 B prompt；按实测每条约 41–51 output token，30 条 ≈ 1230–1530 token ⊂ 2048（留 ~25% 余量）。

## B. 默认 `focus` 模式对照（未变）

```json
{
  "calls_planned": 2,
  "dry_run": true,
  "focus_bytes": 17754,
  "focus_items": 12,
  "mode": "focus",
  "model": "deepseek-chat",
  "packets": 80,
  "prompt_version": 1,
  "skipped_items": 68
}
```

- 分批只作用于 `--mode full`；**默认 `focus` 模式零改动**（0 次概览调用、≤2 次/天预算）。

## C. 失败语义（由单测钉住，真实一轮未触发）

| 场景 | 结果 |
|---|---|
| 3 批全成功 | `overview.error = null`，`items` 按批序拼接（同 symbol 只留第一条） |
| 第 1 批失败、其余成功 | `overview.error = "DataSourceError: …"`；其余批条目仍在；`problems` 里一条 `overview: 批 1/3 失败（…）` |
| 3 批全失败 | `overview.error` = 第一批错误；`_all_layers_failed` 视为概览层失败（与 9-31 D5 一致） |
| `--overview-batch 0` / `201` | 退出码 2（`--overview-batch 必须在 1..200 之间`） |
