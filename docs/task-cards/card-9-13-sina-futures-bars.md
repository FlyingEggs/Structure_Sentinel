# 卡 9-13 · 新浪国内商品期货日线源 + `commodity` 适配器接 bars（L0.5 / L6 / L3.6）

- **状态**：✅ 已完成（2026-12-20；`sina_futures.py` JSONP 剥壳 + `commodity._bars/_fragility`；实测 RB0 4306 根 / M0 ≥5000 根到 2026-12-18；`batch47` **166:0**；全量 2891 passed / 99.58%）
- **前置**：4-5（商品适配器）、8-11（三源 bars 与降级口径）、8-13 / 9-8（bars 派生 fragility）
- **预估**：0.5–1d

## 0. 问题与实测（2026-12-20）

国内商品期货线只有**占位数据源**：`services/sources/exchange.py` → `https://exchange.example.test`、
`services/sources/eastmoney.py` → `https://eastmoney.example.test`；商品适配器也**没有 bars**（`EngineInput.bars` 恒为默认空元组），
所以 L0.5（趋势/波动）、L6（确认）、L3.6（脆弱性）在商品上全部不生效。

本机探测（2026-12-20）：

| 候选 | 结果 |
|---|---|
| 东财期货 `push2his` / `push2`（`secid=113.rbm` / `114.mm`） | `RemoteDisconnected`（连接被重置） |
| `www.shfe.com.cn` | SSL 证书校验失败（本机） |
| `www.dce.com.cn` | **412** Precondition Failed |
| **新浪期货日线** `stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_RB0=/InnerFuturesNewService.getDailyKLine?symbol=RB0` | **200**，JSONP，2009-03-27 起全历史 |
| **新浪期货实时** `hq.sinajs.cn/list=RB0` | **200**（GBK；本卡不接） |

返回形状（实测）：

```text
/*<script>location.href='//sina.com';</script>*/
var _RB0=([{"d":"2009-03-27","o":"3550.000","h":"3663.000","l":"3513.000","c":"3561.000",
            "v":"354590","p":"45548","s":"0.000"}, ...]);
```

- 元素：`d` 日期、`o/h/l/c` 开高低收、`v` 成交量（手）、`p` 持仓量（手）、`s` 结算价；
- ⚠️ 实测提示：本次取到的 `RB0` 实时串日期为 `2024-07-17`（符号可能停更）→ `date` 原样带出，
  是否陈旧由调用方判定（本卡不做新鲜度判断、不伪造）。

## 1. 目标

1. 新增 `services/sources/sina_futures.py`：JSONP 剥壳 → 行解析 → 客户端（零 key；`RB` → 连续合约 `RB0`）；
2. `commodity` 适配器：`fetch_engine_input()` 增 `bars`（新浪日线）与 `fragility`（bars → BBW 压缩 / 偏离度分位）；
   日线失败 → `()` + warning（不阻断，与 8-11 / 8-13 同口径）；
3. **不做**：不接交易所规则 / 席位 / 实时报价真源（占位域名仍保留，见 §3）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/sina_futures.py`（新）：`DEFAULT_HOST` / `KLINE_PATH_TEMPLATE` /
  `HEADERS` / `FuturesDailyRow` / `sina_futures_symbol` / `parse_daily_kline` / `SinaFuturesClient`
- [ ] `src/structure_sentinel/services/adapters/commodity.py`：`_bars()` + `_fragility()`；`fetch_engine_input()` 填 `bars` / `fragility`
- [ ] `tests/test_sources_sina_futures.py`（新）；`tests/test_adapters_commodity.py`（`_Transport.get_text` + 4 条新用例）；
  `tests/test_adapters_internals.py`（`_Transport.get_text` 一行）
- [ ] `scripts/mutmut_scope.py`：新增 `batch47`
- [ ] 文档：`docs/task-cards/README.md` 9-13 行；本卡 + 证据

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `services/sources/exchange.py` / `eastmoney.py`（占位域名仍在；交易所规则/席位真源另卡）
- [ ] 不接 `hq.sinajs.cn` 实时报价（本卡只做日线；规则段仍来自占位 exchange）
- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`
- [ ] 不改其他适配器（`btc` / `us_stock` / `metal`）与其测试

## 4. 裁决 (Constraints)

- **D1｜JSONP 必须剥壳**：取 ``=(`` 之后、最后一个 ``)`` 之前再 `json.loads`；缺包装 / 缺右括号 / 坏 JSON /
  顶层非数组 → `DataSourceError("sina_futures.kline …")`；
- **D2｜数值是字符串**：`o/h/l/c/v` 必填、`p` 可缺（缺 → `None`，不填 0）；非数字 / 布尔 → `DataSourceError`（带下标）；
- **D3｜符号映射**：`sina_futures_symbol("RB") == "RB0"`；空白 symbol → `SnapshotValidationError("sina_futures.symbol")`；
  `count < 1` → `SnapshotValidationError("sina_futures.count")`（都不请求网络）；
- **D4｜复用基类重试与缓存**：`_JsonpTransport` 把文本端口包成 `HttpTransport`（`{"rows": …}`），
  TTL 缓存默认关（与 `sina_us` 同口径）；
- **D5｜适配器降级不阻断**：日线失败 → `bars=()` + `fragility=None` + `logging.warning`；
  条数 = `max(bars_required, 2 × bars_confirmation)`（= 100，与 `btc`/`us_stock` 同口径）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 源单测通过（JSONP 剥壳 / 行解析 / 客户端 / 重试缓存） <!-- check: uv run pytest tests/test_sources_sina_futures.py tests/test_adapters_commodity.py tests/test_adapters_internals.py -q --no-cov -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch47`：**166:0**（survived = 0，见 §7.5；变异不写 `check`，按仓库惯例不勾）

## 6. 回退方案

删 `sina_futures.py` 与其测试；`commodity.py` 去掉 `_bars` / `_fragility` 与两处 `EngineInput` 字段；`mutmut_scope.py` 去掉 `batch47`。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/sources/sina_futures.py`（新）：
  `DEFAULT_HOST` / `KLINE_PATH_TEMPLATE`（`var%20_{code}=` 在路径里）/ `HEADERS`（带 `Referer`）/
  `FuturesDailyRow(date, open, high, low, close, volume, open_interest=None)` / `sina_futures_symbol` /
  `parse_daily_kline` / `_JsonpTransport`（把文本端口包成 `HttpTransport` → 复用 `DataSourceBase` 重试与缓存）/
  `SinaFuturesClient(transport, base_url=…, attempts=3, cache_ttl_s=0.0)`；
- `src/structure_sentinel/services/adapters/commodity.py`：
  `fetch_engine_input()` 增 `bars` 与 `fragility`；新增 `_bars(transport)`（`max(bars_required, 2×bars_confirmation)` = 100 根，
  失败 `()` + `logging.warning`）与 `_fragility(bars)`（`compression_percentile` / `deviation_percentile`，两者皆 None → `None`）；
  模块 docstring 补日线口径；
- 测试：`tests/test_sources_sina_futures.py`（新，JSONP 剥壳 / 行解析 / 客户端 / 重试缓存）；
  `tests/test_adapters_commodity.py`（`_Transport.get_text` + 4 条：bars 形态、fragility、28 根无分位、日线失败降级）；
  `tests/test_adapters_internals.py`（`_Transport.get_text` 一行，该文件不校验 bars）；
- `scripts/mutmut_scope.py`：新增 `batch47`（`sina_futures.py` + 2 个测试文件）。

### 7.2 真网实测（2026-12-20，本机，零 key）

```text
SinaFuturesClient(HttpxTransport(timeout_s=30.0))
  RB → 4306 根  2009-03-27..2026-12-18  last: o 2970 h 2973 l 2946 c 2947 v 693463 p 1860176
  M  → 5000 根  2006-06-08..2026-12-18  last: o 2866 h 2921 l 2861 c 2902 v 1176415 p 1912208
```

- **日线是新鲜的（2026-12-18）**；与探测阶段 `hq.sinajs.cn`（实时串、日期 `2024-07-17`）不同 ⇒ 本卡用日K、不接实时串；
- `RB0` 全历史 4306 根、`M0` ≥5000 根（`fetch_daily_bars` 只取末尾 `count` 根）。

### 7.3 变异 `batch47`（`sina_futures.py`，166 变异体）

- 首轮：**166 / 160 killed / survived = 6**，全部集中在 `_jsonp_rows`（剥壳边界）：
  - `mutmut_3`：`text.find("=(")` → `rfind`（JSON 字符串里没有 `=(` 时看不出差别）；
  - `mutmut_4` / `_5`：`if start < 0:` → `<= 0` / `< 1`（文本正好以 `=(` 开头时才不同）；
  - `mutmut_11`：`body.rfind(")")` → `find`（JSON 字符串里没有 `)` 时看不出差别）；
  - `mutmut_12` / `_13`：`if end < 0:` → `<= 0` / `< 1`（`=()`：右括号在下标 0 时文案不同）；
- 补 3 条（JSON 字符串里含 `=(`/`)`、文本以 `=(` 开头、`=()` 报「JSON 解析失败」）后复跑：**见 §7.5**

### 7.4 验证数据

- 受影响子集（sina_futures + commodity + internals）：**122 passed**；
- 全量 `pytest -q`（干净单跑）：**2891 passed / 分支覆盖 99.58%**；`sina_futures.py` **100%**（89 stmts / 20 branches）；
  `coverage_guard --min 90`：**104 文件全部 ≥ 90%**（rc=0）；
- `ruff check` / `ruff format --check`（377 files）/ `mypy`（223 files）/ `lint-imports`（11 kept, 0 broken）全绿。

> 过程记录：本轮有一次全量 pytest 与另一进程并发跑，覆盖率数据被污染（`commodity.py` 误显 76%）——
> 单独复跑后 `commodity.py` 98%（2 行缺失为既有 `params`/`anchor_symbols` 属性），`coverage_guard` rc=0。
> 结论：并发运行会让 `.coverage` 互相覆盖，门禁须单跑。

### 7.5 变异复跑结果

- 复跑 `batch47`：**166 / 166 killed / survived = 0**（首轮 6 个幸存全部被新用例杀掉）；
- 补的 3 条用例（`test_payload_markers_inside_json_strings_are_ignored` / `test_text_starting_with_opener_is_accepted` /
  `test_empty_payload_reports_json_failure`）分别打掉：`find↔rfind` ×2、`< 0 → <= 0/< 1` 的左边界 ×2、右边界 ×2。

