# 卡 9-54 · Binance 清算流采集器（3 个月免费路线，**只采集不接信号**）

- **状态**：📝 待批准（2026-12-25 用户选：真清算数据先走「采集 3 个月」免费路线）
- **前置**：9-51（统计口径）、9-28（`data/bars` 缓存与 gitignore 先例）
- **预估**：0.5–1d

## 0. 背景（为什么是「采集」而不是「接入」）

- 真清算数据：Coinglass **付费**；Binance 公共 WS `!forceOrder@arr`（全市场强平流）**公开但只有实时、无历史**
  ⇒ 想算「扫荡后反转率」的真清算口径，只能**自己长期落盘**（3 个月后再看样本够不够）；
- 免费替代（现网）是 `volume_profile` 成交密集带代理（`UNKNOWN fuel_type`），9-51 读数已表明「扫荡本身无优势」；
- **关键约束**：项目**禁新增依赖** ⇒ 不能直接用 `websockets` 库。两条路（**待你拍板 D1**）：
  - **A**：用标准库 `socket` + `ssl` 手写最小 RFC6455 客户端（握手/文本帧/ping-pong/重连，~150 行 + 假 socket 单测）；
  - **B**：申请例外，把 `websockets` 加进 `pyproject.toml`（需你明确批准改依赖）。

## 1. 目标

1. `services/sources/binance_forceorder.py`（新）：连 `wss://fstream.binance.com/ws/!forceOrder@arr`，
   解析 `{"o":{"s":symbol,"S":side,"p":price,"q":qty,"T":time}}` → `LiquidationEvent(symbol, side, price, qty, ts)`；
2. `scripts/collect_liquidations.py`（新）：按天落盘 `data/liquidations/YYYY-MM-DD.jsonl`（**gitignore**）、
   断线退避重连（`BACKOFF_S` 复用 9-46 口径）、`--minutes` 限时（本机可控）、心跳/统计日志；
3. **只采集**：不接 adapter / 引擎 / 提醒；3 个月后按 9-51 同口径统计真清算带再评估。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/binance_forceorder.py`（新）+ 单测（假 socket / 假帧）
- [ ] `scripts/collect_liquidations.py`（新）+ 单测（限时 / 落盘 / 重连）
- [ ] `.gitignore` 加 `data/liquidations/`；本卡 + 证据 + README

## 3. 非任务范围

- [ ] 不改任何 adapter / engine / execution / thresholds；不接提醒/AI
- [ ] 不加依赖（除非 D1 选 B 且你明确批准）；不接付费源

## 4. 裁决（待批准时确认）

- **D1｜传输实现待拍板**：A（标准库手写 RFC6455）/ B（申请加 `websockets` 依赖）；
- **D2｜字段最小化**：只落 `ts/symbol/side/price/qty`（不落原始帧，省空间）；
- **D3｜落盘安全**：按天 append-only JSONL、单行一条、坏行跳过计数（不静默吞）；
- **D4｜不接信号**：采集器不进任何判定链路；3 个月后才谈「能否替代代理」。

## 5. 验收标准（待批准后补齐 `<!-- check: ... -->`）

- [ ] 帧解析（正常/坏帧/大写方向）单测；[ ] 限时采集 + 原子落盘；[ ] 断线重连退避；
      [ ] 引擎/适配器/依赖零改动；[ ] lint/format/mypy/lint-imports/全量测试通过

## 6. 回退方案

删两个新文件 + `.gitignore` 一行；数据在 gitignore 内，删目录即可。

## 7. 读数（实现期回填）

（首轮 `--minutes 5` 实测：连接成功率、事件条数、文件大小）

## 8. 修订记录

- 2026-12-25 立项（用户选「先走 3 个月免费采集」）：传输实现（A/B）待拍板；只采集不接信号。
