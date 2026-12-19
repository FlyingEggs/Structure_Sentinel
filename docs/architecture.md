# Structure Sentinel 架构设计（v2.1 冻结版）

> **状态**：方案冻结，4 项裁决已锁定（见 §15 附录 D），可进入实现。
> **覆盖范围**：本仓既有实现（现状）+ 早期 v1 方案（3 层）+ 完整 v2 提案（5 层 + 十层逻辑 + 多品种）。
> **配套执行物**：`docs/task-cards/`（12 张卡，见 `docs/task-cards/README.md`）。
> **门禁**：`ruff check` / `ruff format --check` / `mypy` / `pytest` / `lint-imports` / `mutmut`。

---

## 0. 当前基线（所有卡片以此为参照）

| 指标 | 现状 |
|---|---|
| 测试 | 956 passed，覆盖率 98.81% |
| 变异 | 卡 4-5 新增 6 模块（`us_stock`、`sources.base/gex/etf_flow`、`fuel_structure` 增量、注册表）**survived = 0**；历史遗留 387（全部落在卡 5 范围） |
| 遗留幸存分布 | `snapshot_io` 170、`api/cli` 80、`sources/coinglass` 63、`panel` 49、`engine` 10（等价）、`sources/http` 8、`sources/__init__` 3、`execution` 3（等价）、`confirmation` 1（等价） |
| 已清零 | 核心判定层 98/98；适配层（BTC + ETH + 美股 + 金属 + 商品期货）、参数外置、`gates`、L0~L11（除记录在案的等价）、执行层、状态落盘、数据层基类全部清零 |
| 声明依赖 | 仅 `httpx`（`pyyaml` 只是 dev 侧传递依赖，**不可用于运行时**） |
| Python 目标 | 3.10（无 `tomllib`，参数只能用 JSON） |
| 架构门禁 | import-linter：`api -X-> models`；`snapshot_io` 是唯一快照 I/O 边界 |
| 硬约束 | 面板/引擎**不产出任何开平仓、买卖、加减仓字段或文案** |
| 数据现状 | `data/`：`sample_snapshot.json` + `instruments/`（btc/eth/nvda）+ `history/`（CSV 约定与合成样本在 `tests/fixtures/history/`） |
| 外部参考 | `quant-backtest-validator`（MIT, AuroraCode）：**仅方法论对照**，不引入依赖、不复制代码；判定词汇 `PASS/CONDITIONAL PASS/FAIL/INSUFFICIENT` + `P0..P3` 对齐（卡 4-12） |

---

## 1. 设计原则（7 条铁律 → 每条都有强制手段）

| # | 铁律 | 含义 | 强制手段 |
|---|---|---|---|
| 1 | 引擎零品种分支 | `engine/` 内不允许出现任何品种名/asset_class 判断 | `tests/test_architecture.py` 扫源码禁词 + review 拒收 |
| 2 | 适配器只翻译 | adapter 只做「异构数据 → 标准契约」，不含决策 | 契约测试 + import-linter（`engine -X-> services.adapters`） |
| 3 | 参数外置 | 参数/时段/规则写在 `data/instruments/*.json`，改参数不改代码 | 未知键报错 + 缺省回退单测 |
| 4 | 契约先行 | 先定 `EngineInput / TradePlan / OrderInstruction`，再写实现 | dataclass + `mypy --disallow-untyped-defs` 编译期拦截 |
| 5 | 可插拔 | 新品种 = 1 个 adapter 文件 + 1 个 json | 新卡验收含「`git diff` 仅新增 + 注册表 1 行」 |
| 6 | 人工否决权 | 关键节点保留人工确认 | `GateResult` 三态：`APPROVE / REJECT / NEED_CONFIRM` |
| 7 | 合规前置 | 合规未通过不实盘 | `compliance_status != FREE` → 实盘 `REJECT`，纸交易 `PAPER_BYPASS` |

> 铁律 1 是全系统最贵的一条：守住，第三个品种进来不会腐烂；守不住，两周后 `engine/` 里就会长满 `if symbol == "RB"`。

---

## 2. 自动化分级（10 层 × 机器/人 × 落点）

| 层 | 名称 | 自动化 | 机器负责 | 人负责 | 本仓落点 |
|---|---|---|---|---|---|
| L0 | 大趋势 | 🟢 全自动（数据已接） | DTWEXBGS/DGS10/DFII10 抓取（FRED）+ 周线均线规则 | 鹰派/鸽派定性、措辞微变 | `engine/layers/trend.py` + `services/sources/fred.py`（卡 4-8 / 7-1） |
| L0.5 | 市场状态 | 🟢 全自动 | ADX(14)、ATR%、HH/HL 结构、波动分位 | — | 新增 `engine/layers/market_state.py` |
| L1 | 时间框架 | ⚪ 配置 | — | 全部（INTRADAY/SWING/TREND） | `InstrumentParams.timeframe` |
| L2 | 事件定价 | 🟡 半自动 | 隐含概率分档判定 | 预期差方向、措辞解读 | 现有 `services/event_pricing.py`（薄封装） |
| L3 | 燃料结构 | 🟢 全自动（只读标准字段） | 体量/距离/消耗/集中度计算；卡 8-6 `fuel_type` 形态 + 卡 8-7 `gamma_regime` 反转标记（默认中性） | 燃料质量最终裁定 | 现有 `services/fuel_structure.py` + adapter 供数（`gamma_regime` 由 `CapitalFlow.gex_flip_level` 推导） |
| L3.5 | 基本面锚定 | 🟡 半自动（卡 8-7，默认关闭） | 燃料方向 vs 估值分位/盈利修正 → `ALIGNED/CONFLICT/UNKNOWN`；`CONFLICT` 才抬 L5 门槛、降 L7 仓位（默认倍率 1.0），**不做方向否决** | 锚数据来源与校准 | 新增 `services/anchor.py`（`evaluate_anchor` + `gamma_regime`；`EngineInput.fundamental_anchor`，缺项 `UNKNOWN`） |
| L3.6 | 脆弱性状态 | 🟢 全自动（只给乘数，卡 7-3） | 压缩/拥挤/偏离分位 + 持仓衰减 → 标签与敞口乘数；**不做方向否决** | 阈值与乘数校准 | 新增 `engine/layers/fragility.py`（输入 `EngineInput.fragility`，缺输入 `SKIPPED\|NO_INPUT`）；加密侧由 `services/fragility_metrics.py` + 适配器填 compression/crowding（卡 7-4）；美股由 100 根日线填 `compression_percentile`（`bars:bbw`，卡 8-13） |
| L4 | 资金验证 | 🟢 全自动 | 费率/基差/CVD/OI/ETF/席位 规则化；卡 8-14 `funding`/`capital` 按数据存在与否分流（非衍生品恒 `conflict` + `degraded=True`，不发「矛盾」告警） | — | 现有 `services/funding_flow.py`（`classify_flow` + 卡 8-14 `classify_capital_flow`） |
| L5 | 概率赔率 | 🟡 半自动 | 赔率计算 + 门槛判断 | 概率先验/人工覆盖 | 现有 `services/odds.py` + `services/scenarios.py` |
| L6 | 确认信号 | 🟢 全自动 | 放量收回、回踩不破、量价配合 | 第一根针 vs 第二波边界 | 新增 `engine/layers/confirmation.py` |
| L7 | 仓位管理 | 🟢 全自动 | 仓位=允许亏损÷止损距离、杠杆取 min | — | 新增 `engine/layers/position.py` |
| L8 | 退出机制 | 🟢 全自动 | 止损（`stop_method`：固定距离 / ATR×倍数）/止盈（**满足 R:R 门槛的**下一燃料区，无则合成 `max(2R, min_reward_risk)`）/时间止损；**移动止损**由持有者按 `trail_trigger_r`/`trail_distance_r` 逐 bar 施加（默认关闭，卡 7-8）；**分批止盈**按 `partial_take_profit_r`/`partial_fraction` 先落袋一批（默认关闭，卡 7-10；止损优先，tie 时不分批） | — | 新增 `engine/layers/exit.py`（卡 7-7 接口径；卡 7-8 加 `next_trailing_stop`、卡 7-10 加 `partial_take_profit_level` 纯函数） |
| L9 | 交易心理 | 🔴 不可自动（可强制） | 冷却期、日内次数上限、连亏降档 | 核心纪律 | 新增 `engine/layers/discipline.py` + `execution/trade_log.py` |
| L10 | 黑天鹅 | 🟡 半自动 | 黑名单窗口、仓位乘数、杠杆硬顶 | 黑天鹅判断与应急决策 | 新增 `engine/layers/tail_risk.py` + `services/sources/calendar.py` |

---

## 3. 品种差异与适配层

### 3.1 差异矩阵（适配层是必选项，不是可选项）

| 品种 | 燃料数据源 | 燃料性质 | 资金维度 | 交易时段 | 核心事件 |
|---|---|---|---|---|---|
| BTC/ETH | Coinglass 清算地图、Hyperliquid OI | 强平订单（被动触发） | 费率/基差/CVD/ETF | 7×24 | FOMC、CPI、SEC |
| 美股 NVDA/MSFT/GOOGL/TSLA | GEX、Call/Put 墙、Gamma 翻转位 | 做市商对冲（主动调整） | ETF 流向、Put/Call、IV | 盘前/盘中/盘后 | 财报、FOMC、期权到期 |
| 黄金/白银 | CFTC 净多、ETF 持仓 | 期货持仓 + 实物 ETF | 实际利率、ETF 流向 | 伦敦/纽约 | 实际利率、央行购金、地缘 |
| 商品期货 RB/M/Y | 龙虎榜席位多空、期限结构 | 席位持仓 + 展期收益 | 展期收益、席位净多 | 日盘 + 夜盘（分品种） | USDA、OPEC、政治局、交易所风控 |
| 外汇/指数（预留） | 期货持仓、期权偏斜 | 期货持仓 + 央行干预 | 持仓变化 | 各时段 | 央行决议、经济数据 |

同一个"第 3 层"，在 BTC 是清算地图、NVDA 是 GEX 墙、螺纹钢是龙虎榜席位——**数据源、解读逻辑、触发机制全不同**。

### 3.2 适配器清单

| 适配器文件 | 覆盖 | 燃料源 | 资金源 | 约束/合规 | 卡片 |
|---|---|---|---|---|---|
| `services/adapters/btc.py` | BTCUSDT | Coinglass 热图 | Binance 费率/基差/CVD + ETF | 7×24、T+0、无涨跌停、FREE | 4-1 |
| `services/adapters/eth.py` | ETHUSDT | Coinglass + Hyperliquid | Binance + ETF | 同上 | 4-1 后补 |
| `services/adapters/us_stock.py` | NVDA/MSFT/GOOGL/TSLA | GEX/期权链 | ETF + Put/Call + IV | 盘前盘中盘后、FREE（券商审查） | 4-5 |
| `services/adapters/metal.py` | XAU/XAG | CFTC + ETF | 实际利率 + ETF | 伦敦/纽约、FREE | 4-6 |
| `services/adapters/commodity.py` | RB/M/Y… | 席位 + 期限结构 | 展期 + 席位净多 | 日盘+夜盘、涨跌停、保证金、`REPORT_REQUIRED` | 4-6 |
| `services/adapters/binance_spot.py` | **Binance 现货代币**：PAXG/XAUT（金属代币）+ NVDAB/TSLAB/AAPLB/MSFTB/MSTRB/COINB（股票代币，`*_b` 后缀） | 复用 `CryptoAdapter`；`fuel_source=volume_profile`（成交密集区代理） | 同 `CryptoAdapter`（Binance 现货 K 线；永续数据本机不可达，**手动映射到永续下单**） | 7×24、T+0、FREE（同加密） | 8-1 |
| 预留 | 外汇/指数/期权 | — | — | — | P7 |

### 3.3 翻译规则（统一出口字段）

| 品种 | L3 燃料 → 标准 | L4 资金 → 标准 | L1/L7/L8 约束 → 标准 |
|---|---|---|---|
| BTC | 上下清算区 → `upper/lower` 体量+距离+consumed | 费率/基差/CVD/ETF | 24×7、T+0、无涨跌停、tick 0.01 |
| 美股 | Call Wall / Put Wall / Gamma flip → `upper/lower` | ETF/Put-Call/IV | 盘前盘后、无涨跌停 |
| 黄金 | CFTC 净多变化 + ETF → `upper/lower` | 实际利率、ETF | 伦敦/纽约时段 |
| 商品期货 | 席位净多/净空 → `upper/lower` | 展期收益、席位共识 | 夜盘时间表、涨跌停、保证金、换月日 |

**引擎只读标准字段**（`market.price` / `market.zones` / `market.funding` / `constraints`），不关心底层是清算地图、GEX 还是席位。

---

## 4. 架构（6 层 + 配置横切）

```
┌───────────────────────────────────────────────────────────────────┐
│ ① API 层        api/cli.py（现有）｜argparse｜退出码 0/2/3        │
└───────────────────────────────▲───────────────────────────────────┘
                                │ TradePlan / 渲染文本或 JSON
┌───────────────────────────────┴───────────────────────────────────┐
│ ② 执行层        execution/{risk_gate, order_translator,           │
│                 paper_trader, trade_log}｜唯一出现"下单"的地方      │
└───────────────────────────────▲───────────────────────────────────┘
                                │ TradePlan（纯数字，无动词）
┌───────────────────────────────┴───────────────────────────────────┐
│ ③ 引擎层        engine/pipeline.py + engine/layers/*              │
│                 L0→L0.5→L1→…→L10｜零 I/O｜零品种名                 │
│                 薄封装调用 services/ 的 L2~L5 判定函数              │
└───────────────────────────────▲───────────────────────────────────┘
                                │ EngineInput（标准契约）
┌───────────────────────────────┴───────────────────────────────────┐
│ ④ 适配层        services/adapters/{btc, eth, us_stock,            │
│                 metal, commodity}.py｜异构数据 → EngineInput        │
└───────────────────────────────▲───────────────────────────────────┘
                                │ 原始 payload
┌───────────────────────────────┴───────────────────────────────────┐
│ ⑤ 数据层        services/sources/*｜重试/限流/缓存/降级｜凭证注入   │
└───────────────────────────────────────────────────────────────────┘
┌───────────────────────────────────────────────────────────────────┐
│ ⑥ 配置层（横切）data/instruments/*.json｜Thresholds｜时段/日历/合规 │
└───────────────────────────────────────────────────────────────────┘
```

**依赖方向（import-linter 目标契约）**

```
api → execution → engine → services(L2~L5) → models
                         │                    ▲
                         └── 只读 EngineInput ─┘
services/adapters → models + services/sources   （不得 import engine/execution）
services/sources  → models（仅端口）             （不得 import 上层）
```

契约清单（**卡 4-2 一次性落地，需单独批准 `pyproject.toml` 改动**）：

1. `api -X-> models`（**现有，保留**）
2. `engine -X-> services.adapters / services.sources / execution / api`
3. `services.adapters -X-> engine / execution / api`
4. `services.sources -X-> engine / services.adapters / execution / api`
5. `services -X-> engine / execution / api`

---

## 5. 核心契约

### 5.1 为什么**不改** `MarketSnapshot`

现有 `MarketSnapshot` 8 个字段被 `snapshot_io`（170 个变异体）、`panel`（49）、全部 golden 测试依赖。若改成大字典结构，等于重写唯一 I/O 边界 + 全部测试失效 + 变异基线归零。

**采用组合式扩展**：

```python
@dataclass(frozen=True, slots=True)
class EngineInput:
    market: MarketSnapshot  # 现状形状原样保留
    macro: MacroState | None = None  # L0
    state: MarketState | None = None  # L0.5
    constraints: TradingConstraints = DEFAULT_CONSTRAINTS
    quality: DataQuality = DEFAULT_QUALITY
```

现有 L2~L5 继续读 `market`；新层读 `macro / state / constraints`。**加层不改旧层**。

### 5.2 输入契约（`models/contracts.py`）

```python
AssetClass = Literal["CRYPTO", "US_STOCK", "COMMODITY", "METAL", "FX", "INDEX"]
TrendState = Literal["UP", "DOWN", "RANGE"]
Direction = Literal["LONG", "SHORT", "NONE"]
PolicyStance = Literal["HAWKISH", "NEUTRAL", "DOVISH"]
ComplianceStatus = Literal["FREE", "REPORT_REQUIRED", "RESTRICTED"]


@dataclass(frozen=True, slots=True)
class SessionState:
    is_open: bool
    label: str  # "24x7" / "PRE_MARKET" / "NIGHT"


@dataclass(frozen=True, slots=True)
class EventWindow:
    name: str
    starts_at: str  # UTC ISO8601
    ends_at: str


@dataclass(frozen=True, slots=True)
class MacroState:  # L0
    dxy: float | None
    us10y_yield: float | None
    real_yield: float | None
    nasdaq_futures_change_pct: float | None
    policy_stance: PolicyStance
    weekly_trend: TrendState


@dataclass(frozen=True, slots=True)
class MarketState:  # L0.5
    adx_14: float
    trend_direction: TrendState
    volatility_percentile: float  # 0-100
    atr_pct: float


@dataclass(frozen=True, slots=True)
class TradingConstraints:  # L1/L7/L8/L10
    trading_hours: tuple[tuple[str, str], ...]  # (("00:00","24:00"),)
    is_holiday_eve: bool
    t_plus: int
    price_limit_pct: float | None
    margin_ratio: float | None
    leverage_cap: float  # 市场允许值（不是我的风控上限）
    min_order_size: float
    tick_size: float
    compliance_status: ComplianceStatus
    next_rollover_date: str | None


@dataclass(frozen=True, slots=True)
class DataQuality:
    sources: tuple[str, ...]
    staleness_seconds: float
    completeness: float  # 0-1，必填字段填充率


@dataclass(frozen=True, slots=True)
class InstrumentParams:  # 风控层（≠ 引擎阈值 Thresholds）
    instrument: str
    asset_class: AssetClass
    symbol: str
    exchange: str
    timeframe: Literal["INTRADAY", "SWING", "TREND"]
    max_leverage: float
    max_risk_per_trade_pct: float
    max_position_pct: float
    stop_distance_pct: float
    time_stop_days: int
    anchor_symbols: tuple[str, ...]
    blackout_events: tuple[str, ...]
    # —— v2.2 补充：全部带默认值，向后兼容 ——
    currency: str = "USD"
    bars_required: int = 100
    reduce_on_high_surprise: bool = True
    blackout_minutes_before: int = 30
    blackout_minutes_after: int = 15
    stop_method: Literal["TECHNICAL", "ATR", "FIXED"] = "TECHNICAL"
    atr_multiplier: float = 2.0
    target_method: Literal["NEXT_FUEL"] = "NEXT_FUEL"
    fuel_min_strength: float = 0.0
    fuel_max_distance_pct: float = 5.0
    weekly_trend_method: Literal["MA60", "MA200"] = "MA200"
    dxy_rising_block_long: bool = True
    programmatic_report_filed: bool = False


FuelQuality = Literal["HIGH", "MEDIUM", "LOW"]
SurpriseRisk = Literal["LOW", "MEDIUM", "HIGH"]
TermStructure = Literal["BACKWARDATION", "CONTANGO", "FLAT"]
SeatConsensus = Literal["BULLISH", "BEARISH", "SPLIT"]


@dataclass(frozen=True, slots=True)
class MarketEvent:  # L2 输入：一个快照可含多个事件
    name: str
    time: str  # UTC ISO8601
    priced_in_prob: float  # 0-1
    consensus: str
    surprise_potential: SurpriseRisk


@dataclass(frozen=True, slots=True)
class FuelSide:  # L3 每侧燃料（quality/source 供审计与加权）
    level: float
    strength: float  # 名义额或等值（单位由 adapter 负责，见 §3.3）
    distance_pct: float
    quality: FuelQuality
    consumed_ratio: float
    source: str  # coinglass_liquidation / gex_call_wall / eastmoney_seat


@dataclass(frozen=True, slots=True)
class CapitalFlow:  # L4 统一抽象：按资产类别填可选字段，缺数据用 None
    net_buy_ratio: float | None = None
    volume_change_pct: float | None = None
    funding_rate: float | None = None
    basis: float | None = None
    cvd: float | None = None
    open_interest_change_pct: float | None = None
    liquidation_long_pct: float | None = None
    etf_flow: float | None = None
    put_call_ratio: float | None = None
    gex_flip_level: float | None = None
    iv_percentile: float | None = None
    roll_yield: float | None = None
    term_structure: TermStructure | None = None
    seat_net_long_change: float | None = None
    seat_consensus: SeatConsensus | None = None
    cftc_net_long: float | None = None
    etf_gold_flow: float | None = None


# 燃料质量权重（模块常量，避免 dataclass 可变默认值）
FUEL_QUALITY_WEIGHT: dict[FuelQuality, float] = {"HIGH": 1.0, "MEDIUM": 0.7, "LOW": 0.4}
```

### 5.3 输出契约

```python
@dataclass(frozen=True, slots=True)
class TradePlan:  # 引擎出口：纯数字，无动词（卡 4-2）
    symbol: str
    timestamp: str
    direction: Direction
    decision: Literal["TRADE", "NO_TRADE", "WAIT_CONFIRMATION"]
    no_trade_reason: str | None
    confidence: float
    entry_price: float | None
    stop_loss: float | None
    take_profit: float | None
    max_holding_deadline: str | None
    position_size_pct: float | None
    leverage: float | None
    order_type: Literal["LIMIT", "MARKET"]
    reasoning: Mapping[str, str]  # layer_0_trend / … / layer_10_tail_risk


@dataclass(frozen=True, slots=True)
class OrderInstruction:  # 执行层专属（卡 4-3），面板/引擎永不出现
    symbol: str
    side: Direction
    quantity: float
    price: float | None
    order_type: Literal["LIMIT", "MARKET"]
    contract_month: str | None = None
```

### 5.4 指令边界（已裁决 · D1）

- 引擎产出 `TradePlan`（**数字**：仓位比例、止损价、止盈价、截止时间）。
- **面板（`services/panel.py`）永不展示任何仓位/止损/买卖字段**；现有 `test_rendered_output_contains_no_trading_instruction` 与 `test_notes_forbid_directional_instruction` 原样保留。
---

### 5.5 适配器端口：采纳与不采纳（v2.2 补充）

| 补充方案的端口方法 | 处理 | 原因 |
|---|---|---|
| `get_snapshot()` | 并入 `fetch_engine_input()` | 我们交付的不是裸 `MarketSnapshot`，而是 `EngineInput`（含约束/质量），避免再包一层 |
| `translate_order()` | **采纳**，卡 4-3 起进入端口 | 只有执行层能翻译指令；adapter 负责品种特有格式（手数/合约月份） |
| `validate_constraints()` | **不采纳** | 时段/合规/涨跌停的判定必须唯一在 `RiskGate`；放进 adapter 会违反铁律 2（适配器只翻译） |
| `pre_process(raw_data)` | **不采纳** | adapter 内部解析函数已足够，通用钩子只是多一层间接 |

---

## 6. 引擎流水线与早退规则

```python
def run_pipeline(inp: EngineInput, params: InstrumentParams, th: Thresholds) -> TradePlan:
    if not quality_gate(inp.quality, max_staleness_s=60, min_completeness=0.80):
        return TradePlan.no_trade("DATA_QUALITY_BELOW_GATE")

    trend = l0_trend(inp.macro, th)                       # 半自动（卡 4-8）
    if not trend.allowed_directions:
        return TradePlan.no_trade("L0_TREND_BLOCKS")

    state = l05_market_state(inp.state, th)                # 全自动（卡 4-8）
    event = l2_event_pricing(inp.market.event, th)         # 半自动（薄封装）
    if event.surprise_risk == "HIGH" and params.reduce_on_high_surprise:
        return TradePlan.no_trade("L2_HIGH_SURPRISE")

    fuel = l3_fuel(inp.market.zones, inp.market.price, th)      # 现有 fuel_structure
    capital = l4_capital(inp.market.funding, th)                 # 现有 funding_flow
    odds = l5_odds(fuel, capital, event, th, params)             # 现有 odds + scenarios
    if not odds.pass_threshold:
        return TradePlan.no_trade("L5_ODDS_BELOW_THRESHOLD")

    confirm = l6_confirmation(bars, inp.market.price, th)         # 卡 4-2
    if not confirm.confirmed:
        return TradePlan.wait_confirmation("L6_NOT_CONFIRMED")

    position = l7_position(odds, inp.constraints, params)         # 卡 4-2
    exits = l8_exit(odds, confirm, inp.market, params)            # 卡 4-2

    disc = l9_discipline(trade_state, params, clock=clock)        # 卡 4-4
    if not disc.allowed:
        return TradePlan.no_trade(f"L9_{disc.reason}")

    tail = l10_tail_risk(event, params, calendar)                 # 卡 4-4
    size = position.size_pct * tail.position_multiplier

    return TradePlan.trade(direction=fuel.direction, entry=inp.market.price,
                           stop=exits.stop, target=exits.target, size=size, …)
```

**每层输入/输出/早退**

| 层 | 输入 | 输出 | 早退 |
|---|---|---|---|
| 质量闸门 | `quality` | `bool` | `DATA_QUALITY_BELOW_GATE` |
| L0 | `macro` | `{trend, allowed_directions}` | `allowed_directions` 为空 |
| L0.5 | `state` | `{regime, atr_pct}` | — |
| L1 | `params.timeframe` | 无决策 | — |
| L2 | `market.event` | `{priced_in, surprise_risk}` | HIGH + 配置 |
| L3 | `market.zones/price` | `{bias, asymmetry}` | — |
| L3.6 | `inp.fragility`（可选） | `{label, multiplier, assessed, reason}` | — （只乘仓位，绝不早退） |
| L4 | `market.funding`（加密）/ `capital`（股票/金属/商品） | `{sustainability, score}` | 缺数据 → `conflict`（卡 7-2） |
| L5 | L3+L4+L2 | `{odds_ratio, pass}` | 门槛未过 |
| L6 | 价格行为 + 成交量 | `{confirmed, signals}` | `WAIT_CONFIRMATION` |
| L7 | L5 + constraints + params | `{size_pct, leverage, risk_amount}` | — |
| L8 | L5 + L6 + params（+ `bars` 算 ATR） | `{stop, target, deadline}` + 来源标签（`FIXED`/`ATR`/`ATR_FALLBACK`） | `L8_REWARD_RISK_BELOW_MIN`（卡 7-6；卡 7-7 起目标规则已保证 R:R ≥ 门槛，该闸门成为防御性不变量） |
| L9 | `trade_state` + params | `{allowed, reason}` | 冷却/超次/连亏 |
| L10 | 事件日历 + macro | `{blackout, multiplier}` | 仓位打折 |

---

## 7. 参数与配置层

### 7.1 参数表（每品种一套）

| 参数 | BTC | 美股 | 黄金 | 商品期货 | 来源 |
|---|---|---|---|---|---|
| 杠杆上限 | 3x | 2x | 2x | 2x | `min(params.max_leverage, constraints.leverage_cap)` |
| 止损距离基准 | 2% | 1.5% | 0.8% | ATR×2.5 | `params` |
| 单笔最大亏损 | 2% | 2% | 2% | 2% | `params` |
| 最大仓位 | 10% | 10% | 10% | 8% | `params` |
| 时间止损 | 5 天 | 5 天 | 5 天 | 10 天 | `params` |
| 时间框架 | SWING | SWING | SWING | SWING | `params` |
| 相关性锚定 | DXY+NDX+US10Y | NDX+US10Y | 实际利率 | 无 | `params` |
| 黑天鹅窗口 | FOMC/CPI/NFP | FOMC/财报/到期 | 实际利率/央行 | USDA/OPEC/政治局 | `params` |
| 日内最大次数 | 3 | 3 | 3 | 2 | `params` |
| 冷却期 | 60min | 60min | 60min | 120min | `params` |
| 连亏降档 | 3 | 3 | 3 | 2 | `params` |
| 交易时段 | 7×24 | 盘前/盘中/盘后 | 伦敦/纽约 | 日盘+夜盘 | **`constraints`（adapter 提供）** |
| 涨跌停/保证金/换月 | 无/无/无 | 无/无/无 | 无/无/无 | 有/有/有 | **`constraints`** |
| 合规状态 | FREE | FREE | FREE | REPORT_REQUIRED | **`constraints`** |
| 币种 | USD | USD | USD | CNY | `params.currency` |
| 数据长度要求 | 100 | 100 | 100 | 100 | `params.bars_required` |
| 燃料最小体量 | 5e7 | 1e8（GEX） | 2.1e8 | 5000（手） | `params.fuel_min_strength` |
| 燃料最大距离 | 5% | 5% | 5% | 5% | `params.fuel_max_distance_pct` |
| 止损方式 | 技术位 | 技术位 | 技术位 | ATR×2.5 | `params.stop_method` / `atr_multiplier`（**卡 7-7 起 L8 真正读它**：`ATR` → `atr_pct÷100×倍数`，样本不足回退固定距离并标 `ATR_FALLBACK`） |
| 止盈方式 | 下一燃料区 | 同 | 同 | 同 | `params.target_method`（卡 7-7：取「**满足 `min_reward_risk` 的**下一燃料区」，无则合成 `max(2R, min_reward_risk)`） |
| 高意外事件减仓 | 是 | 是 | 是 | 是 | `params.reduce_on_high_surprise` |
| 黑名单前置/后置 | 30/15min | 30/15min | 30/15min | 30/30min | `params.blackout_minutes_before/after` |
| 周线趋势口径 | MA200 | MA200 | MA60 | MA60 | `params.weekly_trend_method` |
| DXY 上行禁多头 | 是 | 是 | 否 | 否 | `params.dxy_rising_block_long` |
| 程序化报备已提交 | — | — | — | false | `params.programmatic_report_filed` |

### 7.2 格式：JSON（已裁决 · D2）

- 项目声明依赖只有 `httpx`；`pyyaml` 仅是 dev 侧传递依赖（mutmut 带入），`uv sync --no-dev` 会 `ImportError`。
- `requires-python >=3.10` → 无 `tomllib`；装 `tomli` 属新增依赖。
- 结论：`data/instruments/*.json` + 复用 `snapshot_io` 校验风格（未知键报错、类型严格、缺省回退）。

```json
{
  "instrument": "btc",
  "asset_class": "CRYPTO",
  "symbol": "BTCUSDT",
  "timeframe": "SWING",
  "max_leverage": 3.0,
  "max_risk_per_trade_pct": 0.02,
  "max_position_pct": 0.10,
  "stop_distance_pct": 0.02,
  "time_stop_days": 5,
  "anchor_symbols": ["DXY", "NDX", "US10Y"],
  "blackout_events": ["FOMC", "CPI", "NFP"],
  "discipline": {
    "max_trades_per_day": 3,
    "cooldown_after_loss_minutes": 60,
    "no_trade_after_consecutive_losses": 3
  }
}
```

### 7.3 参数优先级（唯一规则表，禁止各处自行裁决）

| 冲突项 | 规则 | 唯一实现点 |
|---|---|---|
| 杠杆 | `min(params.max_leverage, constraints.leverage_cap)` | `effective_leverage_cap()` |
| 仓位 | `min(risk_amount / (leverage × 止损距离), params.max_position_pct)`（卡 9-3；`leverage ≤ 0` → 0 + `ZERO_LEVERAGE`） | `engine/layers/position.py` |
| 单笔风险 | `size_pct × leverage × 止损距离 ≤ max_risk_per_trade_pct`（只缩不放）；入场/止损/杠杆任一缺失或非正 → 退回「敞口 ≤ 预算」；`leverage ≤ 0` 时原样放行 | `execution/risk_gate.py`（卡 9-1） |
| 时段 | `constraints.trading_hours` 决定 `can_trade`，config **不可放宽** | `execution/risk_gate.py` |
| 概率 | `market.scenarios` 非空 → 用之；否则 `config.base_rate`；记录 `probability_source` | `engine/layers` L5 封装 |
| 燃料 | `remaining_usd = notional × (1 − consumed_ratio)` **唯一口径** | `LiquidationZone.remaining_usd` |
| 合规 | `compliance_status != FREE` → 实盘 `REJECT` | `execution/risk_gate.py` |

### 7.4 `Thresholds`（引擎口径）vs `InstrumentParams`（品种风控）

- `Thresholds` 承载**跨品种可比口径**（现有 9 项 + 新增 20 项）：
  现有：`priced_probability`、`partial_probability`、`zone_window_pct`、`top_address_concentration`、`squeeze_short_liquidation_share`、`probability_sum_tolerance`、`baseline_probability`、`funding_neutral_band`、`asymmetry_tolerance`；
  卡 4-2：`odds_threshold=1.5`、`min_reward_risk=1.5`（卡 7-6）、`adx_trend_threshold=25`、`atr_pct_range=(1,5)`、`volume_multiplier=1.5`、`retest_tolerance_pct=0.3`、`bars_confirmation=2`；
  卡 4-4：`blackout_position_multiplier=0.5`、`state_staleness_s=60`；
  卡 4-8 / v2.2 补充：`base_rate_up=0.45`、`base_rate_down=0.45`、`base_rate_range=0.10`、`min_sustainable_signals=2`、`cvd_bearish_below=-1e8`、`funding_rate_bearish_below=-0.01`、`funding_rate_bullish_above=0.01`、`etf_flow_consecutive_days=3`、`max_staleness_s=60`、`min_completeness=0.80`；
  卡 7-3（L3.6）：`fragility_compression_below=15.0`、`fragility_crowding_above=90.0`、`fragility_deviation_above=95.0`、`fragility_decay_multiplier=1.0`（1.0 = 只留标签不惩罚）、`min_position_multiplier=0.25`（L10×L3.6 合成乘数的 floor）；
  卡 7-8（移动止损）：`trail_trigger_r=0.0`（**0 = 关闭**，默认；浮盈达 `×R` 才启动跟踪）、`trail_distance_r=1.0`（启动后止损跟到「最有利价 ∓ `×R`」）——路径规则，由持有者（回测 `runner`）逐 bar 施加，**不进 `ExitPlan`/`TradePlan`**；
  卡 7-10（分批止盈）：`partial_take_profit_r=0.0`（**0 = 关闭**，默认；浮盈达 `×R` 先落袋）、`partial_fraction=0.5`（第一批比例，须在 `(0,1)` 开区间）——同样是路径规则，由 `runner` 施加；第一批的价与比例记在 `TradeOutcome.partial_price` / `partial_fraction`，`exit_price`/`exit_reason` 永远描述**剩余腿**。
  卡 8-7（L3 形态 / L3.5 锚定 / L3.6 螺旋，**全部默认中性 = 关闭**）：`gamma_positive_wall_factor=1.0`、`gamma_negative_wall_factor=1.0`（GAMMA_HEDGE 上方墙推力密度乘数：正 Gamma <1 压制、负 Gamma >1 加速）；`anchor_valuation_cheap_below=20.0`、`anchor_valuation_expensive_above=80.0`（估值分位信号区间，0–100）；`anchor_conflict_odds_multiplier=1.0`、`anchor_conflict_position_multiplier=1.0`（`CONFLICT` 才生效）；`spiral_position_multiplier=1.0`（L3.6 螺旋只降仓）。
- `InstrumentParams` 只放**品种风控/数据口径数字**（§7.1 全表）：杠杆、风险、仓位、止损方式、燃料阈值、周线口径、黑名单分钟数、币种、报备状态。
- **口径冲突的裁决**：`odds_threshold` 属引擎口径（跨品种可比），不进品种配置；
  `funding_neutral_band`（还债判定）与新增 `funding_rate_bearish_below/bullish_above`（L4 打分）并存、互不替代，避免改动已清零的 L4 判定。
---

## 8. 数据层（`services/sources/`）

| 数据源 | 覆盖 | 频率 | 限流/降级 | 卡片 |
|---|---|---|---|---|
| Coinglass | BTC/ETH 清算热图/费率/CVD | 实时 | 套餐限流 + 短缓存 | 现有 |
| Binance 公共行情 | BTC/ETH 1h K 线（`data-api.binance.vision`，**无 key**） | 实时 | 1200 req/min；失败降级为 `bars=()` | 7-1 ✅ |
| Binance 合约（`fapi`） | 资金费率 / 持仓量 / taker 买卖差 / 多空比 | 实时 | 权重按端点；失败只让该项为 `None` | 7-2 ✅ |
| Hyperliquid | OI | 实时 | 按 API | 后续 |
| GEX/期权链 | 美股 Gamma + `iv30`（CBOE 延迟期权链 `cdn.cboe.com`，无 key、延迟约 15 分钟；**须浏览器 UA + Referer**） | 盘中（延迟） | 免费、合理频率；无历史期权库 —— `iv_percentile` 由本地滚动历史自算（卡 8-15，`data/history/iv/`） | 4-5、8-9 ✅、8-15 |
| FINRA 卖空量 | 美股每日 `shortVolume / totalVolume`（GitHub Actions 镜像：`data/finra` 分支 `finra/short_volume/latest.json`） | 日频（T+1） | 免费；本机被 Cloudflare 挡 → Actions 每日拉；失败 → `short_volume_ratio=None` | 8-16 ✅ |
| ETF 流向 | 加密/美股/黄金 | 日频 | 按 API | 后续 |
| 东方财富 | 商品席位龙虎榜 | 日频（盘后） | 按 API | 4-6 |
| 交易所行情 | 商品期货 | 实时 | 期货公司 | 4-6 |
| FRED | 广义美元/10Y/实际利率 + release dates | 日频 | 免费（需 `FRED_API_KEY`） | 4-8、7-1 ✅ |
| 事件日历 | CPI/NFP/FOMC（FRED 自动）+ OPEX（算法） | 日频 | 按 API；失败降级为 `events=()` | 7-1 ✅ |

**封装规范**（沿用现有 `HttpTransport` 端口 + `FakeTransport` / `MockTransport` 测试先例）：

```
services/sources/base.py（可选）
  retry(3, 指数退避) + RateLimiter + TTLCache + 结构化降级
  fetch(**kwargs) -> Mapping[str, Any]   # 只返回 payload，不解释语义（语义归 adapter）
  所有异常统一收敛为 DataSourceError（现有类型）
```

**数据质量闸门**（卡 4-1 落地，唯一实现点）：

```python
def quality_gate(
    q: DataQuality, *, max_staleness_s: float, min_completeness: float
) -> bool:
    return q.staleness_seconds <= max_staleness_s and q.completeness >= min_completeness
```

- `completeness` = 必填字段填充率，由 adapter 计算；
- `staleness` 由**注入时钟**计算（禁止读系统时间，保证可回放）；
- 阈值放 `Thresholds`（`max_staleness_s=60`、`min_completeness=0.80`），不散落调用点。

**客户端统一基类（v2.2 补充，卡 4-5 首次落地）**：`retry(max_attempts=3, backoff=2.0)` + `RateLimiter(rate_limit)` + `TTLCache(maxsize=1000, ttl=cache_ttl)`，三者参数从品种配置读取，不允许各客户端自定义。
**接口形态**：首版只用 **REST + 快照回放**；WebSocket 实时订阅留到有了纸交易需求再开（避免为未使用的并发模型付出复杂度）。
**凭证**：只从环境变量读取（现有 `COINGLASS_API_KEY`），配置文件里只允许 `${VAR}` 引用，**禁止明文入库**。

**历史 K 线（卡 7-5 ✅）**：`services/history.py`（分页 `startTime` 递进 → 严格递增 CSV）+ `scripts/fetch_history.py`
负责把多年序列落成 `data/history/*.csv`（**CSV 不入库**，`data/history/README.md` 记命令与指纹约定）。
回测侧供电在 `services/backtest_inputs.py`：**定长尾随窗口 + 逐 bar 现算清算区**（禁止前视），
`scripts/run_backtest.py --zones-from-bars` 走它。

---

## 9. 执行层（唯一出现"下单"的地方）

```
TradePlan → RiskGate(三态) → OrderTranslator(adapter 翻译) → PaperTrader → OrderResult → trade_log
```

**RiskGate 检查顺序（顺序即优先级）**

| # | 检查 | 动作 |
|---|---|---|
| 1 | 合规 `REPORT_REQUIRED` | 实盘 → `REJECT("COMPLIANCE_NOT_FILED")`；纸交易 → `APPROVE(reason="PAPER_BYPASS_COMPLIANCE")` |
| 2 | 交易时段 / 节前夜盘 | 越界 → `REJECT("OUTSIDE_TRADING_HOURS")` / `REJECT("HOLIDAY_EVE")` |
| 3 | 杠杆 | 超 `effective_leverage_cap` → 降杠杆 |
| 4 | 单笔风险 | 超预算（`size×leverage×止损距离 > max_risk_per_trade_pct`）或超 `max_position_pct` → 降仓位（卡 9-1） |
| 5 | 黑天鹅窗口 | `position_size_pct ×= position_multiplier`（默认 0.5）→ `NEED_CONFIRM("BLACKOUT_WINDOW")` |
| 6 | 人工确认节点 | 首笔/大仓位/合规变更/黑窗口/解除冷却 → `NEED_CONFIRM` |

> **可执行计划 = `gate.adjusted_plan or plan`**（卡 9-2）：统一决策入口 `app/decision.py` 的
> 视图、`translate_order`、`trade_log` 记录与 `decision_id` 指纹一律用这份计划；
> `REJECT`（无调整副本）时退回原计划**仅用于展示**，绝不记账。
> **回测 runner 同样过这道闸门**（卡 9-4）：`REJECT` 不建仓；`APPROVE` / `NEED_CONFIRM` 都按
> 可执行计划建仓（回测没有人工确认节点，`NEED_CONFIRM` 按「已确认」口径；session 固定 `BACKTEST` 开放、
> `blackout=False`——L9/L10 在回测的启用另卡）。
>
> **大仓位确认的判据是「超上限」**（卡 9-5）：看**原始计划** `position_size_pct` 是否
> `> params.max_position_pct`，而不是看被闸门缩过的仓位。引擎产出恰好等于上限
> （BTC 默认 0.10）→ 自动放行；外部/手工计划要得更多 → `NEED_CONFIRM / LARGE_POSITION`
> 并给出缩到上限的 `adjusted_plan`。


**人工确认节点**

| 节点 | 触发 | 方式 |
|---|---|---|
| 首次实盘 | 启动后第一笔 | 人工确认 |
| 大仓位 | 上游要求的仓位 > `params.max_position_pct`（默认 10%） | 人工确认（卡 9-5） |
| 合规变更 | `REPORT_REQUIRED` | 确认已报备 |
| 黑天鹅窗口内下单 | 黑名单事件前后 | 人工确认 |
| 连亏解除冷却 | L9 触发 | 人工确认 |

**边界**：本版只到 `PaperTrader` + `trade_log`，`LiveTrader` 单独立卡（涉及真实资金，风险等级最高）。

---

## 10. 测试与质量

### 10.1 测试金字塔（每卡都要走）

| 级别 | 内容 | 工具 |
|---|---|---|
| 契约测试 | adapter 必填字段、`EngineInput` 完整性、`TradePlan` 字段 | pytest |
| 架构测试 | 引擎无品种名、依赖方向 | pytest + `lint-imports` |
| 行为测试 | golden snapshot 回归（`test_panel.py` 12 例，断言不改） | pytest |
| 变异测试 | **新增模块 survived = 0** | mutmut 3.10 |
| 策略验证 | 纸交易 ≥50 笔 / 回测阈值 | 独立卡 4-7 |

### 10.2 架构测试（把铁律变成 CI）

```python
INSTRUMENT_TOKENS = (
    "BTC",
    "ETH",
    "NVDA",
    "MSFT",
    "GOOGL",
    "TSLA",
    "XAU",
    "螺纹",
    "豆粕",
    "黄金",
    "白银",
    "RB2",
)


def test_engine_layer_has_no_instrument_names() -> None:
    for path in Path("src/structure_sentinel/engine").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        leaked = [t for t in INSTRUMENT_TOKENS if t in text]
        assert not leaked, f"{path} 泄漏品种名：{leaked}"


def test_adapter_fills_required_contract_fields() -> None:
    for adapter in all_adapters():
        inp = adapter.fetch_engine_input()
        assert inp.market.price > 0
        assert inp.constraints.tick_size > 0
        assert 0.0 <= inp.quality.completeness <= 1.0
```

白名单：`services/adapters/`、`services/sources/` 允许出现品种名；`engine/` 与 `services/` 顶层不允许。

### 10.3 策略验收阈值（工程验收 ≠ 策略验收）

| 验证项 | 方法 | 通过标准 |
|---|---|---|
| 规则有效性 | 历史回测 ≥3 年 | 胜率 >45%、盈亏比 >1.5、MDD <20% |
| 品种泛化 | 同引擎跑 BTC/NVDA/RB | 三品种都出信号，**`engine/` git diff 为空** |
| 样本外 | 留出最后 20% | 不显著劣于样本内 |
| 纸交易 | ≥50 笔 | 滑点 <0.1%、信号延迟 <5s |

**判定由代码产出（卡 7-5 ✅）**：`backtest/calibration.py` 把上表第 1、3 行做成三态判定
（`PASS / FAIL / INSUFFICIENT` + 原因码），`scripts/calibrate.py` 跑网格并落报表；
首轮真实数据结论见 `docs/reports/card-7-5-btc-1h-calibration.md`。
**选中阈值只进报表，不改 `Thresholds` 默认值**（一次数据拟合不直接改系统行为）。

### 10.4 变异纪律（本仓最硬约束）

- 当前基线：1689 / killed 1311 / survived 377 / suspicious 1。
- 每张新卡：**新增模块 survived = 0**（定向跑，不要求全量）。
- 等价变异体：**改结构让变异体可测**，禁止假测试、禁止 `skip`。案例：`_nearest(above_side: bool)` 的 `None`/`False` 等价 → 改为 `direction: Literal[...]` + 字典查表（`KeyError` 可测）。
- mutmut 3.10 **不支持按单变异体豁免**（`do_not_mutate` 只按文件 glob）；要豁免只能用 `# pragma: no mutate`（属 `src/` 改动，需单独批准）。
---

## 11. 落地路线（12 张卡，详见 `docs/task-cards/`）

| 卡 | 内容 | 前置 | 阶段 | 预估 |
|---|---|---|---|---|
| 4-1 | 契约 + 适配端口 + BTC adapter + 参数（代码内）+ 架构测试 | — | P0 | 1–2d |
| 4-1b | 参数外置 JSON + `--instrument` | 4-1 | P0 | 1d |
| 4-2 | `engine/` + L6/L7/L8 + `TradePlan` + import-linter 4 契约 | 4-1、4-1b | P1 | 3–5d |
| 4-3 | `execution/`：RiskGate + PaperTrader + trade_log | 4-2 | P1 | 3–5d |
| 4-4 | L9/L10 + `data/state` 落盘 + 时钟注入 | 4-3 | P4 前置 | 2–3d |
| 4-5 | 美股 adapter（GEX） | 4-1b | P3 | 3–5d |
| 4-6 | 黄金 + 商品期货 adapter（CFTC/席位/夜盘/合规） | 4-3、4-5 | P4/P5 | 5–8d |
| 4-7 | 回测基建（历史落盘 + 复权/主力拼接 + 阈值报表） | 4-3 | P1 后置 | 5–10d |
| 4-8 | L0/L0.5（macro + ADX/结构） | 4-2 | P2 | 2–3d |
| 4-9 | ETH adapter（最小增量验证可插拔性） | 4-5 | P3 | 1d |
| 4-10 | LiveTrader + 实盘灰度（**需单独批准 + 真实资金评审**） | 4-3、4-6 | P6 | 待评估 |
| 4-11 | 组合级风控（跨品种总风险、单品种上限、相关性归零保护） | 4-6 | P6 前置 | 3–5d |
| 卡 5 | 变异债务 387 → 0（分 5 批；`engine` 10 + `execution` 3 等价已记录） | — | 持续 | 10–15d |

**文档交付物**（随卡产出，不单独开卡）：`docs/adapter_guide.md`（加品种 5 步，卡 4-5 交付）、`docs/config_reference.md`（参数全表 + JSON schema，卡 4-1b 交付）。

**渐进上线**：BTC 纸交易（2w）→ BTC 小仓位实盘（2w）→ NVDA 纸交易（2w）→ 商品期货纸交易（4w）→ 多品种实盘（持续）。

---

## 12. 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| 燃料区吸力统计上很弱（集群 39% vs 随机 38%） | L3 单独使用会失效 | L3 只作结构坐标；L5 赔率门槛 ≥1.5 过滤 |
| 全自动失控 | 极端行情爆仓 | L9/L10 硬约束 + 人工确认节点 + 杠杆 ≤3x |
| 引擎泄漏品种名 | 架构腐烂 | 架构测试 + import-linter + review 拒收 |
| 数据源不稳定 | 信号延迟/缺失 | 重试 + 缓存 + 降级；`completeness <0.8` 拒绝交易 |
| 商品期货合规周期长 | 实盘延迟 | 纸交易先行；`REPORT_REQUIRED` 硬闸门；合规与开发并行 |
| 换月跳空 | 回测失真 | 复权连续合约 + 真实主力拼接双轨验证（卡 4-7） |
| 跨品种相关性瞬间归零 | 分散失效 | 黑天鹅窗口整体仓位 ×0.5；单品种 ≤10% |
| 双份真相（杠杆/概率/燃料折扣） | 静默算错 | §7.3 优先级表 + 单一实现点 |
| YAML/TOML 依赖陷阱 | 干净环境 `ImportError` | 参数用 JSON（§7.2） |
| 变异债务累积 | 门禁形同虚设 | 每卡清零 + 等价变异体规则 + 全量跑验收 |
| 回测数据缺失（`data/` 仅 1 个 golden） | 无法验证策略 | 独立卡 4-7，不在 P1 顺带做 |
| 实盘误触 | 真实亏损 | `live=False` 默认、`LiveTrader` 单独立卡、合规/人工双重确认 |

---

## 13. 目标目录结构

```
src/structure_sentinel/
├── api/cli.py                       # 现有：argparse + 退出码 0/2/3
├── models/
│   ├── market.py                    # 现有：MarketSnapshot / LiquidationZone / FundingFlowSnapshot / EventPricing / Scenario
│   ├── analysis.py                  # 现有：FuelStructure / OddsView / Panel …
│   ├── errors.py                    # 现有：SnapshotValidationError
│   └── contracts.py                 # 新增：EngineInput / MacroState / MarketState / TradingConstraints /
│                                    #      DataQuality / InstrumentParams / TradePlan / OrderInstruction
├── services/
│   ├── event_pricing.py             # L2（现有）
│   ├── fuel_structure.py            # L3（现有）
│   ├── funding_flow.py              # L4（现有）
│   ├── odds.py / scenarios.py       # L5（现有）
│   ├── thresholds.py                # 引擎口径（现有 + 新增 6 项）
│   ├── snapshot_io.py               # 唯一快照 I/O 边界（现有）
│   ├── panel.py / pipeline.py       # 渲染 / 采集编排（现有）
│   ├── state_store.py               # 新增：data/state 唯一 I/O 边界（卡 4-4）
│   ├── adapters/                    # 新增：端口 + 各品种翻译器
│   │   ├── __init__.py              #   InstrumentAdapter / INSTRUMENTS / get_params /
│   │   │                            #   effective_leverage_cap / quality_gate
│   │   ├── params_io.py             #   参数 JSON 加载与校验（卡 4-1b）
│   │   ├── btc.py / eth.py / us_stock.py / metal.py / commodity.py
│   └── sources/                     # 数据层（现有 + 新增客户端）
│       ├── __init__.py              #   DataSourceError / MarketDataSource / merge_live
│       ├── http.py / coinglass.py   #   现有：HttpTransport 端口 + CoinGlass 适配
│       └── fred.py / gex.py / eastmoney.py / calendar.py
├── engine/                          # 新增：流水线 + 层（零 I/O、零品种名）
│   ├── __init__.py
│   ├── pipeline.py
│   └── layers/{trend, market_state, confirmation, position, exit, discipline, tail_risk}.py
├── execution/                       # 新增：唯一"下单"层（本版只到 Paper）
│   ├── risk_gate.py / order_translator.py / paper_trader.py / trade_log.py
└── backtest/                        # 新增：回测（卡 4-7）
    └── {loader, runner, metrics, report}.py
data/
├── sample_snapshot.json             # 现有 golden
├── instruments/*.json               # 新增：参数外置
├── state/*.json                     # 新增：L9 运行时状态（可回放进仓库）
└── history/                         # 新增：回测历史（格式见卡 4-7）
```

---

## 14. 附录

### 附录 A｜命名规范

| 项 | 规范 | 例 |
|---|---|---|
| 品种标识 | 交易所原生大写 | `BTCUSDT` / `NVDA` / `XAUUSD` / `RB2610` |
| 资产类别 | 枚举 6 值 | `CRYPTO / US_STOCK / COMMODITY / METAL / FX / INDEX` |
| 时间 | UTC ISO8601 带 `Z` | `2026-12-11T21:30:00Z` |
| 百分比 | `_pct`（0.8 表示 0.8%） | `atr_pct` / `change_24h_pct` |
| 比率 | `_ratio`（0–1 或倍数） | `asymmetry_ratio` |
| 金额 | `_usd` | `remaining_usd` / `net_flow_usd` |
| 距离 | `distance_pct`（绝对百分比） | `0.21` 表示 0.21% |
| 早退原因 | 大写下划线 | `L5_ODDS_BELOW_THRESHOLD` / `DATA_QUALITY_BELOW_GATE` |
| 趋势词 | 代码只用 `UP/DOWN/RANGE`；`BULLISH/BEARISH/NEUTRAL` 仅作同义映射（→UP/DOWN/RANGE） | `weekly_trend="DOWN"` |
| 燃料质量 | `HIGH / MEDIUM / LOW`（权重见 `FUEL_QUALITY_WEIGHT`） | `quality="MEDIUM"` |
| 事件意外度 | `LOW / MEDIUM / HIGH` | `surprise_potential="HIGH"` |
| 期限结构 | `BACKWARDATION / CONTANGO / FLAT` | `term_structure="CONTANGO"` |
| 席位共识 | `BULLISH / BEARISH / SPLIT` | `seat_consensus="SPLIT"` |
| 币种 | ISO 4217 | `currency="USD"` / `"CNY"` |

### 附录 B｜旧模型 → 新契约映射（**不改旧字段，只新增**）

| 旧 | 新落点 | 处理 |
|---|---|---|
| `MarketSnapshot.as_of/price/change_24h_pct` | `EngineInput.market.*` | 保留 |
| `MarketSnapshot.zones`(LiquidationZone) | `market.zones` | 保留；`remaining_usd` 为唯一燃料口径 |
| `MarketSnapshot.funding`(FundingFlowSnapshot) | `market.funding` | 保留；按品种扩展可选字段（ETF/席位/展期） |
| `MarketSnapshot.event/scenarios` | `market.*` | 保留；scenarios = 人工覆盖，params = 先验 |
| `MarketSnapshot.threshold_overrides` | 保留 | 覆盖引擎 `Thresholds` |
| `FuelStructure.asymmetry_ratio` | 唯一结构比 | 保留（**不新增第三个指标**） |
| `odds._asymmetry` | 显著性判断 | 保留；`odds_threshold` 进 `Thresholds` |
| `CoinGlassConfig.symbol/exchange` | `InstrumentParams.symbol` + adapter | 从 config 移出 |
| — | `EngineInput.macro/state/constraints/quality` | 新增（组合式扩展） |

### 附录 C｜与早期方案（v1）的差异记录

| 项 | v1 | v2.1（本稿） | 原因 |
|---|---|---|---|
| 分层 | 3 层（引擎/适配/参数） | 6 层（+执行/数据/API） | 无执行层无法解决"指令"硬约束 |
| L7/L8 输出 | `RiskPlan`（折中） | `TradePlan`（引擎）+ `OrderInstruction`（执行层） | 指令物理隔离，保住现有禁令 |
| 配置格式 | JSON | JSON | 3.10 + 依赖证据 |
| 契约 | `InstrumentAdapter` → 旧 `MarketSnapshot` | `EngineInput` 组合式 | 重写 `MarketSnapshot` 会炸 170 变异体基线 |
| 质量闸门 | 无 | `DataQuality` + `quality_gate` | 数据烂 ≠ 模型不准 |
| 架构强制 | code review | pytest 架构测试 + import-linter | 约定会腐烂 |
| 变异纪律 | 每卡清零 | 每卡清零 + 等价变异体改结构 + 全量跑验收 | 卡 1 实战教训 |
| 回测 | 未提 | 独立卡 4-7 + 量化阈值 | `data/` 目前仅 1 个 golden |

### 附录 D｜裁决记录（2026-10-12 冻结）

| 编号 | 议题 | 裁决 | 落点 |
|---|---|---|---|
| D1 | `TradePlan` 是否进面板 | **不进**：引擎出数字、面板零展示、执行层翻译成指令 | §5.4、卡 4-2/4-3 |
| D2 | 参数文件格式 | **JSON**（`data/instruments/*.json`） | §7.2、卡 4-1b |
| D3 | L9 状态落盘位置 | **`data/state/*.json`**（可回放、进仓库） | §13、卡 4-4 |
| D4 | import-linter 契约扩写时点 | **卡 4-2 一次性加 4 条** | §4、卡 4-2 |

---

### 附录 E｜v2.2 补充方案「吸收/拒绝」台账（避免重复讨论）

| # | 补充方案条目 | 处理 | 落点 | 理由 |
|---|---|---|---|---|
| 1 | `events[]` + `priced_in_prob` + `surprise_potential` | 采纳 | §5.2 `MarketEvent`；L2 扩展在卡 4-2/4-8 | 现有 `market.event` 只有单个事件、无意外度，L2 无法做 HIGH 早退 |
| 2 | `fuel.upper/lower` 的 `quality` + `source` | 采纳 | §5.2 `FuelSide`；`ZoneView` 增两字段（卡 4-2 契约、4-5/4-6 填充） | 质量加权与审计来源确实缺失；`consumed_ratio` 取代布尔 `consumed`（更细） |
| 3 | `capital_flow` 统一抽象（按资产类别可选字段） | 采纳 | §5.2 `CapitalFlow`；L4 由加密子集扩展（卡 4-5 前置） | 现有 `FundingFlowSnapshot` 只覆盖加密，跨品种 L4 跑不通 |
| 4 | 快照内 `symbol/asset_class/currency` | 部分采纳 | `symbol/asset_class/currency` → `InstrumentParams`（单一真相） | 适配器与快照各存一份必然漂移（§7.3 已裁决） |
| 5 | `fuel.asymmetry_score`（上方体量÷下方体量） | 拒绝 | 沿用 `FuelStructure.asymmetry_ratio`（燃料÷距离） | 第三份不对称指标会让面板自相矛盾；纯体量比可用 `unconsumed_above/below` 现算 |
| 6 | `fuel_rules.consumed_discount: 0.5` | 拒绝 | 维持 `remaining_usd = notional × (1 − consumed_ratio)` | 已扣减过，再打折等于二次惩罚（60% 已消耗会算成只剩 20%） |
| 7 | `BaseAdapter.validate_constraints()` | 拒绝 | 闸门唯一在 `RiskGate`（§9） | 与铁律 2 冲突：适配器只翻译，不做判定 |
| 8 | `BaseAdapter.pre_process(raw_data)` | 拒绝 | adapter 内部解析函数 | 通用钩子只增加间接层，无实际复用场景 |
| 9 | `Signal` 可被 `RiskGate` 原地改字段 | 拒绝 | `TradePlan` 不可变 + `GateResult.adjusted_plan` | 可变信号无法审计"原始计划 vs 调整后计划" |
| 10 | `Signal.reasoning` 嵌套字典 | 收敛 | `Mapping[str, str]`（§5.3） | 结构化数据已由 `TradePlan` 的类型化字段承载，reasoning 只放可读结论 |
| 11 | YAML 配置（`config/*.yaml`、`global.yaml`） | 拒绝 YAML / 采纳"组合级风控"概念 | JSON（D2）+ 新增卡 4-11 | 3.10 无 `tomllib`、`pyyaml` 非声明依赖；组合级风控是关键缺口 |
| 12 | `bars_required / stop_method / atr_multiplier / target_method / reduce_on_high_surprise / blackout_minutes_* / weekly_trend_method / dxy_rising_block_long / fuel_min_strength / fuel_max_distance_pct / currency / programmatic_report_filed` | 采纳 | `InstrumentParams`（§5.2，schema 由卡 4-1b 冻结） | 全是品种风控/数据口径，正是 params 该放的东西 |
| 13 | `probability_table.base_rate_*`、`capital_rules.*`、`min_sustainable_signals` | 采纳 | `Thresholds`（§7.4，卡 4-2/4-8） | 概率先验与资金打分阈值是跨品种可比口径 |
| 14 | `DataSourceBase` 的 retry/限流/TTL | 采纳为规范 | §8（卡 4-5 首次落地） | 统一封装能避免每个客户端各写一套 |
| 15 | WebSocket 实时订阅 | 延后 | 首版 REST + 快照回放 | 无纸交易需求前，并发模型是纯成本 |
| 16 | 人工确认通道（Telegram/邮件） | 延后 | 首版 CLI 提示 + `data/state` 记录 | 通道属通知基础设施，单独评估 |
| 17 | `docs/adapter_guide.md`、`docs/config_reference.md` | 采纳 | 随卡交付（4-5 / 4-1b） | "加品种只加 adapter+json" 必须有一页纸的操作指南 |
| 18 | 商品 `compliance.programmatic_report_filed`、`exchange` | 采纳 | `InstrumentParams`（`RiskGate` 与卡 4-6 使用） | 合规闸门需要一个可审计的"是否已报备"开关 |

---

## 15. 一句话总结

**十层逻辑写一次（`engine/`），每个品种一个翻译器（`services/adapters/`），参数全部外置（`data/instruments/*.json`），
指令只出现在执行层（`execution/`），铁律由测试与 import-linter 强制。**
加品种 = 加一个 adapter + 一个 json；改参数不改代码；面板永不出现交易指令；每一次"自动"背后都有可回放的数字与可审计的理由。






