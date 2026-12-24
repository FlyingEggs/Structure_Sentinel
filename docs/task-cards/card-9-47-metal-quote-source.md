# 卡 9-47 · 金属报价源：XAUUSD/XAGUSD 的 `exchange` 三级源走不通 → 金改 Binance 现货（PAXG/XAUT）

- **状态**：📝 待批准（2026-12-24 用户：xauusd 用 Binance 那上面有）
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

- [ ] 单测通过 <!-- check: uv run pytest tests/test_adapters_metal.py tests/test_adapters_internals.py -q --no-cov -->
- [ ] gold 报价走 Binance 现货并带 `source` <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_quote_comes_from_binance_spot -->
- [ ] Binance 挂 → 降级 exchange（顺序可断言） <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_quote_falls_back_to_exchange -->
- [ ] 规格表缺失时显式报错（不填默认值） <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_specs_missing_is_an_error -->
- [ ] 金属行 `notes` 有来源标注 <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_source_is_declared -->
- [ ] 引擎 / 阈值 / 闸门 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [ ] Lint 0 error <!-- check: uv run ruff check . -->
- [ ] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [ ] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

`metal.py` 报价顺序退回「只走 `ExchangeClient`」；删 `METAL_QUOTE_SYMBOLS` / `METAL_CONTRACT_SPECS` / `notes()`；
删新增用例与样例。

## 7. 读数（实现期回填）

（真网 gold：改前 ERROR `sina_futures.kline 顶层不是数组` → 改后 NO_TRADE/WAIT 且 `notes` 有 `binance:PAXGUSDT`；
顺便对比价格量纲：PAXG 现价 ≈ XAUUSD 现价，误差 < 1%）

## 8. 修订记录

- 2026-12-24 立项（用户：xauusd 用 Binance 那上面有；FRED key 已放 GitHub Secrets，本机仍缺 → L0 降级照旧）。
