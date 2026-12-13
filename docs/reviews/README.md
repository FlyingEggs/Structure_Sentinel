# 审查闭环（`docs/reviews/`）

> 配套：`scripts/pr_review_check.py`（卡 6e）、`AGENTS.md` §6「云端审查提出意见必须逐条修复」。

## 一、这个目录是什么

| 文件 | 作用 |
|---|---|
| `waivers.txt` | 豁免表：确实不修的 review 意见在此登记，**必须带到期日** |
| `README.md` | 本说明 |

## 二、CI 怎么判（`ci.yml` 的 `pr-review` job）

```
线程 = 顶层评论 + 所有 in_reply_to_id 指向它的回复
已处理 ⇔ (a) 线程内有非 bot 的实质回复  或  (b) 线程状态为 resolved
未处理 ⇔ 两者都不成立 → 退出码 1 → 检查红
```

判定细节（都是刻意的）：

- **bot 不算回应**：`user.type == "Bot"` 或 login 以 `[bot]` 结尾；
- **纯指令不算回应**：`/resolve`、`@coderabbitai ignore` 这类（首词以 `/` 或 `@` 开头且 ≤2 个词）不计入；
- **过短不算回应**：< 10 个字符（含空白）不计入；
- **无 token 时 fail-loud**：REST 拿不到 `resolved`，脚本标 `UNKNOWN` 并按未处理算——**绝不把"查不到"当"通过"**。

## 三、豁免格式

```
# comment_id<TAB>到期日<TAB>理由
4901991145	2026-12-31	已确认是工具误报，等上游修复
```

- 三列、Tab 分隔、日期 `YYYY-MM-DD`；坏行忽略（不会静默生效一条错日期）；
- **到期日已过 → 检查红（退出码 3）**——豁免是延期还款，不是免死金牌。

## 四、本地怎么跑

```bash
# 只判「有没有人工回复」（不需要 token；resolved 未知会按未处理算）
uv run python scripts/pr_review_check.py --pr 2 --repo FlyingEggs/Structure_Sentinel

# 带上 token 才能读到 resolved 状态
$env:GITHUB_TOKEN = "ghp_xxx"
uv run python scripts/pr_review_check.py --pr 2 --repo FlyingEggs/Structure_Sentinel
```

退出码：`0` 全处理 / `1` 有未回应 / `2` 用法错 / `3` 豁免过期或 API 失败。

## 五、纪律

- **不要为了变绿而随手 `/resolve`**：线程里的实质回复才是证据；
- **不要长期挂豁免**：到期日过了 CI 会红，届时只有两条路——修，或重新评估并改到期日（后者会被 review 看见）；
- 本门禁**只保证"有人回应过"**，不保证"回应有效"；有效性仍由机读验收（卡 6b）+ 人工 review 负责。
