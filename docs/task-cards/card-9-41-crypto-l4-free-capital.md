# 卡 9-41 · 补 L4 数据（加密代理口径接上免费的合约资金面 + 脆弱性，让费率冲突「让程序知道」）

- **状态**：✅ 已完成（2026-12-23；用户 2026-12-23 批准「顺序执行」）
- **前置**：7-2（Binance 合约 funding/OI/taker/多空比 免费源）、7-4（fragility 分位）、9-8 / 9-9（deviation + metrics 归档）、
  9-17（`watchlist_report` 代理口径）、9-39（评级：缺 L4 会被折成 SPECULATIVE）
- **预估**：0.5–1d

## 0. 背景（9-39 的根因在数据侧：`capital` 是**被写死成缺**，不是取不到）

用户 2026-12-23：**BNB 资金费率年化 19.7% 与做空信号严重冲突、ADA 负费率与做空冲突 —— 程序不知道**

代码事实：

| 事实 | 位置 |
|---|---|
| 加密**无 key** 走代理口径：`data_gaps = PROXY_GAPS`（写死 `macro, events, capital, fragility`） | `scripts/watchlist_report.py:85-90` / `:199-200` |
| 代理口径只用 1h K 线 + `volume_profile` 代理，**没接** `CryptoAdapter` 的免费合约资金面 | `scripts/watchlist_report.py::decide_crypto_proxy`（`:162-202`） |
| 免费源其实已在仓里：funding/OI/taker/多空比（卡 7-2）、metrics 归档 decay（9-9）、bars 派生 fragility（7-4/9-8） | `services/sources/binance_futures.py`、`binance_metrics.py`、`services/fragility_metrics.py` |
| `CryptoAdapter.fetch_engine_input()` 本来就会填 `capital`/`fragility`（live 口径） | `services/adapters/btc.py` |

⇒ 代理口径把 `capital` / `fragility` **一律标缺**，于是 9-39 的评级里 4 个 TRADE 全部 `SPECULATIVE`；
接上免费源后，`capital` 有数据 → 评级会如实升到 `LOW/MEDIUM`，且 **L4 会把费率冲突判成 degraded/conflict**（9-14 / 8-14 口径）。

## 1. 目标

1. `scripts/watchlist_report.py::decide_crypto_proxy`：
   - 保留 1h 已收盘 K + `volume_profile` 代理（L3 口径**不变**，仍然 `l3=volume_profile(proxy)`）；
   - **新增**：调 `adapter` 的免费资金面（funding / OI / taker / 多空比 / metrics decay）与 bars 派生 fragility，
     填入 `EngineInput.capital` / `fragility`；
   - `data_gaps` 改为**动态**：成功取到的层不再记缺；失败才记（`capital` / `fragility`），`macro` / `events` 仍缺
     （FRED key 不在本卡范围）；
   - `notes` 文案改为如实：`l3=volume_profile(proxy)` 保留；`capital(L4 未生效)` 只在真的失败时出现；
2. **评级（9-39）自动跟上**（无需改评级代码）：`capital` 有数据 + L3 代理 → `LOW`（或 `MEDIUM`，取决于 fragility）；
3. **可观测**：样例里给出「接入前 vs 接入后」的 `data_gaps` / 评级 / 逐层 L4 文本对照（含 BNB / ADA 的费率读数）；
4. 若 `capital` 的 funding 与方向冲突 → **如实进 L4 的 degraded/conflict 文案**（沿用 8-14 口径，不改阈值）。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/adapters/btc.py`：`CryptoAdapter` **加两个公开方法**（additive，不改既有行为）
  `free_funding()`（= `_funding(None)`）/ `fragility_from(bars)`（= `_fragility(bars)`）——
  避免脚本去碰私有方法（实现期调整，见 §8）
- [ ] `scripts/watchlist_report.py`：`_proxy_gaps`（动态 `data_gaps` / `notes`）+ `proxy_funding` / `proxy_fragility`
  （可注入，`_crypto_adapter` 做 `CryptoAdapter` 类型收窄）+ `decide_crypto_proxy` 接 `funding_fn` / `fragility_fn`
- [ ] `tests/test_watchlist_report.py`：+4 例（`_proxy_gaps` 4 组合 parametrize / 接上成功 / 全失败仍记缺）
- [ ] 样例：`docs/reports/card-9-41-l4-before-after.md`（BNB / ADA 的费率与评级前后）
- [ ] 文档：本卡 + 证据 + README

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改引擎**（`engine/**`、`models/**`、`thresholds.py`）：折扣/弃权在卡 9-40；本卡只补数据
- [ ] 不引 Coinglass（需要 key）；不新增依赖；不抓新品类数据源（沿 7-2 / 9-9 已有客户端）
- [ ] 不改 `services/adapters/**` 的既有行为（实现期只**追加** `CryptoAdapter.free_funding` / `fragility_from`
      两个公开方法，见 §2/§8；适配器其它文件零改动）
- [ ] 不改 L3 代理口径（仍是 `volume_profile`；真实清算热图需 Coinglass，另说）
- [ ] 不改 `macro` / `events`（FRED key 缺失，仍记 gap）；不改 9-31/9-34/9-36 D 交付物
- [ ] 不做实盘、不改 `LiveTrader`

## 4. 裁决 (Constraints)

- **D1｜只在成功时移除 gap**：`capital` 只有在 funding/OI/taker/多空比 **至少一项** 取到时才算「有数据」；
  全失败仍记 `capital`（不假装有）。
- **D2｜L3 口径不变**：`notes` 仍含 `l3=volume_profile(proxy)`（9-39 的 `proxy_l3` 仍为真 → 评级仍 ≥ LOW）。
- **D3｜限流**：复用 7-2/9-9 客户端的 `attempts` / `cache_ttl_s`；单品种失败只影响该品种（不中断批次）。
- **D4｜文案如实**：`notes` 里删除写死的 `capital(L4 未生效)`；改为「`capital=binance_futures`」或「`capital 取数失败`」。
- **D5｜样本必须含冲突案例**：样例需给出 `BNB`（费率为正、信号做空）与 `ADA`（费率为负、信号做空）的 L4 读数，
  并说明 L4 判成什么（一致 / 冲突 / 降级）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 单测通过 <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -->
- [x] 成功路径：`capital` 不在 `data_gaps`；失败路径：`capital` 仍在 `data_gaps` <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -k feeds_free_capital -->
- [x] `fragility` 同理（bars 足够则填，否则记缺） <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -k keeps_gaps_when_free_sources_fail -->
- [x] `macro` / `events` 仍记缺（不改） <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -k proxy_gaps_are_dynamic -->
- [x] 样例含 BNB / ADA 的费率读数与前后评级对照 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-41-l4-before-after.md').read_text(encoding='utf-8'); sys.exit(0 if 'bnb' in t and 'ada' in t and 'funding' in t else 1)" -->
- [x] 引擎 / 模型 / 阈值零改动（**适配器仅 +2 公开方法**，见 §2/§8） <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/thresholds.py -->
- [x] 依赖零改动 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

`decide_crypto_proxy` 回到 `data_gaps=PROXY_GAPS` 写死口径；删样例；README 去 9-41 行。

## 7. 读数（2026-12-23 本机，真实取数无 key）

`uv run python scripts/watchlist_report.py --instruments bnb,ada --workers 1 --out-json <tmp>/bnb_ada.json`（产物时间 `2026-12-23T10:46:08Z`）：

| 项 | 接入前（9-39 时） | 接入后（本卡） |
|---|---|---|
| `data_gaps` | `macro, events, capital, fragility` | **`macro, events`** |
| `notes` | `… + capital(L4 未生效) + …` | `… + **capital=binance_futures** + …` |
| `layer_4_capital` | `NO_FLOW` | **`conflict`**（bnb / ada 都是） |
| `layer_3_6_fragility` | `SKIPPED\|NO_INPUT` | bnb `STABLE x1.00` / ada `FRAGILE_DECAY x1.00` |
| 9-39 评级 | `SPECULATIVE`（0/3，×0.30） | **`LOW`**（2/3，缺 `L3 代理`，×0.45，建议「降半仓候选」） |
| 引擎 `decision` | （9-39 时 4 个 TRADE） | `WAIT_CONFIRMATION` / `L6_NOT_CONFIRMED`（L6 量能未过） |

- **费率冲突「让程序知道」**：`layer_4_capital = conflict`（8-14 口径，未改阈值）+ `layer_5_alerts`（bnb 4 / ada 2）。
- 单测 +4 例；样例 `docs/reports/card-9-41-l4-before-after.md`。
- 门禁：ruff / format / mypy / lint-imports **0**；全量 **4439 passed**；分支覆盖 **99.57%**；逐文件 126/126；改动行 0。
- 遗留：`macro` / `events` 仍缺（无 `FRED_API_KEY`）；L3 仍 `volume_profile` 代理。

## 8. 修订记录

- 2026-12-23 立项（用户批准开卡）：9-39 只让「缺 L4」可见，本卡让它**不再缺**。
- 2026-12-23 实现期调整：① 给 `CryptoAdapter` 加 **2 个公开方法**（`free_funding` / `fragility_from`，additive），
  脚本不碰私有 `_funding` / `_fragility`；② `PROXY_GAPS` / `PROXY_NOTES` 拆成 `PROXY_GAP_HEAD` + 4 个文案常量
  （`_proxy_gaps` 按取数结果拼装）；③ `proxy_funding` / `proxy_fragility` 用 `_crypto_adapter` 做 `CryptoAdapter`
  类型收窄（mypy）；④ `decide_crypto_proxy` 增可注入的 `funding_fn` / `fragility_fn`（单测离线）。
- 2026-12-23 观测：接入后 bnb / ada 由 `TRADE(SPECULATIVE)` 变为 `WAIT_CONFIRMATION / L6_NOT_CONFIRMED`——
  原因不是本卡改判定，而是 **L4 有数据后评级升到 LOW（不再触发 9-40 的 SPECULATIVE 弃权）**，但 L6 量能确认本身没过。
