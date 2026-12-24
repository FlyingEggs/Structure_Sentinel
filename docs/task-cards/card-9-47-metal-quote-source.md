# 卡 9-47 · 金属报价源：XAUUSD/XAGUSD 的 `exchange` 三级源走不通 → 金改 Binance 现货（PAXG/XAUT）

- **状态**：✅ 已完成（2026-12-25 实现 + 证据 `docs/evidence/card-9-47-metal-quote-source.md` 11/11 pass；
  用户「继续执行」＝批准实现；真网读数与「下一个阻塞」见 §7）
- **前置**：9-43（`exchange.py` 三级行情源）、9-46（源健康记忆 + `quote["source"]` 标注）、8-1（`paxg` / `xaut` 已注册为 Binance 现货品种）
- **预估**：0.5–1d

## 0. 背景（2026-12-24 真网复现）

`metal.MetalAdapter.fetch_engine_input()` 第一行就是：

```python
# symbol = XAUUSD / XAGUSD
quote = ExchangeClient(transport, ...).fetch(self._params.symbol)
```

`ExchangeClient.fetch` 不传 `exchange` → 默认 `DEFAULT_EXCHANGE = "SHFE"`，于是三级源全部落在**国内期货**口径上，
而 `XAUUSD` / `XAGUSD` 不是国内期货代码：

| 级 | 实际请求 | 结果 |
|---|---|---|
| `push2his` | `secid=113.xauusdm`（东财不存在） | 失败/限流（9-46 熔断后直接跳过） |
| `push2` | 同上快照 | 同上 |
| `sina` | `sina_futures_symbol("XAUUSD") = "XAUUSD0"` | **`sina_futures.kline 顶层不是数组`**（结构错） |

今晚真网复跑（2026-12-25 01:0x 北京）原样报错：

```
gold | METAL | ERROR | DataSourceError: exchange 全部行情源失败（push2his: 熔断中（跳过） /
push2: 熔断中（跳过） / sina: sina_futures.kline 顶层不是数组）
```

还差一环：即使报价取到了，`metal._constraints(quote)` 会用 `require_number(rules, "min_order_size" / "tick_size")`
读 `quote["rules"]`——**金属没有静态规格表**（商品有 `CONTRACT_SPECS`，金属没有）→ 真网拿到 quote 也会在 `_constraints` 报错。
（现有单测能过是因为 fixture 的 `exchange_quote_gold.json` 里塞了 `rules` 段。）

## 1. 目标

1. **金（gold）报价改走 Binance 现货**：`PAXGUSDT`（或 `XAUTUSDT`，1 代币 = 1 金衡盎司，**与 XAUUSD 同量纲**）
   → 取最近一根日线 → 映射成现有 quote 形状（`last/high/low/volume/name/trade_date`），
   并带上 9-46 的 `source`（`binance:PAXGUSDT` 这类新标签，或复用 `source` 字段语义，见 D2）；
2. **金属静态规格表**：`METAL_CONTRACT_SPECS = {"gold": {...}, "xag": {...}}`（`tick_size` / `min_order_size`，
   数值取自交易所公开合约表并逐条注明来源），`_constraints` 走「表为准 + quote 若有 `rules` 则覆盖」——
   与商品 9-43 D1 同形（**不猜数字**，表里没有就显式报错）；
3. **降级与健康记忆复用**：候选顺序 = `binance:PAXGUSDT` → `binance:XAUTUSDT`（可选）→ 原 `exchange` 三级；
   失败计数/熔断/退避直接复用 9-46 的 `SourceHealth`（新增源名进 `SOURCE_ORDER` 的合法集合，或另开一个
   报价源表，见 D3）；
4. **银（xag）**：Binance 没有白银代币。**待用户拍板**（D4）：
   - A：保留 ERROR（明确标缺口，等有新源再修）；
   - B：上期所 `AG0`（沪银主连，CNY/kg）+ 汇率换算（**需要 USDCNY 源，当前没有**，工作量大、口径易错）；
   - C：用 SLV（白银 ETF）代理 —— 但 `etf_flow` 已在用 SLV，混用会把「代理」当「现货」，D1 反对。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/adapters/metal.py`：报价源切换（Binance 现货 → 兜底 exchange）、
      `METAL_QUOTE_SYMBOLS`、`METAL_CONTRACT_SPECS`、`_constraints` 读表、`notes()`（复用 9-46 可选能力协议
      `_SourceNotes` → 行 `notes` 写 `bars_source=`/`quote_source=`）
- [ ] `src/structure_sentinel/services/sources/exchange.py`：**只加公共 helper**（`breaker_available` /
      `record_source_failure` / `record_source_success` / `pauses`），`ExchangeClient` 改为委托——
      熔断记忆与退避刻度只有一份；三级解析口径/字段序/阈值一字不动（**实现期补**，见 §8 修订 1）
- [ ] `tests/test_adapters_metal.py`：报价源顺序 / source 标注 / 规格表缺失报错 / 现有 `ExchangeClient`
      契约用例按新顺序同步（**不改断言口径，只改期望的源顺序**）
- [ ] `tests/test_adapters_internals.py`：`METAL_INSTRUMENT` 相关若受影响同步
- [ ] `docs/task-cards/card-9-47-metal-quote-source.md`（本卡）+ 证据 + `docs/task-cards/README.md`
- [ ] 样例：`docs/reports/card-9-47-metal-quote-sample.md`（真网 gold 一行：不再是 ERROR）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`services/evidence.py`、`services/thresholds.py`、`execution/risk_gate.py`
- [ ] 不改 `services/sources/exchange.py` 的三级解析口径与字段序（9-43 D1 / 9-46 已冻结）
- [ ] 不改商品（COMMODITY）、加密（CRYPTO）、美股（US_STOCK）任何适配器
- [ ] 不加新依赖、不改 `pyproject.toml` / `uv.lock`
- [ ] 不改 `METAL_INSTRUMENTS` 的 `symbol`（`XAUUSD`/`XAGUSD` 是品种标识，9-43 口径不改）

## 4. 裁决 (Constraints)

- **D1｜不猜价格、不猜规格**：Binance 拿不到 → 降级 exchange → 全挂仍 ERROR（原文案）；`tick_size`/`min_order_size`
  只允许「表 + 逐条注释来源」，不许写默认值兜底；
- **D2｜来源诚实标注**：`quote["source"]` 继续必带（9-46 D4），金属行 `notes` 写出实际用了哪个源
  （建议 `bars_source=binance:PAXGUSDT` 这种「供应商:代码」写法，便于一眼分辨现货代币 vs 期货）；
- **D3｜熔断复用**：Binance 报价也走 `_SOURCE_HEALTH`（键 = `binance:PAXGUSDT`），失败计数/120 s 熔断/半开
  与 9-46 一致；**不放宽** 9-46 的阈值；
- **D4｜银（xag）待拍板**：见 §1-4 的 A/B/C，**未拍板前不动 xag 分支**（保持现状 ERROR，卡里写明缺口）；
- **D5｜交易所口径不变**：`InstrumentParams.exchange = "COMEX"` 与 `symbol` 不改；只换**取价源**。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_adapters_metal.py tests/test_adapters_internals.py -q --no-cov -->
- [x] gold 报价走 Binance 现货并带 `source` <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_quote_comes_from_binance_spot -->
- [x] Binance 挂 → 降级 exchange（顺序可断言） <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_quote_falls_back_to_exchange -->
- [x] 规格表缺失时显式报错（不填默认值） <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_specs_missing_is_an_error -->
- [x] 金属行 `notes` 有来源标注 <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_source_is_declared -->
- [x] 引擎 / 阈值 / 闸门 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

`metal.py` 报价顺序退回「只走 `ExchangeClient`」；删 `METAL_QUOTE_SYMBOLS` / `METAL_CONTRACT_SPECS` / `notes()`；
删新增用例与样例。

## 7. 读数（实现期回填）

### 7.1 真网（2026-12-25 本机）—— **报价这一步已经通了**

一次性读数脚本（读数后删除，等价逻辑见 §5 的四条 `-k` 用例）：

| 环节 | 改前（9-46 状态） | 改后（本卡） |
|---|---|---|
| gold 报价 | ERROR `exchange 全部行情源失败（push2his: 熔断中（跳过） / push2: 熔断中（跳过） / sina: sina_futures.kline 顶层不是数组）` | **成功**：`PAXGUSDT` `trade_date=2026-12-24` `last=3609.59` `high=3638.94` `low=3586.5` `volume=862.5225` |
| `quote["source"]` | —（报价就没取到） | `binance:PAXGUSDT` |
| 适配器 `notes()` | —（不假装有来源） | `bars_source=binance:PAXGUSDT` |
| xag | 三级全挂 | **一字不变**（D4：未拍板 ⇒ 表里不配 ⇒ 仍只走 exchange） |

量纲核对：PAXG 现价 3609.59 vs XAUUSD 约 3600（同量纲，误差 < 1%），`PAXGUSDT` / `XAUTUSDT`
两个日线端点本机各 200（`data-api.binance.vision`）。

### 7.2 复跑暴露的下一个阻塞（**不在本卡范围**，见 §8 修订 2）

`watchlist_report --instruments gold,xag` 改后 gold **仍然 ERROR**，但报错点已经从「报价」换成了别的：

```
决策失败（gold）：网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol
```

拆开看（同一读数脚本）：

| 数据源 | 域名 | 本机结果 |
|---|---|---|
| 报价（**本卡**） | `data-api.binance.vision` | **200（通）** |
| CFTC 净多 | `cftc.example.test`（卡 4-6 起的**占位域名**） | SSL EOF |
| ETF 流向 | `etf.example.test`（同上，**占位域名**） | handshake timeout |

⇒ 金属适配器自 4-6 起 CFTC / ETF 两路就只是占位（单测用 fixture）⇒ **这两路不通，gold 仍是 ERROR**。
本卡把「报价」这一环换成了真源；剩下两路要另开卡（CFTC COT 真源 + ETF 流向真源，顺带 xag 的银源 D4）。
**没有**为了让 gold 跑通而把 CFTC / ETF 降级成 `None`（D1 不猜数据）。

### 7.3 门禁读数（2026-12-25 本机）

- `uv run pytest -q`：**4528 passed**（本卡新增 30 例：`test_adapters_metal.py` 25 例 /
  `test_sources_exchange.py` 5 例；既有用例与金标**零改动、零 skip**），分支覆盖 **99.48%**（阈值 97%）；
- `adapters/metal.py`：188 stmts / 36 branches / **99%**（未覆盖的 171/312 两行是历史遗留，非本卡改动行）；
  `sources/exchange.py`：221 stmts / 42 branches / **100%**；
- ruff check / ruff format --check / mypy / lint-imports：**0 error**（11 契约 KEPT）；
- `coverage_guard`：128 文件全部 ≥90%；`diff_coverage`（`--base origin/main`）：**99.47%**（阈值 95%）；
- **未做**：mutmut 批次 —— `metal.py` 落在既有批次里，按 9-46 先例登记为 CI 待办。

## 8. 修订记录

- 2026-12-24 立项（用户：xauusd 用 Binance 那上面有；FRED key 已放 GitHub Secrets，本机仍缺 → L0 降级照旧）。
- 2026-12-25 修订 1（用户「继续执行」＝批准实现）：开卡时状态为「📝 待批准」，本轮按批准执行。
  实现期发现两处需要**先改卡再改代码**：
  1. **熔断/退避要复用就必须有公共入口**：`_SOURCE_HEALTH` 与 `_pauses` 原本长在 `ExchangeClient`
     私有方法里 ⇒ §2 补 `services/sources/exchange.py`：把 4 个 helper 提到模块级，`ExchangeClient`
     改为委托（**加法式改动**；阈值 2 次/120 s、`BACKOFF_S`、三级解析口径与字段序一字未动 ⇒ 9-46 的
     18 例测试原样通过）；
  2. **`rules` 的口径**：报价**带** `rules` 键 ⇒ 它就是全集（校验仍是 `exchange.rules 必须是 JSON 对象`，
     9-43 旧口径不变）；报价**没有** `rules` 键（真实 Binance/东财/sina 报价都没有）⇒ 查
     `METAL_CONTRACT_SPECS`，表里也没有就报错（D1 不猜）。这样**既有断言零改动**（`_constraints_are_metal_specific`
     与 5 例约束错误用例照旧），同时真实 gold 路径能拿到规格。
- 2026-12-25 修订 2（**立项期的 §7 预期被真网证伪**）：开卡时写的「改后 gold = NO_TRADE/WAIT」不成立 ——
  报价通了，但金属适配器的 CFTC（`cftc.example.test`）与 ETF 流向（`etf.example.test`）是卡 4-6 起的
  **占位域名**，本机永不达 ⇒ gold 仍是 ERROR，只是报错点从「报价三级全挂」换成「CFTC/ETF 不可达」。
  ⇒ §7 读数按实测重写（7.1 报价值 + 7.2 下一个阻塞），并把「CFTC COT 真源 + ETF 流向真源（含 xag 银源 D4）」
  列为本卡**之外**的后续卡；本卡**不**为了让 gold 跑通而把 CFTC/ETF 降级成 `None`（D1）。
