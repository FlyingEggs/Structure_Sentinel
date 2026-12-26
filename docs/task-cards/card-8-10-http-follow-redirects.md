# 卡 8-10 · HTTP 传输层跟随重定向（307）+ GEX 解析器真网缺陷修复（别名根）

- **状态**：✅ 已完成（2026-12-18）｜范围经用户批准扩大：传输层跟随 307 + `gex.py` 解析器两处真网缺陷（字母数字 root / 按 `data.symbol` 过滤）；真网 `GexClient.fetch("NVDA")` 全链路成功；`batch34` 重跑 **340:2**（2 个等价已记录）；全量 2503 passed / 分支覆盖 99.58%
- **前置**：8-9（GEX 真源接入）
- **预估**：0.25d（原 307 修复）+ 0.25d（解析器两处缺陷）

## 0. 问题（真网 live 实测暴露，2026-12-18）

**问题 1｜传输层不跟随重定向**：卡 8-9 交付后用**项目自己的** `GexClient` 打真网：

```
DataSourceError: HTTP 307：https://cdn.cboe.com/api/global/delayed_quotes/options/NVDA.json
```

| 请求 | 结果 |
|---|---|
| `httpx.Client()`（默认 `follow_redirects=False`） | **307**，`Location: https://cdn-api.cboe.com/api/global/delayed_quotes/options/NVDA.json`（Cloudflare） |
| `httpx.Client(follow_redirects=True)` | **200**，2,462,015 字节，`data.options` **5,528** 条，`current_price≈136.6` |

（此前探针用 `urllib` 自动跟随重定向所以看到 200 —— 真源数据本身没问题，卡在 `HttpxTransport`。）

**问题 2｜OCC 根允许字母数字**：真实 NVDA 链含根 `B1VDA` 的 1,038 条合约（如 `B1VDA261218C00105000`）；
8-9 的正则 `^([A-Z]+)(\d{6})([CP])(\d{8})$` 会直接抛「不是合法 OCC 代码」。

**问题 3｜同一文件混多个根**：`options/NVDA.json` 同时含 `NVDA`（4,490 条）与 `B1VDA`（1,038 条）；
必须只取 `data.symbol` 根，否则两条根的行权价/γ 混在一起歪曲墙与 flip。

探针（拟修复口径：字母数字根 + 只取 `data.symbol` + 45 天窗口）实测：5,528 条 → 解析失败 0、缺字段 0；
跳过别名根 1,038、窗口外 2,322、保留 2,168；`call_wall=140`、`put_wall=130`、`gamma_flip≈135.03`、`PCR≈0.6095`。

## 1. 目标

1. 项目默认 HTTP 传输层跟随 3xx ⇒ `GexClient` 与所有数据源对 CDN 重定向稳健；
2. `normalize_chain` 支持字母数字 OCC 根（`B1VDA`），并**按 `data.symbol` 过滤根**（`symbol` 缺失/非字符串明确报错）。

## 2. 修改范围 (In-Scope)

- [ ] 修改 `src/structure_sentinel/services/sources/http.py`：`HttpxTransport._active_client` 创建客户端时加 `follow_redirects=True`
- [ ] 修改 `tests/test_http_transport.py`：新增 `test_redirects_are_followed`（MockTransport 307→200）与 `test_default_client_follows_redirects`
- [ ] 修改 `src/structure_sentinel/services/sources/gex.py`：
  - `OCC_PATTERN` → `^([A-Z][A-Z0-9]*)(\d{6})([CP])(\d{8})$`（根字母开头、允许字母数字）；
  - `normalize_chain` 读取 `data.symbol`（`_require_str`，缺失/空/非字符串 → `gex.data.symbol 必须是非空字符串`）；
  - `_window_contracts(options, horizon, symbol)` 跳过 `root != symbol` 的合约（不报错，属别名根）；
  - 模块 docstring 补「根过滤」口径与实测数字
- [ ] 修改 `tests/fixtures/gex_nvda.json`：追加 `B1VDA270115C00150000`（γ 0.02 / OI 777）别名根合约
- [ ] 修改 `tests/test_sources_gex.py`：`_chain` 加 `symbol` 参数；补 6 个用例（数字根解析、别名根过滤、fixture 别名根不污染金标、
  数字开头根被拒、`symbol` 非法 4 态精确报错、`symbol` 缺失精确报错）；既有内联 payload 补 `symbol`
- [ ] 修改 `tests/test_sources_clients.py` / `tests/test_adapters_us_stock.py`：内联 GEX payload 补 `symbol` 字段
- [ ] 修改 `docs/task-cards/README.md`（8-10 行）
- [ ] 真网复测（手工，不进 CI）：`GexClient(...).fetch("NVDA")` 全链路成功（记录进 §7）
- [ ] 重跑既有 `batch34`（`gex.py` 改过）：非等价幸存必须为 0，等价逐个记录

## 3. 非任务范围 (Out-of-Scope)

- [ ] **不改 `gex.py` 的 URL/请求头**：仍 `https://cdn.cboe.com/...` + UA/Referer（不硬编码跳转后的 `cdn-api.cboe.com`，CDN 节点会变）
- [ ] 不改 `etf_flow.py`（仍是占位域名，ETF 真源另卡）、不改 `models/**` / `engine/**` / `services/thresholds.py`
- [ ] 不改 `pyproject.toml` / `uv.lock`；不新增依赖；**不新增变异批次**（`http.py` 属传输层，按卡 8-5 先例不进变异批次；只看重跑 `batch34`）
- [ ] 不改 `test_http_transport.py` 既有 6 条用例的断言口径（只追加新用例）

## 4. 裁决 (Constraints)

- **D1｜修传输层而不是改 GEX URL**：Cloudflare 把 `cdn.cboe.com` 307 到 `cdn-api.cboe.com`（可能按地域/时间变体）；
  跟随重定向是 HTTP 客户端标准行为，对所有数据源生效；
- **D2｜`follow_redirects=True` 只作用于自建客户端**：注入的 `client` 由调用方管理，不强行改其配置；
- **D3｜真网复测不写进卡检查**：CI 不打外网（与 8-9 D4 一致），实测结果写进 §7；
- **D4｜OCC 根接受字母数字、必须以字母开头**：`^([A-Z][A-Z0-9]*)(\d{6})([CP])(\d{8})$`；
- **D5｜只取 `data.symbol` 根**：`symbol` 是必填字段（缺失/空/非字符串 → 精确报错，不静默跳过过滤）；
  其他根（`B1VDA` 等别名根）**跳过不报错**；
- **D6｜fixture 增一条 `B1VDA` 合约**：让金标归一化本身就能证明别名根被过滤（否则份额/PCR 与 flip 都会偏）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 重定向跟随（MockTransport 307→200 + 默认客户端属性）与既有传输用例全过 <!-- check: uv run pytest tests/test_http_transport.py -q --no-cov -->
- [x] GEX 归一化（字母数字根/别名根过滤/`symbol` 校验）与客户端用例通过 <!-- check: uv run pytest tests/test_sources_gex.py tests/test_sources_clients.py -q --no-cov -->
- [x] 美股适配器端到端契约不变 <!-- check: uv run pytest tests/test_adapters_us_stock.py -q --no-cov -->
- [x] 传输层确实开启重定向（源码断言） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/sources/http.py').read_text(encoding='utf-8'); sys.exit(0 if 'follow_redirects=True' in t else 1)" -->
- [x] GEX 仍指向 CBOE 真源且无占位域名 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/sources/gex.py').read_text(encoding='utf-8'); sys.exit(0 if 'cdn.cboe.com' in t and 'example.test' not in t else 1)" -->
- [x] 未改 ETF 占位/依赖 <!-- check: git diff --quiet -- src/structure_sentinel/services/sources/etf_flow.py uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

回退 `http.py` / `gex.py` / `tests/test_http_transport.py` / `tests/test_sources_gex.py` / `tests/test_sources_clients.py` /
`tests/test_adapters_us_stock.py` / `tests/fixtures/gex_nvda.json` 七处改动、删除本卡与证据、移除 README 行；
回退后行为与卡 8-9 结束时一致（live 仍报 307、解析器仍不认 `B1VDA`）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/sources/http.py`：`HttpxTransport._active_client` 建 `httpx.Client(timeout=..., follow_redirects=True)`（并注明 CBOE 307 由来）；
- `tests/test_http_transport.py`：新增 `test_redirects_are_followed`（MockTransport 307 → 200 链，断言最终 JSON 与两次 URL）
  与 `test_default_client_follows_redirects`（生产未注入客户端 `follow_redirects is True`）；
- `src/structure_sentinel/services/sources/gex.py`：
  - `OCC_PATTERN` → `^([A-Z][A-Z0-9]*)(\d{6})([CP])(\d{8})$`（根字母开头、允许字母数字，适配 `B1VDA`）；
  - `normalize_chain` 读取 `data.symbol`（`_require_str`；缺失/空/非字符串 → `gex.data.symbol 必须是非空字符串`）；
  - `_window_contracts(options, horizon, symbol)` 跳过 `root != symbol`（别名根不报错、不参与聚合）；
  - 模块 docstring 补「根过滤」口径与实测数字；
- `tests/fixtures/gex_nvda.json`：追加 `B1VDA270115C00150000`（γ 0.02 / OI 777）别名根合约；
- `tests/test_sources_gex.py`：`_chain` 加 `symbol` 参数；新增 7 个用例（数字根解析、别名根过滤、别名根在前不中断扫描、
  fixture 别名根不污染金标、数字开头根被拒、`symbol` 非法 4 态精确报错、`symbol` 缺失精确报错）；
  既有内联 payload 补 `symbol`；
- `tests/test_sources_clients.py` / `tests/test_adapters_us_stock.py`：内联 GEX payload 补 `symbol`；
- `docs/task-cards/README.md` 新增 8-10 行。

### 7.2 裁决执行

- **D1**：只修传输层（`follow_redirects=True`），`gex.py` 的 URL 保持 `https://cdn.cboe.com/...`（不写死 `cdn-api.cboe.com`）；
- **D2**：`follow_redirects` 只作用于自建客户端；注入 client 仍由调用方配置（`test_redirects_are_followed` 自配 MockTransport client）；
- **D3**：真网复测只写 §7.3，不进卡检查；
- **D4/D5**：根正则 `^([A-Z][A-Z0-9]*)(\d{6})([CP])(\d{8})$`；只取 `data.symbol` 根，`symbol` 必填且精确报错；
- **D6**：fixture 增 `B1VDA` 合约后金标断言（PCR 0.625 / 份额 0.60 & 0.40）不变即证明别名根被过滤。

### 7.3 真网复测（2026-12-18，本机；手工，不进 CI）

- 重定向：`httpx.Client()` 请求 `cdn.cboe.com/.../options/NVDA.json` → 307 `Location: https://cdn-api.cboe.com/...`；
  `follow_redirects=True` → 200（2,462,015 字节，5,528 条合约）；
- 修复后项目自身 `GexClient(HttpxTransport(timeout_s=30.0), attempts=2).fetch("NVDA")` **成功**（耗时 5.08s）：
  - `price = 136.6765`
  - `levels = [{call_wall, 140.0, notional_usd 2,514,027,541.0, share 0.02997},
    {put_wall, 130.0, notional_usd 2,730,017,413.95, share 0.05340}]`
  - `gamma_flip = 135.0347`，`put_call_ratio = 0.60947`
- 载荷结构探测（NVDA）：根分布 `NVDA` 4,490 条 / `B1VDA` 1,038 条；解析失败 0、缺字段 0；
  窗口外 2,322 条被过滤、窗口内保留 2,168 条。

### 7.4 变异 `batch34` 重跑（`services/sources/gex.py` 改动后）

`uv run python scripts/mutmut_scope.py --run batch34 --max-children 12`：

- 第一次重跑：**340 变异体 / 267 killed / 70 timeout / 3 survived**（本轮机器负载高，大量 timeout 属 mutmut 计时抖动，
  等价于被检出；3 个幸存 = 2 个既有等价 + **`x__window_contracts__mutmut_25`：`continue` → `break`**）→ 补测
  「别名根出现在主根之前仍要继续扫描」（`test_alias_root_before_primary_root_does_not_stop_scan`）；
- 最终重跑：**340 变异体 / 338 killed / 0 timeout / 2 survived**，两个幸存均为**等价变异**：
  1. `x__expiry_of__mutmut_15`：`int(digits[4:7])` ≡ `int(digits[4:6])`（OCC 6 位日期串切片越界自动截断）；
  2. `x__gamma_flip__mutmut_18`：`prior_strike = ""` ≡ `None`（首轮 `before == 0.0`，`before < 0.0` 恒 False，判断不产生差异）。
- 结论：`gex.py` **非等价幸存 = 0**。

### 7.5 验证数据

- 受影响子集：`test_http_transport`（11）+ `test_sources_gex`（66）+ `test_sources_clients`（16）+ `test_adapters_us_stock`（60）
  → **153 passed**（`--no-cov`）；
- 全量 `uv run pytest -q`：**2503 passed / 分支覆盖 99.58%**（阈值 97%）；`gex.py` 覆盖 136 stmts / 40 branches = 100%，
  `http.py` 39 stmts / 6 branches = 100%；`ruff check` / `ruff format --check`（309 files）/ `mypy`（196 files）/
  `lint-imports`（11 kept, 0 broken）全绿；
- `git diff --quiet -- src/structure_sentinel/services/sources/etf_flow.py uv.lock` 通过。


