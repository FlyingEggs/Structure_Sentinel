# 卡 8-9 · GEX 真源接入（CBOE 延迟期权链）——解 8-8b 阻塞

- **状态**：✅ 已完成（2026-12-18）｜CBOE 延迟期权链真源接入（`normalize_chain`）；全量 2491 passed / 分支覆盖 99.58%；`batch34` **323:2**（2 个均等价，见 §7.4）；8-8b 已解除归档
- **前置**：8-8b（阻塞卡，本卡解除）、8-8（`GAMMA_HEDGE` 标注）、4-5（`us_stock` 消费契约）
- **预估**：1d（1 个模块重写 + 1 个新测试文件 + 2 个既有测试文件适配 + `batch34` 变异）
- **来源**：用户提问「真源是网络不通还是什么？GitHub 有没有办法？」→ 实测确认 **CBOE 403 是 UA/Referer 问题**（见 §0）

## 0. 问题与实测（2026-12-18，中国大陆网络）

- 卡 8-8b 把 `cdn.cboe.com` 的 403 当成了「不可达」；复测发现**加 Referer 即 200**：

  | 请求头 | `cdn.cboe.com/.../delayed_quotes/quotes/AAPL.json` | `.../options/AAPL.json` |
  |---|---|---|
  | 默认（脚本 UA，无 Referer） | 403 | 403 |
  | 仅浏览器 UA（无 Referer） | 403 | — |
  | 浏览器 UA + `Referer: https://www.cboe.com/` | **200** | **200** |

- 载荷实测：`data.options` 共 3,596 个合约（NVDA 5,528 / TSLA 5,928 / MSFT 4,654），
  每合约自带 **`gamma`/`delta`/`iv`/`open_interest`/`volume`**，顶层 `data.current_price` = 现价，`timestamp` = 延迟时间戳。
- GitHub 开源实现（源码实读）的主流免费路线就是这条 CBOE 端点：
  `Matteo-Ferrara/gex-tracker`（228★，`GEX = spot×γ×OI×100×spot×0.01`，call+/put−）、
  `itsfabtrading/Gex-Multi`（同端点；`gamma_flip` 用 BS 重定价网格找零点）；
  `gammagrid`/`gamma-seed` 走 yfinance —— **Yahoo 在本机 403（大陆）**，不可用。
- 其余候选：Nasdaq 期权链 timeout、Finnhub/Tradier 401、EODHD 403、Deribit/OKX/Bybit/Binance-eapi timeout、
  雪球要 cookie、marketdata.app 无 token 返回 203 `s:ok`（商业源、稳定性不明，不作主源）。

## 1. 目标 (Objective)

把 `GexClient` 从占位域名（`gex.example.test`）换成 **CBOE 官方延迟期权链真源**，并在客户端内把期权链归一化成既有
`data{price, levels[], gamma_flip, put_call_ratio}` 契约 ⇒ `us_stock` 适配器与引擎**零改动**即可吃真数据。

## 2. 修改范围 (In-Scope)

- [ ] 重写 `src/structure_sentinel/services/sources/gex.py`：
  - `DEFAULT_BASE_URL = "https://cdn.cboe.com/api/global/delayed_quotes/options"`，URL = `{base}/{SYMBOL大写}.json`；
  - 请求头必须含浏览器 `User-Agent` + `Referer: https://www.cboe.com/`（403 的真正原因，写进 docstring）；
  - 新增纯函数 `normalize_chain(payload, *, window_days=WINDOW_DAYS)`：解析 OCC 代码（`yymmdd` + `C/P` + 8 位千分 strike）、
    窗口过滤（**到期 ≤ `timestamp` 日起 45 天**）、按行权价/类型聚合 OI 与 `γ×OI`；输出契约字段；所有结构错误收敛为 `DataSourceError`（`gex.*` 路径）
- [ ] 重写 `tests/fixtures/gex_nvda.json` 为 **CBOE 链形状**（NVDA，含 1 条窗口外合约验证过滤；数值见 §4 D5）
- [ ] 新增 `tests/test_sources_gex.py`：归一化结果逐字段、窗口过滤/自定义窗口、OCC 解析错误、时间戳错误、现价非法、
  `options` 形态错误、空窗口、单选侧（仅 call/仅 put）、`gamma_flip` 过零边界（恰好落在行权价）、墙按 `γ×OI` 而非 OI、份额分母是**同类型**总 OI
- [ ] 更新 `tests/test_sources_clients.py`：CBOE URL（含小写 symbol 大写化）、请求头（UA/Referer）、`base_url` 可注入、
  信封错误、缓存 key 区分 symbol、`attempts=0`
- [ ] 更新 `tests/test_adapters_us_stock.py`：`GEX_FRAGMENT` 改 `/delayed_quotes/options/`；capital 断言改真源可得字段
  （`put_call_ratio`/`gex_flip_level`）+ 真源缺项为 `None`；把 6 个「归一化档位校验」用例改为直测 `_zones_of`（不再经假 GEX 载荷）；
  `test_requests_carry_symbol` 改为断言 URL 带符号
- [ ] `scripts/mutmut_scope.py` 新增 `batch34`（`services/sources/gex.py` + `tests/test_sources_gex.py` + `tests/test_sources_clients.py` + `tests/test_adapters_us_stock.py`）
- [ ] 更新 `docs/task-cards/card-8-8b-gex-real-source.md`：解除阻塞 → 完成（保留历史 BLOCKED 记录：8-8 卡的证据 check 仍依赖这些字样）
- [ ] 更新 `docs/task-cards/README.md`（8-8b 改 ✅、新增 8-9 行）；`docs/architecture.md` 数据层表 GEX 行写清真源
- [ ] 证据：`uv run python scripts/card_check.py --card docs/task-cards/card-8-9-gex-cboe-source.md --write-evidence`（及 8-8b 同法）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不改 `services/adapters/us_stock.py`**（只保证归一化输出满足既有消费契约）
- [ ] **不改 `services/sources/etf_flow.py`**（ETF 流向真源仍缺，占位保留；本卡只解决 GEX）
- [ ] 不改 `models/**`、`engine/**`、`services/thresholds.py`、`scripts/scan_us_market.py`
- [ ] 不引入新依赖（`httpx` 已有；OCC 解析只用标准库 `re`/`datetime`/`dataclasses`）；不改 `pyproject.toml`/`uv.lock`
- [ ] 不接加密期权（Deribit/OKX/Bybit 本机 timeout）；不写「BS 重定价网格」类近似模型；不改既有变异批次

## 4. 裁决 (Constraints)

- **D1｜`gamma_flip` = 静态链估算**：按行权价升序累加 `net_k = Σcall(γ·OI) − Σput(γ·OI)`，
  取**首个「由负转非负」**的相邻区间做线性插值；无过零 → `None`。假设写进模块 docstring 与报告：
  dealer 卖 put / 买 call（call+/put−）、`r=q=0`、直接用链内 `gamma`（不是 BS 重定价）。
- **D2｜窗口 = 到期 ≤ 载荷 `timestamp` 日起 45 个自然日**；`GexClient(..., window_days=…)` 可注入。
- **D3｜`notional_usd` = 该墙 OI × 100 × 现价**（名义敞口，与既有「燃料 $」读法一致）。
- **D4｜离线测试**：真网不进 CI；fixture 为截取样本。真网连通性仅在报告里留实测记录。
- **D5｜fixture 数值（NVDA）**：`timestamp=2026-12-18 12:06:16`、`current_price=141.0`；
  窗口内：call 150（OI 48, γ .01）、call 160（OI 32, γ .005）、put 120（OI 20, γ .01）、put 200（OI 30, γ 0）；
  窗口外：call 150 2027-06-18（OI 999，必须被过滤）⇒ 归一化应得
  `call_wall=150 / share 0.60 (HIGH) / notional 676,800`、`put_wall=120 / share 0.40 (MEDIUM) / notional 282,000`、
  `put_call_ratio=0.625`、`gamma_flip=132.5`（S(120)=−0.2 → S(150)=+0.28，插值 120+30×0.2/0.48）。
- **D6｜`open_interest_share` 分母 = 同类型（call/put）窗口内总 OI**（与 4-5「Call/Put 未平仓集中度」措辞一致）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 真源客户端与归一化（URL/请求头/窗口/墙/份额/名义/翻转/比率/错误） <!-- check: uv run pytest tests/test_sources_gex.py tests/test_sources_clients.py -q --no-cov -->
- [x] 美股适配器经真源 fixture 端到端通过 <!-- check: uv run pytest tests/test_adapters_us_stock.py -q --no-cov -->
- [x] GEX 不再指向占位域名 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('src/structure_sentinel/services/sources/gex.py').read_text(encoding='utf-8'); sys.exit(0 if 'cdn.cboe.com' in t and 'example.test' not in t else 1)" -->
- [x] 未改适配器/ETF 占位/依赖（前卡未提交改动仍在工作区 ⇒ 机读断言收敛为未触碰文件 + 不可变产物） <!-- check: git diff --quiet -- src/structure_sentinel/services/sources/etf_flow.py uv.lock -->
- [x] 注册表只增不减（≥18；9-36/9-50 扩池后 91） <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())>=18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 8-8b 已解除阻塞并归档（保留历史 BLOCKED/403 记录不动 8-8 证据） <!-- check: uv run python -c "import pathlib,sys; p=pathlib.Path('docs/task-cards/card-8-8b-gex-real-source.md'); t=p.read_text(encoding='utf-8'); sys.exit(0 if '✅' in t and '403' in t and 'cdn.cboe.com' in t and '已解除' in t else 1)" -->
- [ ] 变异 `batch34`：survived = 0 或逐条记录等价/补测

## 6. 回退方案

`git checkout --` 回退 `gex.py`、`tests/fixtures/gex_nvda.json`、`tests/test_sources_clients.py`、`tests/test_adapters_us_stock.py`、
`scripts/mutmut_scope.py`、`docs/architecture.md`、`docs/task-cards/README.md`、8-8b 卡；删除 `tests/test_sources_gex.py` 与本卡证据。
回退后 `GexClient` 恢复为占位 URL，行为与卡 8-8 结束时一致。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/sources/gex.py`（重写）：
  - `DEFAULT_BASE_URL = "https://cdn.cboe.com/api/global/delayed_quotes/options"`；URL = `{base}/{SYMBOL.upper()}.json`，`params={}`；
  - `REQUEST_HEADERS`：`Accept` + 浏览器 `User-Agent` + `Referer: https://www.cboe.com/`（**缺 Referer/UA 就是 403**）；
  - `normalize_chain(payload, *, window_days=45)`：校验 `data/current_price/options/timestamp`，解析 OCC 代码，
    窗口过滤（到期 ≤ 时间戳日 + 45 天），聚合 `γ·OI` 得出 call/put 墙、份额（同类型总 OI）、名义敞口（OI×100×现价）、
    `put_call_ratio`、静态 `gamma_flip`；`gamma`/`open_interest` 不接受负值；所有结构错误收敛为 `DataSourceError("gex.*")`；
  - `GexClient(transport, *, base_url, attempts, cache_ttl_s, window_days)`：把 `window_days`/`cache_ttl_s` 透传给归一化与基类。
- `tests/fixtures/gex_nvda.json`：改为 **CBOE 链形状**（5 个合约，含 1 条 2027-06-18 窗口外合约；数值见 §4 D5）。
- `tests/test_sources_gex.py`（新增，56 个用例）：金标归一化、窗口边界（182 保留 / 183 保留 / 181 过滤）、
  窗口外出现在前面不中断扫描、两位月份、OCC 非法/空串/非字符串/到期日非法、时间戳 4 种形态（含 10 字符合法边界）、
  现价（含 1.0 边界与 bool 拒绝）、options 形态、γ/OI 负值、仅 call/仅 put、γ 全零不打墙、同 strike 累加（墙 + flip）、
  墙按 γ·OI（非 OI、非 γ/OI）、份额分母同类型、PCR（含小数 OI 边界）、γ 全负无翻转、翻转落点/首个过零、
  平局取低行权价、千分位行权价。
- `tests/test_sources_clients.py`：GEX 侧重写为 CBOE 契约（URL 大写符号、无 params、**头三条精确断言**、`base_url` 注入、
  `window_days` 透传、信封错误、缓存默认不缓存 / `cache_ttl_s` 生效、attempts=0）；ETF 侧仅适配 `_Transport` 三元组。
- `tests/test_adapters_us_stock.py`：`GEX_FRAGMENT` → `/delayed_quotes/options/`；capital 断言改真源可得字段
  （`put_call_ratio=0.625`、`gex_flip_level=132.5`；`iv_percentile/net_buy_ratio/volume_change_pct` 为 `None`）；
  6 个归一化档位校验用例改直测 `_zones_of`；`test_requests_carry_symbol` 断言 GEX URL 与 ETF 参数。
- `scripts/mutmut_scope.py`：新增 `batch34`（`services/sources/gex.py` + 3 个测试文件）。
- `docs/task-cards/card-8-8b-gex-real-source.md`：⛔ 阻塞 → ✅ 已完成（保留历史 BLOCKED/403 记录）；
  `docs/task-cards/README.md` 8-8b 改 ✅ 并新增 8-9 行；`docs/architecture.md` 数据层 GEX 行写明 CBOE 真源与请求头要求。

### 7.2 裁决执行

- **D1**：`_gamma_flip` 为静态链估算（call 正 / put 负，按行权价升序累加找首个由负转非负区间，线性插值），无过零返回 `None`。
  假设（dealer 卖 put/买 call、`r=q=0`、直接用链内 γ）写在模块 docstring。
- **D2**：窗口 = 载荷 `timestamp[:10]` 起 45 天；`window_days` 可注入（测试用 181/182/183 锁边界）。
- **D3**：`notional_usd = OI × 100 × 现价`（名义敞口）。
- **D4**：全部离线测试；真网连通性只留在本卡/8-8b/报告记录。
- **D5**：fixture 与预期数值一致（call wall 150 share 0.60 HIGH / put wall 120 share 0.40 MEDIUM / PCR 0.625 / flip 132.5）。
- **D6**：`open_interest_share` 分母 = 同类型总 OI（有专门用例防止被 put OI 稀释）。

### 7.3 兼容性与注意

- 归一化输出**不含** `iv_percentile` / `net_buy_ratio` / `volume_change_pct`（真源没有）⇒ `us_stock` 读为 `None`（已加断言）；
- `etf_flow` 仍是占位域名（本卡 Out-of-Scope）：`us_stock` 的 live 路径中 ETF 一路仍不可用（`etf_flow_usd` 由占位端点提供，接真源另卡）；
- 归一化纯函数导出：`from structure_sentinel.services.sources.gex import normalize_chain`。

### 7.4 变异 `batch34`（`services/sources/gex.py`）

`uv run python scripts/mutmut_scope.py --run batch34 --max-children 12`（清 `mutants/` 重跑）：

- 首轮：316 变异体 / 295 killed / 21 survived；逐个看 diff 后补测（缓存 TTL 默认值与透传、现价 1.0 边界、错误文案整句精确断言、
  10 字符合法时间戳、窗口外出现在前面不中断扫描、两位月份解析、PCR 小数 OI 边界、γ·OI 权重 vs 除法、同 strike 累加、
  同类型 OI 仅 1 张仍打墙），并把 `_wall` 里「`not weights or side_oi <= 0.0`」化简为「`not weights`」（前者会产出等价死分支）；
  另新增 `gamma/open_interest` 非负校验（负值会让墙/份额口径失去意义）。
- 二轮：323 变异体 / 313 killed / 7 timeout（mutmut 记「超时」，等价于被检出）/ 3 survived → 补「同 strike 权重累加决定墙位」用例。
- 三轮（最终）：**323 变异体 / 321 killed / 2 survived**，两个幸存均为**等价变异**并记录理由：
  1. `x__expiry_of__mutmut_15`：`int(digits[4:7])` 代替 `int(digits[4:6])` —— `digits` 是 OCC 6 位日期串，
     Python 切片越界上限自动截断，`digits[4:7] == digits[4:6]` 恒成立；
  2. `x__gamma_flip__mutmut_18`：`prior_strike: float | None = ""` 代替 `None` —— 首轮迭代 `before == 0.0`，
     `before < 0.0 <= cumulative` 必为 False，`prior_strike is not None` 的真假差异不产生任何可观察行为。
- 结论：新模块 `gex.py` **非等价幸存 = 0**。

### 7.5 验证数据

- 受影响子集：`tests/test_sources_gex.py` + `tests/test_sources_clients.py` + `tests/test_adapters_us_stock.py` → **132 passed**（`--no-cov`）；
- 全量 `uv run pytest -q`：**2491 passed / 分支覆盖 99.58%**（阈值 97%）；`ruff check` / `ruff format --check`（306 files）/
  `mypy`（196 files）/ `lint-imports`（11 kept, 0 broken）全绿；`gex.py` 语句/分支覆盖 133/133、38/38 = 100%；
- `git diff --quiet -- src/structure_sentinel/services/sources/etf_flow.py uv.lock` 通过；
- 实网记录（2026-12-18，本机）：CBOE 期权链 `AAPL 200/3596`、`NVDA 200/5528`、`TSLA 200/5928`、`MSFT 200/4654`；
  缺 Referer 时 `403`（UA only / 默认脚本都 403）——请求头要求已写进模块 docstring 与测试断言。


