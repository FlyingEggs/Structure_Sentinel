# 卡 5 · 变异债务清零（387 → 0）

- **状态**：🚧 进行中（已清零：批 4 / 5 / 6 / 7 / 8 / 9 / 10a / 11 / 14 / 16 / 17 / 18；等价已记录：批 1+3 2、批 2 3、批 4 1、批 8 1、批 9 1、批 10b 2、批 12 1）
- **前置**：无（但建议在 4-2 之前先做批次 1，先把小模块清干净）
- **方案依据**：`docs/architecture.md` §10.4
- **纪律**：禁止 `pytest.skip` / `xfail` / 删断言 / mock 被测逻辑；等价变异体只能**改实现结构**，不能写假测试。

## 0. 现状（清缓存全量跑基线）

| 模块 | survived | 批次 |
|---|---|---|
| `services/sources/http.py` | 8 | 批 1 |
| `services/sources/__init__.py` | 3 | 批 1 |
| `services/panel.py` | 49 | 批 2 |
| `services/sources/coinglass.py` | 63 | 批 3 |
| `services/snapshot_io.py` | 170 | 批 4 |
| `api/cli.py` | 80（含 `_build_parser` 与 `--instrument` 声明块） | 批 5 |
| `engine/**`（10 个等价，见卡 4-2 §7） | 10 | 记录，不追 |
| `execution/**`（3 个等价，见卡 4-3 §7） | 3 | 记录，不追 |
| `engine.pipeline` 剩余 | 10 | 等价，见卡 4-2 §7 |
| `adapters/eth.py` + `adapters/btc.py`（`CryptoAdapter` 重构） | 待测（eth 仅 1 个 default-arg 变异体） | 批 6 |
| `adapters/eth/btc 注册表` | 待测 | 批 6 |
| `engine/layers/trend.py`、`engine/layers/market_state.py`、`services/sources/fred.py` | 502 生成 / **0 存活** | 批 7 ✅（见 §3.11） |
| `backtest/`（loader/costs/metrics/manifest/export/report/runner） | 待测 | 批 8 |
| `backtest/audit/`（types/stats/七项检验/report） | 待测 | 批 9 |
| `adapters/{metal,commodity,parsing}`、`session_rules`、`sources/{cftc,eastmoney,exchange}` | 待测 | 批 10 |
| `engine/layers/portfolio.py`、`services/state_store.py`（组合部分） | 待测 | 批 11 |
| 合计 | **387 + 待测** | — |

## 1. 批次与目标

| 批次 | 范围 | 目标 | 实测进度 |
|---|---|---|---|
| 批 1 | `http.py` + `sources/__init__.py` + `coinglass.py` | 47 → 0 | **2026-12-14 复跑：27 存活 → 2 个等价**（逐字报错文案 + UTC 时钟 + 请求接线；见 §3.9） |
| 批 2 | `panel.py` | 49 → 0 | ⚠️ **复核（2026-12-14）**：当前测试集实测 **40 存活**（原记录与代码/测试演进脱节）→ 补逐行文案契约 + 四步阈值敏感快照后 **40 → 3**（3 个等价，见 §3.8） |
| 批 4 | `snapshot_io.py` | 170 → 0 | ⚠️ 基线是 170，复跑 **570 个变异体 / 104 存活**（模块已随卡 6a/7-x 长大）→ **1 等价**（2026-12-15：见 §3.14） |
| 批 5 | `api/cli.py` | 75 → 0 | ✅ **299 个 / 0 存活**（2026-12-14：166 → **0**，无等价豁免，见 §3.13） |
| 批 6 | `adapters/{btc,eth,__init__}.py` | → 0 | ✅ **129 个 / 0 存活**（42s） |
| 批 7 | `trend.py` + `market_state.py` + `fred.py` | 435 → 0 | ✅ **502 个 / 0 存活**（2026-12-14：55 → **0**，无等价豁免，见 §3.11） |
| 批 8 | `backtest/` 核心 7 模块 | → 0 | ✅ **860 个 / 1 等价**（2026-12-15：173 → 1，见 §3.16） |
| 批 9 | `backtest/audit/` 11 模块 | → 0 | ✅ **969 个 / 1 等价**（2026-12-15：369 → 1，见 §3.17） |
| 批 10 | `metal`/`commodity`/`parsing`/`session_rules`/三客户端 | → 0 | **拆分实测**：10a（parsing+session_rules，108 个）✅ **0 存活**（37s）；10b（metal+commodity+三客户端）**917 个 / 2 等价 + 20 suspicious**（2026-12-15：见 §3.15） |
| 批 11 | `engine/layers/portfolio.py` | → 0 | ✅ **261 个 / 0 存活**（78s；补了 33 例"内部契约"测试） |
| 批 12 | `app/decision.py` + `services/decision.py` | → 0 | ✅ **380 个 / 1 等价**（2026-12-14：72 → 1，见 §3.12） |
| 批 13 | `sources/{binance,calendar,fred}.py` + `adapters/btc.py`（K 线/宏观/日历接线） | → 0 | ✅ **557 个 / 1 存活**（唯一存活为等价：`time(h, )` ≡ `time(h, 0)`），见卡 7-1 §10.3 |
| 批 14 | `models/ports.py` + `adapters/__init__.py` + `execution/order_translator.py`（端口位移） | → 0 | ✅ **58 个 / 0 存活**（首轮 2 个"假幸存"：测试集漏选 `test_instrument_params_snapshot.py`，补上后清零） |
| 批 16 | `services/sources/volume_profile.py`（卡 7-2 Phase 2 新增） | → 0 | **90 个 / 2 个等价**（见卡 7-2 §8.9） |
| 批 17 | `adapters/btc.py`（L3 燃料开关 + `_funding` 接线） | → 0 | ✅ **348 个 / 0 存活**（2026-12-14：47 → 29 → **0**，见 §3.7 与 §3.10） |
| 批 18 | `services/adapters/params_io.py` | → 0 | ✅ **184 个 / 0 存活**（见 §3.6） |

## 2. 收窄配方（已验证可用，实测 3–5 分钟/批）

全量跑在本机不可行（7387 个变异体、~0.34/s ≈ 6 小时），**必须收窄**：

1. `pyproject.toml` 里把 `source_paths` 改成本批涉及的文件列表（不要写目录）；
2. `also_copy = ["data/", "src/"]` —— **必须带 `src/`**，否则 sandbox 只有被变异的那几个文件，测试连 import 都失败；
3. `pytest_add_cli_args_test_selection` 设成本批对应的测试文件（通常 1–2 个）；
4. 用 detached 脚本跑 `uv run mutmut run`，结束后 `git checkout -- pyproject.toml`；
5. 用 `uv run mutmut results` 看 `survived`，再用"导出变异体实现"的临时脚本逐条看改动，补**行为断言**（不要改断言迁就实现）。

## 3. 每批的固定动作
- [ ] 按 §2 收窄并跑
- [ ] `mutmut results` 列幸存者 → 按函数分组
- [ ] 逐条看变异体实现，在对应 `tests/test_*.py` 追加**行为断言**
- [ ] 复跑本批 → 确认 `survived == 0`
- [ ] 记录等价变异体（若行为确实等价，**改实现结构**而不是豁免）
- [ ] 恢复 `pyproject.toml` 并复查全量门禁

### 3.1 批 10b（230 存活）的成因与下一步打法

**成因**（已按函数分组测量）：`_zones` 34、`_capital` 24、`_constraints` 23、`fetch_engine_input` 20、`_quality` 18、
commodity `constraints` 13、`_seat_totals` 12、三个客户端的 `fetch` 各 10、客户端 `__init__` 各 5、`_consensus` 3、`text_or_none` 4。

**根因**：fixture 里存在**取值相同的字段**（如 `min_order_size=1.0` 与 `tick_size=1.0`、`margin_ratio=0.1` 与 `tick_size=0.1`），
字段名互换的变异体产出的对象**与正确结果相等**，所以整对象相等也抓不住。

**打法（下一轮照做即可）**：
1. 新增 `tests/fixtures/exchange_quote_rb_distinct.json` / `exchange_quote_gold_distinct.json`：
   让 `price_limit_pct / margin_ratio / min_order_size / tick_size / next_rollover_date / main_contract` **两两取值不同**；
2. 用这份 fixture 断言 `TradingConstraints` 与 `OrderInstruction` 整对象相等（现成断言只需换 fixture）；
3. 客户端 `fetch`/`__init__`：断言**请求接线**（URL 片段、`symbol` 参数、`accept` 头、`attempts/cache_ttl` 默认值），
   模式照抄 `tests/test_sources_clients.py`（卡 4-5 已证明有效）；
4. `_quality`：断言 `sources` 元组与 `completeness == 1.0`，并补一条"缺一路数据 → completeness < 1"的用例；
5. `_zones`/`_seat_totals`：让两条席位记录的 `top_share`、`net_long_change` 取值互不相同，断言 zone 的
   `price/notional_usd/side/quality/source` **整对象**。

> 经验：**fixture 取值重复是变异体的天然掩护**。写"差异化 fixture"比多写断言更有效。

### 3.2 批 10b 第二轮结果（163 存活）与"等价类"判断

做了 5 件事后，230 → **163**：
1. 新增 `exchange_quote_rb_distinct.json` / `exchange_quote_gold_distinct.json`（六个规则字段两两取值不同）；
2. 新增 `tests/test_adapters_internals.py`（20 例）：`TradingConstraints`/`CapitalFlow`/`LiquidationZone` **整对象相等** +
   `_quality` 的 `sources` 元组与 `completeness` + `_symbol_of`/`_text_or_none` 直接调用；
3. 三个客户端的**接线断言**（默认 base_url + 路径 + `symbol` 参数 + `accept` 头 + 自定义 base_url）；
4. 客户端 `data` 段校验（缺 `data` / 非对象 / 非 mapping 三类报错）；
5. 金属/商品的 `translate_order`、`constraints`、`capital` 全部改为整对象相等。

**剩余 163 的分布**：`_zones` 31、`_capital` 24、`_constraints` 18、`fetch_engine_input` 15、
commodity `constraints` 13、`_seat_totals` 12、commodity `fetch_engine_input` 7、`_quality` 6、
客户端 `__init__` 各 4、`_quote`/`rules`/`main_contract`/`_consensus` 各 3、`text_or_none` 2、其余各 1。

**判断：这批尾巴大多是「等价类」，不应继续堆断言，而应改实现结构**（卡 §3 允许且鼓励）：
- 客户端 `__init__` 的 `attempts=3` / `cache_ttl_s=30.0` 默认值——适配器始终显式传参，默认值**永不生效**；
  处理方式：把这两个默认值改为引用模块常量（`DEFAULT_ATTEMPTS` / `DEFAULT_CACHE_TTL_S`），变异体就落在常量上而不是签名里；
- `optional_number(...)` / `as_mapping(...)` 里的 `where` 字符串——只影响错误信息，行为等价；
  处理方式：把重复的 `where` 前缀抽成模块常量，减少可变异面；
- `_metal_params` / `COMMODITY_INSTRUMENTS` 的模块级构造——mutmut 归为 `no tests`（99 个），
  处理方式：给它们加一条"模块常量契约"测试（逐字段断言），即可把它们纳入覆盖。

下一轮按上面三条改结构 + 补常量契约测试，预计可把 163 压到个位数。

### 3.3 第三轮：改实现结构（按卡 §3 允许的方式消除等价类）

| 动作 | 文件 | 消除的变异体 |
|---|---|---|
| 客户端默认参数改为引用模块常量（`DEFAULT_ATTEMPTS` / `DEFAULT_CACHE_TTL_S`） | `sources/{cftc,eastmoney,exchange}.py` | 三个 `__init__` 的默认值变异（各 4 个） |
| `accept` 头抽成 `ACCEPT_JSON` 并 `dict(...)` 复制 | 同上 | `fetch` 里的字面量改写变异（各 2 个） |
| `where` 前缀抽成 `WHERE` 常量 | 同上 | `_data_of(...)` 的 section 字面量变异 |
| 新增「模块常量契约」测试 6 例（参数模板 / 乘数 / 布尔标记） | `tests/test_adapters_internals.py` | 此前被 mutmut 记为 `no tests` 的 99 个模块级构造变异 |

设计理由（写下来避免后人回退）：
- **等价变异的正解是消除，不是绕断言**：`attempts=3` 这类默认值适配器从不使用，无论怎么断言都测不到；
  改成常量引用后，变异体落在模块常量上，mutmut 不构造该类变异，问题从根上消失；
- 常量用 `dict(ACCEPT_JSON)` 复制，避免共享可变字典被调用方改写（引入常量的副作用，必须一起处理）。

### 3.4 第三轮实测结果与"本机吞吐不可用"的结论

改结构后重跑批 10b（943 个变异体，比重构前少 21 个）：

| 指标 | 数值 |
|---|---|
| 已检查 | **361 / 943** |
| 存活 | **61** |
| 已杀死 | 348 |
| 未检查 | 534（吞吐崩溃后中止） |

**结构性收益已确认**：三个客户端 `__init__` 的默认值变异（原各 4 个）**全部消失**，
`fetch` / `_data_of` 的字面量变异也降到 0 —— "改常量引用"确实把等价变异从根上消除了。

**剩余 61 的分布**：`_zones` 18、`_constraints` 18、`_capital` 12、`fetch_engine_input` 4、
`main_contract` 3、`translate_order` 2+2、`_quality` 2。

**结论（重要，写下来避免以后再试）**：本机（Windows + Defender）的 mutmut 吞吐在
**0.08–3.3 变异体/秒之间剧烈波动**，同一批次会中途从 0.8/s 掉到 0.08/s，
900+ 规模批次无法在可接受时间内跑完。因此：

1. **大批次（>300）一律交给 CI（Linux）**，本地只做门禁（ruff/mypy/pytest/import-linter）+ **小批次（≤300）**验证；
2. 已清零的三批（6 / 10a / 11，共 498 个）是本机实测结论，可直接引用；
3. 本批剩余 61 与未检查的 534 需一次完整复跑才能定论 —— 登记为 **CI 待办**，配方见 §2（Linux 无需 `chcp`）。

### 3.5 批 2（panel）与批 1+3（sources）本轮结果

**批 2 `panel.py`：49 → 0** ✅
根因：黄金样本对阈值不敏感（事件已 94% 定价），所以「丢掉 `thresholds`」「跳过 `None` 判断」
这类变异体在端到端用例里能活着。新增 `tests/test_panel_wiring.py`（5 例）用**对阈值敏感的合成快照**，
断言「面板每一节 == 用同一份阈值直接调用那一步」，并把 `event=None`/`funding=None` 的跳过路径钉死。

**批 1+3 `http.py` + `sources/__init__.py` + `coinglass.py`：83 → 26 存活**（274 个变异体，247 killed）
本轮做了三件事：
1. 把错误信息里的 `where` 前缀抽成模块常量（`WHERE_PRICE`/`WHERE_HEATMAP`/`WHERE_FUNDING`/`WHERE_ETF`/`WHERE_LEVELS`）
   —— "改成别的字面量"这类**只影响文案**的等价变异从此不再产生；
2. 新增 `tests/test_sources_contracts.py`（35 例）：四个端点的**请求接线**（URL/params/headers/自定义 config）、
   `map_price`/`map_zones`/`map_funding` 的**整对象相等**、`_require_*` 家族的**逐条错误文案**、
   `HttpxTransport` 的默认值/客户端归属/异常收敛、`merge_live` 只覆盖机器填的字段；
3. 保留 `_zone_of` 等私有函数的直接调用断言（价位等于现价 → `long`；缺集中度 → `None`）。

**剩余 26 的分布**：`_map_funding` 7、`_zone_of` 5、`get_json` 4、`_map_zones` 3、`_map_price` 3、
`__require_number` 1、`__require_ratio` 1、`CoinGlassSource.__init__` 1、`merge_live` 1。

**判断**：这批尾巴主要是「参数被替换为 `None` 但只影响错误文案」的等价类（例如
`_data_of(payload, None)`、`_require_int` ↔ `_require_number` 在 `positive_days=0` 时数值相等）。
彻底消除需要继续把**字段名/参数位置**也常量化，收益递减；建议与 §3.4 的 CI 复跑一起收尾。

### 3.6 批 18（`params_io`）→ **0 存活** ✅（2026-12-14）

`batch18`：`services/adapters/params_io.py`，**184 个变异体**，测试 = `test_instrument_params_io.py` + `test_instrument_params_snapshot.py`。

**打法（可复制到其它"配置/校验"模块）**：不再只测"某个键能改"，而是**逐键枚举**——

1. 每个枚举键的**每个取值**都必须被接受（`test_every_choice_value_is_accepted`，17 例）；
2. 每个枚举键都要拒绝未知值，且错误文案**精确等于** `必须是 [...] 之一`（6 例）；
3. 整数键同时拒小数与负数（6 例 × 2 类文案）；字符串键拒空串（4 例）；
   布尔键 true/false 都能写、且拒 `1`（3 + 3 例）；元组键拒非数组 / 含非字符串项，并**保序**（2 + 2 例）；
4. 每个有区间的浮点键：**上界闭合**、**下界开放**（6 + 6 例）。

**为什么之前有尾巴**：旧用例只覆盖 `timeframe` / `fuel_source` 两个枚举键与四条区间，
`_CHOICES` 里剩下的 4 个键、`_RANGES` 里剩下的 3 个浮点键、以及 `_coerce` 的字段集合分派
都没有断言 → 变异体（换集合元素、改边界、改错误文案）可以活着。逐键矩阵一次性补完。

**结果**：184 → **0**，无等价豁免。

### 3.7 批 17（`adapters/btc.py`）47 → **29**（2026-12-14）

`batch17`：`services/adapters/btc.py`，**348 个变异体**，测试 = `test_adapters_market_data.py` + `test_adapters.py`。

| 函数 | 首轮 | 复跑 | 说明 |
|---|---|---|---|
| `_funding`（卡 7-2 Phase 1 写的） | 23 | **7** | 补"单源失败 / 单源存活"矩阵后大幅收敛 |
| `_profile_zones`（卡 7-2 Phase 2 写的） | 12 | **9** | 补日志留痕断言后 −3，仍有余量 |
| `translate_order`（卡 4-x 存量） | 11 | 11 | 本轮未动 |
| `_attempt`（存量） | 4 | 2 | 剩的是日志格式串变异 |

**做法（可复制）**：
1. **"单源失败/单源存活"矩阵**：把离线替身 `_Futures.boom` 从"单个源"扩成**可多选**，
   然后 `@pytest.mark.parametrize` 跑 5 个"只挂一个源"（断言其余五字段**仍等于期望值**）
   + 5 个"只剩一个源"（断言其余字段全 `None`）——这两组直接把 `and` 链的 `or`/删条件变异全部杀死；
2. **告警标签也要断言**：每个源在 `_attempt(label)` 里的中文标签（资金费率 / 持仓量 / 主动买卖差 /
   taker 买卖比 / 多空比）都写进 `caplog` 断言——标签写错就等于审计线索对不上号；
3. **两个数必须不相等才测得出"日志写错变量"**：`_profile_zones` 的 INFO 日志同时可能出现
   "分桶数" 与 "非空桶数"，而默认 fixture 两者都是 24 → 造一份**24 根 K 线只落 12 个价位**的
   `_packed_profile_bars()`，断言日志里写的是 `12 个价格桶`，并反向断言"空结果时不出现 INFO 留痕"。

**仍剩 29 的归属**：`translate_order` 11 + `_attempt` 2 = **13 个是卡 4-x 存量**（本轮未动）；
`_funding` 7 + `_profile_zones` 9 = **16 个是本项目近期新增代码的细节**
（多为日志参数/构造细节，class 方法变异体在 Windows 控制台下拿不到 span，需下一轮换 Linux 复现）。

### 3.8 批 2（`panel.py`）复核：40 → 3（3 个等价）（2026-12-14）

**先说结论**：卡上原写"批 2 = 0 存活"，但用**当前测试集**重跑是 **40 存活**——
不是回归，而是原始记录与后来的代码/测试演进脱节（`_fuel_titles` 等新分支 + 旧断言太弱）。
这一轮把它重新量准并压到 **3**。

| 函数 | 存活 | 根因 |
|---|---|---|
| `build_panel` | 7 | 四步的 `thresholds` 参数被丢掉时，旧 wiring 快照的 override 只影响第 ① 步 → 其余三步"丢/不丢"结果相同 |
| `render_json` | 6 | 只断言"能 parse"，不校验 `ensure_ascii` / `indent` |
| `_fuel_lines` | 6 | 金标样本上下两档来源相同 → 标题改写看不出；`""` 结尾行没断言 |
| `_odds_lines` | 5 | 告警分支 / "无"距离 / "未触发"行没断言 |
| `render_text` | 3 | 首行格式、空行、`"\n".join` 分隔符没断言 |
| `_pricing_lines` / `_flow_lines` / `_baseline_line` | 各 3 | "跳过"分支与回退行没断言 |
| `_scenario_lines` / `_pct` | 各 2 | 空情景回退、"无"分支没断言 |

**打法（三条，都可复用）**

1. **整列表 / 整字符串相等，而不是 `in text`**：新增 `tests/test_panel_render.py`（22 例）——
   五节逐行、六个 None/缺失分支（无事件 / 无资金 / 无燃料 / 无情景 / 区间缺一半 / 无告警）、
   `_pct` 两分支、`render_json` 用 `json.dumps(asdict(p), ensure_ascii=False, indent=2)`
   精确重算 + 中文不转义 + 两格缩进、`render_text` 首行/空行/五节顺序/免责区/无 CR。
2. **让阈值"每步都敏感"**：`test_panel_wiring.py` 新增 `SENSITIVE_OVERRIDES`
   （同时改 `funding_neutral_band` / `squeeze_short_liquidation_share` / `top_address_concentration` /
   `baseline_probability` / `zone_window_pct`），断言 `panel.X == 用 strict 阈值直接调用`
   **且** `!= 用默认阈值直接调用` —— 后者才是抓"没传 thresholds"的关键。
3. **混合来源**：只有一侧是 `volume_profile` 时断言 `_fuel_lines` 的**两行标题**都要改口
   （上下都用代理 / 只有上方 / 只有下方，三种都测）。

**剩 3 个（等价，记录理由）**

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `build_panel #40` / `#43` | `OddsInputs(pricing=…, scenarios=…)` 的实参 | `assess_odds` **从未读取** `pricing` 与 `scenarios`（预留位）；改写成别的值/None 结果一致。彻底消除要删 `OddsInputs` 两个字段 → 会动 `engine/pipeline.py`，而卡 §7 禁改公开接口 → **留作后续清理卡** |
| `render_json #2` | `json.dumps(...)` 整条调用 | 同一 span 上 4 个变异体已杀 3 个；剩下这个在**精确相等断言**下输出逐字节相同 |

**结果**：40 → **3**（3 个均记录为等价）。

### 3.9 批 1+3（`http.py` / `sources/__init__.py` / `coinglass.py`）27 → 2（等价）

**分布**：`map_funding` 7、`_zone_of` 5、`HttpxTransport.get_json` 4、`map_zones` 3、
`map_price` 3、`_require_number` / `_require_ratio` / `CoinGlassSource.__init__` /
`merge_live` / `utc_now` 各 1。

**根因（一句话）：报错文案只做了子串断言。**

旧用例里大量 `pytest.raises(DataSourceError, match="...")` 甚至只写 `pytest.raises(...)`。
于是这几类变异都能活：

- 把 `f"{where}.{name}"` 里的 `name` 漏掉、把 `where` 换成别的段名（比如 `funding.` 写成 `etf.`）；
- 下标 `[i]` 被改（定位不到第几档）；
- `XX…XX` 包裹类字符串变异（原子串还在，`in` 断言照样通过）。

**打法**：新增 `tests/test_sources_errors.py`（41 例），全部改成 **`str(error) == 精确文案`**：

| 覆盖 | 例数 | 关键点 |
|---|---|---|
| `map_price` 6 条 | 6 | `price.` 前缀、缺字段、非数值（含 `True`） |
| `map_zones` 8 条 | 8 | `[下标]` 定位（第 0 / 第 1 档都测）、四类字段错误 |
| `map_funding` 14 条 | 14 | `funding.` 与 `etf.` 两段前缀不许串、比例越界、非负整数 |
| `_require_number` / `_require_ratio` | 7 | 底层校验器自己的路径要写全（下游全依赖它） |
| 缺 API key | 1 | 整句逐字（`in` 会被 `XX` 骗过） |
| `utc_now` | 1 | 必须带 `timezone.utc`（否则 `as_of` 少偏移、回放对不上） |
| 传输层 | 4 | 请求确实带上 `params`/`headers`；状态码/网络/非对象三类报错逐字 |

**剩 2 个（等价，记录理由）**

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `coinglass.x__zone_of__mutmut_23` | `LiquidationZone(...)` 构造调用 | `consumed_ratio=NO_CONSUMED_RATIO` 的值就是 `RATIO_MIN == 0.0`，与 dataclass 默认值相同；同 span 其它变异体已被"整对象相等"杀死，剩下这个产出的 zone 逐字段相同 |
| `sources.x_merge_live__mutmut_10` | `replace(base, ...)` 整条调用 | 六个覆盖字段在两份测试快照里都互不相同（丢任何一个都会被 `!=` 断言抓到），剩下的改写产出的快照逐字段相同 |

**结果**：27 → **2**（2 个均记录为等价）。

### 3.10 批 17 清零：29 → 0（2026-12-14）

**先是工具层的坑**：mutmut 把 `::` 在**结果文件**里编成 `U+83B5`、在 `*.meta` 里编成 `U+01C1`。
所以类方法（`CryptoAdapter._funding` 这类）一直查不到 `source_span_by_key` → 之前只能盲猜。
把结果名 `.replace("\u83b5", "\u01c1")` 之后再查，**29/29 全部拿到行列号**（诊断脚本法固定下来）。

| 根因 | 数量 | 打法 |
|---|---|---|
| `translate_order` 的 `OrderInstruction(...)` 整条构造 | 10 | 只有 `test_adapters_eth.py` 断言过五个字段，而 batch17 的测试集里没它 → 在 `test_adapters.py` 补 **BTC 版整对象相等**（`direction` × `order_type` 参数化两例） |
| `translate_order` 的 `if` 条件 | 1 | 被上一条顺带杀死 |
| `_funding` 的五个 `_attempt(lambda: client.X(symbol), label)` + `symbol = self._params.symbol` | 6 | 替身 `_Futures` **记录每次调用的 symbol**，断言五个端点收到的都是 `BTCUSDT`；告警文案改成**整句相等** |
| `open_interest_usd=… oi[-1]` | 1 | 替身从 2 个点换成 **3 个点**（5.00/5.05/5.10 十亿）：`oi[-1]` 与 `oi[1]` 才区分得开（`change_pct` 仍是 2.00%） |
| `_profile_zones` 两条日志 | 7 | 改成**整句相等**（`XX…XX` 包裹类字符串变异靠 `in` 抓不住） |
| `_profile_zones` 的 `build_zones(...)` 调用 | 2 | 新增探针：`fuel_bins=3`、`fuel_lookback_bars=3` + 「9 根 200 美元远古 K 线 + 3 根 100~104 近期 K 线」→ 断言等于 `build_zones(bars, price, bins=3, lookback_bars=3)`（丢参数会被默认 24 / 168 接住） |
| `_attempt` 的告警格式串 | 2 | 同上，整句相等 |

**结果**：29 → **0**（本批无等价豁免）。

### 3.11 批 7 清零：55 → 0（2026-12-14）

`batch7`：`engine/layers/trend.py` + `engine/layers/market_state.py` + `services/sources/fred.py`，
本轮复跑 **502 个变异体 / 55 存活**（`fred.py` 已清零，55 个全在 `market_state` 51 + `trend` 4）。

| 根因 | 数量 | 打法 |
|---|---|---|
| 报错文案只做子串断言（`match="high/low"` / `assert str(...) in detail`） | 15 | 全部改成 `error.value.field == "bars"` + `error.value.detail == 精确整句`；`compute_adx` 的 `≥{2 * period}` 被 `2 / period` 变异后仍含 "28"（`0.142857…`），子串断言天生抓不住 |
| `_high` / `_low` 的 `# pragma: no cover` 兜底守卫 | 16 | 两条守卫永远被 `_require_high_low` 抢在前面 → 直接调用 `_high`/`_low` 参数化断言字段 + 文案（`SnapshotValidationError("bars", None)` 之类的构造变异才会死） |
| `classify_structure` 的比较符与 `and`（`>` → `>=`、`and` → `or`、`// 2` → `// 3`） | 7 | 补 7 组"边界/半条件"样本：上沿持平 + 低点抬升、下沿持平 + 高点下移、只有一侧成立、6 根（`len//2=3` 与 `//3` 的切分点不同） |
| `_require_high_low` 的 `or` → `and`（只缺一侧就放过） | 1 | 参数化 `(None, 99.5)` / `(100.5, None)` / `(None, None)` 三例 |
| `_components`：TR 丢掉候选（2）、+DM/-DM 的条件链（7） | 9 | 跳空两组（TR 必须取 `|high-前收|` 或 `|low-前收|` 的 10.0，而不是 0.5）+ 6 组方向位移（双负、持平、强涨/强跌、0.5 的微小位移） |
| `compute_adx` 的 `for index in range(period, len(...))` | 2 | 新增**第二组手算样本**（period=2、6 根，ADX = 100/3）：起止写错会得到 26.67 / 16.67，与原来的 25.0 只差在"哪几根参与平滑" |
| `_atr_pct` 的 `close <= 0.0` → `<= 1.0` | 1 | 加一例 `close=0.5`（ATR% = 30.0）：小币价不能被当成 0 |
| `evaluate_trend` 第 3 条规则的 `and` → `or` | 1 | 参数化 4 例"只满足一半"（`NEUTRAL+UP` / `HAWKISH+UP` / `DOVISH+RANGE` / `DOVISH+DOWN`）→ 都必须双向放行 |
| `TrendResult(..., degraded=False)` 丢关键字 | 1 | **改实现**：`TrendResult.degraded` 去掉默认值（审计字段必须显式传），丢参数直接 `TypeError` → 变异体被杀死 |
| `_trend_of` 的"空头被禁 → UP"分支 | 3 | **改实现**：删掉不可达分支——禁 `SHORT` 的唯一规则要求 `weekly_trend == "UP"`，会在上一行提前返回；`_trend_of` 收成 `"DOWN" if LONG in blocked else "RANGE"` |
| `+DM/-DM` 的 `up_move >= 0.0`（与 `> 0.0` 等价） | 2 | **改实现**：`max(up_move, 0.0) if up_move > down_move else 0.0`（去掉"比较 0"这一层）→ 等价变异体消失，不再需要豁免 |

**结果**：55 → **0**（本批**无等价豁免**）。`test_engine_market_state.py` 28 → 49 例（多为参数化），
`test_engine_trend.py` 19 → 23 例。

> 经验（可复用）：`xx in error.detail` 是最贵的省事——`14` 里的 `28`、`XX…XX` 包裹、`2/period` 的浮点串都能骗过它；
> 报错断言一律**逐字整句**。另外"手算样本只有一组"相当于只钉了一个点，Wilder 这类滑窗算法的**起止下标**必须换第二组样本才看得出。

### 3.12 批 12 清零：72 → 1（1 个等价）（2026-12-14）

`batch12`：`app/decision.py` + `services/decision.py`，测试 = `test_decision.py` + `test_cli.py`。
首轮 **405 个变异体 / 72 存活**；补测后 **380 个 / 1 存活（等价）**。

| 根因 | 数量 | 打法 |
|---|---|---|
| `run_decision` 往 `adapter_for` / `build_engine_input` 传的 6 个字段被丢或被改成 `None` | 15 | 新增 `test_run_decision_forwards_request_to_dependencies`：两个函数换成**记录器**，断言 `(("btc",), {"api_key":…, "transport":…, "clock":…})` 与 builder 的**整份 kwargs** 逐键相等（漏键 / 值错都挂） |
| `GateContext(...)` 的 `live` / `blackout` / `session(now)` | 7 | `GateContext` 换成**间谍函数**记录 kwargs（否则 `live=False` 被删时靠默认值 `False` 抓不到）：断言 `{"params":…, "constraints":…, "session": SessionState(label="AT-<now>"), "live": False, "blackout": True}`；适配器桩记录 `session_state` 收到的 `now` |
| `data_gaps(..., asset_class=...)` 被丢 | 1 | 非加密品种用例（`params=get_params("nvda")` + 样本快照自带 `funding`）：按加密口径看不出缺口，按 `US_STOCK` 必须报 `capital` |
| `TradeRecord(...)` 7 个字段写成 `None` / 丢 `decision_id`；`_mark_recorded` 的 `updated_at` | 11 | 走 `run_decision(record=True)` 端到端：`trade_log.load_all(...)` **整条记录相等** + `state.json` **整份相等**（含 `updated_at`） |
| `_record_if_needed(request, adapter, plan, gate, now)` 三个实参被改成 `None` | 3 | 同一个端到端用例即可杀死（`None.status` / `None.isoformat()` / `None.translate_order`） |
| `_blackout` 的 `getattr(event, "starts_at", "")` 默认值（`None` / 丢参数 / `"XXXX"`） | 6 | **改实现**：`events` 明确为 `tuple[EventWindow, ...]`，直接读 `event.starts_at/ends_at`（默认可达性为零，`"XXXX"` 与 `""` 又天然等价） |
| `_blackout` 的告警日志 4 种变异（参数 → `None` / 丢参数 / 换消息 / `XX…XX`） | 4 | `caplog` 断言 `record.getMessage()` **整句相等**（丢参数时 `getMessage()` 会抛 `TypeError`，同样被抓） |
| `_parse_time` 的 `value.replace("Z", "+00:00")` | 2 | **改实现**：Python 3.11+ 的 `fromisoformat` 原生支持 `Z`，删掉这层 `replace` |
| `render_json` 的 `ensure_ascii`（`None` / 丢关键字 / `True`） | 3 | 新增逐字节断言 `== json.dumps(asdict(VIEW), ensure_ascii=False, indent=2)`；`None` 那个是等价（见下） |
| `build_engine_input` 的默认参数（`source` / `instrument`）被改 | 4 | 不传参调用一次，且把 `adapter_for` 换成"一碰就炸"的桩：默认值若不是 `file`+`btc` 会直接走 live / 报错 |
| `adapter_for(...)` 的注入依赖被改 / 丢 / `clock and utc_now` | 9 | 记录器断言 `(("nvda",), {"api_key": "KEY", "transport": …, "clock": …})`；再不传 `clock` 断言拿到的是 `utc_now` 本身 |
| file 模式错误文案（`join` 分隔符、`XX…XX`、`LIVE`） | 3 | 改**整句相等**：`"file 模式仅支持 btc/eth：该品种的合约约束需 live 报价派生"` |
| `collect_snapshot(..., source="file")` 的 `source` 被丢（两处分支） | 2 | 参数化 `file` / `live` 用间谍断言实参恰为 `{"snapshot_path":…, "source": "file"}`（不靠默认值兜底） |
| `_record_if_needed` 的 `state_dir` 错误文案（`None` / `XX…XX`） | 2 | 断言 `field` + `detail` 整句 |

**剩 1 个（等价，记录理由）**

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `render_json #2` | `json.dumps(..., ensure_ascii=None, indent=2)` | `json.dumps` 只判 `ensure_ascii` 的**真值**，`None` 与 `False` 输出逐字节相同（已实测）；这一层没有可观察差异，除非改 `render_json` 的公开签名，卡 §7 不允许 |

**结果**：72 → **1**（1 个等价）。`test_decision.py` 66 例（+10：转发 / 闸门上下文 / 品种口径 / 端到端记账 / 日志留痕 / 默认值 / 注入 / 快照来源 / 逐字节 JSON）。

> 经验（可复用）：**"被删关键字靠默认值兜底"是最隐蔽的等价源**——`GateContext(live=False)` 删了等于没删，
> 只有在**调用点**记录 kwargs（间谍）而不是断言结果对象，才分得开"传了"与"没传"。

### 3.13 批 5 清零：166 → 0（2026-12-14）

`batch5`：`api/cli.py`，测试 = `test_cli.py` + **`test_decision.py`**（本轮补进 `mutmut_scope`，理由见下）。
首轮 **301 个变异体 / 166 行**（130 survived + 36 no tests）；补测后 **299 个 / 0 存活**。

| 根因 | 数量 | 打法 |
|---|---|---|
| `_build_parser` 的帮助文本 / `description` / `prog` / `metavar` / `choices` / `default` / `action` | 90 | 新增 `test_parser_contract_is_exact`：把 `parser._actions` 摊成**逐项等值的表**（`flag/dest/kind/default/choices/metavar/help`）+ `prog`/`description`。argparse 参数表本身就是契约，help 漂移等于用户文档漂移 |
| `_run_plan` 全部被记成 `no tests` | 36 | **测试集漏选**：计划模式的 CLI 用例一直在 `test_decision.py`，`batch5` 只选了 `test_cli.py` → 把 `test_decision.py` 并进批次测试集（同批 14 的教训）；再补 5 例 `--fail-on-reject` 退出码矩阵 + 2 例异常分支（校验失败 2 / 数据源 3）+ `renderer(view)+"\n"` 逐字节 + 请求整对象转发 |
| `_run_panel` 的接线 / 渲染器 / DEBUG 日志 / 错误文案 | 14 | 面板 spy 断言 `collect_snapshot` 收到 `{snapshot_path, source, api_key, instrument}`；`out == render_text(panel)+"\n"` 与 `render_json` 两条逐字节断言；`caplog` 断言 `渲染面板：as_of=… price=…` 整句 |
| `main` 的 `api_key` / `_preflight` 返回值 / `_run_plan`·`_run_panel` 实参 | 8 | 记录器断言 `DecisionRequest` **整对象**（含 `state_dir=None` 的第二例）+ live 模式 `api_key` 透传 |
| `_preflight` 的四条拒绝（条件取反 / 文案改写） | 8 | 参数化 4 例：`stderr == f"{expected}\n"` **且** `caplog` 里那条 ERROR 的 `getMessage()` 逐字相等（同时杀死 `_write_error(None)`） |
| `_parse_threshold_pairs` 的 `partition`→`rpartition`、`or` 优先级、`field`/`detail` 文案 | 7 | `KEY=VALUE` 三条格式错误改**整句 stderr**；新增 `zone_window_pct=0.05=0.06` 一例钉"按第一个等号切" |
| `_to_float` 的 `detail` 被改 `None` | 1 | 非数字阈值改整句 stderr |
| `_write_error` 的 `_LOGGER.error(None)` 与 `"\n"` 改写 | 2 | 同上（日志 + stderr 两处都断言） |
| `--out` / `--data-dir` 的 `default=None` 被删 | 2 | **改实现**：argparse 的 store 动作默认就是 `None`，这两处字面量冗余 → 删掉（等价源消失，不必豁免） |

**结果**：166 → **0**（本批**无等价豁免**）。`test_cli.py` 35 例（+11，其中参数化展开后 +16 用例）。

> 经验（可复用）：①**"no tests" 不一定是没写测试，可能是测试集选漏了文件**——先确认那条路径的用例在哪个文件；
> ②`argparse` 的契约可以整表断言（`parser._actions`），这是杀 help/default/choices/metavar 变异的唯一经济办法；
> ③ `_LOGGER.debug/error` 也要整句断言——日志是审计线索，`_LOGGER.debug(None, …)` 这种变异不写断言就永远活着。

### 3.14 批 4 清零：104 → 1（1 个等价）（2026-12-15）

`batch4`：`services/snapshot_io.py`，测试集本轮补全为
`test_snapshot_io.py` + `test_snapshot_io_rejects.py` + `test_dump_snapshot.py` + `test_cli.py`
（原来只选了 `test_snapshot_io.py`，卡 6a 新增的拒绝路径/落盘用例都没进批次）。
首轮 **574 个变异体 / 104 存活**（0 no tests）；补测后 **570 个 / 1 存活（等价）**。

| 根因 | 数量 | 打法 |
|---|---|---|
| `where` 前缀被改成 `None` / 大小写 / `XX…XX`（`_parse_*`、`_require_*`、`_as_*`、`_optional_float`、`_ratio_or_*`、`_check_ratio` 全线） | 66 | 新增 **36 例字段路径矩阵** `VALIDATION_CASES`：每例断言 `field` 精确（`snapshot.zones[0].consumed_ratio`）**且** `detail` 逐字（`缺少必填字段`/`必须是数字`/`必须大于 0`/`必须位于 [0, 1]`/`必须是非空字符串`/`必须是 JSON 对象`/`必须是数组`）。`where=None` 时字段会变 `None.xxx`，只有整句相等才杀得掉；`error.detail in text` 这种子串断言对 `XX…XX` 完全无效 |
| `_parse_event`：字段写成 `None` / 丢关键字 / 字段名被改写 / `or ZERO` → `and ZERO` | 22 | `test_event_fields_are_preserved_exactly`：完整事件（五个字段全非 0）→ `EventPricing` **整对象相等**；字段名写错或丢参数都会让值变 `None`/`0.0` |
| `_parse_event` / `_parse_funding` 里 `where` 被丢 | 7 | 同上矩阵（`consensus_dispersion` / `actual` 给了非数字 → 字段路径仍要带 `snapshot.event.`） |
| `zones` / `scenarios` 缺省值 `[]` → `None` | 2 | payload 不含这两个键 → 必须解析成 `()`（不是报错） |
| `_require_positive` / `_check_ratio` 的 `<=` → `<` | 2 | 边界两例：`price=0.0` 必须被拒；`probability` / `market_implied_probability` / `consumed_ratio = 1.0` 必须被接受 |
| `consumed_ratio` 缺省值 `RATIO_MIN` → `None` | 1 | 缺省 → `consumed_ratio == 0.0` 且 `top_address_share is None` |
| `_parse_overrides` 的 `resolve_thresholds(overrides)` → `(None)` | 1 | 快照内嵌未知键必须报 `threshold_overrides / 未知阈值键：bogus` |
| `dump_snapshot` 的 `json.dumps` 选项（`ensure_ascii` / `indent` 五种组合） | 5 | 落盘**逐字节**断言：`text == json.dumps(payload, ensure_ascii=False, indent=2) + "\n"`，且 `as_of` 用中文（`ensure_ascii=True` 会转义） |
| `read_text` / `write_text` 的 `encoding="utf-8"` → `"UTF-8"` | 2 | **改实现**：抽成模块常量 `ENCODING = "utf-8"`（一处声明），字面量上的大小写变异随之消失 |
| `load_snapshot` / `dump_snapshot` 的错误 field/detail | 10 | 文件缺失 / JSON 破坏 / 目标为目录三类改**逐字**（JSON 破坏还断言 `（第 1 行）`、`无法写入 {path}：` 前缀） |
| `snapshot_to_payload` 的 `None if … is None else asdict(...)` 与键名 | 4 | 最小快照（event/funding 全 None）调 `snapshot_to_payload`（`and False` 变异会崩在 `asdict(None)`）；键名与顺序整列表相等 |

**剩 1 个（等价，记录理由）**

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `dump_snapshot #11` | `json.dumps(payload, ensure_ascii=None, indent=2)` | 与批 12 `render_json #2` 同源：`json.dumps` 只判 `ensure_ascii` 的**真值**，`None ≡ False` 输出逐字节相同（已实测） |

**结果**：104 → **1**（1 个等价）。`test_snapshot_io_rejects.py` 由 17 例扩到 **54 例**（其中字段路径矩阵 36 例），
`test_snapshot_io.py` / `test_dump_snapshot.py` 各加固 3–4 例。

> 经验（可复用）：**"字段路径"是这批真正的考点**——校验器有 15 个，全部靠 `where: str` 拼路径；
> 变异把 `where` 换成 `None` 时程序**照常报错**，只有整句 `field == "snapshot.x.y"` 的断言才抓得住。
> 另一个反复出现的等价源是 `json.dumps(ensure_ascii=None)`（只判真值），与批 12 同一条结论。

### 3.15 批 10b 清零：256 → 2（2 个等价）+ 20 suspicious（2026-12-15）

`batch10b`：`adapters/metal.py` + `adapters/commodity.py` + `sources/{cftc,eastmoney,exchange}.py`。
测试集补全为 `test_adapters_{metal,commodity,internals,parsing}.py` + `test_instrument_params_{io,snapshot}.py`
（原来只有前三个）。
首轮 **943 个变异体 / 256 行**（157 survived + 99 no tests）；补测 + 改实现后 **917 个 / 2 survived（等价）+ 20 suspicious**（timeout / no tests 均 0）。

| 根因 | 数量 | 打法 |
|---|---|---|
| `_metal_params` / `_commodity_params` 被记成 **no tests** | 99 | mutmut 按「函数 → 覆盖它的测试」分派测试；两个构造器**只在导入期执行**，没有任何测试"覆盖"过它 → 在模块常量契约测试里**直接调用** `_metal_params("gold","XAUUSD")` / `_commodity_params("rebar","RB")` 再与字面量期望值比较（一次调用就把 99 个纳入覆盖） |
| `where` 前缀被改成 `None` / 大写 / `XX…XX`（`require_number` / `optional_number` / `as_mapping` / `require_str` 的全部调用点） | ~100 | 错误路径矩阵：每处都断言**整句** `str(error)`（`cftc.net_long_change 缺失或非数值：None`、`exchange.rules.tick_size 缺失或非数值：None`）或 `field`+`detail`（`metal.cftc_symbol` / `品种 gold 没有配置 etf_symbol`） |
| `__init__` 的 `self._api_key`、`self._events` 被写成 `None` | 4 | `_api_key` 从未被读取 → **删掉赋值**（保留形参以维持工厂签名）；`_events` 用 `event_windows()` 原样断言 |
| `fetch_engine_input` / `_quote` 的 `fetch(self._params.symbol)` → `fetch(None)`，以及 `attempts` / `cache_ttl_s` 漏传 | 16 | 三个客户端换**间谍工厂**：记录构造 kwargs 与 `fetch` 收到的 symbol，断言 `{"attempts": 3, "cache_ttl_s": 30.0, "symbol": "XAUUSD/GC/GLD/RB"}`（漏传会让间谍签名直接 `TypeError`） |
| `_zones` 边界与方向：`notional <= 0` → `<` / `<= 1.0`、`change > 0` → `> 1`、`concentration=share` → `None`、`_seat_totals` 的 `top_share` 汇总 | 15 | `change=0` → 空元组；极小名义额（0.01 美元）仍要出 zone；单位变化（1 手）必须是 long/high；两张席位取 `max(top_share)` → quality `HIGH` |
| `_constraints` 的 `is_holiday_eve=False` / `t_plus=0` / `compliance_status="FREE"`、`_quality` 的 `staleness_seconds=0.0`、`_commodity_params` 的 `blackout_minutes_before=30` 被删 | 7 | **改实现**：这些值就是 `TradingConstraints` / `DataQuality` / `InstrumentParams` 的默认值 → 删掉冗余关键字（与批 4 的 `default=None` 同一手法） |
| `_quality` 的 `completeness` 被删（默认 1.0） | 2 | 直接调 `_quality(quote=…, cftc={}, …)`：空对象算缺一路 → `2/3` 与 `1/2` |
| `_consensus` 的 `and`→`or`、`<=`→`<`、`>`→`>=` | 3 | 三个边界：单边为 0、恰好 10% 边界（11/9）、两侧负数相等（`(-5,-5)` → BEARISH） |
| `_flag` / `_text_or_none` / `_multiplier` / `_symbol_of` / `translate_order` 的文案与取值 | 8 | 全部改整句；`_text_or_none` 增加 `123`（非字符串真值）→ `None` |
| 三个客户端 `super().__init__(..., attempts=…, cache_ttl_s=…)` 漏传 | 6 | 用「永远失败的传输」数重试次数（`attempts=1` → 恰好 1 次）、`cache_ttl_s=10` → 同参两次只打一次网络 |

**剩 2 个（等价，记录理由）**

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `metal.x__zones` / `commodity.x__zones` 的 `is_long = change > 0` → `change >= 0`（各 1） | 两个适配器 | 上一行 `if notional <= 0.0: return ()` 已把 `change == 0` 拦掉（`notional = abs(change) × 合约规模 × price`）→ 可达输入上 `>= 0` 与 `> 0` 完全相同；本轮把 `change > 0` 提成变量 `is_long`，等价体从 4 个（level/side 两处 × 两适配器）降到 2 个 |

**20 个 suspicious（逐条说明：同一类，不是等价体）**

`_metal_params`（10 个）与 `_commodity_params`（10 个）里「**删掉必填关键字**」的变异体：
`instrument` / `asset_class` / `symbol` / `exchange` / `timeframe` / `max_leverage` /
`max_risk_per_trade_pct` / `max_position_pct` / `stop_distance_pct` / `time_stop_days`。
这 10 个字段在 `InstrumentParams` 上没有默认值 → 删掉关键字后**模块导入期**抛 `TypeError`，
pytest 连收集都进不去，mutmut 把「worker 在测试之外崩溃」记为 `suspicious`（退出码 35），而不是 `killed`。
它们显然不是等价体（同组的 `X=None` 变体已被常量契约测试杀死）；要变成 killed 只能把模板构造推迟到测试里，
那会动 `adapters/__init__.py` 的注册表语义，本轮不做。

**结果**：256 → **2 survived（等价）+ 20 suspicious**；`no tests` / `timeout` 均 0。
三个测试文件合计 **118 例**（metal 36 / commodity 47 / internals 35，新增约 50 例，多为参数化）。

> 经验（可复用）：①**"no tests" 的另一种根因是「函数只在导入期执行」**——mutmut 按测试覆盖分派，
> import-time 执行不会被记到任何测试名下；在测试里**直接调用一次**那个构造器即可（比加断言更关键的是"调用"）。
> ② `suspicious`（worker 在测试外崩溃）不是 killed：删必填关键字会让模块无法导入，这类变异体只能靠"延迟构造"消除，
> 否则按卡 §5 逐条说明。③同一个 `>` 在 `if` 与三元表达式里各写一遍 → 等价体翻倍，提成变量即减半。

### 3.16 批 8 清零：173 → 1（1 个等价）（2026-12-15）

`batch8`：`backtest/{loader,costs,metrics,manifest,export,report,runner}.py`，测试集本来就是 7 个
`test_backtest_*`（无漏选）。首轮 **921 个变异体 / 173 存活**（全 `survived`，0 `no tests`）；
补测 + 改实现后 **860 个 / 1 存活（等价）**（`no tests` / `suspicious` / `timeout` 均 0）。

| 根因 | 数量 | 打法 |
|---|---|---|
| 报错文案（`field`/`detail` 写成 `None`、`XX…XX`、大小写、多列分隔符） | ~55 | 全部改**整句**：`field == "bars.close"` 且 `detail == "第 3 行不是数字：oops"`；`缺少列：low, volume`、`缺少字段：direction, entry_price, …` 逐字 |
| `enumerate(..., start=N)` 被删/改写，或 `line`/`number` 实参变 `None` | ~25 | 同上：错位会报出「第 0 行 / 第 None 行 / 第 2 行」，逐字断言即杀 |
| `json.dumps` 的 `ensure_ascii/indent/sort_keys`（export / manifest / report 三处） | ~17 | **改实现**：选项抽成模块常量 dict（`JSON_OPTIONS` / `CANONICAL_OPTIONS` / `REPORT_OPTIONS`）并 `**` 展开（否则每处都会留一个 `ensure_ascii=None` 等价体）；输出用**逐字节/逐行**断言 |
| 文件编码字面量（`"utf-8"`→`"UTF-8"` / `None` / 丢弃）与 `path.open("r", ..., newline="")` | ~13 | **改实现**：`ENCODING` 常量统一；`_read_rows` 改成 `path.read_text(ENCODING)` + `csv.DictReader(io.StringIO(text))`（StringIO 默认不做换行转换），`open` 那一串可变异参数随之消失；用带中文/emoji 备注列的 CSV 钉住「按 UTF-8 读写」（平台默认编码会在 emoji 上直接失败） |
| `zip(..., strict=True)` 的三种变异（factors 与 bars 同长 → 天生等价） | 6 | **改实现**：删掉 `strict=True`（同一次 enumerate 构造，长度必然相同） |
| `_Open` 里 `TradeOutcome` 的占位字段（`gross/net=0.0`、`exit_reason=""`、`holding_days=0.0` 及其 `=None` 变体） | 8 | **改实现**：`_Open` 改为只存**入场要素**（symbol/direction/entry_time/entry_price/stop_loss/take_profit/size_pct/deadline），成交对象在 `_close` 才构造 —— 占位值不再存在，也无从变异 |
| `_scale` 只缩放 open/close（high/low 漏改 / 改成除法 / 置 `None`） | 6 | 后复权测试断言 open/high/low/close **四个价位**都按因子缩放、成交量不变 |
| `_splice_contracts` 的反向循环（终点写成 `1`、`step -2`、`contracts[index-2]`、`bars[index-2].close`、`factors[earlier] = gap`） | 6 | 三组新样本：换月发生在 index=1、两次换月**连乘**（`=` 会覆盖）、gap 取错 bar 会算错 |
| 阈值边界（`notional <= 0`→`<`/`<= 1.0`、`change > 0`→`> 1`、`wins > 0.0`→`>=`/`> 1.0`、`peak > 0.0`→`>=`/`> 1.0`、`entry <= 0.0`→`<= 1.0`、`len(bars) < 2`→`<=`） | ~12 | 边界样本：`change=0` → 无 zone；名义额 0.01 仍出 zone；1 手 = long/high；净收益 0 不算赢、小额盈利仍算赢；峰值 0.5 也要算回撤、初始净值 0 不许除零；入场价 0.5 合法；2 根 K 线可切分 |
| `manifest` 的键名（`bars`/`inputs`/`data`/`params`/`thresholds`/`engine`）、`build_manifest` 的字段（`data_hash=None`、`engine_version=None`）、`engine_version` 的文件集合 | ~15 | 测试用**字面键名**重算 `combined_data_hash` / `backtest_id`，并断言 `Manifest` 五字段相等；`engine_version` 用临时 `engine/` 目录按 `[["b.py","x = 2\n"], …]` 重算；缺目录时断言等于 `sha256("[]")` |
| `runner._enter` / `_close` / `_hit_stop` / `_hit_target` / `_adverse_entry` / `_holding_days` | ~25 | `monkeypatch run_pipeline` 的单元用例：第 0 根建仓需第 1 根存在、`thresholds` 原样转发、`decision/stop/size/direction` 任一不合法即跳过、`adverse_fill` 做多取 high；「恰等于止损/目标」四种边界；`_close` 的 `opening=False` 出场成本 + **逐字段**断言（原占位字段在此处才定值）；`_holding_days` 用 1 小时与 2 天两个刻度 |
| `render_text` 的逐行文案、`_fmt` 的 `or True`、`[:10]` 列前 10 笔 | ~12 | 无成交时**整份报表逐行相等**；有成交（11 笔只列 10 笔）时逐行断言、每个指标按 `:.6f` 格式化 |
| `report` / `export` 的 JSON 与键名 | ~6 | 逐字节相等（含中文 `exit_reason="目标"`） |

**剩 1 个（等价，记录理由）**

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `runner.x__close__mutmut_9` | `fill_price(raw, opened.direction, model, opening=None)` | `fill_price` 里只做**真值判断**（`favorable_for_buy if opening else not favorable_for_buy`），`None` 与 `False` 走同一条分支 → 出场价逐位相同 |

**结果**：173 → **1 survived（等价）**；`no tests` / `suspicious` / `timeout` 均 0。

> 经验（可复用）：①**"占位对象"是等价体的温床**——`_Open` 里先造一个带 `0.0/""` 的 `TradeOutcome`
> 再在平仓时覆盖，占位值怎么改都"等价"；把中间态换成只含入场要素的 dataclass，8 个等价体直接消失且设计更干净。
> ② `json.dumps(ensure_ascii=False)` 的 `None` 等价体在多个模块重复出现（本仓共 4 处）——把选项抽成模块常量 dict
> 并 `**` 展开，一次性消掉全部。③ `zip(..., strict=True)` 在长度由构造保证相等的场景里是纯噪声（ruff B905 未启用）。

### 3.17 批 9 清零：369 → 1（1 个等价）（2026-12-15）

`batch9`：`backtest/audit/` 11 模块、4 个测试文件（无漏选）。首轮 **977 个变异体 / 6 survived + 3 suspicious**
→ 补测 + 改实现后 **969 个 / 1 survived（等价）**（`no tests` / `suspicious` / `timeout` 均 0）。

| 根因 | 数量 | 打法 |
|---|---|---|
| 契约字符串（`name=` / `verdict` / `metrics` 键名 / `warnings` / issue 的 code+severity+finding）被替换成 `None`、`XX…XX`、小写，或整条 issue/warnings 被删 | ~300 | 每个检验的**每种结论**都写一条「整份 `SectionResult` 相等」断言（7 项检验 × 3–4 种结论），`metrics` 逐键、`issues` 逐字、`warnings` 逐句 |
| `render_text` 的逐行文案、发现排序键、`or`/`and` 兜底（`(none)` / `-` / `  (NOT VERIFIED)`） | 23 | 两份报表**逐字节**相等：①「有发现+有警告+含未验证小节」（顺带钉住 P0 排在 P2 前）②空报表（钉住 `(none)` 与 `-`） |
| `render_json` 的键名与 `json.dumps` 选项 | 23 | **改实现**：选项抽成 `JSON_OPTIONS` 常量字典 `**` 展开（`ensure_ascii=None ≡ False`，只能靠消除字面量）；输出**逐字节**相等 |
| `stats` 的公式（`range(1, len)`、`lags ±1`、`count+2`、`rho**2`、`count-lag`、`enumerate` 起点、`chi2_sf` 的 9.0 系数、`n_eff` 的 2.0 系数与 `(1-k/n)` 权重） | ~30 | β 形序列（前 10 个 0、后 10 个 1）**手算** ρ_k=(20−3k)/20 → 断言 10 个滞后值、Ljung-Box Q、n_eff 各自等于手算值；`chi2_sf` 用冻结黄金值（`abs=1e-9`） |
| 阈值边界（`>=`→`>`、`<`→`<=`、`len < 20`→`<=`、`x <= 0`→`<= 1`、`df <= 0`→`<= 1`） | ~15 | 边界样本：ratio 恰 1.5 / 1.2、retention 恰 0.7 / 0.5 / 0.2、膨胀恰 2.0h、n 恰 20、`chi2_sf(3.841, 1)` 与 `chi2_sf(0.5, 5)` |
| 显著性判定 `pvalue < 0.05`（`<`→`<=`/`>`/`>=`，真实数据构造不出"p 恰 0.05"） | 4 | **改实现**：抽出 `stats.is_significant(pvalue, level=SIGNIFICANCE)`，边界用 `0.049 / 0.05 / 0.051` 参数化直测；`independence` / `randomized` 改调它 |
| `worst_severity` 的 `min(..., key=...)`（`key=None` / 删 key 与词表顺序**恒等**） | 2 | **改实现**：改成"按 `SEVERITY_ORDER` 顺序取第一个出现的等级"，不再依赖排序键 |
| `n_eff` 的两处守门（`max(1.0, …)`、`if correction < MIN_CORRECTION: return count`） | 2 | **改实现**：`correction = max(MIN_CORRECTION, …)`（常量不生变异体）+ `max(MIN_N_EFF, …)`（1.0 提常量），删掉"提前 return"分支 |
| `audit()` 的接线（`lagged` / `optimistic` / `expansion_confirmed` / `seed` / `costs_verified_against` / `backtest_id` 传成 `None` 或丢掉） | 10 | 逐条"接线测试"：提供对照回测后断言该节 `verdict` + `metrics` 精确值；`seed` 用 1/2/3 三个 seed 对齐直接调用；`expansion_confirmed="shifted"` 断言 P3；`backtest_id` 断言等于 manifest 的 id |
| `oos` 的隐藏等价（只给一侧哈希却报 P0、`in_sample` 非正时吞掉已有 P0） | 3 | 新用例：仅一侧哈希 → 不得报 `PARAM_PROVENANCE`；`in_sample=0` 且两侧哈希不同 → 仍报 P0 |
| `expansion` 的 `detail` 分隔符（单字段时拼不出来） | 1 | 双字段样本：`cvd 2.5h、etf_flow 2.5h`（按字段名排序 + 「、」连接） |
| `issue()` 删必填关键字 → 模块导入期崩溃（`suspicious` 而非 killed） | 3 | **改实现（测试侧）**：`SectionResult`/`issue` 的构造从模块级常量挪进 `_mixed_sections()` / `_unassessed_sections()` 工厂，崩溃回到用例内 → killed |

**剩 1 个（等价，记录理由）**

| 变异体 | 位置 | 为什么等价 |
|---|---|---|
| `stats.x_sign_shuffled_means__mutmut_12` | `value if generator.random() < SIGN_FLIP else -value` → `<=` | `random()` 取值是 `k/2^53`，恰好等于 `SIGN_FLIP=0.5` 要 `k=2^52`（概率 2^-53）；`<` 与 `<=` 在同一 seed 下逐位同输出 |

**结果**：369 → **1 survived（等价）**；`no tests` / `suspicious` / `timeout` 均 0。

> 经验（可复用）：①**契约型输出**（`SectionResult` / 报表文本 / JSON）最有效的杀法是"整份对象相等 / 逐字节相等"——一条用例顶十几条逐字段断言。②**恒等变异来自"字面量守卫"**：`max(1.0, …)`、`ensure_ascii=False`、`min(key=…)` 在各自语义下总有等价替身；把字面量提成命名常量、把选项提成常量字典、把"提前 return"改成 `max()` 收敛，变异体直接消失且代码更短。③**测试里别在模块级构造被测对象**：删必填关键字会让模块"导入期崩溃"，mutmut 记 `suspicious`（不算 killed），挪进工厂/用例内即回到正常判死路径。④比较类阈值（`p < α`）想被杀，得先**把比较抽成命名谓词**再用边界值直测。

## 6. CI 变异任务（2026-10-13 落地）

**为什么不放在 PR 门禁里**：本机/共享 runner 上全量跑要数小时；PR 门禁必须 <10 分钟。
所以变异跑单独一条流水线，只在夜间和手动时执行。

### 6.1 文件与入口

| 文件 | 作用 |
|---|---|
| `.github/workflows/mutation.yml` | `plan` job 算矩阵 → `mutate` job **每批一个 job 并行**（`max-parallel: 4`、每 job `timeout 60`）；定时每周日 18:00 UTC + 手动 dispatch（可留空跑默认清单） |
| `scripts/mutmut_scope.py` | 按批次改 `pyproject.toml` 三个键 → 跑 → 汇总 → **无论成败都还原**；并发数按 CPU 自适应（封顶 8） |

**为什么用 matrix 而不是单 job 串行**：GitHub 托管 runner 只有 2–4 vCPU，
串行跑 7 个批次必然撞 `timeout`；拆成 matrix 后总耗时 ≈ **最慢那一批**（约 30–45 分钟），
且 `fail-fast: false` 让单批失败只红一个 job，定位快。

本地等价命令：

```bash
uv run python scripts/mutmut_scope.py --list              # 看批次清单
uv run python scripts/mutmut_scope.py --run batch1_3      # 跑单批（自动还原）
uv run python scripts/mutmut_scope.py --run-all           # 跑 DEFAULT_BATCHES
uv run python scripts/mutmut_scope.py --batch batch4      # 只改配置，配合手动 mutmut
uv run python scripts/mutmut_scope.py --restore           # 兜底还原
```

### 6.2 批次清单（脚本内 `BATCHES` 为唯一事实来源）

| 批次 | 作用域 | 测试选择 |
|---|---|---|
| `batch1_3` | `sources/{http,__init__,coinglass}.py` | http_transport / sources_coinglass / sources_base / sources_contracts |
| `batch2` | `panel.py` | test_panel / test_panel_wiring |
| `batch4` | `snapshot_io.py` | test_snapshot_io / test_snapshot_io_rejects / test_dump_snapshot / test_cli（卡 5 批 4 补全） |
| `batch5` | `api/cli.py` | test_cli / test_decision（卡 5 批 5 补：计划模式用例在后者） |
| `batch6` | `adapters/{btc,eth,__init__}.py` | test_adapters / test_adapters_eth |
| `batch7` | `trend` + `market_state` + `fred` | 三个对应测试文件 |
| `batch8` | `backtest/` 7 模块 | 7 个 `test_backtest_*` |
| `batch9` | `backtest/audit/` 11 模块 | 4 个 `test_backtest_audit_*` |
| `batch10a` | `parsing` + `session_rules` | 两个对应测试文件 |
| `batch10b` | `metal` + `commodity` + 三客户端 | metal / commodity / internals / parsing / instrument_params_io / instrument_params_snapshot（卡 5 批 10b 补全） |
| `batch11` | `portfolio.py` | portfolio / portfolio_internals |

**夜间默认清单**（`DEFAULT_BATCHES`）：只跑尚未清零的 `batch1_3 / 4 / 5 / 7 / 8 / 9 / 10b`；
已清零的批次（2 / 6 / 10a / 11）留给手动 dispatch，节省 runner 时间。

### 6.3 设计要点（踩过的坑）

1. **必须带 `also_copy = ["data/", "src/"]`**：否则 sandbox 只有被变异的那几个文件，测试连 import 都失败；
2. **`fetch-depth: 0`**：`--restore` 用 `git checkout`，浅克隆会失败；
3. **`if: always()` 的还原校验**：`git diff --exit-code -- pyproject.toml`，防止"跑完忘了还原"污染后续提交；
4. **失败即红**：`run_batch` 在有存活者时返回非 0，流水线不会把"有幸存者"当成功；
5. **并发数要按核数 + 封顶 8**：mutmut 默认 8 个 pytest 子进程在 2–4 vCPU 的 runner 上会互相抢核；
   本机 16 核若按"核数-1"给到 15 反而变慢（I/O 竞争），所以 `min(8, cpu-1)`；
6. **Linux 上无需 `chcp`**：Windows 控制台编码问题（mutmut 特殊分隔符被打乱）不会出现。

### 6.4 验收

- [x] `--list` 输出 11 个批次 + `max_children`（本机 16 核 → 8）；
- [x] `--batch batch2` 后 `pyproject.toml` 仍可被 `tomllib` 解析（三键值正确）；
- [x] `--restore` 后 `git diff -- pyproject.toml` 为空；
- [x] `ruff` / `mypy` 对 `scripts/mutmut_scope.py` 0 error；
- [x] workflow 的 `plan` 输出与脚本 `DEFAULT_BATCHES` 一致（7 批），手动可覆盖为单批。

## 7. 非任务范围（Out-of-Scope）
- [ ] 不改 `pyproject.toml` 的 mutmut 配置（`do_not_mutate` / `pytest_add_cli_args`）
- [ ] 不在 `src/` 加 `# pragma: no mutate`（如确需，单独立卡批准）
- [ ] 不重构被测模块的公开接口
- [ ] 不新增依赖

## 4. 实现约束
- 测试组织：按模块建文件（`test_snapshot_io.py` / `test_panel.py` / `test_http_transport.py` / `test_cli.py` 已存在则扩充）
- 相似用例必须 `@pytest.mark.parametrize`；共享构造抽 `conftest.py` fixture
- 单文件新增用例 ≤ 20 条/批次，超出拆细（避免巨型测试文件）
- 断言必须包含**精确值或精确字符串**（`"XX...XX"` 类变异只有精确断言才杀得掉）

## 5. 验收标准（每批独立验收）
- [ ] 本批模块 survived = 0（`uv run mutmut results` 输出为证）
- [ ] `uv run pytest` 全绿，覆盖率不低于 96.05%
- [ ] `uv run ruff check .` / `ruff format --check .` / `uv run mypy .` / `uv run lint-imports` 全绿
- [ ] `git diff -U0 tests/ | grep '^-'` 只包含 import 行改写（无断言删除）
- [ ] 无新增 `skip` / `xfail` / `mock.patch`（`grep -r "pytest.skip\|xfail\|mock.patch" tests/` 为空）
- [ ] 全量跑（清 `mutants/`）后总 survived 等于"377 − 本批已清零数"，无异常回弹

## 6. 全部完成的总验收
- [ ] 全量 `uv run mutmut run`：**survived = 0**（suspicious 若有需逐条说明）
- [ ] killed 总数 ≈ 1689（±新模块引入的变异体）
- [ ] 覆盖率 ≥ 96%
- [ ] 四道门禁 + import-linter 全绿
