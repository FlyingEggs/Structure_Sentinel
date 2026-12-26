# 卡 9-49 · 数据缺口收敛三件套（HTTP 非 JSON / FRED 扇出 / 加密代理口径接 FRED）

- **状态**：✅ 已完成（2026-12-25 实现 + 证据；用户「合成一张直接做」＝批准实现；前后读数见 §7）
- **前置**：9-46（源健康记忆）、9-41（加密代理口径 + 免费 L4/L3.6）、7-1（FRED 客户端）、8-5/8-16（`get_json_value` / `get_text` 端口）
- **预估**：0.5–0.75d（三处都很小，但都在热路径上）

## 0. 背景（2026-12-25 一轮 `daily_refresh --force` 的实测）

FRED key 配上后美股宏观打通（`events` 缺口 0/50），但一轮 90 品种仍有 **37+41 条缺口 / 5 条 ERROR**，
逐条追下去发现三处「本可以拿到却没拿到」的**代码性**原因：

| # | 现象（实测） | 真因 |
|---|---|---|
| 1 | 商品每轮**随机一个** ERROR：`hog` → 下一轮 `cotton`，报 `JSONDecodeError: Expecting value: line 1 column 1` | 东财席位页偶发返回**非 JSON**（200 + HTML/限流页）→ `HttpxTransport.get_json_value` 的 `response.json()` 抛裸 `JSONDecodeError`，而 `commodity._seats` 只 catch `DataSourceError` ⇒ 本该「席位降级为无席位」（9-43 D5）却整行 ERROR |
| 2 | 美股 `macro` 偶发缺 4/50（`cat`/`lly`/`ma`/`meta`，上一轮是 `skhy`） | **FRED 调用扇出**：`_fred_client()` 每品种新建客户端、默认不缓存 ⇒ 50 只 ×（3 序列 + 3 日历）≈ **300 次/轮**，撞 FRED **120 次/分钟**上限 |
| 3 | 加密 18 只 `macro` / `events` **各 18 条**缺口 | 无 `COINGLASS_API_KEY` ⇒ 走代理口径 `decide_crypto_proxy`，`PROXY_GAP_HEAD = ("macro","events")` **写死**且**不调 FRED**（9-41 立项时只接了 L4/L3.6） |

## 1. 目标

1. **HTTP 层**：非 JSON 响应收敛成 `DataSourceError`（`响应不是合法 JSON：<url>（…）`），
   让「解码失败」和「网络失败/状态码」走**同一条**兜底链（`commodity._seats` 的 D5 降级才真正生效）；
2. **FRED 扇出收敛**：`FredClient` 加**进程内共享 TTL 缓存**（默认 `300 s`，键 = URL + 参数），
   同一轮同一序列只问 FRED 一次（300 → ~6 次/轮）；`cache_ttl_s=0` 仍可退回「每次都问」，
   **不改解析口径、不改任何字段**；
3. **加密代理口径接 FRED**：`decide_crypto_proxy` 填 `EngineInput.macro` / `.events`，
   `_proxy_gaps` 由「写死 macro/events」改为**动态**（取到就不记缺），notes 如实写 `l0=fred` / `l10=fred+opex`；
4. 不做：不改 `engine/`、`execution/`、`services/evidence.py`；不加依赖；
   **不猜数据**（拿不到就照旧记缺口，绝不填默认值）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/http.py`：`get_json_value` 把 `ValueError`（坏 JSON）收敛成 `DataSourceError`
- [ ] `src/structure_sentinel/services/sources/fred.py`：`DEFAULT_CACHE_TTL_S` + `_SHARED_CACHE` + `reset_cache()`；
      `FredClient.get_json` 走共享 TTL；新增 `monotonic` 注入点（测过期不真等）
- [ ] `src/structure_sentinel/services/adapters/btc.py`：`CryptoAdapter.macro_state()` 公开方法（9-41 的
      `free_funding` / `fragility_from` 同款先例，脚本不碰私有 `_macro`）
- [ ] `scripts/watchlist_report.py`：`proxy_macro` / `proxy_events` + `decide_crypto_proxy` 两个注入点；
      `_proxy_gaps(funding, fragility, macro, events)` 改动态；删 `PROXY_GAP_HEAD`，增 `PROXY_NOTE_L0` / `PROXY_NOTE_L10`
- [ ] `tests/conftest.py`：autouse 里加 `fred_source.reset_cache()`（进程级缓存逐用例清零，9-46 同款）
- [ ] `tests/test_http_transport.py` / `tests/test_sources_fred.py` / `tests/test_watchlist_report.py`：新增 + 同步
- [ ] 文档：本卡 + 证据 + README 行 + 样例 `docs/reports/card-9-49-gap-convergence-sample.md`（一轮前后读数）

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`execution/risk_gate.py`、`services/evidence.py`、`services/thresholds.py`
- [ ] 不改 `metal.py` / 金属报价链（9-47 冻结）、不改 CFTC/ETF 占位域名（属卡 9-48）
- [ ] 不改 `commodity.py` 的席位口径（本卡只让**传输层**把坏 JSON 收敛成可降级的错误）
- [ ] 不改 `FredClient` 的请求参数/解析/字段路径（`series_id`/`sort_order`/`api_key`/`observations` 一律不动）
- [ ] 不加新依赖、不改 `pyproject.toml` / `uv.lock`；不填任何"默认宏观/默认事件"

## 4. 裁决 (Constraints)

- **D1｜不猜数据**：三处都只做「把能拿到的拿到 / 把失败归到正确的兜底」，拿不到仍记 `data_gaps`；
- **D2｜改口径要写进卡**：`FredClient` 默认从「不缓存」改为「共享缓存 300 s」——
  这是**推翻 7-1 的旧口径**（理由：实测 300 次/轮撞 120 次/分钟上限），旧行为保留为 `cache_ttl_s=0`；
- **D3｜共享缓存的键必须含全部参数**（URL + 排序后的 params），`api_key` 不同不会串（payload 与 key 无关，
  但键里含它 → 换 key 自动不命中旧条目）；
- **D4｜只缓存成功**：失败（`DataSourceError`）不写缓存，避免一次抖动毒化整轮；
- **D5｜代理口径也要诚实标注**：`l0=fred` / `l10=fred+opex` 写进 notes，取不到写 `macro(L0 未生效)`；
- **D6｜测试隔离**：进程级缓存在 `conftest` 逐用例清零（否则用例互相命中）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 非 JSON 响应收敛成 `DataSourceError` <!-- check: uv run pytest tests/test_http_transport.py -q --no-cov -k non_json_body_becomes_data_source_error -->
- [x] FRED 共享缓存：多客户端同参数只打一次 <!-- check: uv run pytest tests/test_sources_fred.py -q --no-cov -k cache_is_shared_across_clients -->
- [x] FRED 缓存 TTL 到点会重打 <!-- check: uv run pytest tests/test_sources_fred.py -q --no-cov -k cache_ttl_expires_and_refetches -->
- [x] 代理口径喂进 macro/events <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -k proxy_decider_feeds_macro_and_events -->
- [x] 代理口径缺口动态（取到就不记缺） <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -k proxy_gaps_are_dynamic -->
- [x] 引擎 / 闸门 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [x] 金属报价链零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/adapters/metal.py -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

三处独立：`http.py` 恢复 `return response.json()`；`fred.py` 把 `DEFAULT_CACHE_TTL_S` 改 `0.0`（默认即不缓存，行为回到 7-1）；
`watchlist_report.py` 把 `_proxy_gaps` 的 macro/events 恢复成写死并删 `proxy_macro`/`proxy_events`。

## 7. 读数（实现期回填）

### 7.1 一轮 `daily_refresh --force --json`（真网，2026-12-25 08:4x 本机，FRED + DEEPSEEK key 均已配）

| 口径 | 卡 9-49 前（同日 08:2x 那轮） | 卡 9-49 后（08:40 那轮） |
|---|---|---|
| `tiers` | NO_TRADE 72 / WAIT 13 / **ERROR 5** | NO_TRADE 77 / WAIT 9 / **ERROR 4** |
| ERROR 名单 | brk_a、brk_b、**cotton**、gold、xag | brk_a、brk_b、gold、xag（**商品 0 ERROR**：席位降级生效） |
| 缺口总条数 | **86**（macro 41 + events 37 + capital 7 + fragility 1） | **48**（macro 20 + events 20 + capital 7 + fragility 1）→ **−38 条（−44%）** |
| CRYPTO `macro`/`events` | 18 / 18 | **0 / 0**（`btc: gaps=[]`，notes `l0=fred` + `l10=fred+opex`） |
| US_STOCK `macro` | 1–4（随 FRED 限流抖动） | **0 / 50**（`nvda: gaps=[]`） |
| US_STOCK `events` | 0 / 50 | 0 / 50 |
| COMMODITY `macro`/`events` | 20 / 20 | 20 / 20（**不变**：商品适配器本来没有宏观口径，9-43 结论） |
| watchlist 步耗时 | 194.3 s / 209.3 s | **168.0 s**（−26 ~ −41 s，FRED 不再重复问） |
| 四步合计 | ≈3.5 min | ≈2 min 50 s（bars 0.5 + watchlist 168.0 + packets 0.3 + ai 1.3） |

### 7.2 FRED 扇出收敛（离线读数，`50 只 × (3 序列 + 1 日历)`）

| 口径 | FRED 请求数 |
|---|---|
| `cache_ttl_s=0`（7-1 旧口径） | **200** |
| 默认共享缓存（9-49） | **4**（3 序列 + 1 日历，−98%） |

等价单测：`tests/test_sources_fred.py::test_cache_is_shared_across_clients`（两个客户端同参数只打一次）。

### 7.3 门禁读数（2026-12-25 本机）

- `uv run pytest -q`：**4535 passed**（本卡净增 7 例：`test_http_transport.py` 1 / `test_sources_fred.py` 6 /
  `test_watchlist_report.py` 1，其中 2 例旧口径用例被改写为 9-49 新口径）；分支覆盖 **99.48%**（阈值 97%）；
- ruff check / ruff format --check / mypy / lint-imports：**0 error**（11 契约 KEPT）；
- `coverage_guard`：128 文件全部 ≥90%；`diff_coverage`（`--base origin/main`）：**99.50%**（阈值 95%）；
- **未做**：mutmut 批次（按 9-46/9-47 先例登记为 CI 待办）。

## 8. 修订记录

- 2026-12-25 立项（用户「合成一张直接做」＝批准）：三处来自当日一轮 `daily_refresh` 的实测归因（见 §0）；
  其中第 2 条**推翻 7-1「FRED 默认不缓存」的旧口径**，理由与退路见 D2。
