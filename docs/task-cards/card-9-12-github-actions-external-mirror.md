# 卡 9-12 · GitHub Actions 代取外网源（Nasdaq API 探测 + `data/nasdaq` 镜像分支）

- **状态**：🚧 进行中（2026-12-19，已批准）
- **前置**：8-16（FINRA 镜像工作流先例：runner 取数 → 孤儿数据分支 → 本机读 raw）
- **预估**：0.5d（只加工作流 + 卡；**零 `src/` 改动**）

## 0. 问题

剩余缺口里有一类**本机访问不到、但 GitHub 托管 runner（美国）能到**的外网源：

| 源 | 本机实测 | 为什么值得曲线 |
|---|---|---|
| `api.nasdaq.com`（screener / analyst / quote） | **ReadTimeout**（卡 8-4 已记录） | Nasdaq 有 **analyst target price**、**earnings forecast**（→ `FundamentalAnchor` 的盈利修正/目标分歧候选）与 screener（市值/交易所） |
| Yahoo Finance（`query2.finance.yahoo.com`） | **403**（地区拦截） | 券商目标价、earningsTrend |
| `spglobal.com`（S&P 指数公告） | 403 | 指数调整（PASSIVE_FLOW 前瞻窗口） |

8-16 已有成熟先例：**GitHub Actions 取数 → 推到独立孤儿数据分支 → 本机从 raw.githubusercontent 读回**（`data/finra`）。
本卡把这套“曲线”复制到 Nasdaq（先探测 + 落盘原始 JSON，供后续解析卡用）。

## 1. 目标

1. 新增 `.github/workflows/nasdaq-mirror.yml`：
   - 触发：`push`（本工作流/脚本改动时，便于分支内自测）+ `workflow_dispatch` + `schedule`（工作日）；
   - runner 上用 `curl` 抓 4 类候选端点（**带浏览器 UA + `Accept: application/json` + `Referer`/`Origin`**）：
     - `api.nasdaq.com/api/screener/stocks?...&sortColumn=marketCap&sortOrder=desc`（Top 市值）
     - `api.nasdaq.com/api/analyst/{SYM}/targetprice`
     - `api.nasdaq.com/api/analyst/{SYM}/earnings-forecast`
     - `api.nasdaq.com/api/quote/{SYM}/summary?assetclass=stocks`
     以及一条 Yahoo `quoteSummary`（`earningsTrend`）作对照；
   - 每类把 **HTTP 状态码 + 响应体** 写到 `mirror/...`，汇总 `manifest.json`；
   - 把结果推到孤儿分支 `data/nasdaq`（`HEAD:data/nasdaq`，force）。
2. 提交/推送后（本分支 push 即触发）实际跑一次 → 从 `data/nasdaq` 分支读回，确认哪些端点/字段可用（写入卡 §7）。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `.github/workflows/nasdaq-mirror.yml`
- [ ] 文档：`docs/task-cards/README.md` 9-12 行；本卡 + 证据

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改 `src/**`**（本卡只探测/镜像；解析与接入另卡）
- [ ] 不改 `data/**`、不改 `pyproject.toml` / `uv.lock`
- [ ] 不新增依赖（runner 只用 `curl` / `python3` 标准库）
- [ ] 不把任何 key/凭证写进工作流

## 4. 裁决 (Constraints)

- **D1｜只读公开端点**：不加任何 token；不绕过登录
- **D2｜原始落盘**：响应体原样保存（失败也保存错误/状态码），解析留给后续卡（先看字段再写解析器）
- **D3｜孤儿数据分支**：与 8-16 一致（`data/nasdaq` 不污染 main / 不触发 CI）
- **D4｜诚实标注**：`schedule`/`workflow_dispatch` 只在默认分支生效（8-16 先例）；本卡用 `push` 触发来验证一次

## 5. 验收标准 (Acceptance Criteria)

- [x] 工作流文件含 Nasdaq 候选端点与浏览器请求头 <!-- check: uv run python -c "import pathlib; t=pathlib.Path('.github/workflows/nasdaq-mirror.yml').read_text(encoding='utf-8'); assert 'api.nasdaq.com' in t and 'User-Agent' in t and 'data/nasdaq' in t" -->
- [x] `src/` 与依赖零改动 <!-- check: git diff --quiet -- src/ pyproject.toml uv.lock -->
- [x] 注册表仍 18 <!-- check: uv run python -c "from structure_sentinel.services.adapters import available_instruments as a; assert len(a())==18, a()" -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过 <!-- check: uv run pytest -q -->
- [ ] 变异：不适用（不改代码）

## 6. 回退方案

删 `.github/workflows/nasdaq-mirror.yml`、本卡与证据；远端 `data/nasdaq` 分支可留可删（与本卡外代码无关）。

## 7. 修订记录与验收数据（实现期）

（实施时填写）
