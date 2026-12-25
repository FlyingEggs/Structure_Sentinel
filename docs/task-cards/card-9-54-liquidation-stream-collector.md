# 卡 9-54 · Binance 清算流采集器（3 个月免费路线，**只采集不接信号**）

- **状态**：✅ 已完成（2026-12-25 实现 + 证据；用户：采集路线 + **批准加 `websockets` 依赖（D1=B）**；
  真网冒烟见 §7.1：**握手通、本机不推流**，待用户本机跑 `--minutes 5` 验证）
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

- **D1｜传输实现 = B（已拍板 2026-12-25）**：**用户批准加 `websockets` 依赖**（同步客户端
  `websockets.sync.client.connect`，不用 asyncio；连接函数可注入，单测用假连接）；
  这是本卡唯一允许改 `pyproject.toml` / `uv.lock` 的地方（`uv add websockets`）；
- **D2｜字段最小化**：只落 `ts/symbol/side/price/qty`（不落原始帧，省空间）；
- **D3｜落盘安全**：按天 append-only JSONL、单行一条、坏行跳过计数（不静默吞）；
- **D4｜不接信号**：采集器不进任何判定链路；3 个月后才谈「能否替代代理」。

## 5. 验收标准 (Acceptance Criteria)

- [x] 帧解析（对象/数组、忽略非 forceOrder、坏帧精确路径） <!-- check: uv run pytest tests/test_sources_binance_forceorder.py -q --no-cov -k parse_ -->
- [x] 流：到时限即停 / 断线重连退避 / 坏帧跳过告警 <!-- check: uv run pytest tests/test_sources_binance_forceorder.py -q --no-cov -k stream_ -->
- [x] 退避取档、超出沿用末档 <!-- check: uv run pytest tests/test_sources_binance_forceorder.py -q --no-cov -k backoff_ -->
- [x] 按天 append-only 落盘（不覆盖） <!-- check: uv run pytest tests/test_collect_liquidations.py -q --no-cov -k append_events -->
- [x] 采集统计与 `--max-events` 上限 <!-- check: uv run pytest tests/test_collect_liquidations.py -q --no-cov -k collect_ -->
- [x] 入口/参数校验（坏参数退出码 2） <!-- check: uv run pytest tests/test_collect_liquidations.py -q --no-cov -k main_ -->
- [x] `websockets` 已进依赖（D1=B，用户批准） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('pyproject.toml').read_text(encoding='utf-8'); sys.exit(0 if 'websockets' in t else 1)" -->
- [x] `data/liquidations/` 已 gitignore <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/liquidations/' in t else 1)" -->
- [x] 引擎 / 适配器 / 执行层 / 阈值零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/adapters/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

删两个新文件 + `.gitignore` 一行；数据在 gitignore 内，删目录即可。

## 7. 读数（实现期回填）

### 7.1 真网冒烟（2026-12-25 本机）——**握手通了，流没推**

`uv run python scripts/collect_liquidations.py --minutes 1 --json` → `{"batches": 0, "events": 0, "bytes": 0,
"notional_usd": 0.0, "top_symbols": []}`，stderr **无任何告警**（没有断线/坏帧/连接错误）。

一次性诊断脚本（连着对比两条流，读后删除）：

| 流 | 连接 | 窗口 | 收帧 |
|---|---|---|---|
| `wss://fstream.binance.com/ws/btcusdt@aggTrade`（对照：正常情况下 10+ 帧/秒） | **1.41 s 成功** | 20.5 s | **0** |
| `wss://fstream.binance.com/ws/!forceOrder@arr`（本卡目标） | **1.19 s 成功** | 65.8 s | **0** |

⇒ **本机环境 WS 握手成功但不推流**（同刻 HTTP 到 Binance 正常，见卡 9-51 的 3000 根 K 线读数）——
连最忙的 aggTrade 都是 0 帧，所以**不是本卡代码的问题**；同时「连接 → `recv(timeout=1s)` 循环 → 到时限」
这条路径确实走到了（无异常、无告警、按时退出）。

**遗留（待用户本机验证）**：在能收到推流的机器上跑
`uv run python scripts/collect_liquidations.py --minutes 5 --json`，确认 `events > 0` 且
`data/liquidations/<日期>.jsonl` 有行；然后按天常驻（3 个月后再按 9-51 同口径统计真清算带）。

### 7.2 门禁读数（2026-12-25 本机）

- 单测 **21 例**：`tests/test_sources_binance_forceorder.py` 13（解析 / 坏帧精确路径 / 到时限 / 断线重连退避 /
  坏帧跳过告警 / 退避取档 / 默认 URL / `_default_connect` 传参）+ `tests/test_collect_liquidations.py` 8
  （按天 append / 统计与 `--max-events` / 入口文本与 JSON / 坏参数退出码 2 / 摘要行）；
- 全量 **4583 passed**，分支覆盖 **99.48%**；`binance_forceorder.py` 116 stmts **99%**（唯一未覆盖分支 = Protocol stub）；
- ruff check / ruff format --check / mypy（**310 文件**）/ lint-imports：0 error；
  `coverage_guard` 131 文件全 ≥90%；`diff_coverage` **99.54%**；
- 依赖：`uv add websockets`（`pyproject.toml` +5 行、`uv.lock` +293 行）——**本卡唯一改依赖处**（D1=B 用户批准）；
- `.gitignore` 增 `data/liquidations/`（落盘只在本地）。
