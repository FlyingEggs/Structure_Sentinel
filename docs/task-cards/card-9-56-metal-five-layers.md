# 卡 9-56 · 金属/原油五层输入接线（macro / bars / state / events / fragility）

- **状态**：📝 待批准 → **已批准并实现**（2026-12-25 用户「按照 1-2-3 顺序做」，其中 1 = 本卡）
  → **✅ 已完成**（三品种 `data_gaps` 全部清零，见 §7.1）
- **前置**：9-47（金报价 Binance）、9-48（CFTC/ETF 真源 + 银 B + 并入原油）、9-49（FRED 共享缓存）、
  8-13（美股的 macro/events/fragility 口径，本卡**照抄同一口径**）
- **预估**：0.5–0.75d

## 0. 背景（9-48 §7.1 真网读数）

9-48 之后 `gold` / `xag` / `crude_oil` 三行不再 ERROR，但三行仍全部是 `NO_TRADE`，
`data_gaps` 都是同一串：**`macro, state, bars, events, fragility`**。

原因：金属适配器（4-6 立项）**只**接了报价 / CFTC / ETF 三路，`EngineInput` 的
`bars` / `macro` / `events` / `fragility` 四个字段从来没填过（`state` 是 `bars` 的派生 ——
`services/decision.py:161` 明确：有 `bars` 就自动摘掉 `state` 缺口）。对照组：
加密（7-x + 9-49）与美股（8-13）都已接这四项。

## 1. 目标

1. **bars（L0.5 / L6 的输入）**：每品种取最近 `max(bars_required, 2×bars_confirmation)` 根日线
   （默认 100 根）→ `PriceBar` 元组；取不到 → `()` + warning（不阻断，与美股 8-11 同口径）。
   - 金：Binance 现货日线（`PAXGUSDT` → `XAUTUSDT`，与 9-47 报价同一源与顺序）；
   - 银：新浪期货 `AG0` 日线（与 D5 报价同一源）；
   - 原油：Yahoo `CL=F` 日线（新增多根支持）；
2. **macro（L0）**：FRED 三序列（`DTWEXBGS` / `DGS10` / `DFII10`）→ `MacroState`
   （与美股 8-13 **逐字段同口径**：缺 key / 全失败 → `None`；单序列失败只让该字段 `None`）；
3. **events（L10）**：注入非空时以注入为准；否则 `FredCalendar` + `opex_windows` 回退
   （与美股 8-13 同一实现路径，含「缺 key 只保留 OPEX 窗口」）；
4. **fragility（L3.6）**：`compression_percentile(bars)` / `deviation_percentile(bars)`（8-13 同一对函数）；
5. 不做：不改引擎/阈值/闸门/评分；不改报价链与 CFTC/ETF 口径；不加新依赖。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/yahoo.py`：新增「多根日线」支持（`range=6mo`，取末 N 根）
- [ ] `src/structure_sentinel/services/adapters/metal.py`：`_bars` / `_macro` / `_calendar_windows` /
      `_fragility` 四项 + `fetch_engine_input` 填 `bars/macro/events/fragility`
- [ ] `tests/test_adapters_metal.py`：bars / macro / events / fragility 四条新用例（含降级路径）
- [ ] `tests/test_sources_yahoo.py`：多根日线解析 + 截断 + 错误路径
- [ ] 文档：本卡 + 证据 + README 行 + 样例（三行 `data_gaps` 前后对比）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`services/decision.py`、`services/thresholds.py`、`execution/risk_gate.py`
- [ ] 不改 `metal.METAL_QUOTE_SYMBOLS` / `SINA_QUOTE_SYMBOLS` / `YAHOO_QUOTE_SYMBOLS` / `METAL_CONTRACT_SPECS`
- [ ] 不改 CFTC / ETF 的口径（9-48 已拍板）
- [ ] 不加新依赖、不改 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜照抄美股 8-13 的宏观口径**：不新造字段、不改阈值；`MacroState` 四字段与 us_stock 逐字一致
  （`dxy` / `us10y_yield` / `real_yield` / `dxy_change_pct`），`DXY_SERIES="DTWEXBGS"` 等常量同值
  （与 8-13 D5 的「不抽公共模块」同先例：btc/us_stock 各持一份，metal 再持一份）；
- **D2｜bars 是按品种的源，不做跨品种兜底**：金 Binance → 银新浪 → 原油 Yahoo；
  各自失败就 `()` + warning（不猜、不借别的品种的线）；宁可少一层也不造数；
- **D3｜events 的优先级不变**：调用方注入的 `events` 非空 ⇒ 完全以注入为准（9-47 起的既有契约）；
  只有空的时候才走日历（美股 8-13 同款）；
- **D4｜fragility 只由 bars 派生**：两分位都算不出 → `None`（不猜），`data_source` 如实写哪几个分位算出来了；
- **D5｜`state` 不单独接**：它是 `bars` 的派生（`services/decision.py:161`），`bars` 一到位它自动消失。

## 5. 验收标准 (Acceptance Criteria)

- [x] 金属 `EngineInput` 带 bars/macro/events/fragility <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k "bars_and_fragility or macro_comes_from_fred or events_fall_back_to_opex" -->
- [x] 缺 FRED key 时 macro=None、events 只剩 OPEX（降级不报错）<!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k "without_fred_key" -->
- [x] 日线取不到 → bars=() + warning（不阻断判定）<!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k "bars_unavailable" -->
- [x] Yahoo 多根日线（截断 + 坏包装报错）<!-- check: uv run pytest tests/test_sources_yahoo.py -q --no-cov -k "bars" -->
- [x] 引擎 / 阈值 / 闸门 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

四项各自独立降级：`bars=()` / `macro=None` / `events` 只剩 OPEX / `fragility=None`。
要整体回退就删掉 `fetch_engine_input` 里新增的四个关键字参数（三行改动），回到 9-48 的行为。

## 7. 读数（实现期回填）

### 7.1 真网读数（2026-12-25，本机，已注入 `FRED_API_KEY`）

`watchlist_report --instruments gold,xag,crude_oil`：

| 品种 | 改前（9-48） | 改后（本卡） |
|---|---|---|
| gold | NO_TRADE，`data_gaps = macro, state, bars, events, fragility` | **NO_TRADE，`data_gaps = -`（全清）** |
| xag | 同上 | **NO_TRADE，`data_gaps = -`** |
| crude_oil | 同上 | **NO_TRADE，`data_gaps = -`** |

- 三行的 `state` 也随之消失（D5：它是 `bars` 的派生）；
- **一次瞬态超时**（如实记录）：首轮 `crude_oil` 报 `The read operation timed out`（Yahoo 请求）；
  单独重跑立即通过，且 Yahoo `range=6mo` 探针 **1.3 s / 100 根**（`2026-08-05 → 2026-12-24`）⇒ 判为网络抖动，
  不是代码缺陷；`_bars` 的降级（`()` + warning）保证这类抖动只让 L0.5/L6 本轮不生效、不阻断判定。
- 三行**仍都是 `NO_TRADE`**，原因 `L3_NO_DIRECTIONAL_BIAS`（CFTC 周度净多变化给不出方向偏置）——
  这属于**策略口径**，不是数据缺口。

### 7.2 门禁

全量 **4661 passed**，分支覆盖 **99.25%**；ruff / ruff format / mypy（318 文件）/ lint-imports 全 0；
`coverage_guard` 133 文件全部 ≥90%；`card_check --strict` 9/9 PASS（证据入库）。

## 8. 修订记录

- 2026-12-25 立项（由 9-48 §7.1「三行仍 NO_TRADE、缺口同一串 macro/state/bars/events/fragility」派生）。
