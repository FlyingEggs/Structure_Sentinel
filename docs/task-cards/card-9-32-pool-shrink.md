# 卡 9-32 · 品种池缩容（crypto 10 + **us 50** + commodity 20 = 80）

- **状态**：🚧 进行中（2026-12-22 已批准；池缩容 80 已落地，§7 容量实测发现「80 品种概览需 ≥4096 token」→ 待拍板）
- **前置**：9-29（池注册表，`DEFAULT_US_TOP=200`）、9-30（packets）、9-31（概览层容量边界，卡 §8.2-1）
- **预估**：0.5d

## 0. 背景（用户 2026-12-22 拍板）

> 用户 2026-12-22 二次确认：**「只改美股的数量，其他不变」** → 只动 `DEFAULT_US_TOP`（200 → 50）；
> `DEFAULT_CRYPTO_TOP=10`、`DEFAULT_COMMODITY_TOP=20`、商品筛选门槛/排序键（9-19 口径）**一概不动**。

卡 9-31 真实一轮暴露：**概览层 230 品种的输出被 `max_tokens=2048` 截断**（`finish_reason=length` → 概览层记 `error`）。
用户拍板：**美股限制到前 50**（币圈前 10 本来就不多，保持不变），**商品期货 20 个（持仓量 + 成交量大的）**。
→ 池规模 230 → **80**，概览层 80 条输出可以装进 2048 token（D1 的 `max_tokens` 与三层结构**不动**）。

## 1. 目标

1. `pool_registry.DEFAULT_US_TOP`：**200 → 50**（`DEFAULT_CRYPTO_TOP=10`、`DEFAULT_COMMODITY_TOP=20` 不变）；
   `POOL_NOTES` / 模块 docstring / `scripts/build_pool.py` docstring 文案同步「crypto 10 + us 50 + commodity 20」；
2. 真网重建 `data/pools/watchlist.json`（入库）→ 期望 **80 = 10 / 50 / 20**，报告落
   `docs/reports/card-9-32-pool-2026-12-22.md`；
3. 清 `data/packets/` 后重出包（本地，不联网）→ `written=80`；`ai_report.py --dry-run --json` 复核
   `packets=80` + `overview_bytes`（读数写进本卡 §7）；
4. 单测 pin `DEFAULT_US_TOP == 50`；复跑变异 `batch60`（`pool_registry.py`）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/pool_registry.py`：`DEFAULT_US_TOP` 200 → 50；`POOL_NOTES` + 模块 docstring 文案
- [ ] `scripts/build_pool.py`：仅 docstring 第一行（`crypto 10 + us 200` → `us 50`）
- [ ] `tests/test_services_pool_registry.py`：pin `DEFAULT_US_TOP == 50`（+ 渲染用例里的 `requested` 数字改用常量）
- [ ] `data/pools/watchlist.json`：真网重建入库（10 / 50 / 20）
- [ ] `docs/reports/card-9-32-pool-2026-12-22.md`（新，`build_pool.py --report` 产出）
- [ ] 文档：本卡 + 证据 + `docs/task-cards/README.md` 9-32 行

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改加密 / 商品的筛选逻辑与门槛**：`commodity_universe.py`、`sources/crypto_universe.py`、`sources/eastmoney_us.py` 零改动
      （商品仍是 9-19 口径：20 日均 OI ≥ 10 万 **且** 均量 ≥ 10 万 → 按均 OI 降序 Top-20）
- [ ] **不改 9-28 / 9-30 / 9-31 交付物**：`bars_pool.py` / `bars_provider.py` / `market_packet.py` /
      `batch_bars.py` / `build_packets.py` / `ai_narrative.py` / `ai_report.py` / `sources/deepseek.py`（只**跑**它们的脚本）
- [ ] **不改 9-31 的 D1 / 三层结构**（`max_tokens=2048`、概览 1 + 重点按资产 + 跨品种 1）——容量问题用**缩池**解决，不改规格
- [ ] 不改 `engine/**`、`models/**`、`services/adapters/**`、`services/thresholds.py`、`pyproject.toml`、`uv.lock`
- [ ] 不删 `data/bars/` 既有 3 份缓存；**不重抓 80 品种日线**（9-28 `batch_bars` 按需跑，不在本卡）
- [ ] 不改 9-17 注册表 / `watchlist_report.py` / 邮件（那是卡 9-33 的事）

## 4. 裁决 (Constraints)

- **D1｜只改默认值**：`DEFAULT_US_TOP = 50`；`--us-top` 参数能力保留（临时覆盖用），退出码语义沿用 9-29（0 成功 / 1 全空 / 2 参数非法）。
- **D2｜池规模验收**：`crypto=10`、`us=50`、`commodity=20`；若商品源当日失败导致 `< 20`，**如实记录 failures 与缺口**（改卡再谈，不静默降级）。
- **D3｜容量复核**：`ai_report.py --dry-run --json` 读出 `packets=80` 与 `overview_bytes`、`focus_calls`，写进本卡 §7；
  若本机有 `DEEPSEEK_API_KEY`，**可**补一轮真实 `--max-symbols 80` 验证（无 key 则如实标注「未实测，等下次有 key」）。
- **D4｜重出包前清目录**：删 `data/packets/**`（gitignore）再跑 `build_packets.py`，避免被裁掉的 150 份 US packet 残留。
- **D5｜零改动红线**：见 §3；`git diff --quiet` 断言。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_services_pool_registry.py tests/test_build_pool.py tests/test_build_packets.py tests/test_ai_report.py -q --no-cov -->
- [x] 默认值 pin 为 50 <!-- check: uv run python -c "import sys; from structure_sentinel.services.pool_registry import DEFAULT_COMMODITY_TOP, DEFAULT_CRYPTO_TOP, DEFAULT_US_TOP; sys.exit(0 if (DEFAULT_CRYPTO_TOP, DEFAULT_US_TOP, DEFAULT_COMMODITY_TOP) == (10, 50, 20) else 1)" -->
- [x] 真实池入库为 10 / 50 / 20 且通过 9-28 契约 <!-- check: uv run python -c "import json,pathlib,sys; from structure_sentinel.services.bars_pool import parse_pool; p=json.loads(pathlib.Path('data/pools/watchlist.json').read_text(encoding='utf-8')); a=p['assets']; ok=len(a['crypto'])==10 and len(a['us'])==50 and len(a['commodity'])==20 and len(parse_pool(p))==80; sys.exit(0 if ok else 1)" -->
- [x] 重出包为 80 份（`build_packets --dry-run --json` 的 manifest：`pool_size=80`、`written=80`；`data/packets/` 不入库，故走 dry-run） <!-- check: uv run python -c "import json,subprocess,sys; r=subprocess.run([sys.executable,'scripts/build_packets.py','--dry-run','--json'],capture_output=True,text=True,encoding='utf-8'); m=json.loads(r.stdout); sys.exit(0 if m['pool_size']==80 and m['written']==80 else 1)" -->
- [x] `--mode full --dry-run` 复核概览容量（packets=80 且字节数已记录；9-34 起默认 `focus` 不再产概览字节 → 显式 `--mode full` 复核 9-31/9-32 的概览口径） <!-- check: uv run python -c "import json,pathlib,subprocess,sys; r=subprocess.run([sys.executable,'scripts/ai_report.py','--mode','full','--dry-run','--json'],capture_output=True,text=True,encoding='utf-8'); d=json.loads(r.stdout); c=pathlib.Path('docs/task-cards/card-9-32-pool-shrink.md').read_text(encoding='utf-8'); sys.exit(0 if d['packets']==80 and d['overview_bytes']>0 and 'overview_bytes=' in c else 1)" -->
- [x] 9-28 / 9-30 / 9-31 交付物零改动 <!-- check: git diff --quiet -- src/structure_sentinel/services/bars_pool.py src/structure_sentinel/services/bars_provider.py src/structure_sentinel/services/market_packet.py src/structure_sentinel/services/ai_narrative.py src/structure_sentinel/services/sources/deepseek.py scripts/batch_bars.py scripts/build_packets.py scripts/ai_report.py -->
- [x] 引擎 / 模型 / 适配器 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->
- [ ] 变异 `batch60`（`pool_registry.py`）复跑：survived = 0 或逐条记录等价（变异行不写 `check`、按惯例不勾）

## 6. 回退方案

`DEFAULT_US_TOP` 改回 200；`POOL_NOTES` / docstring 回退；`git checkout -- data/pools/watchlist.json` 还原旧池；
删 `docs/reports/card-9-32-pool-2026-12-22.md`；重跑 `build_packets.py` 回到 230 份；README 去 9-32 行。

## 7. 实测读数（2026-12-22 本机）

- **真实池**（真网重建：`uv run python scripts/build_pool.py --report docs/reports/card-9-32-pool-2026-12-22.md`）：
  **crypto=10 · us=50 · commodity=20（合计 80）**；`us skipped=0`、`commodity failures=0`；
  us 前 5 = AAPL / GOOGL / GOOG / MSFT / NVDA；
  commodity 20 = M / RB / HC / MA / TA / SA / FG / V / CF / I / SR / PP / EG / JM / LH / AG / AL / OI / UR / CU。
- **重出包**（清 `data/packets/` 后 `uv run python scripts/build_packets.py`）：`written=80`（manifest `pool_size=80`）。
- **`ai_report.py --dry-run --json`**：`packets=80`、**`overview_bytes=20425`**（原 230 品种 56608 → **-64%**）、
  **`focus_calls=3`**（crypto 2038 / us 1990 / commodity 1985 B）、`summary_bytes=699`。
- **真实一轮**（用户级 `DEEPSEEK_API_KEY`，`--focus-limit 12`，**不带** `--max-symbols`）：`rc=0`；
  重点 3 组 3 条、跨品种 5 条、`problems=0`；**但概览层仍失败**：
  `overview_error = SnapshotValidationError: ai_narrative.reply: 回复不是合法 JSON`。
- **容量实测**（直连 API 逐点量 `finish_reason` / `usage`，prompt = 当前 `build_overview_prompt`）：

| n（概览品种） | max_tokens | finish_reason | completion_tokens | 回复字符 | 结论 |
|---|---|---|---|---|---|
| 20 | 2048 | stop | 816 | 2453 | 完成（9-31 那轮能过就是这条） |
| 40 | 2048 | **length** | 2048 | 5809 | 截断 |
| 60 | 2048 | **length** | 2048 | 6109 | 截断 |
| 80 | 2048 | **length** | 2048 | 6212 | 截断 |
| 80 | 4096 | stop | 4013 | 10726 | 勉强（余量 ~2%） |
| 80 | 6144 | stop | **3289** | 9679 | 完整：`parse_reply` 成功，`validate_overview` 出 **78 条** + 2 条 problem（模型自己把 MA / V 各重复了一次） |

→ **诚实结论**：**缩池到 80 仍然不够**。每条概览项实测 ≈ **41–51 token**（80 × ≈41 = 3289 / ≈51 = 4090），
9-31 D1 的 `max_tokens=2048` 只能装 ~40 条；要覆盖 80 条需 **≥4096（建议 6144 留余量）**，或把概览分批（每批 ≤30 → 3 次调用）。
这属于 9-31 D1 的规格变更，按 9-31 §8.2-1「待拍板」，**未拍板前不动**（本卡只完成池缩容与复核）。

- **变异 `batch60`**（`pool_registry.py`；`mutmut_scope.py --run batch60 --max-children 6` 全量 328 个）：**328 变异体 / 324 killed / survived = 4**；
  4 个全在 `_us_block`（`mutmut_12/14/19/21`）＝**卡 9-29 已记录的同一批等价**，本卡改动（`DEFAULT_US_TOP` 常量 + 文案）**零新增幸存**。

## 8. 修订记录

- 2026-12-22：只改 `DEFAULT_US_TOP`（200 → 50）；`POOL_NOTES` / docstring 文案同步；`DEFAULT_CRYPTO_TOP=10`、
  `DEFAULT_COMMODITY_TOP=20` 与商品门槛/排序键（9-19 口径）**未动**（用户二次确认「只改美股的数量，其他不变」）。
- 发现并登记待办：见 §7 容量实测（**80 品种概览需 ≥4096 token**）；修复方案（提 `max_tokens` 到 6144 或概览分批）等用户拍板。
- 2026-12-23（收尾）：§5「重出包为 80 份」的 check 原读 `data/packets/manifest.json`（gitignore，CI 全新检出上没有，
  一旦本卡转 ✅ 就必红）→ 改为 `scripts/build_packets.py --dry-run --json` 的 manifest 断言（同 `pool_size=80` / `written=80`，
  只读入库的 `data/pools/watchlist.json`，可移植、判据未放宽）。
- 2026-12-23（收尾，**跨卡漂移**）：§5「`--dry-run` 复核概览容量」在 9-34 落地后变红——9-34 把 `ai_report` 默认模式改成
  `focus`（概览层取消、改规则概览表），`--dry-run --json` 不再产 `overview_bytes`。本卡是 9-31/9-32 概览口径的容量复核，
  → check 显式加 `--mode full`（仍可用，实测 `packets=80` / `overview_bytes=20106` / `focus_calls=3`），判据未放宽。
  提醒：`--mode full` 的 80 条概览在 `max_tokens=2048` 下仍会截断（§7 的待拍板项依旧成立）。
