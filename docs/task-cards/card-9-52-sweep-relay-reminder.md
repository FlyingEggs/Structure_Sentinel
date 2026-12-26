# 卡 9-52 · 扫荡「观察层」提醒：事件后三态确认（**不是入场信号**）

- **状态**：✅ 已完成（2026-12-25 实现 + 证据；用户「9-52 批准，默认打开代理口径」＝批准 + **D4 拍板**；
  读数见 §7；monitor/digest 接线拆卡 9-55，见 §8 修订 1）
- **前置**：9-51（读数已出：**扫荡本身无统计优势**）、9-41（免费 L4 资金面）、9-22（monitor 冷却）、9-26（digest）
- **预估**：0.5–1d

## 0. 背景（9-51 读数把文案钉死了）

9-51 真网读数（BTC/ETH 1h 与 BTC 1d）：1h 8 组 edge 全在 ±6.5pp、无一越 2 SE；
1d 唯一越 2 SE 的两组是**负向**（`swing below −27.0pp`、`band below −15.5pp`）⇒ **「扫荡 → 反转」没有统计优势**。
所以本卡的提醒**只能是「候选 + 三态确认 + 可信度折扣」**，页脚必须引 9-51 读数；**禁止**写成入场/反转信号。

## 1. 目标

1. `services/sweep_relay.py`（纯函数）：给定 `bars + 事件 + 资金面（OI/量能/CVD 代理）` 输出三态：
   `RELAY_CONFIRMED`（量能未衰竭 + OI 方向与扫荡相反（旧仓了结）/或新仓接续可按口径）+ CVD 转向；
   `RELAY_MISSING`（量能继续放大/恐慌、CVD 同向加速）；`UNKNOWN`（数据缺）；
2. 生成「候选衰竭点」记录：zone 价位 / 剩余燃料（含 9-51 衰减口径）/ 距现价 / 三态 / 折扣；
3. 接 **9-22 monitor 的观察提醒区**（复用冷却）+ 9-26 digest 的「观察」段；**不动 engine/gate/tier/decision**；
4. 文案硬约束：必须同时出现「候选」「三态」「9-51 无统计优势」三句。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/sweep_relay.py`（新）+ `tests/test_services_sweep_relay.py`（14 例）
- [ ] `scripts/sweep_reminder.py`（新）：`--instruments/--interval/--bars/--recent/--horizon/--json` 读数入口
      （**替代** monitor/digest 接线，理由见 §8 修订 1）+ `tests/test_sweep_reminder.py`（8 例）
- [ ] `src/structure_sentinel/services/sources/volume_profile.py`：**D4** —— `decay_half_life_bars` 默认
      `DEFAULT_DECAY_HALF_LIFE_BARS = 48`（代理口径默认打开衰减）+ `tests/test_sources_volume_profile.py` 同步
- [ ] `scripts/monitor.py` / `services/email_digest.py`：观察提醒区 **拆卡 9-55**（见 §8 修订 1）
- [ ] 本卡 + 证据 + README

> 以上五条即本轮实际改动范围（完成情况由 §5 的机读 check 判定；strict 规则下 §2 不勾 `[x]`）。

## 3. 非任务范围

- [ ] 不改 `engine/**`、`execution/**`、`services/thresholds.py`、`services/evidence.py`（折扣只作展示，不改判定）
- [ ] 不把扫荡写进 AI 叙事当信号；不发「立即入场」类文案；不加依赖；不接付费源

## 4. 裁决（待批准时确认）

- **D1｜只观察**：三态只影响「提醒展示」，不进 `TradePlan`；
- **D2｜数据缺就 UNKNOWN**（D1 不猜）：OI/CVD/量能任一缺失 → 该维度记 UNKNOWN，不给「确认」；
- **D3｜文案纪律**：任何提醒必须带「候选 / 三态 / 9-51 读数」三要素；
- **D4｜代理口径默认打开衰减（已拍板 2026-12-25）**：`volume_profile.build_zones` 的
  `decay_half_life_bars` 默认从 `0` 改为 **`DEFAULT_DECAY_HALF_LIFE_BARS = 48`**（1h ≈ 2 天 / 1d ≈ 48 天）——
  这会**牵动 L3 的 `remaining_usd`**（9-51 §7.2 读数：−31%~−42%）；`decay_half_life_bars=0` 仍可逐处关掉。

## 5. 验收标准 (Acceptance Criteria)

- [x] 三态：三项齐且都支持 → `RELAY_CONFIRMED` <!-- check: uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k confirmed_when_oi_cvd_and_volume_all_support -->
- [x] 三态：任一项不支持 → `RELAY_MISSING` <!-- check: uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k missing_when_volume_contracts -->
- [x] 三态：任一维度缺 → `RELAY_UNKNOWN`（缺哪个如实暴露） <!-- check: uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k any_missing_dimension_gives_unknown -->
- [x] CVD 代理方向按扫荡侧判定（上方看买盘 / 下方看卖盘，1.0 中性） <!-- check: uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k cvd_side_must_match -->
- [x] 量能窗口不足 → `None`（不拿残样本凑） <!-- check: uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k volume_ratio -->
- [x] 候选卡三要素（候选 / 三态 / 9-51 无统计优势） <!-- check: uv run pytest tests/test_services_sweep_relay.py -q --no-cov -k render_reminder_carries_the_three_mandatory_elements -->
- [x] D4：代理口径默认打开衰减（48 根）+ 可显式关 <!-- check: uv run pytest tests/test_sources_volume_profile.py -q --no-cov -k decay -->
- [x] CLI：只取近期扫荡 / 一品种一次资金面 / 无事件明说 / 坏参数退出码 2 <!-- check: uv run pytest tests/test_sweep_reminder.py -q --no-cov -->
- [x] 引擎 / 闸门 / 阈值 / 依赖零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/execution/ src/structure_sentinel/services/thresholds.py src/structure_sentinel/services/evidence.py pyproject.toml uv.lock -->
- [x] Lint 0 error <!-- check: uv run ruff check . -->
- [x] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [x] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 5. 验收标准（待批准后补齐 `<!-- check: ... -->`）

- [ ] 三态判定（含 UNKNOWN）单测；[ ] monitor/digest 观察区契约测试；[ ] 引擎/闸门/阈值零改动；
      [ ] lint/format/mypy/lint-imports/全量测试通过

## 6. 回退方案

删 `sweep_relay.py` 与 monitor/digest 的观察段；引擎侧零改动，回退无副作用。

## 7. 读数（实现期回填）

### 7.1 真网读数（BTC/ETH · 1h · 最近 10 根，2026-12-25 本机）

`uv run python scripts/sweep_reminder.py --instruments btc,eth --interval 1h --bars 300 --recent 10`

| 品种 | 候选卡 | `RELAY_CONFIRMED` | `RELAY_MISSING` | `RELAY_UNKNOWN` |
|---|---|---|---|---|
| btc | 14 | 3 | 7 | 4 |
| eth | 12 | 3 | 5 | 4 |
| 合计 | **26** | **6** | **12** | **8** |

- `CONFIRMED` 的 6 张全是**上方扫荡**、量能比 1.97–2.76（放量）、OI 升 + CVD 买盘占优 ⇒ 「接力迹象齐」；
  但按 **9-51 读数**这只说明「**有接力**」，**不说明能赚**（扫荡→反转无统计优势）⇒ 候选卡脚注每张都带这句；
- `UNKNOWN` 8 张来自两类：**最近几根还没有 horizon 前向窗口**（量能比算不出）、**免费资金面缺 taker 比**（D2 不猜）；
- 卡面长这样（一条事件 3 行）：
  ```
  候选衰竭点（只观察，不是入场信号）：上方扫荡 @ 4.996e+04（穿透 0.59%，收回=是，第 296 根）
  三态=RELAY_CONFIRMED（OI 支持 · CVD 支持 · 量能 ×1.97 支持）
  口径：成交密集带是代理不是清算带；卡 9-51 读数（…）⇒ 扫荡→反转无统计优势；三态只作观察记录，不进 TradePlan
  ```

### 7.2 D4 落地（代理口径默认打开衰减）

- `volume_profile.DEFAULT_DECAY_HALF_LIFE_BARS = 48`：`build_zones` 的默认从 0 → 48；
- 全量回归：**只有 `test_sources_volume_profile.py` 5 例受影响**（3 例「纯分桶」断言改为显式
  `decay_half_life_bars=0`，1 例 `test_decay_is_off_by_default` 改写成
  `test_decay_is_on_by_default` + 新增 `test_decay_can_be_switched_off_explicitly`）；
  `sweep_stats.py` 的读数把「不衰减」那侧显式写 `decay_half_life_bars=0`（保住 9-51 的对照口径）；
- 影响面（9-51 §7.2 已量）：代理口径的剩余燃料 −31%~−42%。

### 7.3 门禁读数（2026-12-25 本机）

- 新增单测 22 例（`test_services_sweep_relay.py` 14 / `test_sweep_reminder.py` 8）+ volume_profile 改 5 例；
  全量 **4607 passed**，分支覆盖 **99.47%**；ruff/format/mypy/lint-imports 0；证据见
  `docs/evidence/card-9-52-sweep-relay-reminder.md`；
- 顺手修：Windows GBK 控制台遇到 `⇒` 崩 → `_safe_write` 降级替换（与 9-35 `daily_refresh` 同款）。

## 8. 修订记录

- 2026-12-25 立项（用户「先量化再决定文案」）：9-51 读数已出 ⇒ 文案约束写进 D3；开卡待批准。
- 2026-12-25 修订 1（用户「9-52 批准，默认打开代理口径」＝批准 + **D4 拍板**；**实现期范围调整**）：
  1. **D4 落地**：`volume_profile.build_zones` 默认 `decay_half_life_bars=48`（见 §7.2）；
  2. **monitor / digest 接线拆卡 9-55**：monitor 的 `run_cycle` 与 digest 的 `render_digest` 都只吃
     `watchlist` 的行（`latest.json`），**没有 K 线与资金面**——要在它们的「观察区」里放候选卡，得先给它们
     逐品种取 bars + `free_funding()`（新增注入点 + 渲染层契约测试），属独立改动面 ⇒ 本卡改用
     `scripts/sweep_reminder.py` 作为可运行的观察入口，接线单独开卡（9-55，见其卡）。
