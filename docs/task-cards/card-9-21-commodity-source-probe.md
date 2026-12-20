# 卡 9-21 · 商品期货真源探测（实时报价 / 席位 / 仓单 / 多月份合约）

- **状态**：📝 待批准（2026-12-20；只出卡不写业务代码——等回复「批准」）
- **前置**：9-13（新浪商品日线；当时记录：上期所 SSL 失败、大商所 412、东财期货 `RemoteDisconnected`）、9-16（探测卡先例）
- **预估**：0.5d

## 0. 背景

9-17 的样例里商品 `rebar`/`soybean_meal` 全 `ERROR`，根因是 `commodity` 适配器的两个源仍是占位：

- `services/sources/exchange.py` → `https://exchange.example.test`（`last`/`high`/`low`、`term_structure`、`rules`）；
- `services/sources/eastmoney.py` → `https://eastmoney.example.test`（龙虎榜席位：`seats[].net_long_change` / `net_short_change` / `top_share`）。

`commodity._zones` / `_capital` / `_seat_totals` **要求席位非空**（`seats` 缺 → `SnapshotValidationError`），所以商品十层要跑通，
**报价与席位两路都必须有真源**（或改降级口径——那是另卡）。用户同时要「供给/需求端」信息（期限结构、库存/仓单）——现在都没有。

## 1. 目标

新增 `scripts/probe_commodity_sources.py`：对下列候选源各发**一次** GET（timeout 12s、不重试、记录 `status`/`elapsed_ms`/`bytes`/`head`），
输出 JSON + 文本摘要，并把结论写入本卡 §7，作为后续「接入卡」的依据（本卡**不改适配器**）：

| 候选 | 用途 |
|---|---|
| 新浪实时 quote `hq.sinajs.cn/list=RB0,M0`（带 Referer；GBK） | 最新价 / 高 / 低 / 成交量；9-13 探测过 200，**字段形状待实测** |
| 东财期货**席位/持仓排名**候选端点 | 龙虎榜 `net_long_change`/`net_short_change`（替代 `eastmoney.example.test`） |
| 上期所 / 大商所 / 郑商所 官网持仓排名页（如 SHFE `www.shfe.com.cn`、DCE `www.dce.com.cn`） | 席位兜底源；本地不可达时看 runner 是否可达 |
| 交易所**仓单/库存日报**（SHFE/DCE/CZCE） | 用户要的「供给端」 |
| 新浪期货**多月份合约列表/报价**（如 `RB2605` 等） | 期限结构（近远月价差） |
| 东财期货日线 `push2his`（`secid=113.rbm`/`114.mm`） | 现状已知 `RemoteDisconnected`（9-13）——复测一次作对照 |

## 2. 修改范围 (In-Scope)

- [ ] `scripts/probe_commodity_sources.py`（新）：`PROBES`（上述 6 类、可多 URL）、`probe_one`、`main(argv, *, getter=…, clock=…)`、`--out`
- [ ] `tests/test_probe_commodity_sources.py`（新）：注入 fake getter（200 / 4xx / 超时 / DNS 错）→ JSON 形状、`ERR:` 文案、head 截断、退出码
- [ ] 文档：本卡 + `docs/evidence/card-9-21-commodity-source-probe.md` + `docs/task-cards/README.md` 9-21 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改 `src/**`**（不改 `commodity.py`、不改 `exchange.py`/`eastmoney.py`；不接真源——接入是下一张卡）
- [ ] 不改 `scripts/watchlist_report.py` / `scripts/commodity_universe.py`；不做定时/提醒（9-22）
- [ ] 不提交探测产物到 main；不落盘/不打印任何密钥（本卡探测均为公开端点，无 key）

## 4. 裁决 (Constraints)

- **D1｜探测口径同 9-16**：每项一次 GET、`timeout=12s`、不重试、跟随重定向；`status` 记 HTTP 码或 `ERR:<异常类名>`；
  `elapsed_ms` 整数毫秒；`bytes` 响应体字节；`head` = 去空白后前 80 字（`errors="replace"`）；**不落全文**；
- **D2｜GBK 也要能看**：新浪 `hq.sinajs.cn` 是 GBK —— `head` 解码尝试 `utf-8` 失败后回退 `gb18030`（只影响 head，不影响状态码）；
- **D3｜退出码**：`0` 探测完成（个别失败也算）；`1` 全部条目失败；`2` 参数非法；
- **D4｜结论入卡**：§7 逐源写 `status`/`elapsed_ms`/`bytes` 与「该源能否支撑哪一层（quote / 席位 / 期限结构 / 库存）」；
  可达的记为「可接入」，不可达的记为「BLOCKED（原因）」，**不猜**；
- **D5｜本机 vs runner**：若结论分歧（如交易所站点本机 SSL 失败），§7 同时记两处结论并注明（与 9-16 对照）。

## 5. 验收标准 (Acceptance Criteria)

- [ ] 探测脚本单测通过 <!-- check: uv run pytest tests/test_probe_commodity_sources.py -q --no-cov -->
- [ ] 脚本 `--help` 可用 <!-- check: uv run python scripts/probe_commodity_sources.py --help -->
- [ ] `src/**` 与依赖零改动 <!-- check: git diff --quiet -- src/ pyproject.toml uv.lock -->
- [ ] Lint 0 error <!-- check: uv run ruff check . -->
- [ ] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [ ] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 6 类源的探测结论写入本卡 §7（每源带 elapsed_ms） <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-21-commodity-source-probe.md').read_text(encoding='utf-8'); need=('sina_quote','eastmoney_seats','exchange_rank','warehouse_receipt','multi_month','eastmoney_kline'); sys.exit(0 if all(k in t for k in need) and t.count('elapsed_ms=') >= 6 else 1)" -->

> 本卡只加探测脚本 + 文档、无 `src/` 新模块 ⇒ 不设 mutmut 批次。

## 6. 回退方案

删 `scripts/probe_commodity_sources.py`、`tests/test_probe_commodity_sources.py`；`docs/task-cards/README.md` 去 9-21 行。
