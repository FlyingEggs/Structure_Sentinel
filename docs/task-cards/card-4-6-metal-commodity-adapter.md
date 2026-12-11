# 卡 4-6 · 黄金 + 商品期货适配器（CFTC / 席位 / 夜盘 / 合规）

- **状态**：待批准
- **前置**：4-3（RiskGate 合规闸门）、4-5（客户端风格）
- **解锁**：实盘卡 4-10
- **方案依据**：`docs/architecture.md` §3.1 §3.3 §7.1 §8 §9
- **本卡最复杂**：首次引入"时段/涨跌停/保证金/换月/合规"五类**执行可行性**约束。

## 1. 目标
新增两个适配器，把异构数据翻译成标准 `EngineInput`：
- 黄金：CFTC 净多 + 黄金 ETF 流向 → 燃料与资金；伦敦/纽约时段；
- 商品期货：龙虎榜席位净多/净空 + 期限结构 → 燃料与资金；日盘 + 夜盘、涨跌停、保证金、换月日、`REPORT_REQUIRED`。

## 2. 修改范围（In-Scope）
- [ ] 新增 `services/sources/cftc.py`、`services/sources/eastmoney.py`、`services/sources/exchange.py`
      统一注入 `HttpTransport`，异常收敛 `DataSourceError`，只返回 payload
- [ ] 新增 `tests/fixtures/{cftc_gold, eastmoney_seats_rb, exchange_quote_rb, calendar_commodity}.json`
- [ ] 新增 `services/adapters/metal.py`
      `MetalAdapter`：CFTC 净多变化 → `zones`（填 `FuelSide.quality`/`source="cftc_net_long"`）；
      资金 → **`CapitalFlow`**（`cftc_net_long`/`etf_gold_flow`/`net_buy_ratio`/`volume_change_pct`）
      `session_state`：伦敦/纽约时段；`constraints`：`leverage_cap=2.0`、`t_plus=0`、`compliance=FREE`
- [ ] 新增 `services/adapters/commodity.py`
      `CommodityAdapter`：席位净多/净空 → `zones`（填 `FuelSide.quality`/`source="eastmoney_seat"`）；
      资金 → **`CapitalFlow`**（`roll_yield`/`term_structure`/`seat_net_long_change`/`seat_consensus`/`net_buy_ratio`/`volume_change_pct`）
      `session_state`：日盘 + 夜盘（分品种，含 `is_holiday_eve` 夜盘关闭）
      `constraints`：`price_limit_pct`、`margin_ratio`、`next_rollover_date`、`compliance=REPORT_REQUIRED`、
      `leverage_cap=2.0`，并从 `params.programmatic_report_filed` 读取报备状态供 `RiskGate` 判定
      `translate_order(plan, *, main_contract)`：返回带 `contract_month` 的 `OrderInstruction`（本卡只做翻译，不执行）
- [ ] 新增 `data/instruments/{gold,rebar,soybean_meal}.json`
      gold：`stop_distance_pct=0.008`、`anchor_symbols=("REAL_YIELD",)`、`fuel_min_strength=2.1e8`；
      rebar/meal：`max_position_pct=0.08`、`time_stop_days=10`、`stop_method="ATR"`、`atr_multiplier=2.5`、
      `fuel_min_strength=5000`、`blackout_minutes_before=30`、`blackout_minutes_after=30`、
      `max_trades_per_day=2`、`cooldown_after_loss_minutes=120`、`programmatic_report_filed=false`
- [ ] 修改 `services/adapters/__init__.py`：注册 `"gold"`、`"xag"`、`"rebar"`、`"soybean_meal"`
- [ ] 新增 `tests/test_adapters_metal.py`、`tests/test_adapters_commodity.py`、`tests/test_session_rules.py`

## 3. 非任务范围（Out-of-Scope）
- [ ] **不改 `engine/`**（验收项：`git diff --stat engine/` 为空）
- [ ] 不做 CTP 真实连接、不做实盘下单（留 4-10）
- [ ] 不做换月自动移仓策略（本卡只提供 `next_rollover_date` 与提示）
- [ ] 不做席位数据的盘后增量更新调度
- [ ] 不新增依赖（`zoneinfo` 为 stdlib）

## 4. 实现约束
- 时段判定必须支持跨日（夜盘 21:00–23:00 属次日交易日），用纯函数 `in_trading_hours(now_utc, hours) -> bool` 并单测
- `is_holiday_eve` 命中时，夜盘一律 `is_open=False`
- 涨跌停/保证金只作为**约束数据**透传，不在 adapter 内做拦截（拦截在 RiskGate）
- 席位数据缺失 → `completeness` 降低，由 `quality_gate` 决定是否可交易（**禁止**用 0 填充冒充真实值）
- 商品期货燃料口径：席位净多变化（手）→ `notional_usd` 需乘合约乘数并在文档注明换算表位置
- 禁止在 adapter 内出现"买/卖/开仓/平仓"等指令文案

## 5. 验收标准
- [ ] `uv run pytest` 全绿，覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] **`git diff --stat src/structure_sentinel/engine/` 为空**
- [ ] 黄金：CFTC 净多增加 → `unconsumed_above_usd > 0`；ETF 流出 → `funding.etf_net_flow_usd < 0`
- [ ] 商品：席位净多 → 上方燃料；展期 BACK → `funding` 判定为正向
- [ ] 夜盘 22:00（交易日）→ `session_state().is_open is True`；节前夜盘 → `False`
- [ ] `rebar` 约束：`price_limit_pct == 7.0`、`margin_ratio == 0.12`、`compliance_status == "REPORT_REQUIRED"`
- [ ] RiskGate 联动：rebar `live=True` → `REJECT("COMPLIANCE_NOT_FILED")`；`live=False` → `APPROVE(reason="PAPER_BYPASS_COMPLIANCE")`
- [ ] `translate_order()` 输出 `contract_month` 非空
- [ ] `git diff --stat` 仅含上述 12 个文件
- [ ] 定向变异：两个 adapter + 三个 client survived = 0

## 6. 回退方案
删除两个 adapter 与注册表 4 行即可回退；约束数据缺失时 `quality_gate` 会拒绝交易，不会产生"裸奔下单"。
