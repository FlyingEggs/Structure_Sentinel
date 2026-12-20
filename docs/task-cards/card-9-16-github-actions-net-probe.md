# 卡 9-16 · GitHub Actions 可达性探测（美国 runner 能不能取到各类数据源）

- **状态**：✅ 已完成（2026-12-20；runner 上 **8/9 通**（唯一失败 = 东财 kline，与 8-4 同因、有腾讯/新浪兜底）；FRED Secrets 在 runner 生效；`tests/test_probe_sources.py` 17 passed；全量 3048 passed / 99.61%；详见 §7.3）
- **前置**：9-12（runner 探测先例：Nasdaq 超时 / Yahoo 429 / stockanalysis 200）、8-16（runner 取数 → 孤儿分支先例）
- **预估**：0.5d

## 0. 背景

「每天自动出全品种日报」打算放在 GitHub Actions（用户 2026-12-20 明确倾向）。但仓库只验证过三件事：
runner 上 `api.nasdaq.com` 超时（curl rc=28，9-12）、Yahoo 429、stockanalysis 200；FINRA CDN 可达（8-16）。
**下面这些源从美国 runner 能不能访问，从来没测过**——而它们决定 9-18 能不能全放在 Actions 上：

| 待探测 | 用途 | 本机（2026-12-20） |
|---|---|---|
| 东财 `push2.eastmoney.com`（排名）/ `push2his.eastmoney.com`（美股日线） | 美股榜单 + 日线第一源 | 可通（kline 曾限流 → 有腾讯/新浪兜底） |
| 腾讯 `web.ifzq.gtimg.cn` | 美股日线第二源 | 可通 |
| 新浪 `stock.finance.sina.com.cn`（美股日线）/ `stock2.finance.sina.com.cn`（期货日线） | 美股第三源 / 商品唯一源 | 可通（RB0 4306 根、M0 ≥5000 根） |
| `cdn.cboe.com`（期权链） | 美股 GEX + IV30 | 可通（NVDA 已验证，需 UA/Referer） |
| `data-api.binance.vision` | 加密日线/1h + volume_profile | 可通（无需 key） |
| `api.coinlore.net` | 加密市值榜（只排名） | 可通 |
| `api.stlouisfed.org` | L0 宏观 + L10 事件日历（**需 secret** `FRED_API_KEY`） | 有 key 时可通（7-1 实测） |

## 1. 目标

1. 新增 `scripts/probe_sources.py`：对固定 9 项清单各发**一次** GET，输出 JSON + 文本摘要
   （`status` / `elapsed_ms` / `bytes` / `head` 前 80 字节），单源失败不影响其他；
2. 新增 `.github/workflows/net-probe.yml`：`push`（限 paths）+ `workflow_dispatch` 触发，
   runner 上跑探测并把 `probe/latest.json` 推到孤儿分支 `data/probe`（8-16 手法）；
3. 把 9 项的真实结论写进本卡 §7 —— 作为卡 9-18（每日定时）的排期依据。

## 2. 修改范围 (In-Scope)

- [ ] `scripts/probe_sources.py`（新）：`PROBES` 清单（9 项）/ `probe_one` / `main(argv, *, getter=…)` / `--out`
- [ ] `tests/test_probe_sources.py`（新）：注入 fake getter（200 / 4xx-5xx / 超时 / 连接错 / 无 key）→
  JSON 形状、`ERR:…` 文案、`head` 截断、`skipped`、退出码
- [ ] `.github/workflows/net-probe.yml`（新）
- [ ] 文档：本卡 + `docs/evidence/card-9-16-github-actions-net-probe.md` + `docs/task-cards/README.md` 9-16 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `src/**`（本卡不新增服务模块；探测脚本只 import 既有 URL 常量 + `httpx`）
- [ ] 不改既有 3 个 workflow（`finra-short-volume.yml` / `nasdaq-mirror.yml` / `mutation.yml`）
- [ ] 不写日报、不接 `schedule`（那是卡 9-18）、不做任何判定/策略
- [ ] 不把探测产物提交到 main（只推孤儿分支）；不打印、不落盘任何密钥

## 4. 裁决 (Constraints)

- **D1｜清单固定 9 项、URL 全部 import 常量**：`eastmoney_rank`（`eastmoney_us.DEFAULT_RANK_URL`）、
  `eastmoney_kline`（`DEFAULT_KLINE_URL`）、`tencent_us`（`tencent_us.DEFAULT_BASE_URL`）、
  `sina_us`（`sina_us.DEFAULT_BASE_URL`）、`sina_futures`（`sina_futures.DEFAULT_HOST`）、
  `cboe_gex`（`gex.DEFAULT_BASE_URL`，带 UA/Referer）、`binance_vision`（`binance.DEFAULT_BASE_URL` +
  `/api/v3/klines?symbol=BTCUSDT&interval=1d&limit=2`）、`coinlore`（`api.coinlore.net/api/tickers/`）、
  `fred`（`fred.DEFAULT_BASE_URL` + `series/observations?series_id=DTWEXBGS&limit=1`）——**禁止手抄 URL**；
- **D2｜统一口径**：`timeout=12s`、**不重试**（`attempts=1`）；`status` 记 HTTP 码（int）或
  `ERR:<异常类名>`；`elapsed_ms` 为整数毫秒；`bytes` 为响应体字节数；`head` = 去空白后前 80 字节
  （`errors="replace"`，换行压成空格）；
- **D3｜密钥零外泄**：`fred` 探测用环境变量 `FRED_API_KEY` 放进 params；输出/日志**只留 head**，
  且 head 之前先剔除 `api_key` 字样与查询串；缺 key → `status="skipped"`、`note="no FRED_API_KEY"`；
- **D4｜退出码**：`0` 探测完成（个别源失败也算完成）；`1` 全部条目失败；`2` 参数非法；
- **D5｜workflow**：`on: push`（`paths: [.github/workflows/net-probe.yml, scripts/probe_sources.py]`，便于分支自测，
  9-12 同款）+ `workflow_dispatch`；`permissions: contents: write`；推 `data/probe` 孤儿分支
  （`probe/latest.json`，提交说明含 UTC 日期）；`env: FRED_API_KEY: ${{ secrets.FRED_API_KEY }}`。

## 5. 验收标准 (Acceptance Criteria)

- [x] 探测脚本单测通过 <!-- check: uv run pytest tests/test_probe_sources.py -q --no-cov -->
- [x] 脚本 `--help` 可用 <!-- check: uv run python scripts/probe_sources.py --help -->
- [x] `src/**` 与依赖零改动 <!-- check: git diff --quiet -- src/ pyproject.toml uv.lock -->
- [x] workflow 含 push/dispatch/孤儿分支/secret 关键项 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('.github/workflows/net-probe.yml').read_text(encoding='utf-8'); need=('push:','workflow_dispatch','data/probe','secrets.FRED_API_KEY','contents: write'); sys.exit(0 if all(k in t for k in need) else 1)" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [x] 9 项探测结论写入本卡 §7 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/task-cards/card-9-16-github-actions-net-probe.md').read_text(encoding='utf-8'); need=('eastmoney_rank','eastmoney_kline','tencent_us','sina_us','sina_futures','cboe_gex','binance_vision','coinlore','fred'); sys.exit(0 if all(k in t for k in need) and 'runner' in t else 1)" -->

> 本卡无 `src/` 新模块 ⇒ 不设 mutmut 批次（按仓库惯例，脚本层不做变异；逻辑由单测覆盖）。

## 6. 回退方案

删 `scripts/probe_sources.py`、`tests/test_probe_sources.py`、`.github/workflows/net-probe.yml`；
`docs/task-cards/README.md` 去 9-16 行；`data/probe` 孤儿分支可删（不影响 main）。

## 7. 修订记录与验收数据（实现期）

### 7.1 改动清单

- `scripts/probe_sources.py`（新）：`Probe` / `ProbeResult` / `HttpGetter` / `httpx_get` / `build_probes`（9 项，URL 全 import
  `services.sources.*` 常量）/ `probe_one` / `probe_all` / `head_text` / `render_text` / `render_json` / `main`；
- `tests/test_probe_sources.py`（新，17 例）：清单与常量一致、200/403/异常、head 截断与密钥抹除、FRED 无 key `skipped`、
  有 key 传参、JSON 往返、文本摘要、退出码、`--out`、`sys.argv` 回退；
- `.github/workflows/net-probe.yml`（新）：`push`（限 paths）+ `workflow_dispatch`、`contents: write`、
  `FRED_API_KEY: ${{ secrets.FRED_API_KEY }}`、推 `data/probe` 孤儿分支（`probe/latest.json`）；
- 文档：本卡 + 证据 + README 9-16 行。

### 7.2 本机基线（2026-12-20 03:2xZ，`uv run python scripts/probe_sources.py`，本机无 FRED key）

| key | status | 备注（本机） |
|---|---|---|
| eastmoney_rank | 200 | 161 B |
| eastmoney_kline | `ERR:RemoteProtocolError` | 复现 8-4 已知「东财 kline IP 级限流」 |
| tencent_us | 200 | 1.7 KB |
| sina_us | 200 | 945 KB（全历史） |
| sina_futures | 200 | 523 KB（RB0 全历史 JSONP） |
| cboe_gex | 200 | 2.4 MB（带 UA/Referer） |
| binance_vision | 200 | 368 B |
| coinlore | 200 | 37 KB |
| fred | `skipped` | `note=no FRED_API_KEY`（本机未设；仓库 Secrets 已设，待 runner 实测） |

### 7.3 runner 结论（2026-12-20T04:28:58Z，run `50580919137` / job `156073689011`，产物在 `data/probe:probe/latest.json`）

| key | status | elapsed_ms | bytes | 备注（runner，ubuntu-latest / 美国） |
|---|---|---|---|---|
| eastmoney_rank | 200 | 2141 | 169 | 东财榜单可通 |
| eastmoney_kline | `ERR:RemoteProtocolError` | 774 | 0 | 与 8-4 已知一致（kline IP 级断连）；8-11 的 auto 链有腾讯/新浪兜底，不阻断 |
| tencent_us | 200 | 2873 | 1699 | 美股日线第二源可通 |
| sina_us | 200 | 1501 | 945723 | 美股日线第三源可通 |
| sina_futures | 200 | 1339 | 522669 | RB0 全历史 JSONP 可通 |
| cboe_gex | 200 | 596 | 2459509 | 期权链可通（带 UA/Referer） |
| binance_vision | 200 | 453 | 368 | 加密日线可通 |
| coinlore | 200 | 458 | 37066 | 加密市值榜可通 |
| fred | 200 | 279 | 372 | **Secrets 的 `FRED_API_KEY` 在 runner 生效**（本机基线里是 `skipped`） |

**结论**：runner 上 **8/9 通**（唯一失败 = 东财 kline，与本机同因、已有兜底）⇒ **GitHub Actions 可以承载每日全品种日报**；
卡 9-18 维持全量 `--instruments`（18 个），不剔除任何资产类；`data/probe` 孤儿分支已建立（`probe/latest.json` 可读）。

