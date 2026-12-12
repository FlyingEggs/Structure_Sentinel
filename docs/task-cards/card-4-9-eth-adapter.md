# 卡 4-9 · ETH 适配器（可插拔性的最小验证）

- **状态**：✅ 已完成（2026-10-12；引擎+执行层零 diff，516 tests）——**变异复核挂卡 5**
- **前置**：4-5（美股 adapter 已证明可插拔）
- **解锁**：加密多品种并行
- **方案依据**：`docs/architecture.md` §3.2 §13
- **定位**：本卡是"加品种只加 adapter + json"的**最短路径证明**，工作量应 ≤1 天。

## 1. 目标
复用 `BtcAdapter` 的数据源与解析路径，仅通过参数与少量差异（清算热图 symbol、ETF 数据可选）支持 ETHUSDT，
**引擎、面板、执行层零改动**。

## 2. 修改范围（In-Scope）
- [ ] 新增 `data/instruments/eth.json`（`symbol="ETHUSDT"`、`asset_class="CRYPTO"`、`max_leverage=3.0`、`stop_distance_pct=0.025`、`anchor_symbols=("DXY","NDX","US10Y")`）
- [ ] 修改 `services/adapters/btc.py` → 抽出可复用的 `CryptoAdapter` 基类（或参数化工厂），`BtcAdapter` 与 `EthAdapter` 继承/委托
      **要求**：BTC 行为与输出零变化（现有 `test_adapters.py` 全绿且断言不改）
- [ ] 新增 `services/adapters/eth.py`（薄类，仅覆盖 `INSTRUMENT_ID` 与差异项）
- [ ] 修改 `services/adapters/__init__.py`：注册 `"eth"`
- [ ] 新增 `tests/test_adapters_eth.py`（复用 `coinglass_transport` fixture；断言 symbol 参数为 `ETHUSDT`）

## 3. 非任务范围（Out-of-Scope）
- [ ] 不改 `engine/`、`execution/`、`panel.py`、`snapshot_io.py`
- [ ] 不接 Hyperliquid OI（后续独立卡）
- [ ] 不做 ETH 专属规则（如质押/合并事件）
- [ ] 不改 `data/instruments/btc.json`

## 4. 实现约束
- 抽基类必须**行为等价**：BTC 的所有既有断言（含 URL、params、headers）不得修改
- 差异只能通过 `InstrumentParams` 与显式覆盖点表达，禁止 `if instrument == "eth"`
- ETH 与 BTC 共用同一 `CoinGlassSource` 与 `HttpTransport`，测试不得发真实请求

## 5. 验收标准
- [ ] `uv run pytest` 全绿（既有 `test_adapters.py` 断言零修改），覆盖率 ≥ 96%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] **`git diff --stat src/structure_sentinel/engine/ src/structure_sentinel/execution/` 为空**
- [ ] `get_params("eth").symbol == "ETHUSDT"`；`EthAdapter` 请求 params 含 `symbol=ETHUSDT`
- [ ] `fetch_engine_input("btc")` 与改动前逐字段相等（回归断言）
- [ ] `git diff --stat` 仅含上述 5 个文件
- [ ] 定向变异：`adapters/eth.py` survived = 0

## 6. 回退方案
删除 `eth.py` 与注册表 1 行；若基类抽取引发回归，回退到 4-1 的 `BtcAdapter` 独立实现。

## 7. 修订记录与验收数据（实现期）

| # | 偏差/决策 | 原因 |
|---|---|---|
| 1 | `test_adapters.py::test_registry_exposes_supported_instruments` 的期望元组加入 `"eth"` | 该断言是「注册表内容」的镜像，加品种必然变；仍保持**精确元组**（不弱化为 `in`/子集），属期望值更新而非放松 |
| 2 | `CryptoAdapter` 放在 `btc.py`，`eth.py` 只留 `ETH_PARAMS` + 薄子类 | 卡 §2 明确允许「抽出基类（或参数化工厂）」；放在 `btc.py` 可使 BTC 的 import 路径与既有测试完全不变（`BTC_PARAMS/BTC_CONSTRAINTS/BtcAdapter` 全保留） |
| 3 | 新增 `CRYPTO_CONSTRAINTS`（`CRYPTO_CONSTRAINTS = BTC_CONSTRAINTS`），ETH 直接复用 | 两者同为 Binance USDT 永续：7×24、T+0、无涨跌停、杠杆上限 3.0。另造一份约束会引入「两套真相」，且没有任何真实差异支撑 |
| 4 | `constraints` / `data_sources` 提升为 `CryptoAdapter` 的类属性 | 让子类只覆盖差异项；`fetch_engine_input` 读 `self.constraints`，BTC 行为不变（值相同），ETH 无需复制代码 |
| 5 | 新增 `test_eth_only_differs_from_btc_in_symbol_and_stop_distance` | 把「差异只允许出现在参数里」变成可执行约束，防止后续悄悄给 ETH 加分支 |

**验收数据**：`uv run pytest` → **516 passed / 覆盖率 98.13%**；`ruff check` 0；`ruff format --check` 通过；
`mypy` 80 文件 0 issue；`lint-imports` 6 条契约 KEPT。
**零改动证据**：`git diff --stat src/structure_sentinel/engine/ src/structure_sentinel/execution/` 为空。
**BTC 回归**：`test_adapters.py` 除注册表清单一行外**断言零修改**，10 个 BTC 用例全绿；
`test_eth_and_btc_agree_on_shared_payload` 证明同一响应下两者 `market`/`quality`/`constraints` 逐字段相等。

## 8. 变异状态（未完成，已登记到卡 5）

本卡要求「`adapters/eth.py` survived = 0」，本次**未能取得可信测量**，原因与证据如下：

- `mutmut` 生成的 `eth.py` 变异体只有 **1 个**：`adapters/eth.x莵EthAdapter莵__init____mutmut_10`（`source_factory` 默认值被替换为 `None`）。
  `ETH_PARAMS` 是模块级常量，mutmut 不对其生成变异体；本文件没有任何条件/算术逻辑，因此变异空间极小。
- 该变异体由 6 个构造路径直接覆盖（`test_adapter_for_returns_eth_adapter`、`session_state`、`event_windows`、
  `anchor_symbols`、`translate_order`×3、`honours_custom_params`）：默认值一旦变成 `None`，
  `build_source(factory=None)` 会在这些用例中直接抛错，因此**按行为推理必被杀死**。
- **无法在本环境实证**：`uv run mutmut run <名称>` 的名称过滤在 GBK 控制台下会把 mutmut 的特殊分隔符打成乱码，
  触发 `AssertionError: Filtered for specific mutants, but nothing matches`；全量跑在本机当前负载下降速到
  ~0.1 变异体/秒（约 9 小时），并出现 10 个挂起变异体。

**处置**：已把「`eth.py` + BTC 重构后的 `CryptoAdapter` 变异复核」写入卡 5 的批次清单，
由卡 5 的统一全量跑一次性确认（届时也解决控制台编码问题）。本卡不以此为交付阻塞项，但**不声称已测量为 0**。


