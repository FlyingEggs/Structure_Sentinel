# 卡 9-46 · 行情源「健康记忆 + 退避重试」：三级降级别再整段挂掉（22/90 ERROR 的收尾）

- **状态**：📝 待批准（2026-12-24 用户「开卡」）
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

- [ ] `src/structure_sentinel/services/sources/exchange.py`：健康记忆 + 退避重试 + `SOURCE_ORDER` + `quote["source"]`
- [ ] `src/structure_sentinel/services/adapters/commodity.py`：`notes` 里追加 `bars_source=<source>`（只加 notes）
- [ ] `tests/test_sources_exchange.py`：熔断/半开、限流重试 vs 结构错不重试、顺序可配置、source 标注
- [ ] `tests/test_adapters_commodity.py`：`notes` 含 `bars_source=…`
- [ ] 文档：本卡 + 证据 + README；样例 `docs/reports/card-9-46-source-health-sample.md`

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

- [ ] 单测通过 <!-- check: uv run pytest tests/test_sources_exchange.py tests/test_adapters_commodity.py -q --no-cov -->
- [ ] 连续 2 次失败 → 该源熔断 120 s（本轮其余品种不再试它） <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k breaker_opens_after_threshold -->
- [ ] 熔断到点后半开：再试一次成功即恢复 <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k breaker_half_open_recovers -->
- [ ] 限流/断连会退避重试，结构错不重试 <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k transport_error_retries_structure_error_does_not -->
- [ ] `SOURCE_ORDER` 可经环境变量切主源（默认不变） <!-- check: uv run pytest tests/test_sources_exchange.py -q --no-cov -k source_order_is_configurable -->
- [ ] quote 带 `source`、行 `notes` 有 `bars_source=` <!-- check: uv run pytest tests/test_sources_exchange.py tests/test_adapters_commodity.py -q --no-cov -k source_is_declared -->
- [ ] 引擎 / 阈值 / 闸门 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [ ] Lint 0 error <!-- check: uv run ruff check . -->
- [ ] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [ ] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

删 `_SOURCE_HEALTH` / `SOURCE_ORDER` / 退避；`quote` 去掉 `source`；`notes` 去掉 `bars_source=`；删新增用例。

## 7. 读数（实现期回填）

（熔断前后：一轮 90 品种里对失败源的尝试次数；真网复跑 20 商品 + gold/xag 是否恢复 NO_TRADE/WAIT）

## 8. 修订记录

- 2026-12-24 立项（用户「开卡」）：承接 9-45 扫描暴露的 22 条 `exchange.py` 源抖动 ERROR。
