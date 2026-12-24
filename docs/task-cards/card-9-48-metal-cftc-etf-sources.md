# 卡 9-48 · 金属最后两路真源：CFTC 净多（`cftc.example.test`）+ ETF 流向（`etf.example.test`）

- **状态**：📝 待批准（2026-12-25 由卡 9-47 §7.2 复跑暴露）
- **前置**：9-47（金属报价源换 Binance 现货，**报价这环已通**）、4-6（金属适配器本体）
- **预估**：1–1.5d（含两处真源选型拍板）

## 0. 背景（2026-12-25 卡 9-47 真网复跑）

卡 9-47 把 gold 的**报价**换成了 Binance 现货（真网 200：`PAXGUSDT` `last=3609.59`），
但 `watchlist_report --instruments gold` 里 gold **仍然 ERROR**，报错点换了人：

```
决策失败（gold）：网络请求失败：[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol
```

拆开看（9-47 §7.2 读数）：

| 数据源 | 常量 | 域名 | 本机结果 |
|---|---|---|---|
| 报价（9-47 已修） | `metal.METAL_QUOTE_SYMBOLS` | `data-api.binance.vision` | **200（通）** |
| CFTC 净多 | `services/sources/cftc.py::DEFAULT_BASE_URL` | `https://cftc.example.test` | SSL EOF（**占位域名**） |
| ETF 流向 | `services/sources/etf_flow.py::DEFAULT_BASE_URL` | `https://etf.example.test` | handshake timeout（**占位域名**） |

两者都是卡 4-6 立项时的**占位域**（单测走 fixture，故一直绿）⇒ 只要这两路不通，`gold` 恒 ERROR，
L3 燃料与 L4 资金面也永远缺两路（`_quality` 只有 1/3）。

## 1. 目标

1. **CFTC 净多 → 真源**：CFTC 官方 COT 报告（周度，公开 CSV / `publicreporting.cftcgov`），
   映射成 `CftcClient.fetch()` 现有返回形状（`net_long` / `net_long_change` / `top_share`）；
   **必须保留「周度」这个口径**（周末发布，`net_long_change` = 本周 − 上周）；
2. **ETF 流向 → 真源**：黄金 ETF（GLD）净流向。候选（**待拍板 D2**）：
   - A：`services/sources/etf_flows_data.py`（**9-10 已有客户端**，`isaergun/etf-flows-data` CSV 真源）；
   - B：`services/etf_shares.py` + `sources/stockanalysis.py`（**8-17 已有份额快照**）→ `Δshares × price`；
   - C：继续留占位（**不推荐**：gold 仍恒 ERROR）；
3. **银（xag）的银源**：卡 9-47 D4 三个选项（A 保留 ERROR / B 沪银 `AG0` + 汇率 / C SLV 代理）仍待拍板，
   本卡**可顺带一起拍**（同一族的「真源 vs 缺口」决策）；
4. 不做：不改引擎/阈值/闸门；不改 `metal.py` 的报价链（9-47 已冻结）；不加新依赖。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/cftc.py`：占位域 → CFTC 官方 COT 端点（解析 + 周度差分）
- [ ] `src/structure_sentinel/services/sources/etf_flow.py`（**或**在 `metal._capital` 接 9-10/8-17 已有客户端，
      按 D2 拍板走一条）
- [ ] `src/structure_sentinel/services/adapters/metal.py`：仅在需要换注入点时改（报价链、规格表不动）
- [ ] `tests/test_sources_cftc.py`（新）/ `tests/test_sources_etf_flow.py`（新）：fixture 级解析 + 错误路径
- [ ] 文档：本卡 + 证据 + README + 样例 `docs/reports/card-9-48-metal-sources-sample.md`（真网 gold 一行）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`services/evidence.py`、`services/thresholds.py`、`execution/risk_gate.py`
- [ ] 不改 `metal.METAL_QUOTE_SYMBOLS` / `_quote_from_klines` / `METAL_CONTRACT_SPECS`（9-47 已冻结）
- [ ] 不把 CFTC / ETF 失败降级成 `None`（**D1：不猜数据**；缺就是缺，仍 ERROR）
- [ ] 不加新依赖、不改 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜不猜数据**：取不到就抛 `DataSourceError`（与现在一致）；只用**官方或已核实可达**的源；
- **D2｜ETF 流向选型待拍板**：见 §1-2 的 A/B/C（9-10 / 8-17 都有现成客户端，优先复用而不是新写一个）；
- **D3｜周度口径必须显式**：COT 是周报，`net_long_change` 必须写清「相对上周」，不许当日环比糊过去；
- **D4｜诚实标注**：`quote` 之外的两路也把来源写进 `notes`（如 `cftc=cot`、`etf_flow=etf_flows_data`）；
- **D5｜银源**：沿用 9-47 D4 的 A/B/C，用户拍板前不动 `xag`。

## 5. 验收标准 (Acceptance Criteria)

- [ ] gold 真网一行不再 ERROR <!-- check: uv run pytest tests/test_adapters_metal.py -q --no-cov -k metal_full_input_from_real_sources -->
- [ ] CFTC 周度口径（`net_long_change` = 本周 − 上周）<!-- check: uv run pytest tests/test_sources_cftc.py -q --no-cov -k net_long_change_is_week_over_week -->
- [ ] 取不到就报错、不降级成 None <!-- check: uv run pytest tests/test_sources_cftc.py tests/test_sources_etf_flow.py -q --no-cov -k missing_is_an_error -->
- [ ] 引擎 / 阈值 / 闸门 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [ ] Lint 0 error <!-- check: uv run ruff check . -->
- [ ] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [ ] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

两路真源各自独立：哪一路不可用就退回该路的占位实现（`gold` 回到 ERROR，不产生假数据）。

## 7. 读数（实现期回填）

## 8. 修订记录

- 2026-12-25 立项（由卡 9-47 §7.2 的真网复跑结论派生：报价已通，卡在 CFTC/ETF 两个占位域名）。
