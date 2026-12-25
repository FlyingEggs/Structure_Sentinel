# 卡 9-52 · 扫荡「观察层」提醒：事件后三态确认（**不是入场信号**）

- **状态**：📝 待批准（2026-12-25 用户定：文案强度由 9-51 读数约束）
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

- [ ] `src/structure_sentinel/services/sweep_relay.py`（新）+ `tests/test_services_sweep_relay.py`
- [ ] `scripts/monitor.py`（观察提醒区，**只加**；复用 9-22 冷却）；`services/email_digest.py`（观察段，**只加**）
- [ ] 本卡 + 证据 + README

## 3. 非任务范围

- [ ] 不改 `engine/**`、`execution/**`、`services/thresholds.py`、`services/evidence.py`（折扣只作展示，不改判定）
- [ ] 不把扫荡写进 AI 叙事当信号；不发「立即入场」类文案；不加依赖；不接付费源

## 4. 裁决（待批准时确认）

- **D1｜只观察**：三态只影响「提醒展示」，不进 `TradePlan`；
- **D2｜数据缺就 UNKNOWN**（D1 不猜）：OI/CVD/量能任一缺失 → 该维度记 UNKNOWN，不给「确认」；
- **D3｜文案纪律**：任何提醒必须带「候选 / 三态 / 9-51 读数」三要素；
- **D4｜待拍板**：是否对**代理口径**（volume_profile）默认打开衰减（9-51 §7.2：−31%~−42%，会牵动 L3 的 `remaining_usd`）。

## 5. 验收标准（待批准后补齐 `<!-- check: ... -->`）

- [ ] 三态判定（含 UNKNOWN）单测；[ ] monitor/digest 观察区契约测试；[ ] 引擎/闸门/阈值零改动；
      [ ] lint/format/mypy/lint-imports/全量测试通过

## 6. 回退方案

删 `sweep_relay.py` 与 monitor/digest 的观察段；引擎侧零改动，回退无副作用。

## 7. 读数（实现期回填）

## 8. 修订记录

- 2026-12-25 立项（用户「先量化再决定文案」）：9-51 读数已出 ⇒ 文案约束写进 D3；开卡待批准。
