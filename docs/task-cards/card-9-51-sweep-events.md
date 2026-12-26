# 卡 9-51 · 扫荡事件检测 + 时间衰减（**先量化**：扫荡后反转率 vs 基线）

- **状态**：✅ 已完成（2026-12-25 实现 + 证据；用户「按照建议来 / 两者都做 / 先走 3 个月免费采集」＝批准；读数见 §7）
- **前置**：9-47（金属报价）、9-50（品种范围）、7-2/7-4（免费 L4/L3.6）、9-39/9-40（可信度/证据折扣）、9-49（FRED 缓存范式）
- **预估**：0.5d

## 0. 背景与边界（用户 2026-12-25 拍板）

用户要把「清算引擎自我喂养 + 主动资金接力」做成**信号提醒**，并提出 5 条提醒（A 定位 vs 触发 / B 燃料耗尽后问谁接力 /
C 触发顺序优先于燃料总量 / D 燃料有半衰期、扫过的要扣掉 / E 地图是估算）。评估结论（上一轮）与三个拍板：

1. **先量化**：先把「扫荡之后到底有没有反转优势」量出来，再决定 9-52 提醒文案的强度；
2. **两种口径都做**：`swing_sweep`（前高/前低扫荡）+ `band_sweep`（成交密集带穿越）；
3. **真清算数据先走 3 个月免费采集**（另卡 9-54，Binance `forceOrder` 实时流无历史）。

外部核验（2026-12-25 本机）：`liqmap` 真实 owner 是 `kdk2639`（不是引用里的 `gudtek69`）；
GitHub 搜 `liquidation sweep freqtrade` **0 命中** ⇒ 外部实现只作**方法论参考**、不当权威论据；
有统计意义的事实只有一条：**清算地图吸力≈0**（本系统 `fuel_structure._STATISTICAL_CAVEAT` 已写「39% vs 38%」）。

**本卡只做「事件 + 统计 + 衰减机制」**：不做提醒文案、不接 monitor/digest、不碰 engine/闸门（那些属 9-52/9-53）。

## 1. 目标

1. `services/sweep_events.py`（新，纯函数）：两种口径的扫荡检测（含 `reclaimed` 标记）、前向收益、
   按 `kind × side` 的统计（含**基线**与 `edge_pp`）；
2. `services/sources/volume_profile.build_zones` 加 `decay_half_life_bars`（**默认 0 = 现状**）：
   打开后按「该桶最后一次被成交距今多少根」做时间衰减 → `consumed_ratio = 1 − 0.5^(age/half_life)`，
   让既有 `remaining_usd` 真打折（提醒 D 落地，口径写明是**成交量时间衰减**、不是真实清算消耗）；
3. `scripts/sweep_stats.py`（新）：Binance 公共 K 线（零 key）跑读数，报告落
   `docs/reports/card-9-51-sweep-stats.md`（1h BTC+ETH）与 `…-1d.md`（日线 BTC）；
4. **读数说话**：edge 不显著 ⇒ 9-52 只能写「候选 + 三态确认 + 可信度折扣」，不许写成入场信号。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sweep_events.py`（新）
- [ ] `src/structure_sentinel/services/sources/volume_profile.py`：`decay_half_life_bars` + `_decayed_ratio`
- [ ] `scripts/sweep_stats.py`（新）
- [ ] `tests/test_services_sweep_events.py`（新，11 例）/ `tests/test_sources_volume_profile.py`（+5 例衰减）
- [ ] 报告：`docs/reports/card-9-51-sweep-stats.md` / `…-1d.md`
- [ ] 本卡 + 证据 + `docs/task-cards/README.md`

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `engine/**`、`execution/risk_gate.py`、`services/thresholds.py`、`services/evidence.py`
- [ ] 不改任何 adapter（`metal.py` / `btc.py` / `us_stock.py` / `commodity.py`）与 `services/universe.py`
- [ ] 不改 `volume_profile` 的 `fuel_type`（仍 `UNKNOWN`）与 `quality`（仍 `MEDIUM`）；**不把衰减默认打开**
- [ ] 不接 Coinglass / 任何付费源；**不加依赖**（不加 `websockets` 等）
- [ ] 不做提醒、不发邮件、不写 AI 叙事

## 4. 裁决 (Constraints)

- **D1｜不偷看未来**：事件判定只用第 i 根**收盘时**已知的信息（当根 high/low/close + 截至 i−1 的窗口）；
  `reclaimed`（收盘是否收回内侧）单独记字段，统计默认只算 `reclaimed=True`；
- **D2｜反转/基线写死**：反转 = 上方扫荡后 horizon 根收益 < 0 / 下方 > 0；基线 = 同期**全体 K 线**的同向比例；
  `edge_pp` = 事件反转率 − 基线（百分点）。两者同一段样本、同一 horizon；
- **D3｜衰减默认关闭**：`decay_half_life_bars=0`（现状）→ `consumed_ratio` 恒 0；打开才生效；
  文案不许把它叫作「真实清算消耗」；
- **D4｜两种口径并排报**：报告里 4 行（swing/band × above/below）一起给，**不许只挑显著的那一行**；
- **D5｜band ≠ 清算带**：`band_sweep` 必须写明是成交密集带代理（`volume_profile`，`UNKNOWN fuel_type`）。

## 5. 验收标准 (Acceptance Criteria)

- [x] 前高/前低扫荡（上/下）与「不收回不算扫荡」 <!-- check: uv run pytest tests/test_services_sweep_events.py -q --no-cov -k swing_sweep -->
- [x] 成交密集带扫荡（带由 i−1 之前的窗口算） <!-- check: uv run pytest tests/test_services_sweep_events.py -q --no-cov -k band_sweep -->
- [x] 前向收益越界/非法基价 → None <!-- check: uv run pytest tests/test_services_sweep_events.py -q --no-cov -k forward_return -->
- [x] 基线与数据（手算样例：基线 50%、edge +50pp） <!-- check: uv run pytest tests/test_services_sweep_events.py -q --no-cov -k summarize_compares_events_against_the_all_bars_baseline -->
- [x] 衰减默认关 + 打开生效 + 负半衰期报错 <!-- check: uv run pytest tests/test_sources_volume_profile.py -q --no-cov -k decay -->
- [x] 读数报告已落盘 <!-- check: uv run python -c "import pathlib,sys; t=pathlib.Path('docs/reports/card-9-51-sweep-stats.md').read_text(encoding='utf-8'); sys.exit(0 if 'band_sweep' in t and '基线' in t and '衰减' in t else 1)" -->
- [x] 引擎 / 闸门 / 阈值 / 适配器 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/risk_gate.py src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py src/structure_sentinel/services/adapters/ pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

删 `services/sweep_events.py` + `scripts/sweep_stats.py` + 两个报告 + 新测试；
`volume_profile` 去掉 `decay_half_life_bars`（默认 0，行为本就未变）。

## 7. 读数（实现期回填）

### 7.1 扫荡后反转率 vs 基线（Binance 公共 K 线，2026-12-25 本机）

**BTCUSDT / ETHUSDT · 1h（3000 根，horizon=5）** → `docs/reports/card-9-51-sweep-stats.md`

| 品种 | kind | side | 事件数 | 反转率 | 基线 | edge |
|---|---|---|---|---|---|---|
| BTC | swing_sweep | above | 162 | 48.8% | 51.0% | −2.2pp |
| BTC | swing_sweep | below | 150 | 42.7% | 49.0% | −6.3pp |
| BTC | band_sweep | above | 767 | 50.7% | 51.0% | −0.2pp |
| BTC | band_sweep | below | 771 | 46.7% | 49.0% | −2.3pp |
| ETH | swing_sweep | above | 161 | 51.6% | 49.4% | +2.2pp |
| ETH | swing_sweep | below | 125 | 47.2% | 50.6% | −3.4pp |
| ETH | band_sweep | above | 786 | 52.0% | 49.4% | +2.7pp |
| ETH | band_sweep | below | 786 | 49.4% | 50.6% | −1.3pp |

**BTCUSDT · 1d（400 根，horizon=3）** → `docs/reports/card-9-51-sweep-stats-1d.md`

| kind | side | 事件数 | 反转率 | 基线 | edge |
|---|---|---|---|---|---|
| swing_sweep | above | 16 | 50.0% | 52.1% | −2.1pp |
| swing_sweep | below | 24 | 20.8% | 47.9% | **−27.0pp** |
| band_sweep | above | 65 | 60.0% | 52.1% | +7.9pp |
| band_sweep | below | 71 | 32.4% | 47.9% | **−15.5pp** |

**怎么读（诚实版）**：

- 1h 的 8 组 edge 全在 **±6.5pp** 内、方向还互相矛盾（BTC 全负、ETH 两正两负）；
  按二项标准误估（n=125–786 → SE≈1.8–4.5pp），**没有一组越过 2 SE** ⇒ **「扫荡 → 反转」没有统计优势**，
  与外部实现自报的（liqmap 59% ≈ 随机 60%）和本系统既有结论（39% vs 38%）一致；
- 1d 只有 16–71 个事件（SE≈6–10pp）：唯一「超过 2 SE」的两组都是**负向**
  （`swing below −27.0pp`、`band below −15.5pp`）⇒ 在 BTC 日线样本里，**下方扫荡后更常见的是继续跌**，
  不是反弹。样本小、不能当结论，但足以**否掉「扫荡=反转点」的默认用法**；
- ⇒ **对 9-52 的含义（用户「先量化再决定文案」）**：提醒文案只能写「**候选 + 三态确认（量能/OI/CVD）+ 可信度折扣**」，
  **禁止**把扫荡本身写成反转或入场信号；建议 9-52 首版只做「**记录 + 观察**」，并把本卡读数直接写进提醒页脚。

### 7.2 衰减力度（提醒 D：同一窗口，不衰减 vs 半衰期 48 根）

| 品种·周期 | 带数 | 剩余（不衰减） | 剩余（半衰期 48） | 被衰减的带 |
|---|---|---|---|---|
| BTCUSDT · 1h | 22 | $7.86B | **$4.55B（−42%）** | 21 / 22 |
| ETHUSDT · 1h | 21 | $3.73B | **$2.57B（−31%）** | 20 / 21 |
| BTCUSDT · 1d | 20 | $217.7B | **$126.4B（−42%）** | 19 / 20 |

⇒ 打开衰减会让「剩余燃料」直接掉 3–4 成：说明**现在的不衰减口径把老成交当成仍有燃料**（D 提醒点对了）。
默认仍关闭（D3）：要不要在 9-52 里对**代理口径**默认打开衰减，等 9-52 一并拍板（改动会牵动 L3 的 `remaining_usd`）。

### 7.3 门禁读数（2026-12-25 本机）

- 单测：`tests/test_services_sweep_events.py` **15 例**（含 4 例补覆盖：平盘不触发 / 窗口全缺 high-low / 带扫荡缺字段 /
  样本太短基线为 None）、`tests/test_sources_volume_profile.py` **+5 例**（衰减）；
  全量 **4563 passed**，分支覆盖 **99.49%**（`sweep_events.py` 100% / `volume_profile.py` 100%）；
- ruff check / ruff format --check / mypy / lint-imports：0 error；`coverage_guard` / `diff_coverage` 见证据；
- **未做**：多品种/更长历史（1d 样本不足）、统计显著性检验（近似 SE 只在卡里手算）；mutmut 批次按先例登记 CI 待办。

## 8. 修订记录

- 2026-12-25 立项（用户「按照建议来 / 两者都做 / 先走 3 个月免费采集」）：本卡先做「事件 + 统计 + 衰减机制」，
  提醒文案与接入（9-52）、自审计面板（9-53）、清算流采集（9-54）另卡。
