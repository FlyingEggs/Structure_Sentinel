# 卡 9-46 · 行情源「健康记忆 + 退避重试」：三级降级别再整段挂掉（22/90 ERROR 的收尾）

- **状态**：✅ 已完成（2026-12-24 实现 + 证据；用户「继续」＝批准实现）
- **前置**：9-43（`exchange.py` 三级行情源 + 席位两跳）、9-45（总结只呈现可做档）
- **预估**：0.5–1d

## 0. 背景（2026-12-24 08:20 全量扫描：22 条 ERROR 全来自同一个文件）

`data/state/latest.json`（90 品种）里 ERROR 共 24 条：

| 品类 | 数量 | 报错 | 归因 |
|---|---|---|---|
| COMMODITY | 20 | `SSL: UNEXPECTED_EOF_WHILE_READING` | `exchange.py` 三级源（东财 `push2his` → `push2` → 新浪 `stock2` 日线）**当刻全挂** |
| METAL | 2（gold/xag） | 同上 | 同一 `exchange.py` |
| US_STOCK | 1 | `HTTP 403：cdn-api.cboe.com` | GEX 源 403（另一条线） |
| US_STOCK | 1 | `gex.data.options 在 45 天窗口内没有可用合约` | 结构性无合约（`brk_b` 类） |

同轮 US_STOCK 48/50 正常 ⇒ **不是整体断网**；而 9-43 已确认东财是「本机 IP 限流（周期性 `Server disconnected`）」，
新浪 `stock2` 则间歇 `SSL: UNEXPECTED_EOF_WHILE_READING`。**两个供应商的抖动同时命中 ⇒ 三级降级被穿透。

代码层原因（`services/sources/exchange.py`）：
1. **每次都从主源开始试**（无「本轮已坏」记忆）⇒ 每个品种都白等 3 次 `attempts` 才降级，80 品种 × 3 级 = 大量无效请求；
2. 三级失败后**没有任何退避/熔断**，且 `DataSourceError` 把「限流/连接抖动」与「响应结构错」混为一谈；
3. 产出里**看不出用了哪个源**（`quote` 无 `source` 字段）——排查只能翻日志。

## 1. 目标

1. **源健康记忆（进程内熔断）**：`exchange.py` 维护 `_SOURCE_HEALTH`（按 host/源 key）：
   连续 `FAIL_THRESHOLD=2` 次失败 → 该源进入 `OPEN` 状态 `OPEN_SECONDS=120`（本轮剩余品种直接跳过）；
   时间到自动半开（再试一次，成功即恢复）。**只影响「先试谁」，不影响产出**（全挂仍 ERROR）；
2. **分类重试**：`限流/断连/SSL`（`httpx.TransportError` 族）→ 短退避重试（`BACKOFF_S=0.5, 1.5`）；
   **响应结构错**（`exchange.klines 为空` / `数值非法`）→ **不重试**（立刻降级到下一源）；
3. **来源诚实标注**：`quote` 增加 `"source": "push2his" | "push2" | "sina"`；`commodity._quote()` 把它写进行 `notes`
   （`bars_source=…` 已有先例）与 `reasoning`（只在 `notes` 里，避免改引擎）；
4. **顺序可配置**：`exchange.py` 增 `SOURCE_ORDER: tuple[str, ...]`（默认 `("push2his", "push2", "sina")`），
   允许用环境变量 `SENTINEL_EXCHANGE_SOURCE_ORDER=sina,push2his,push2` 切主源（**不改生产默认**）；
5. 不做：不改解析口径/字段顺序（9-43 D1）、不改引擎/阈值/闸门、不改 `eastmoney.py` 席位链（另议）。

## 2. 修改范围 (In-Scope)

- [x] `src/structure_sentinel/services/sources/exchange.py`：健康记忆 + 退避重试 + `SOURCE_ORDER` + `quote["source"]`
- [x] `src/structure_sentinel/services/adapters/commodity.py`：`notes` 里追加 `bars_source=<source>`（只加 notes）
- [x] `src/structure_sentinel/app/decision.py`：把适配器的 `notes()` 并进 `DecisionView.notes`（**实现期补**：
      行 `notes` 只有这一条通路，见 §8 修订 2）
- [x] `tests/test_sources_exchange.py`：熔断/半开、限流重试 vs 结构错不重试、顺序可配置、source 标注
- [x] `tests/test_adapters_commodity.py`：`notes` 含 `bars_source=…`
- [x] `tests/test_decision.py`：适配器 `notes()` 并入视图备注（**实现期补**）
- [x] `tests/conftest.py`：熔断记忆逐用例清零 + `DEFAULT_SLEEPER` 静音 + env 隔离名单加一项（**实现期补**）
- [x] 文档：本卡 + 证据 + README；样例 `docs/reports/card-9-46-source-health-sample.md`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `quote_from_payload` / `quote_from_snapshot` 的字段与顺序（9-43 D1 已钉死）
- [ ] 不改 `services/sources/eastmoney.py`（席位链）
- [ ] 不改 `engine/**`、`services/evidence.py`、`services/thresholds.py`、`execution/risk_gate.py`
- [ ] 不加新依赖（仍无 PyYAML / 无 tenacity；退避用 `time.sleep` 或注入的 `sleeper`）
- [ ] 不改 9-45 的总结过滤口径

## 4. 裁决 (Constraints)

- **D1｜熔断不猜数据**：跳过某源 ≠ 编造数据；三级全挂仍抛 `全部行情源失败`（原文案）。
- **D2｜结构错不重试**：`klines 为空/数值非法/字段不足` 属「源变了」→ 立刻降级（不浪费时间重试）。
- **D3｜测试可控**：时间（`clock`）与睡眠（`sleeper`）都注入，单测不真睡、不真等 120 s。
- **D4｜诚实标注**：每份 quote 必须带 `source`；`commodity` 行 `notes` 写 `bars_source=<source>`（可审计）。
- **D5｜默认顺序不变**：默认 `("push2his", "push2", "sina")`；改主源只允许经环境变量（不写死）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_sources_exchange.py tests/test_adapters_commodity.py -q --no-cov -->
- [x] 连续 2 次失败 → 该源熔断 120 s（本轮其余品种不再试它） <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k breaker_opens_after_threshold -->
- [x] 熔断到点后半开：再试一次成功即恢复 <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k breaker_half_open_recovers -->
- [x] 限流/断连会退避重试，结构错不重试 <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k transport_error_retries_structure_error_does_not -->
- [x] `SOURCE_ORDER` 可经环境变量切主源（默认不变） <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k source_order_is_configurable -->
- [x] quote 带 `source`、行 `notes` 有 `bars_source=` <!-- check: uv run pytest tests/test_sources_exchange.py tests/test_adapters_commodity.py -q --no-cov -k source_is_declared -->
- [x] 引擎 / 阈值 / 闸门 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

删 `_SOURCE_HEALTH` / `SOURCE_ORDER` / 退避；`quote` 去掉 `source`；`notes` 去掉 `bars_source=`；删新增用例。

## 7. 读数（实现期回填）

（熔断前后：一轮 90 品种里对失败源的尝试次数；真网复跑 20 商品 + gold/xag 是否恢复 NO_TRADE/WAIT）

### 7.1 实现期读数（2026-12-24 本机，离线替身复刻同一刻故障）

同一轮故障（东财两级断连 + 新浪 TLS EOF，三级全挂）、20 个商品、`attempts=3`（= `BACKOFF_S` 两刻度 + 首试）：

| 口径 | 9-43 行为（无记忆） | 9-46（熔断 120 s） |
|---|---|---|
| `ExchangeClient.fetch` 对失败源的请求数 | **180**（60 / 60 / 60） | **18**（6 / 6 / 6，−90%） |
| 判定结果 | 20/20 ERROR | 20/20 ERROR（**不变**：D1 不猜数据） |
| 每品种白等 | 每源 3 次 × 三源 | 前 2 个品种各 9 次后，第 3 个起 0 次 |

- 依据：`docs/reports/card-9-46-source-health-sample.md`（离线读数脚本，读数后删除）；
- 熔断不改产出：三级全挂仍抛 `exchange 全部行情源失败（push2his: … / push2: … / sina: …）`（原文案，
  单测 `test_client_reports_all_three_sources_when_everything_fails` 保持绿）；
- 该卡未做真网复跑（故障在供应商侧、本机此刻不一定重现）：**沿用 9-43 的真网结论 + 单测替身**。

### 7.2 门禁读数（2026-12-24 本机）

- `uv run pytest -q`：**4498 passed**（本卡新增 12 例：`test_sources_exchange.py` 10 例 /
  `test_adapters_commodity.py` 1 例 / `test_decision.py` 1 例；既有用例与金标**零改动、零 skip**）、
  分支覆盖 **99.47%**（阈值 97%）；
- `exchange.py`：217 stmts / 44 branches / **100%**；`app/decision.py` 116 stmts / 24 branches / **100%**；
- ruff check / ruff format --check / mypy / lint-imports：**0 error**（11 契约 KEPT）。

## 8. 修订记录

- 2026-12-24 立项（用户「开卡」）：承接 9-45 扫描暴露的 22 条 `exchange.py` 源抖动 ERROR。
- 2026-12-24 修订 1（用户「继续」＝批准实现）：开卡时状态为「📝 待批准」，本轮按批准执行。
- 2026-12-24 修订 2（**实现期发现的两处接口现实，先改卡再改代码**）：
  1. 行 `notes` **只能**从 `app/decision.py` 的 `DecisionView.notes` 出来（`InstrumentRow.notes` ←
     `DecisionOutcome.notes` ← `DecisionView.notes`），适配器没有通路 ⇒ §2 补
     `src/structure_sentinel/app/decision.py`：新增可选能力协议 `_SourceNotes`（`notes()`），
     **未改** `models/ports.InstrumentAdapter` 端口（其余适配器零改动）；
  2. 熔断记忆是**进程级**模块状态，会让用例之间互相熔断 ⇒ §2 补 `tests/conftest.py`：
     逐用例 `reset_source_health()` + `DEFAULT_SLEEPER` 静音 + `SENTINEL_EXCHANGE_SOURCE_ORDER`
     进 env 隔离名单。
- 2026-12-24 修订 3（重试与基类重试**不叠加**）：`ExchangeClient` 给基类传 `attempts=1`，把重试/退避
  全收在本类（否则 `attempts=3` × `BACKOFF_S` 会变成 9 次请求）；基类仍负责 TTL 缓存与时钟注入。
