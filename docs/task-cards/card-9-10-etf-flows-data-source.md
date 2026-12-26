# 卡 9-10 · ETF 流向/份额数据集客户端（`isaergun/etf-flows-data` CSV 真源）

- **状态**：✅ 已完成（2026-12-19）｜新增 `etf_flows_data.py`（`isaergun/etf-flows-data` 的 `etf_flows.csv` / `etf_shares.csv` 解析 + `latest_*` + client）；`batch46` **114:0**；全量 2851 passed / 99.60%；仅客户端，未接 adapter/脚本
- **前置**：8-17（`etf_shares` 快照，stockanalysis 估算）、8-11（ETF 兼容降级）
- **预估**：0.5d

## 0. 问题与实测（2026-12-19）

卡 8-17 的 ETF 份额是 `stockanalysis` 页面「Assets ÷ price」的**估算**；`us_stock._etf_flow` 用的
`EtfFlowClient` 还是占位域名 `etf.example.test`（卡 8-11 起永远降级为 `None`）。

本轮 GitHub 调研找到每天自动更新的数据集仓库 `isaergun/etf-flows-data`（GitHub Actions 00:00/12:00 UTC）：

| 文件（raw.githubusercontent.com） | 列 | 本机实测 |
|---|---|---|
| `data/etf_flows.csv` | `date,ticker,flow_usd` | **200**；6,448 行 / 51 tickers / 2026-01-02..2026-12-18；含 SPY/QQQ/IVV/GLD/IAU |
| `data/etf_shares.csv` | `date,ticker,shares,price` | **200**；3,451 行 / 52 tickers / 2025-03-05..2026-12-18；含 SPY/QQQ/IVV |
| `data/etf_aum.csv` | `ticker,aum_usd,updated_date` | 200（示例含 QQQ/VOO/VTI，updated 2026-12-18） |

## 1. 目标（本卡只做客户端，不改 adapter / 脚本）

1. 新增 `services/sources/etf_flows_data.py`：拉 CSV → 解析成 `EtfFlowRow` / `EtfSharesRow`；
   `latest_flow(rows, ticker)` / `latest_shares(rows, ticker)`（按日期取最新一行；无该 ticker → `None`）；
2. 校验严格：表头不符 / 列数不符 / 数值非法（带行号）/ 无数据行 → `DataSourceError`（不猜）；
3. **第三方仓库的诚实边界**：URL 固定；停更/改列由调用方降级（`DataSourceError`）——卡里写清，不接进默认链路。

> 后续接入点（另卡）：① `metal` 的 `etf_gold_flow` 可用 `GLD`/`IAU` 流向（当前走占位 `EtfFlowClient`）；
> ② `scripts/snapshot_etf_shares.py` 的份额可换 `etf_shares.csv`（当前 stockanalysis 估算）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/etf_flows_data.py`（新）：`BASE_URL` / `FLOWS_PATH` / `SHARES_PATH` /
  `REQUEST_HEADERS` / `FLOWS_HEADER` / `SHARES_HEADER`；`EtfFlowRow` / `EtfSharesRow`；`parse_flows_csv` / `parse_shares_csv`；
  `latest_flow` / `latest_shares`；`EtfFlowsDataClient(transport)`（`flows()` / `shares()`，走 `HttpTextTransport.get_text`）
- [ ] 新增 `tests/test_sources_etf_flows_data.py`：解析（正常/表头/列数/坏数字/空）、`latest_*`（多日取最新 / 缺 ticker → None）、
  client URL 与错误透传
- [ ] `scripts/mutmut_scope.py`：新增 `batch46`（`etf_flows_data.py` + 新测试）
- [ ] 文档：`docs/task-cards/README.md` 9-10 行；本卡 + 证据

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `EtfFlowClient`（占位）与其测试；不改 `us_stock` / `metal` adapter（接入另卡）
- [ ] 不改 `scripts/snapshot_etf_shares.py`、`services/etf_shares.py`、`services/sources/stockanalysis.py`
- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜表头必须逐字匹配**：`FLOWS_HEADER = "date,ticker,flow_usd"`、`SHARES_HEADER = "date,ticker,shares,price"`；
  不同 → `DataSourceError`（第三方改列即报错，不靠位置猜）；
- **D2｜坏行报行号**：列数不符 / 数值非法 → `DataSourceError("etf_flows_data: 第 N 行…")`；空文件 / 无数据行 → `DataSourceError`；
- **D3｜`latest_*` 取该 ticker 日期最大的行**（同日多行取**最后出现**的）；没有该 ticker → `None`；
- **D4｜只管解析 + 拉取**：不做缓存、不做落盘、不接 adapter（接入点在 §1 列明）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 数据集源单测（解析 / latest / client） <!-- check: uv run pytest tests/test_sources_etf_flows_data.py -q --no-cov -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch46`：survived = 0 或逐条记录等价

## 6. 回退方案

删 `etf_flows_data.py` 与其测试；`mutmut_scope.py` 去掉 `batch46`；其余代码零改动。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/sources/etf_flows_data.py`（新）：`BASE_URL`（raw.githubusercontent.com 的
  `isaergun/etf-flows-data/main/data`）/ `FLOWS_PATH` / `SHARES_PATH` / `REQUEST_HEADERS` / `FLOWS_HEADER` / `SHARES_HEADER`；
  `EtfFlowRow(day, ticker, flow_usd)` / `EtfSharesRow(day, ticker, shares, price)`；`parse_flows_csv` / `parse_shares_csv`
  （表头逐字 / 列数 / 数值坏（带行号）/ 空 / 无数据行 → `DataSourceError`）；`latest_flow` / `latest_shares`
  （该 ticker 最大日期；同日多行取**最后出现**；缺 ticker → `None`）；`EtfFlowsDataClient(transport)`（`flows()` / `shares()`，
  走 `HttpTextTransport.get_text`）；
- `tests/test_sources_etf_flows_data.py`（新，18 条：解析 8 / latest 5 / client 3 / 其它）；
- `scripts/mutmut_scope.py`：新增 `batch46`（`etf_flows_data.py` + 新测试）。

### 7.2 裁决执行

- **D1**：表头逐字匹配；错表头报错消息带**实际**表头（用例断言 `date,ticker,amount` 在消息里）；
- **D2**：坏行带行号：flows 坏数字 + shares 坏 `shares` / 坏 `price`（参数化 2 条）都断言 `第 2 行数值非法`；
- **D3**：`latest_*` 取最大日期；同日 3 行用例（防止 `[1]` 之类下标取错）；缺 ticker → `None`；
- **D4**：只做客户端：未改 `EtfFlowClient`、`us_stock`、`metal`、`snapshot_etf_shares.py`、`services/etf_shares.py`。

### 7.3 变异 `batch46`（`etf_flows_data.py`，114 变异体）

- 首轮：**114 / 110 killed / survived = 4**（全是缺口）：
  - `parse_shares_csv__mutmut_28` / `_33`：`_float(parts[2], number)` → `_float(parts[2], None)`（行号变 None）；
  - `latest_flow__mutmut_7`：`[row …][-1]` → `[+1]`（同日只有 2 行时 `[1] == [-1]`，看不出差别）；
  - `_data_lines__mutmut_7`：报错消息用 `lines[1]` 而不是 `lines[0]`（原用例只断言「表头不符」）；
- 补 4 条（shares/price 坏数字参数化 2、同日 3 行 1、表头断言实际值 1）→ 复跑 **114 / 114 killed / survived = 0**。

### 7.4 验证数据

- `tests/test_sources_etf_flows_data.py`：**18 passed**；
- 全量 `uv run pytest -q`：**2851 passed / 分支覆盖 99.60%**（阈值 97%）；`etf_flows_data.py` 覆盖率 100%；
- `ruff check .` / `ruff format --check .` / `mypy .` / `lint-imports`（11 kept, 0 broken）全绿；
- 实测（2026-12-19）：`etf_flows.csv` 200（6,448 行 / 51 tickers / 2026-01-02..2026-12-18，含 SPY/QQQ/IVV/GLD/IAU）；
  `etf_shares.csv` 200（3,451 行 / 52 tickers / 2025-03-05..2026-12-18，含 SPY/QQQ/IVV）；
- `card_check --card docs/task-cards/card-9-10-etf-flows-data-source.md --strict --write-evidence`：**8/8 PASS**。
