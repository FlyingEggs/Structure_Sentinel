# 卡 9-50 · 品种范围收敛：币圈前 10 + 金银 2 + 国内商品 20 + 美股前 20（= 52），注册表 90 保留备用

- **状态**：✅ 已完成（2026-12-25 实现 + 证据；用户「选择第二个」＝批准实现；读数见 §7）
- **前置**：9-29（品种池）、9-32（us 200→50）、9-36（注册表 90）、9-17（`watchlist_report` 缺省全注册表）
- **预估**：0.25–0.5d（纯范围与缺省值，不碰数据源）

## 0. 背景（用户 2026-12-25 拍板）

> 「美股调到前 20 的数量来，金银 + 原油 + 国内的商品期货 + 币圈前 10，就这些品种够了。」
> 「国内商品期货用国内的数据源；美股、币圈 + 金银 + 原油采用外网的数据源。」
> 问「落到哪一层」→ 用户选 **方案 2**：**只改池 + 日报默认范围**，注册表 90 保留备用。

现状与目标：

| 口径 | 现在 | 本卡后 |
|---|---|---|
| 注册表 `available_instruments()` | 90（crypto 18 + us 50 + commodity 20 + metal 2） | **90（不删，保留备用）** |
| 池 `data/pools/watchlist.json` | 80（crypto 10 + us 50 + commodity 20） | **50（crypto 10 + us 20 + commodity 20）** |
| 日报缺省范围 `watchlist_report` | 90（全注册表） | **52（池 50 + 金属 2）** |
| 想看的全集 | — | 币圈 10 + 金银 2 + 国内商品 20 + 美股 20 = **52** |

**原油**：外网源已探测（2026-12-25 本机）——`query1.finance.yahoo.com/.../CL=F` **200**、
新浪外盘 `hq.sinajs.cn/list=hf_CL` **200**、stooq 404/断连。但原油的 L3/L4 = CFTC 净多 + ETF 流向，
**正是卡 9-48 的那两个占位域名** ⇒ 原油并入 9-48 一起接（见 §7 遗留），本卡不动它。

## 1. 目标

1. **`services/universe.py`（新）**：`DEFAULT_UNIVERSE`（52）= `CRYPTO_UNIVERSE`(10) +
   `METAL_UNIVERSE`(2) + `COMMODITY_UNIVERSE`(20) + `US_UNIVERSE`(20)；**用注册表品种名**
   （不写 symbol：`MA`=甲醇/万事达、`V`=PVC/Visa 的同符号歧义是 9-36 C 踩过的坑）；
2. **`watchlist_report` 缺省 = 52**：`--instruments` 缺省走 `DEFAULT_UNIVERSE`；新增 `--all`
   才跑注册表 90（旧行为保留，不删能力）；
3. **池重建**：`pool_registry.DEFAULT_US_TOP` 50 → 20，`data/pools/watchlist.json` 重出（us 20）；
4. **两处不许漂移**：池里的符号与 `DEFAULT_UNIVERSE` 逐类**必须相等**（用测试钉住）；
5. 不做：不删注册表任何品种、不删 `data/instruments/*.json`、不接原油（归 9-48）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/universe.py`（新）：四段 tuple + `DEFAULT_UNIVERSE` + 口径注释
- [ ] `src/structure_sentinel/services/pool_registry.py`：`DEFAULT_US_TOP` 50→20、`POOL_NOTES` 文案
- [ ] `scripts/watchlist_report.py`：缺省范围走 `DEFAULT_UNIVERSE`；新增 `--all`
- [ ] `data/pools/watchlist.json`（重建：us 50→20）+ `docs/reports/card-9-50-pool-2026-12-25.md`
- [ ] 测试：`tests/test_services_universe.py`（新）/ `tests/test_watchlist_report.py`（缺省 52、`--all` 90）/
      `tests/test_services_pool_registry.py`（默认规模钉死）
- [ ] 文档：本卡 + 证据 + README 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不删注册表 90 的任何品种、不删 `data/instruments/*.json`、不动金标
      （`tests/test_instrument_params_snapshot.py`）
- [ ] 不改任何适配器 / 引擎 / 阈值 / 闸门（`metal.py`、`engine/**`、`execution/**` 零改动）
- [ ] 不接原油（归卡 9-48：Yahoo `CL=F` + CFTC `CL` + ETF `USO`）
- [ ] 不加新依赖、不改 `pyproject.toml` / `uv.lock`

## 4. 裁决 (Constraints)

- **D1｜用品种名不用 symbol**：`DEFAULT_UNIVERSE` 只放注册表键（`MA`/`V` 歧义不可解）；
- **D2｜注册表保留备用**：90 个仍可用 `--instruments` / `--all` 跑，只是不再进每天默认扫描；
- **D3｜池 ↔ 范围逐类相等**：`tests/test_services_universe.py::test_pool_symbols_match_universe_per_class`
  钉住（两处各写一份最容易漂移）；
- **D4｜顺序固定**：币圈 → 金属 → 国内商品 → 美股（逐轮 diff 可比）；
- **D5｜数据源口径写进注释**：国内商品 → 国内源；美股/币圈/金银/原油 → 外网源（用户同轮拍板）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 默认范围 52 且四段规模固定 <!-- check: uv run pytest tests/test_services_universe.py -q --no-cov -k default_universe_sizes_are_pinned -->
- [x] 范围内每个名字都已注册 <!-- check: uv run pytest tests/test_services_universe.py -q --no-cov -k every_universe_name_is_registered -->
- [x] 池与默认范围逐类符号相等 <!-- check: uv run pytest tests/test_services_universe.py -q --no-cov -k pool_symbols_match_universe_per_class -->
- [x] 日报缺省跑 52 个 <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -k main_default_covers_universe -->
- [x] `--all` 仍跑注册表 90 <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -k main_all_covers_full_registry -->
- [x] 池默认规模 (10, 20, 20) <!-- check: uv run pytest tests/test_services_pool_registry.py -q --no-cov -k default_pool_sizes_are_pinned -->
- [x] 引擎 / 闸门 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/execution/risk_gate.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

删 `services/universe.py`；`watchlist_report` 缺省回 `available_instruments()`、去掉 `--all`；
`DEFAULT_US_TOP` 回 50；重跑 `scripts/build_pool.py` 恢复旧池。

## 7. 读数（实现期回填）

### 7.1 品种范围

| 口径 | 卡 9-50 前 | 卡 9-50 后 |
|---|---|---|
| 池 `data/pools/watchlist.json` | 80（crypto 10 + us **50** + commodity 20） | **50**（crypto 10 + us **20** + commodity 20） |
| 日报缺省范围 | 90（注册表全集） | **52**（crypto 10 + metal 2 + commodity 20 + us 20） |
| 注册表 `available_instruments()` | 90 | **90（未删，`--all` 仍可跑）** |

池重建（`scripts/build_pool.py`，2026-12-25，exit=0，摘要 `docs/reports/card-9-50-pool-2026-12-25.md`）：
us 前 20 = AAPL / GOOGL / GOOG / MSFT / NVDA / AMZN / SPCX / ANT / META / AVGO / TSM / TSLA / LLY /
BRK_A / BRK_B / WMT / SKHY / MU / JPM / **V**（与 9-32 那轮相比：V 进前 20、AMD 掉到第 21）。

### 7.2 一轮 `daily_refresh --force`（真网，52 品种）

```
generated_at=2026-12-25T04:24:34Z  rows=52  ok=true  exit=0
by_class={CRYPTO: 10, METAL: 2, COMMODITY: 20, US_STOCK: 20}
tiers={WAIT: 3, NO_TRADE: 45, ERROR: 4}（brk_a / brk_b / gold / xag —— 与 9-49 后一致）
```

四步耗时：bars 0.4 s / **watchlist 160.3 s**（90 品种时 168.0 s）/ packets 0.3 s / ai 1.0 s。
（耗时大头是最慢的那只品种而不是品种数：`--workers 4` 下 52 与 90 的墙钟差别不大 —— 缩范围主要省的是**扫描量与报文体积**。）

### 7.3 原油（**未接入，并入 9-48**）

外网原油源探测（2026-12-25 本机）：

| 源 | 结果 |
|---|---|
| Yahoo `query1.finance.yahoo.com/v8/finance/chart/CL=F` | **200**（含 `isCMEFuture: true`，可取日线） |
| 新浪外盘 `hq.sinajs.cn/list=hf_CL` | **200**（`纽约原油 80.599`，实时） |
| stooq `cl.f` | 404 / 连接被重置（不可用） |

原油的 L3/L4 = CFTC 净多（`CL`）+ ETF 流向（`USO`），**正是卡 9-48 的两个占位域名**
⇒ 不单独接（否则又是一个恒 ERROR 的品种），并入 9-48：Yahoo 日线报价 + CFTC + ETF。

### 7.4 门禁读数（2026-12-25 本机）

- `pytest -q`：**4542 passed**（本卡 +7 例：`test_services_universe.py` 6 / `test_watchlist_report.py` 1，
  另有 4 例旧断言按新口径改写：缺省范围、`--all`、池规模、摘要 golden）；
  分支覆盖 **99.48%**（阈值 97%）；
- ruff check / ruff format --check / mypy / lint-imports：**0 error**（11 契约 KEPT）；
- `coverage_guard`：129 文件全部 ≥90%；`diff_coverage`：**99.51%**（阈值 95%）；
- **架构铁律拦住一次**：`services/universe.py` 注释里写了 `PAXG/XAUT` → 命中的禁词 `XAU`
  （`tests/test_architecture.py` 的 `INSTRUMENT_TOKENS`）→ 已改写成「Binance 现货代币」；

## 8. 修订记录

- 2026-12-25 立项（用户拍板范围 + 数据源原则 + 选「方案 2」）：只改池与日报缺省，注册表 90 保留；
  原油外网源已探测（Yahoo `CL=F` 200 / 新浪外盘 `hf_CL` 200 / stooq 404），但它的 L3/L4 属卡 9-48 → 并入 9-48。
