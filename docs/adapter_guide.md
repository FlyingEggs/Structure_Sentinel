# 如何新增一个品种（5 步）

> 配套方案：`docs/architecture.md` §3、§7。目标是：**只加适配器 + 参数文件，引擎一行不改**。

## 第 1 步：写适配器

新建 `src/structure_sentinel/services/adapters/<instrument>.py`，实现引擎需要的五个能力
（参考 `btc.py` 与 `us_stock.py`）：

| 方法 | 职责 | 禁止 |
|---|---|---|
| `params` | 返回本品种 `InstrumentParams` | 不要在方法里做判定 |
| `fetch_engine_input()` | 抓数 → 装配 `EngineInput`（`market` / `capital` / `constraints` / `quality` / `events`） | 不要做五步判定 |
| `session_state(now)` | 交易时段（含闭市） | 不要读系统时间，必须用传入的 `now` |
| `event_windows()` | 财报/期权到期/宏观事件窗口 | 不要硬编码具体日期 |
| `anchor_symbols()` | 相关性锚定资产 | 不要写死在方法里，取 `params.anchor_symbols` |
| `translate_order(plan)` | 计划 → 品种指令 | 不要记录/执行下单 |

硬约束：
- 数据源必须可注入（`HttpTransport` 端口），测试用 fixture，**禁止真实网络**；
- 时间换算必须显式；本仓**不允许新增 `tzdata` 依赖**，美股用 `us_stock.py` 里的 DST 规则；
- 适配器内不得出现"买/卖/开仓/平仓"等指令文案。

## 第 2 步：填参数文件

新建 `data/instruments/<instrument>.json`（字段含义见 `docs/config_reference.md`）。
只写与代码默认值不同的项即可，未写的键继承默认值。

## 第 3 步：注册（1 行）

在 `src/structure_sentinel/services/adapters/__init__.py` 的 `_REGISTRY` 里登记
「参数 + 工厂」成对的一条记录。**登记后 `--instrument` 会自动接受该品种**，无需改 CLI。

## 第 4 步：录 fixture 并写契约测试

- 在 `tests/fixtures/` 放入录制样本（`<source>_<symbol>.json`）；
- 新建 `tests/test_adapters_<instrument>.py`，至少覆盖：
  1. 燃料映射（哪个字段 → 上/下、方向、质量、来源）；
  2. 资金字段映射；
  3. 交易时段（盘中/盘前/盘后/闭市，含夏令时与周末）；
  4. 未知/损坏响应 → `DataSourceError`（结构化字段路径）；
  5. `translate_order` 字段一一对应。

## 第 5 步：跑门禁并确认引擎零改动

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run lint-imports
uv run pytest
git diff --stat src/structure_sentinel/engine/   # 必须为空
uv run mutmut run <新适配器变异体>                 # 新增模块 survived 必须为 0
```

## 常见坑

| 坑 | 现象 | 解法 |
|---|---|---|
| 在适配器里做判定 | 引擎测试没法覆盖、变异体杀不掉 | 判定一律留在 `services/` 或 `engine/` |
| 燃料口径混用 | 把 GEX 名义额当成交额相加 | 只用「燃料/距离」结构比，看 `docs/architecture.md` §3.3 |
| 时间换算读系统时钟 | 回测无法复现 | 一律用传入的 `now` / 注入 `clock` |
| 忘记注册参数文件 | `--instrument` 报未知品种 | 第 3 步 + 第 2 步都要做 |
