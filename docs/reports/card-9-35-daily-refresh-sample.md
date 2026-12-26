# 卡 9-35 样例 · 每日预处理编排（2026-12-22 实测）

- **命令**：`uv run python scripts/daily_refresh.py --force --json`（本机，20:25:46 起，总耗时 ≈ **2 分 6 秒**）
- **计划任务**：`StructureSentinel DailyRefresh`（每天 **08:20**，下次运行 2026-12-23 08:20）

## A. `--dry-run --json`（不执行任何子进程）

```json
{
  "dry_run": true,
  "steps": [
    {"name": "bars", "command": ["scripts/batch_bars.py", "--workers", "4"]},
    {"name": "watchlist", "command": ["scripts/watchlist_report.py", "--out-json", "data/state/latest.json"]},
    {"name": "packets", "command": ["scripts/build_packets.py", "--watchlist-json", "data/state/latest.json"]},
    {"name": "ai", "command": ["scripts/ai_report.py"]}
  ]
}
```

## B. 真实一轮（`--force --json`；`data/state/daily_refresh.json`）

```json
{
  "version": 1,
  "day": "2026-12-22",
  "generated_at": "2026-12-22T12:25:46Z",
  "ok": true,
  "partial": false,
  "steps": {
    "bars": {"rc": 0, "seconds": 0.5, "stderr": ""},
    "watchlist": {"rc": 0, "seconds": 123.9, "stderr": "…缺少 FRED_API_KEY，L0 宏观本轮不生效；缺少 FRED_API_KEY，L10 事件日历只保留 OPEX 算法窗口；决策失败（xag）：网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING]…"},
    "packets": {"rc": 0, "seconds": 0.3, "stderr": ""},
    "ai": {"rc": 0, "seconds": 1.3, "stderr": ""}
  }
}
```

- **bars 0.5 s**：今天已抓过一次（80/80 缓存命中，秒回）；冷启动（首次抓 80 品种）约 2–4 分钟。
- **watchlist 123.9 s**：18 品种十层日报（逐品种多源取数 + `--out-json data/state/latest.json`）；
  stderr 里的 `缺少 FRED_API_KEY`（L0/L10 降级）与 `xag` 网络失败（该品种 `ERROR` 行）都是**既有降级路径**、不影响退出码。
- **packets 0.3 s**：80 份 packet 重出（`with_bars=80 / with_ten_layer=8`）。
- **ai 1.3 s**：当天产物已在（`called=2`、重点 12、state 记录 12 品种）→ `already_covered`，**不调 API**。
- **实现期修的两个问题**（如实记录）：
  1. Windows 控制台按 GBK 输出 → 子进程 stderr 按 UTF-8 解码出乱码、`_emit` 写 stdout 时 `UnicodeEncodeError` 崩掉整轮
     → 修：子进程注入 `PYTHONIOENCODING=utf-8`；`_emit` 改用 `_safe_write`（不可编码字符降级替换）。
  2. `--steps` 子集成功会写 `ok=true` 挡住当天全量跑 → 状态加 `partial` 字段，`_today_done` 只认**全量**成功。

## C. 每天 08:20 之后会发生什么

```
08:20  daily_refresh：bars（80）→ watchlist（18 品种十层，latest.json）→ packets（80，ten_layer 8）→ ai（按需，≤2 次调用）
08:50  monitor --digest 首个 slot：读 data/ai/<当天>.json → 新格式邮件（总结 → 逐品种详情+虚线 → AI 叙事 → 口径）
08:50…23:50 其余 15 个 slot：复用同一份 AI 产物（0 次调用）
```
