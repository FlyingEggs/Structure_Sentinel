# 证据目录（`docs/evidence/`）

> 本目录的文件**只允许由脚本生成**，手写视为伪造证据。
> 生成命令：`uv run python scripts/card_check.py --card <card> --write-evidence`

## 一、为什么存在

卡 6b 之前，「任务卡完成」靠散文声明：写不出来命令的验收项照样能标 ✅，
于是「变异 survived = 0」这类债务可以一路挂到后续卡（卡 4-7/4-8/4-9 真实发生过）。
本目录把完成声明替换成**可复核的执行产物**：

| 文件 | 由谁写 | 作用 |
|---|---|---|
| `<card-stem>.md` | `scripts/card_check.py` | 逐条验收项的命令、退出码、输出指纹 |
| `exemptions.txt` | 人工（有到期日） | 存量卡回填期的唯一逃生门 |
| `README.md` | 人工 | 本规范 |

## 二、`<card-stem>.md` 的硬性要求

1. **禁止时间戳、绝对路径、随机顺序**——同一代码状态下重跑必须**字节相同**
   （测试：`tests/test_card_check.py::test_evidence_is_deterministic`）；
2. 每行一个 check：验收项文案、命令、退出码、结论（pass/fail）、输出 sha256 前 16 位；
3. 文件头必须有 `card_sha256`：它等于卡片**规范化文本**（CRLF→LF）的 sha256。
   卡片改一个字符 → 旧证据立刻失效（stale）→ `card_check.py` 返回 3；
4. 输出只留**前 3 条非空行**，指纹 `sha256` 只覆盖这 3 行——**不要哈希全量输出**：
   pytest 尾部带 `999 passed in 5.49s` 这类耗时，会让同一状态重跑出不同证据（已实测踩过）。

## 三、`exemptions.txt` 格式

```
# card-stem<TAB>到期日<TAB>原因
card-4-1	2026-12-31	历史卡，回填排期见卡 6b §9
```

规则：

- 三列、制表符分隔、到期日 `YYYY-MM-DD`；坏行**直接忽略**（不会静默生效）；
- 到期日内：`--all` 跳过该卡并打印 `SKIP`；
- **到期日已过：判失败（退出码 3）**——豁免不是免死金牌，只是延期还款；
- 新增豁免必须写原因，并说明回填计划。

## 四、本地怎么用

```bash
uv run python scripts/card_check.py --card docs/task-cards/card-6b-evidence-gate.md            # 校验
uv run python scripts/card_check.py --card docs/task-cards/card-6b-evidence-gate.md --strict   # CI 同款严格模式
uv run python scripts/card_check.py --card docs/task-cards/card-6b-evidence-gate.md --list-checks
uv run python scripts/card_check.py --card docs/task-cards/card-6b-evidence-gate.md --write-evidence
uv run python scripts/card_check.py --all --strict                                             # 全部 ✅ 卡
```

退出码：`0` 全绿 / `1` 有命令失败 / `2` 卡片不合规 / `3` 证据缺失或过期 / `4` 用法错误。

## 五、纪律

- **不要手改证据文件**：改了也过不了 `card_sha256` 校验，只会让 CI 红；
- **不要为了让证据变绿而写假断言**（AGENTS 明令禁止）；
- 证据是**提交物**：CI 会断言 `git status --porcelain docs/evidence/` 为空，
  即"证据必须由提交带来，不能 CI 现场生成"。
