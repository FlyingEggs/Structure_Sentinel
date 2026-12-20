# 卡 9-23 · 商品席位真源：新浪龙虎榜（主）+ SHFE 持仓排名（兜底）

- **状态**：✅ 已完成（2026-12-20；`services/sources/sina_positions.py` 156 stmts / 54 branches **99%** + `services/sources/shfe.py` 97 stmts / 30 branches **100%**；两源各 29 条、前 3 条 `net_long_change / net_short_change` 逐字相同（交叉校验通过）；全量 **3512 passed / 99.61%**；`batch54` 436:0）
- **前置**：9-21（探测卡，本卡回填修订其 §7）、4-6（`commodity` 适配器的席位形状）、9-13（新浪源先例）
- **预估**：0.5–1d

## 0. 背景（2026-12-20 二次调研）

9-21 把 `eastmoney_seats`（东财席位）与 `exchange_rank`（交易所排名）判为 BLOCKED。二次调研
（GitHub `akfamily/akshare` 源码 + 交易所官网 + 本机实测）找到**两条本机 200 的席位真源**，
且 `commodity` 适配器要的正是「逐会员持仓变化」：

| 源 | 端点 | 本机实测（2026-12-20） |
|---|---|---|
| 新浪龙虎榜 | `GET https://vip.stock.finance.sina.com.cn/q/view/vFutures_Positions_cjcc.php?t_breed={合约}&t_date=YYYY-MM-DD` | **200**（57 KB，GBK HTML；三张表：成交量 / 多单持仓 / 空单持仓，各 20 行 + 「合计」行；列为 名次 / 会员简称 / 持仓量 / 比上交易增减） |
| SHFE 持仓排名 | `GET https://www.shfe.com.cn/data/tradedata/future/dailydata/pm{YYYYMMDD}.dat`（UA 用老式 MSIE） | **200**（478 KB JSON：`{"o_msg":"查询成功","o_cursor":[…]}`；`CJ1`=成交量、`CJ2`=买单量、`CJ3`=卖单量，`*_CHG` 为增减；`INSTRUMENTID` 形如 `cu2701` / `cuall`） |

调研同时确认（不在本卡范围）：**东财 datacenter 没有期货持仓排名报表**（6 个 `RPT_FUTU_*` 候选名全部
`code 9501 报表配置不存在`）；**DCE 瑞数反爬**（`memberDealPosi/batchDownload` 412，akshare 也带
`DceBlockedError`）；CZCE 排名是 `FutureDataHolding.xlsx`（本机 200，但需 xlsx 解析——另卡）。

## 1. 目标

1. 新增 `services/sources/sina_positions.py`：解析龙虎榜 HTML 三张表 → 归一化 `seats[]`；只做取数，不改适配器；
2. 新增 `services/sources/shfe.py`：`pm{date}.dat` → **同一 `seats[]` 形状**（两源互为兜底 / 交叉校验）；
3. 把两源实测（status/bytes）写进 §7，并**回填修订卡 9-21 §7**（追加 §8 修订记录 + 重生成 9-21 证据）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sources/sina_positions.py`（新）：`DEFAULT_URL` / `HEADERS` /
  `SIDES`（成交量 / 多单持仓 / 空单持仓）/ `PositionRow` / `parse_tables(html)` /
  `seats_from_tables(tables, *, contract, trade_date)` / `SinaPositionsClient(transport).fetch(contract, date)`；
- [ ] `src/structure_sentinel/services/sources/shfe.py`（新）：`RANK_URL` / `HEADERS` / `RankRow` /
  `parse_rank(payload)` / `seats_from_rows(rows, *, contract, trade_date)` /
  `ShfeClient(transport).fetch_rank(contract, date)`；
- [ ] `tests/test_sources_sina_positions.py`（新）、`tests/test_sources_shfe.py`（新）；
- [ ] `scripts/mutmut_scope.py`：新增 `batch54`（两源 + 两测试）；
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-23 行 + **卡 9-21 追加 §8 修订记录，并重生成
  `docs/evidence/card-9-21-commodity-source-probe.md`**。

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改** `services/adapters/commodity.py`、`services/sources/eastmoney.py`、`services/sources/exchange.py`
  （两个 `.example.test` 占位仍在；接线与规则源另卡）；
- [ ] 不改 `engine/**`、`models/**`、`services/thresholds.py`、`pyproject.toml` / `uv.lock`；
- [ ] 不做 DCE（412）/ CZCE `FutureDataHolding.xlsx`（xlsx 解析另卡）/ 东财席位；
- [ ] 不引新依赖（HTML 用 stdlib `html.parser`；**禁 pandas / bs4**）；不做定时 / 落盘 / 缓存。

## 4. 裁决 (Constraints)

- **D1｜新浪口径**：`DEFAULT_URL` + `t_breed={合约}`（如 `RB2701`）+ `t_date=YYYY-MM-DD`；头带
  `Referer: https://finance.sina.com.cn/futuremarket/` 与浏览器 UA；页面 **GBK**（走 `HttpTextTransport.get_text`，
  由 httpx 按响应头 charset 解码）；**按表头列名定位**（`名次` / `会员简称` / `成交量|多单持仓|空单持仓` / `比上交易增减`），
  **不按列下标硬编码**；`合计` 行跳过（不是会员）；
- **D2｜SHFE 口径**：`RANK_URL`（`https://www.shfe.com.cn/data/tradedata/future/dailydata/pm{date}.dat`）；
  头 `User-Agent: Mozilla/4.0 (compatible; MSIE 5.5; Windows NT)`；响应 `o_cursor` 必须是数组；
  **只取 `INSTRUMENTID == contract` 的行（实测 `INSTRUMENTID` 是**小写** `rb2701` ⇒ 大小写不敏感匹配）**；
  **必须跳过两类汇总行**：`RANK <= 0` 的会员类别合计行（`PARTICIPANTID*` 是「期货公司会员/…」类别名），
  以及**会员简称为空的汇总行**（2026-12-20 实测 `rb2701` 的合计行 `RANK=999`、`PARTICIPANTABBR1..3` 全空、
  `CJ1/CJ2/CJ3` 是前 20 名合计）——只保留 `RANK ≥ 1` 且会员简称非空的行；`CJ2/CJ2_CHG` = 买单量 / 增减、
  `CJ3/CJ3_CHG` = 卖单量 / 增减，会员简称取 `PARTICIPANTABBR2` / `PARTICIPANTABBR3`；
- **D3｜统一输出形状（两源一致）**：
  `{"symbol": contract, "trade_date": "YYYYMMDD", "seats": [{"name": str, "net_long_change": float, "net_short_change": float, "top_share": None}]}`
  —— 与 `services/sources/eastmoney.py` 的 `data.symbol / data.trade_date / data.seats[]` 同形（后续接线可直接换占位客户端）；
  成员按 `name` **取并集**，只在一侧出现的成员另一侧记 `0.0`；**docstring 必须写明口径**：
  聚合的是「前 20 名会员的合计变化」，不是全市场；`top_share` 一律 `None`（不猜份额）；
- **D4｜入参校验**：`contract` 必须匹配 `^[A-Za-z]{1,2}\d{4}$`（如 `RB2701`）、`date` 必须 `YYYYMMDD`
  → 否则 `SnapshotValidationError`（**不请求网络**）；新浪内部换算 `YYYY-MM-DD`；
- **D5｜错误不静默**：坏 HTML / 缺表 / 缺列 / 非数字 / 坏 JSON / `o_cursor` 非数组 / HTTP 失败 → `DataSourceError`
  （`where` 前缀 `sina_positions.…` / `shfe.…`）；解析出 **0 行 → `DataSourceError`**（「席位数据为空」，不返回空对象）；
- **D6｜不缓存、不落盘、不循环抓取**（新浪注明「采集速度易封 IP」：一次调用只发一次请求）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 两源单测通过 <!-- check: uv run pytest tests/test_sources_sina_positions.py tests/test_sources_shfe.py -q --no-cov -->
- [x] 真实读数写入本卡 §7（两源各一次 200） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-23-commodity-seat-sources.md').read_text(encoding='utf-8'); sys.exit(0 if t.count('status=200') >= 2 and 'sina_positions' in t and 'shfe' in t else 1)" -->
- [x] 适配器与两个占位源未触碰 <!-- check: git diff --quiet -- src/structure_sentinel/services/adapters/commodity.py src/structure_sentinel/services/sources/eastmoney.py src/structure_sentinel/services/sources/exchange.py -->
- [x] 引擎 / 模型 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] 卡 9-21 已修订且证据新鲜 <!-- check: uv run python scripts/card_check.py --card docs/task-cards/card-9-21-commodity-source-probe.md --evidence-only -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch54`：survived = 0（或全部等价并逐条记录；变异不写 `check`，按惯例不勾）

## 6. 回退方案

删 `services/sources/sina_positions.py`、`services/sources/shfe.py` 与两个测试文件；`mutmut_scope.py` 去 `batch54`；
`docs/task-cards/README.md` 去 9-23 行；卡 9-21 的 §8 修订可一并回退（回退后须重生成其证据）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `src/structure_sentinel/services/sources/sina_positions.py`（新）：`DEFAULT_URL` / `HEADERS` / `SIDES`（成交量 /
  多单持仓 / 空单持仓）/ `PositionRow` / `RankTable` / `parse_tables`（stdlib `html.parser` 收表 → **按表头列名定位**，
  跳过 `合计` 行）/ `seats_from_tables`（会员并集、缺席记 `0.0`、`top_share=None`）/
  `SinaPositionsClient(transport).fetch(contract, trade_date)`；
- `src/structure_sentinel/services/sources/shfe.py`（新）：`RANK_URL` / `HEADERS`（老式 MSIE UA）/ `RankRow` /
  `parse_rank`（**只取 `INSTRUMENTID` 大小写不敏感等于合约** 的行；跳过 `RANK <= 0` 与**会员简称为空**的汇总行）/
  `seats_from_rows` / `ShfeClient(transport).fetch_rank(contract, trade_date)`；
- 测试：`tests/test_sources_sina_positions.py`（**25 例**）、`tests/test_sources_shfe.py`（**35 例**）；
- `scripts/mutmut_scope.py`：新增 `batch54`（两源 + 两测试）；
- 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-23 行 + **卡 9-21 追加 §8 修订记录**（其证据已重生成）。

### 7.2 实现期修正（来自真机实测）

1. **新浪表头逐字**：增减列实际叫 `` 比上交易增减 ``（不是「比上交易日增减」）；`会员简称` / `名次` 命中 → 按列名解析 ✅；
2. **SHFE 有两类汇总行**（D2 原只写 `RANK <= 0`）：2026-12-20 实测 `rb2701` 的**合计行 `RANK=999`、`PARTICIPANTABBR1..3`
   全空**（`CJ1/CJ2/CJ3` = 前 20 名合计）→ 跳过条件扩为「`RANK <= 0` **或** 会员简称为空」；
3. **SHFE `INSTRUMENTID` 是小写**（`rb2701`）→ 匹配改为大小写不敏感（输出 `symbol` 仍用输入的大写）。

### 7.3 真实读数与交叉验证（2026-12-20 09:4xZ，合约 `RB2701` / 交易日 `20261218`）

| 源 | status | 耗时 | bytes | seats |
|---|---|---|---|---|
| `sina_positions`（`vFutures_Positions_cjcc.php`） | status=200 | 417 ms | 57,787 | 29 |
| `shfe`（`pm20261218.dat`） | status=200 | 601 ms | 478,335 | 29 |

- **两源各 29 条、排序后前 3 条的 `net_long_change / net_short_change` 逐字相同**：
  `-2075.0 / 0.0`、`-2569.0 / 586.0`、`-303.0 / -1415.0` ⇒ 交叉校验通过（不同数据商同一原始披露）；
- 口径：前 20 名会员的**合计变化**（不是全市场）；`top_share` 恒 `None`；输出形状与 `eastmoney.py` 占位源同形
  （`symbol / trade_date / seats[]`），后续接线可直接替换。

### 7.4 验证数据

- 子集：`uv run pytest tests/test_sources_sina_positions.py tests/test_sources_shfe.py -q --no-cov` → **60 passed**；
- 全量：`uv run pytest -q --cov-report=json` → **3512 passed / 99.61%**（分支覆盖门槛 97%）；
  `services/sources/sina_positions.py` **99%**（156 stmts / 54 branches）、`services/sources/shfe.py` **100%**（97 stmts / 30 branches）；
- `uv run ruff check .` → All checks passed；`uv run ruff format --check .` → 443 files already formatted；
  `uv run mypy .` → Success: no issues found in 261 source files；
  `uv run lint-imports` → 116 files / 369 dependencies / 11 contracts kept / 0 broken；
  `scripts/coverage_guard.py`（逐文件 ≥90%）与 `scripts/diff_coverage.py`（改动行 ≥95%）均退出码 0。

### 7.5 变异 `batch54`（`sina_positions.py` + `shfe.py`）

- **首轮**：**436 变异体 / 410 killed / survived = 26**（**全是测试缺口，无等价**）：
  - 解析器边界：孤立文本 / 孤立 `<td>` / 多余 `</table>` / 双 `</td>` / 行外 `<td>` / 单元格内联标签 `<b>` /
    单元格内空白 / 表头不在首行 / `合计` 行之后的会员行 / 缺 `会员简称` 的杂表 → 补 7 条用例；
  - `_side_of`、`_to_rank_table`、`_rows_from` 的 `continue`→`break`、`or`→`and`、`and`→`or` 等价变形 → 同上用例覆盖；
  - 少 `1` 个表 vs 少 `2` 个表的提示文案（`、` 连接符）→ 补 `missing_two_sides_lists_both` 逐字断言；
  - SHFE：**只空一侧**的汇总行（长非空/短空 等 4 组）、会员简称为 `None`、重复会员累加、`CJ3_CHG` 的 where 路径；
  - `SnapshotValidationError.detail` 逐字（contract / date）、`trade_date` 回填。
- **复跑**（清 `mutants/`）：**436 变异体 / 436 killed / survived = 0**。

结论：本卡新代码**非等价幸存 = 0**。
