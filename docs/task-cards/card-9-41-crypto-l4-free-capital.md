# 卡 9-41 · 补 L4 数据（加密代理口径接上免费的合约资金面 + 脆弱性，让费率冲突「让程序知道」）

- **状态**：📝 待批准（用户 2026-12-23 随 9-39 一并开卡）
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

- [ ] `scripts/watchlist_report.py`：`decide_crypto_proxy` 接 `capital` / `fragility` + 动态 `data_gaps` / `notes`
- [ ] `tests/test_watchlist_report.py`：接上/失败两条路径（`data_gaps` 动态、`notes` 文案、L4 文本进 `reasoning`）
- [ ] 样例：`docs/reports/card-9-41-l4-before-after.md`（BNB / ADA / ETH / SOL 的费率与评级前后）
- [ ] 文档：本卡 + 证据 + README

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] **不改引擎**（`engine/**`、`models/**`、`thresholds.py`）：折扣/弃权在卡 9-40；本卡只补数据
- [ ] 不引 Coinglass（需要 key）；不新增依赖；不抓新品类数据源（沿 7-2 / 9-9 已有客户端）
- [ ] 不改 `services/adapters/**`（`CryptoAdapter` 已具备该能力；只在其上「读」）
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

- [ ] 单测通过 <!-- check: uv run pytest tests/test_watchlist_report.py -q --no-cov -->
- [ ] 成功路径：`capital` 不在 `data_gaps`；失败路径：`capital` 仍在 `data_gaps`
- [ ] `fragility` 同理（bars 足够则填，否则记缺）
- [ ] `macro` / `events` 仍记缺（不改）
- [ ] 样例含 BNB / ADA 的费率读数与前后评级对照
- [ ] 引擎 / 模型 / 适配器 / 阈值零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/thresholds.py -->
- [ ] 依赖零改动 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->
- [ ] Lint 0 error <!-- check: uv run ruff check . -->
- [ ] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [ ] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

`decide_crypto_proxy` 回到 `data_gaps=PROXY_GAPS` 写死口径；删样例；README 去 9-41 行。

## 7. 读数（实现期回填）

（BNB / ADA / ETH / SOL 的 funding、L4 文案、`data_gaps` 与 9-39 评级前后对照）

## 8. 修订记录

- 2026-12-23 立项（用户批准开卡）：9-39 只让「缺 L4」可见，本卡让它**不再缺**。
