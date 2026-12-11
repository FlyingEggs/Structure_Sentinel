# 卡 4-9 · ETH 适配器（可插拔性的最小验证）

- **状态**：待批准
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
