# 卡 9-42 · `ERROR` 行不该评 `HIGH`：`signal_credibility` 对无信号行给 `N/A`

- **状态**：📝 待批准（2026-12-23 由阶段 B/C 真网联调暴露）
- **前置**：9-39（信号可信度评级）、9-40（`services/evidence.py` 唯一事实源）、9-36 阶段 B/C（注册表扩到 90）
- **预估**：0.25d

## 0. 背景（9-39 的同一类问题的残余：无信号的行被给了「高可信度」）

阶段 B/C 真网联调（`docs/reports/card-9-36-stage-bc-real.md`）里，**取数失败**的品种（`brk_b`、4 个商品）
在 JSON 里同时出现：

```json
{"instrument": "silver", "tier": "ERROR", "decision": "-", "data_gaps": [], 
 "signal_credibility": {"rating": "HIGH", "coverage": 3, "coverage_total": 3, "factor": 1.0, "missing": []}}
```

**根因**（`src/structure_sentinel/services/watchlist_report.py::signal_credibility`）：
评级只看 `row.data_gaps` / `notes` / `reasoning`；`ERROR` 行这三样都是**空**（跑挂了，什么都没采到），
于是 `grade(l4_present=True, l36_present=True, l3_proxy=False)` → **HIGH 3/3**。

这正是用户 2026-12-23 指出的同一类错误（「无数据却给高置信度」）：**没有信号的行不应该有可信度评级**，
更不该是最高档。9-39 时那次 26 品种快照里已有 `ERROR 4 HIGH` 的记录（当时未深究）。

## 1. 目标

1. `tier_of(row) == TIER_ERROR` → `signal_credibility(row)` 返回 **`rating="N/A"`**、
   `factor=0.0`、`missing=()`、`coverage=0`、`discounted_confidence=None`、`action_hint="无信号（ERROR）"`；
2. JSON（`_credibility_payload`）随之为 `rating: "N/A"`；Markdown 的 `_rest_table` **不加列**（ERROR 行本来就不显示评级）；
   邮件对 `ERROR` 行仍走 9-36 D 的「一行摘要」（不显示评级）——**版式不变**；
3. `NO_TRADE` / `WAIT` / `TRADE` 行**一字不改**（9-39 的矩阵保持）；
4. **不改** `services/evidence.py::grade()`、**不改**引擎、模型、阈值。

## 2. 修改范围 (In-Scope)

- [ ] `src/structure_sentinel/services/watchlist_report.py`：`signal_credibility` 首行短路 `TIER_ERROR`；
      新增常量 `RATING_NOT_APPLICABLE = "N/A"` / `ACTION_HINT_ERROR`（单一来源，不写字面量散落）
- [ ] `tests/test_services_watchlist_report.py`：`ERROR` 行 → `N/A` 的用例（含 `confidence=None`）+ 既有
      `render_json` / md 金标按需同步
- [ ] 样例：`docs/reports/card-9-36-stage-bc-real.md` 追加「修正后」一列（或在本卡 §7 记录复跑读数）
- [ ] 文档：本卡 + 证据 + README

## 3. 非任务范围 (Out-of-Scope) — 绝对不要碰

- [ ] 不改 `services/evidence.py`（`grade()` 的矩阵与阈值是 9-39/9-40 的裁决）
- [ ] 不改 `tier_of` / `FOCUS_TIERS` / `NO_TRADE` 的评级口径
- [ ] 不改邮件版式（9-36 D-D3 的折叠规则）
- [ ] 不改 `scripts/watchlist_report.py` 的代理口径（9-41 已交付）

## 4. 裁决 (Constraints)

- **D1｜只改 ERROR 行**：`TIER_ERROR` 短路，其余行沿用 `grade()`。
- **D2｜字段形状不变**：`SignalCredibility` 仍是同一个 dataclass，字段一个不增不减（消费者不用改）。
- **D3｜`factor=0.0` 且 `discounted_confidence=None`**：JSON 消费者若乘 factor 也不会得到「1.0 × 0 = 0 但仍 HIGH」的怪组合。
- **D4｜文案**：`action_hint="无信号（ERROR）"`（与 `仅候选（不下单）` 等并列，中文全角括号，与既有文案一致）。

## 5. 验收标准 (Acceptance Criteria)

- [ ] 单测通过 <!-- check: uv run pytest tests/test_services_watchlist_report.py -q --no-cov -->
- [ ] `ERROR` 行评级为 `N/A` 且 `coverage=0` <!-- check: uv run pytest tests/test_services_watchlist_report.py -q --no-cov -k error_row_credibility -->
- [ ] `WAIT` / `TRADE` / `NO_TRADE` 评级不变（9-39 矩阵回归） <!-- check: uv run pytest tests/test_services_watchlist_report.py -q --no-cov -k credibility -->
- [ ] 引擎 / 模型 / 适配器 / 阈值零改动 <!-- check: git diff --quiet -- src/structure_sentinel/engine/ src/structure_sentinel/models/ src/structure_sentinel/services/adapters/ src/structure_sentinel/services/evidence.py src/structure_sentinel/services/thresholds.py -->
- [ ] Lint 0 error <!-- check: uv run ruff check . -->
- [ ] 格式检查通过 <!-- check: uv run ruff format --check . -->
- [ ] 类型检查通过 <!-- check: uv run mypy . -->
- [ ] 分层契约 0 broken <!-- check: uv run lint-imports -->
- [ ] 全量测试通过（分支覆盖 ≥97%） <!-- check: uv run pytest -q -->

## 6. 回退方案

删掉 `TIER_ERROR` 短路与两个常量，恢复 9-39 的单一 `grade()` 口径；删本卡新增用例；README 去 9-42 行。

## 7. 读数（实现期回填）

（复跑 `--instruments brk_b,silver` 的 `rating` 前后对照：`HIGH → N/A`；`coverage 3/3 → 0/3`）

## 8. 修订记录

- 2026-12-23 立项：阶段 B/C 真网联调发现 `ERROR` 行被评 `HIGH`（`docs/reports/card-9-36-stage-bc-real.md` §B）。
