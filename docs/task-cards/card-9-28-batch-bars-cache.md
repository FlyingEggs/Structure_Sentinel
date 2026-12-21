# 卡 9-28 · 批量日线行情层（并发抓取 + 本地缓存 + 缺口检测 · 230 品种）

- **状态**：✅ 已完成（2026-12-21）
- **前置**：7-5（`scripts/fetch_history.py` + `services/history.fetch_range` + 数据指纹先例）、8-4/8-5（美股三源降级 `--bars-source auto` 与 `eastmoney_us/tencent_us/sina_us` 日线客户端）、9-13（`sina_futures` 期货日线）、9-17（`watchlist_report` 逐品种日线取数先例）、9-19（商品品种池脚本）、8-2/8-3（币圈 Top-N 扫描）
- **预估**：0.5–1d

## 0. 背景（用户 2026-12-21 拍板）

目标规模：**币圈 10 + 美股 200 + 国内商品 20 = 230 个品种**（LLM 选 **DeepSeek**；**日线每日一次**）。
后续 9-30（标准化输入包）/ 9-31（LLM 叙事层）都吃这份日线，所以先把“批量行情层”做扎实。

现状（本仓）：

- `scripts/watchlist_report.py` 逐品种**串行** live 取日线（`_crypto_daily` / `_us_daily` / `_futures_daily`），
  **无缓存、无限流、无并发、无缺口检测**；18 个品种就要几分钟 → 230 个会到小时级；
- 美股有现成三源降级（东财 → 腾讯(仅 105/106) → 新浪，见 8-5），但只在 `scan_us_market.py` 内部用；
- 商品/加密日线客户端也在（`sina_futures` / `history.fetch_range`），同样没有批量与缓存。

## 1. 目标

1. **`services/bars_pool.py`（新，纯函数、零 I/O）**：品种池解析 / 缓存文件序列化与读回 / 合并去重 /
   **缺口与过期检测**（显式标 MISSING，不伪造节假日、不填 0）；
2. **`services/bars_provider.py`（新，薄编排 + transport 注入）**：按资产类路由日线源，返回
   `FetchResult(bars, source, failures)`：
   - `crypto` → Binance（`services.history.fetch_range`，`interval="1d"`，**丢弃未收盘末根**，同 9-17 口径）；
   - `us` → 东财 → 腾讯（仅 market 105/106）→ 新浪（同 8-5 的 auto 链；**逐源失败原因**带出）；
   - `commodity` → 新浪期货连续合约（如 `RB0`）；
   - **不新增依赖**（只用现有 clients + stdlib）；
3. **`scripts/batch_bars.py`（新）**：按品种池并发抓日线 → 原子写缓存 → 缺口/过期汇总 → manifest JSON；
   退出码沿用仓库惯例 `0` 有产出 / `1` 全部失败 / `2` 参数非法；
4. **`.gitignore` 加 `data/bars/`**（数据不入库；可复算靠「抓取命令 + manifest 指纹」，同 7-5 D1）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/bars_pool.py`（新，纯函数）：`ASSETS`（crypto/us/commodity）/
  `PoolEntry(asset, symbol, market)` / `parse_pool(payload)` / `cache_relpath(entry)`（`<asset>/<SYMBOL>.json`，
  symbol 大写）/ `CachedBars` / `dump_bars(entry, bars, *, source, fetched_at)` /
  `parse_bars(text)`（坏缓存 → 抛错，由调用方降级为无缓存）/ `merge_bars(old, new)`（按 date 去重、新覆盖旧、升序）/
  `BarPoint(date, open, high, low, close, volume)` / `detect_gaps(bars, *, asset, as_of, max_listed)` → `GapReport`
- [ ] `src/structure_sentinel/services/bars_provider.py`（新）：`FetchResult` / `fetch_daily(entry, *, count, now,
  transport=None)`（按 asset 路由；crypto 用 `history.fetch_range`；us 实现 8-5 同款三源链；commodity 用
  `SinaFuturesClient`；单源/双源失败要写清每源原因）
- [ ] `scripts/batch_bars.py`（新）：`--pool`（默认 `data/pools/watchlist.json`，文件不存在 → 退出码 2）/
  `--asset` + `--symbols`（临时小池，如 `--asset us --symbols NVDA,MSFT`）/ `--out-dir`（默认 `data/bars`）/
  `--count`（默认 400）/ `--workers`（默认 4）/ `--min-interval-ms`（默认 us=150、commodity=150、crypto=0）/
  `--retries`（默认 1）/ `--force` / `--json` / `--out`（manifest）/ `--dry-run`（只读缓存+缺口，不联网）
- [ ] `.gitignore`：新增 `data/bars/`（数据不入库）
- [ ] `tests/test_services_bars_pool.py`、`tests/test_services_bars_provider.py`、`tests/test_batch_bars.py`（新）
- [ ] `scripts/mutmut_scope.py`：新增 `batch59`（`bars_pool.py` + `bars_provider.py` + 对应测试）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-28 行 + 实测数据写 §7

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改** `scripts/watchlist_report.py`、`src/structure_sentinel/services/watchlist_report.py`、
  `scripts/scan_us_market.py`、`scripts/scan_spot_market.py`、`scripts/commodity_universe.py`、
  `scripts/fetch_history.py`（品种池统一走 9-29；本卡只新增，不重构既有）
- [ ] 不改 `engine/**`、`models/**`、`services/adapters/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`；
  **不引新依赖**
- [ ] **不接 LLM**（DeepSeek 是 9-31 的事）；不做 9-30 的 `packet.json` 组装（缺基本面/资金面/十层读数）
- [ ] 不做分钟级/盘中；不落数据库；不抓基本面/席位/库存/期权（各有其源与卡）
- [ ] 不把缓存或任何 key 提交入库；`data/bars/**` 一律 gitignore

## 4. 裁决 (Constraints)

- **D1｜品种池格式**（`data/pools/watchlist.json`，可被 `--pool` 覆盖）：
  ```json
  {"version": 1, "generated_at": "2026-12-21T00:00:00Z",
   "assets": {"crypto": [{"symbol": "BTCUSDT"}],
              "us": [{"symbol": "NVDA", "market": 105}],
              "commodity": [{"symbol": "RB"}]}}
  ```
  `asset` 必须 ∈ `{crypto, us, commodity}`；`us` 条目**必须带 `market` ∈ {105,106,107}**（8-4/8-5 口径：105 NASDAQ /
  106 NYSE / 107 AMEX）；symbol 非空且**同 asset 不允许重复**（重复 → `SnapshotValidationError`，不静默去重）；
  坏形状一律 `SnapshotValidationError`（带 `where`）。
  **commodity 写根代码**（如 `RB`）——`sina_futures_symbol()` 会自己补 `0` 成 `RB0`（写 `RB0` 会变 `RB00`，实测更正见 §8）。
- **D2｜缓存文件**：`<out-dir>/<asset>/<SYMBOL>.json`（symbol 大写），形如
  `{"version": 1, "asset": "us", "symbol": "NVDA", "source": "eastmoney", "fetched_at": "…Z", "count": 400,
    "first": "2025-05-01", "last": "2026-12-19", "bars": [{"date","open","high","low","close","volume"}…]}`；
  **原子写**（`.tmp` + `replace`）；`parse_bars` 坏 JSON / 缺键 / 日期非法 → 抛 `SnapshotValidationError`，
  调用方**降级为「无缓存 + warning」**（不崩、不猜）。
- **D3｜增量与幂等**：`--skip-fresh`（默认开）—— 缓存 `fetched_at` 的 **UTC 日期 == 今天** 且 `bars` 非空 →
  跳过网络（只做缺口检查）；`--force` 关闭跳过；合并用 `merge_bars`（同 date 以新为准、升序、非法行报错不静默丢）。
- **D4｜并发 / 限流 / 重试**：std `ThreadPoolExecutor(max_workers=--workers)`（默认 4；`--workers < 1` → 退出码 2）；
  每源最小请求间隔 `--min-interval-ms`（默认 us=150、commodity=150、crypto=0；互斥锁实现，**不引三方库**）；
  `--retries`（默认 1，仅对 `DataSourceError` / `OSError`，退避 0.5s×2^n）；**单品种失败不阻断**（该行标 `error`）。
- **D5｜缺口与过期（显式 MISSING）**：期望日历**近似**：crypto=每天，us/commodity=周一至周五
  （**不引入交易所节假日表**——无免费权威源；节假日会显示为缺 K 线，属已知误报，在输出里写明）；
  `missing_dates` = 区间内缺的日期（`missing_count` 记总数、`missing_dates` 最多列前 `max_listed=20` 个 +
  `missing_more`）；`stale_days = as_of − last`；`status` ∈ `OK / STALE / GAPS / EMPTY`（`EMPTY` = 0 根；
  同时过期又缺线 → `STALE` 且仍给出 gaps）；`as_of` 由注入 `clock` 给出（UTC 日期）。
- **D6｜源路由与降级（同既有口径）**：crypto → `history.fetch_range(HttpxJsonTransport(), FetchRequest(interval="1d"))`，
  **丢弃 `open_time + 1d > now` 的未收盘末根**（与 9-17 `_crypto_daily` 一致）；
  us → `eastmoney_us.fetch_daily_bars(symbol, market, count, as_of=…)` → `tencent_us.fetch_daily_bars`（仅 105/106）→
  `sina_us.fetch_daily_bars`；commodity → `sina_futures.fetch_daily_bars(symbol, count)`；
  `FetchResult.source` 记实际来源（`binance/eastmoney/tencent/sina/sina_futures`），`failures` 记每源失败原因。
- **D7｜输出与退出码**：stdout 默认逐行表（`asset symbol status bars first last gaps stale source error`）；
  `--json` 打整份 manifest；`--out <path>` 落 manifest（JSON，键稳定、`sort_keys=True`、`ensure_ascii=False`）：
  `{"generated_at", "as_of", "pool_size", "ok", "failed", "rows": [{asset, symbol, status, bars, first, last,
  missing_count, missing_dates, missing_more, stale_days, source, error}]}`；`--dry-run` 不联网（只读缓存 + 缺口）；
  退出码 `0` 至少一个成功 / `1` 全部失败 / `2` 参数或池非法。

## 5. 验收标准 (Acceptance Criteria)

- [x] 池 / 缓存 / 缺口 / provider / 脚本单测通过 <!-- check: uv run pytest tests/test_services_bars_pool.py tests/test_services_bars_provider.py tests/test_batch_bars.py -q --no-cov -->
- [x] 脚本 `--help` 可用（不触网） <!-- check: uv run python scripts/batch_bars.py --help -->
- [x] 真实读数写入本卡 §7（至少 3 个品种：crypto/us/commodity 各一） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-28-batch-bars-cache.md').read_text(encoding='utf-8'); sys.exit(0 if t.count('bars=') >= 3 and 'source=' in t else 1)" -->
- [x] 引擎 / 模型 / 适配器 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 既有取数/扫描脚本未触碰 <!-- check: git diff --quiet -- scripts/watchlist_report.py scripts/scan_us_market.py scripts/scan_spot_market.py scripts/commodity_universe.py scripts/fetch_history.py src/structure_sentinel/services/watchlist_report.py -->
- [x] `data/bars/` 已 gitignore <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('.gitignore').read_text(encoding='utf-8'); sys.exit(0 if 'data/bars/' in t else 1)" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch59`：survived = 0（或全部等价并逐条记录；变异行不写 `check`、按惯例不勾）

## 6. 回退方案

删 `services/bars_pool.py`、`services/bars_provider.py`、`scripts/batch_bars.py`、三个新测试与 `data/bars/` 缓存；
`.gitignore` 去 `data/bars/`；`mutmut_scope.py` 去 `batch59`；`docs/task-cards/README.md` 去 9-28 行。

## 7. 使用方式（交付后）

```powershell
# 1) 小池试跑（3 个品种，验证三资产路由）
uv run python scripts/batch_bars.py --asset us --symbols NVDA --out-dir data/bars
uv run python scripts/batch_bars.py --asset commodity --symbols RB --out-dir data/bars
uv run python scripts/batch_bars.py --asset crypto --symbols BTCUSDT --out-dir data/bars

# 2) 正式 230 品种池（池文件由 9-29 统一生成；本卡先支持手写/外部生成）
uv run python scripts/batch_bars.py --pool data/pools/watchlist.json --workers 4 --out data/reports/bars-manifest.json --json

# 3) 只看缓存与缺口（不联网）
uv run python scripts/batch_bars.py --pool data/pools/watchlist.json --dry-run
```

### 7.1 实测读数（2026-12-21，默认 `--count 400`，`as_of=2026-12-21`）

```text
us        NVDA     bars=400  2025-05-19..2026-12-18  source=tencent       missing=15 (+0)  stale=3  GAPS
commodity RB       bars=400  2025-04-29..2026-12-18  source=sina_futures  missing=29 (+9)  stale=3  GAPS
crypto    BTCUSDT  bars=400  2025-11-16..2026-12-20  source=binance       missing=0  (+0)  stale=1  OK
```

- **crypto**：`source=binance`，当日未收盘的 `2026-12-21` 根被丢弃（`open_time + 1d > now`，同 9-17 口径）→ `last=2026-12-20`、
  `missing=0`、`stale_days=1`、`status=OK`。
- **us**：本轮 **东财 kline 被服务端断开**（`Server disconnected without sending a response`，`count=10/120/400` 均如此）→
  **自动降级 tencent**（400 根 ✓）——降级链在真实故障下生效；`missing=15` 全部是**美股节假日**
  （2025-05-26 / 06-19 / 07-04 / 09-01 / 11-27 / 12-25、2026-01-01 / 01-19 / 02-16 / 04-03 / 05-25 / 06-19 / 07-03 / 09-07 / 11-26），
  即 D5 写明的**已知误报**（不引节假日表）。
- **commodity**：`source=sina_futures`（池里写根代码 `RB` → 请求 `RB0`）；`missing=29`（列前 20 + `missing_more=9`）为国内节假日
  （5/1–5/5、6/2、10/1–10/8、2026 元旦/春节/清明/05-01 等），同样按 D5 记为已知误报。
- 缓存落在 `data/bars/{crypto,us,commodity}/<SYMBOL>.json`（**已 gitignore**，不入库）。

## 8. 修订记录与验收数据（实现期）

### 8.1 交付清单

- 新增：`src/structure_sentinel/services/bars_pool.py`（169 stmts / 62 br，覆盖 **100%**）、
  `src/structure_sentinel/services/bars_provider.py`（114 stmts / 42 br，覆盖 **94%**，未覆盖的 9 条 branch 全是
  `HttpPort` / `DailyRowLike` 的 Protocol 桩行 `...`）、`scripts/batch_bars.py`；
  测试 `tests/test_services_bars_pool.py`（72）、`tests/test_services_bars_provider.py`（22）、`tests/test_batch_bars.py`（35），共 **129** 例；
  `scripts/mutmut_scope.py` 加 `batch59`；`.gitignore` 加 `data/bars/`；README 9-28 行；本卡 + 证据。
- 零改动（按 §3 校验通过）：`engine/**`、`models/**`、`adapters/**`、`thresholds.py`、`pyproject.toml`、`uv.lock`、
  `watchlist_report.py`(x2)、`scan_us_market.py`、`scan_spot_market.py`、`commodity_universe.py`、`fetch_history.py`。

### 8.2 实现期修正（如实记录）

1. **commodity 池 symbol 用根代码**：`sina_futures_symbol("RB0") == "RB00"` → D1/§7 示例把 `RB0` 改成 `RB`（与 9-13/9-19 一致）。
2. **D3 的 `--skip-fresh` 无独立开关**：默认行为即「`fetched_at[:10] == as_of` 且 `bars` 非空 → 跳过网络」，`--force` 关闭；
   空缓存（`bars=[]`）即使当天也重抓。
3. **D4 重试范围略放宽**：`_fetch_with_retries` 捕获 `DataSourceError / SnapshotValidationError / OSError / ValueError`（后两类是
   client 解析坏值与坏结构），只把**该品种**记 `error`、不中断批次；链内各 client 自带 `attempts=3` 重试仍在（两层重试）。
4. **新增 `--market`（默认 105）**：仅用于 `--asset us --symbols …` 临时池（D1 的池文件仍要求每条带 `market`）。
5. **`FetchResult.source` 失败时为 `None`**（D6 未规定；manifest 里 `"source": null`）。
6. **ruff 修正**：`_table` 改推导式（`PERF401`）、`WEEKDAYS` 常量替代 `< 5`（`PLR2004`）、
   `fetch_daily` / `_us_rows` 加 `# noqa: PLR0913  # reason: …`（注入依赖便于单测）；
   测试里裸数字比较改常量（`PLR2004`，同 `tests/test_quality_gates.py` 先例）。
7. `DailyRowLike` 用**只读 `@property`** 协议（行是 `frozen dataclass`，普通属性协议会被 mypy 拒）。

### 8.3 门槛与变异

- `uv run pytest -q --cov-report=json`：**3905 passed**，总分支覆盖 **99.56%**（≥97%）；
- `coverage_guard --min 90`：退出 0（120 文件全 ≥90%）；`diff_coverage --base origin/main`：退出 0（改动行覆盖 **100.00%**）；
- `ruff check .` / `ruff format --check .` / `mypy .`（273 files）/ `lint-imports`（121 files, 387 deps, **11 kept, 0 broken**）全绿；
- `uv run python scripts/batch_bars.py --help` 可用（不触网）；
- 变异 `batch59`（`uv run python scripts/mutmut_scope.py --run batch59`）：614 变异体，**survived = 4（4 条均为等价变异体，见 §8.4）**。

### 8.4 变异 `batch59`（首轮 15 survived → 白盒补齐测试 → 终轮 4 survived，全部等价）

首轮 614:15；逐条看 survivors 后补了 8 条测试（池：多未知资产类排序 / 单根 K 线 `last` / 非 ASCII `source` 不被转义 /
`fetched_at` 恰好 10 字；provider：00:00:00Z 收盘边界 / `history` 行按 UTC 取日期 / us `as_of` 按 UTC / **分页上限 2** 触发
`history.pages` 报错），杀掉 11 条；余下 4 条为等价变异体：

| 变异体 | 改动 | 为何等价 |
|---|---|---|
| `bars_pool.x__pool_entry__mutmut_36` | `isinstance(market,bool) or not isinstance(market,int) or market not in US_MARKETS` → `(bool and not int) or market not in US_MARKETS` | `bool` 值（`True/False` = 1/0）恒不在 `{105,106,107}`，`market not in US_MARKETS` 已覆盖；其余类型两式等价 |
| `bars_pool.x_dump_bars__mutmut_30` | `ensure_ascii=False` → `ensure_ascii=None` | `None` 为假值，`json.dumps` 行为与 `False` 相同（真等价，非测试缺口） |
| `bars_pool.x_detect_gaps__mutmut_38` | `while cursor <= last` → `while cursor < last` | `bars` 已按 date 升序（D2 缓存 / `merge_bars` 保证），`day == last` 必在 `have` 里、永不进 `missing` |
| `bars_provider.x__crypto__mutmut_15` | 删 `limit=history.PAGE_LIMIT` | `history.FetchRequest.limit` 默认值就是 `PAGE_LIMIT`（1000），请求参数逐字相同 |

（注：变异缓存不跟踪测试文件，改完测试必须删 `mutants/` 再 `--run batch59` 才是权威结果——本轮终值即删库重跑所得 614:4。
另：`uv run python scripts/mutmut_scope.py --restore` 会还原 `pyproject.toml`，提交前已确认 `git diff pyproject.toml` 为空。）

