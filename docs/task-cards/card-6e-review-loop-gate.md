# 卡 6e · 审查闭环门禁（未回应的 review 意见直接拦合）

- **状态**：✅ 已完成（2026-12-13）
- **前置**：6b（证据门禁范式）、6d（本次事故来源）
- **方案依据**：`AGENTS.md` §6「云端审查提出意见必须逐条修复」
- **触发**：PR #2 合并时 **8 条** CodeRabbit 意见一条未处理（CI 全绿就合了）

## 0. 问题（实测，不是假设）

| 时间 | 事实 |
|---|---|
| PR #2 03:07 | CodeRabbit 留 8 条意见（6 个独立问题） |
| PR #2 03:49 | `quality-gate` + `card-evidence` 双绿 |
| PR #2 03:56 | **合并**，8 条意见仍为 `open` 状态 |
| 2026-12-13 | 人工发现后另开卡 6d 补救（含 2 个真 bug：时段判断用旧时间、记账可重复） |

根因：**门禁只检查"代码能不能过"，不检查"人有没有回应审查"。** 而 `AGENTS.md` 把后者写成硬规则，却没有任何机器判定——于是它退化成我的自觉。

## 1. 目标 (Objective)

把「PR 上每条 review 意见都被回应」变成 CI 可判定的布尔值：**存在未回应的 reviewer 线程 → 必填检查红 → 合不进去**。

## 2. 修改范围 (In-Scope)

- [ ] 新增 `scripts/pr_review_check.py`
- [ ] 新增 `tests/test_pr_review_check.py`
- [ ] 新增 `docs/reviews/waivers.txt`（豁免表：`comment_id<TAB>到期日<TAB>理由`，**过期即红**）
- [ ] 新增 `docs/reviews/README.md`（判定规则与豁免纪律）
- [ ] 修改 `.github/workflows/ci.yml`：新增 `pr-review` job（仅 `pull_request` 触发，`permissions: pull-requests: read`）
- [ ] 修改 `docs/task-cards/README.md`（索引）

## 3. 非任务范围 (Out-of-Scope) —— 绝对不要碰

- [ ] **不引入 `PyGithub` / `requests`**：只用 `httpx`（已在依赖里）+ 标准库
- [ ] **不自动回复、不自动 resolve**（机器替人签字等于没有签字）
- [ ] **不判断"修得对不对"**——本卡只保证"有人回应过"，不保证回应有效；
      有效性仍由 6b 的机读验收 + 人工 review 负责
- [ ] 不修改 `card_check.py` 与既有卡片的证据
- [ ] 不在没有 token 的本地环境**假装**知道线程是否 resolved（必须显式标注 `UNKNOWN`）

## 4. 判定规则（唯一事实来源）

### 4.1 线程与"已处理"

```
线程 = 顶层评论 + 所有 in_reply_to_id 指向它的回复（按 created_at 排序）
已处理 ⇔ 满足任一：
  a) 线程内有**非 bot** 的回复（作者回复、或他人回复均可）
  b) 线程状态为 resolved（需 token 走 GraphQL；无 token 时该条不可判定）
未处理 ⇔ 两个条件都不成立
```

- bot 判定：`user.type == "Bot"` 或 login 以 `[bot]` 结尾（`coderabbitai[bot]`、`github-actions[bot]` 都覆盖）
- 空 body / 纯命令评论（`/resolve`、`@coderabbitai ignore` 之类）**不算**回应；规则：回复必须含 ≥10 个非空白字符，且不像纯指令（以 `/` 或 `@` 开头且无其它文字）

### 4.2 豁免（唯一逃生门，自动失效）

`docs/reviews/waivers.txt`：`<comment_id><TAB><YYYY-MM-DD><TAB><理由>`

- 到期日内：跳过该条并打印 `WAIVED`
- **到期日已过：判失败（退出码 3）** —— 与 `docs/evidence/exemptions.txt` 同一纪律，不允许无限豁免
- 注释行以 `#` 开头；坏行**忽略**（不静默生效）

### 4.3 退出码

| 码 | 含义 |
|---|---|
| 0 | 全部已处理 / 已豁免 / 无 reviewer 评论 |
| 1 | 存在未处理的 reviewer 线程（**这是唯一的"红"**） |
| 2 | 用法错误（缺 `--pr` 且无事件环境、仓库格式不合法） |
| 3 | 豁免过期、或 API/网络失败（不能把"查不到"当"通过"） |

### 4.4 两种运行环境

| 环境 | 数据来源 | resolved 判定 |
|---|---|---|
| CI（`pull_request` 事件） | REST `/pulls/{n}/comments` + GraphQL `reviewThreads` | ✅ 可判定（用 `GITHUB_TOKEN`） |
| 本地（无 token） | REST 匿名（公开仓可用） | ⚠️ `UNKNOWN` → 按"未处理"处理，并在输出里说明原因 |

**禁止**把"没有 token 所以查不到 resolved"当成通过——那正是今天事故的翻版。

## 5. 接口细节

```
GET  https://api.github.com/repos/{owner}/{repo}/pulls/{pr}/comments?per_page=100   # 分页
POST https://api.github.com/graphql                                                 # 仅 token 时
     query { repository(...) { pullRequest(number:) { reviewThreads(first:100) {
               nodes { isResolved comments(first:1){ nodes { databaseId } } } } } } }
```

- 目标仓库：`--repo`（默认读 `GITHUB_REPOSITORY`）
- PR 号：`--pr`（默认读 `GITHUB_EVENT_PATH` 里的 `pull_request.number`）
- token：`GITHUB_TOKEN` 环境变量（不落盘、不打印）
- 分页上限：`--max-pages 5`（500 条），超出直接报错而不是静默截断

## 6. 验收标准 (Acceptance Criteria)

- [x] 未回应的 reviewer 线程 → 退出码 1，且输出含评论 id 与路径 <!-- check: uv run pytest tests/test_pr_review_check.py -q --no-cov -k unaddressed -->
- [x] 有非 bot 回复 → 退出码 0 <!-- check: uv run pytest tests/test_pr_review_check.py -q --no-cov -k replied -->
- [x] 纯指令回复（`/resolve`、`@coderabbitai ignore`）不算回应 <!-- check: uv run pytest tests/test_pr_review_check.py -q --no-cov -k command_reply_not_counted -->
- [x] 已豁免（未到期）→ 退出码 0 且打印 WAIVED <!-- check: uv run pytest tests/test_pr_review_check.py -q --no-cov -k waived -->
- [x] 豁免过期 → 退出码 3 <!-- check: uv run pytest tests/test_pr_review_check.py -q --no-cov -k waiver_expired -->
- [x] 无 token 时 resolved 标 `UNKNOWN` 并按未处理算 <!-- check: uv run pytest tests/test_pr_review_check.py -q --no-cov -k unknown_without_token -->
- [x] API 失败（非 200）→ 退出码 3，不静默放行 <!-- check: uv run pytest tests/test_pr_review_check.py -q --no-cov -k api_failure -->
- [x] `ci.yml` 的 `pr-review` job 只在 `pull_request` 上运行 <!-- check: uv run pytest tests/test_pr_review_check.py -q --no-cov -k workflow_gate -->
- [x] 全量测试通过 <!-- check: uv run pytest -q -->
- [x] 类型检查通过 <!-- check: uv run mypy . -->
- [x] 未新增依赖 <!-- check: git diff --quiet -- pyproject.toml uv.lock -->

## 7. 实现约束 (Constraints)

- 网络：`httpx` + 必带 `timeout`（默认 20s）；**测试零网络**（transport 注入，照抄 `sources/http.py` 的 `HttpTransport` 端口）
- 类型：禁止 `Any` 泛滥；响应解析用 `Mapping[str, object]` + 显式收窄
- 数据建模：`@dataclass(frozen=True, slots=True)`（`ReviewThread` / `Verdict`）
- 日志：`logging`；结果走 `sys.stdout`；**禁止打印 token**
- 分支：`match/case`；圈复杂度 ≤ 10
- 分页与截断：任何"取到上限仍未结束"的情况必须报错

## 8. 风险与回退

| 风险 | 处理 |
|---|---|
| 误判"纯指令回复也算回应" → 门禁形同虚设 | §4.1 的最小长度与非指令判定 + 专门测试 |
| bot 回复被当成人工回应 | `user.type == "Bot"` 与 `[bot]` 后缀双判定 |
| 无 token 时"看不清 resolved"被当成通过 | 退出码 3/1 而非 0；输出显式 `UNKNOWN` |
| 合并后评论仍需处理（本门禁只管 open PR） | 明确写进 §3 非范围；合并后由 6d 这类整改卡处理 |
| 变成"催回复"的形式主义 | 卡里写死：**只判定"有没有回应"，不判定"回应对不对"** |

**回退**：删除脚本、测试、workflow job、`docs/reviews/`；不影响任何 `src/` 代码。

## 9. 预估

**0.5 天**（脚本 0.2d：REST 分页 + 线程归并 + 豁免；测试 0.2d；CI 与文档 0.1d）。

## 10. 修订记录

| # | 决策 | 原因 |
|---|---|---|
| 1 | 用 REST 拉评论 + GraphQL 取 resolved，而不是只看 REST | REST 不暴露 thread resolved 状态；只有 GraphQL 有 `reviewThreads.isResolved`，且 CI 有 `GITHUB_TOKEN` |
| 2 | 无 token 时 fail-loud（1/3）而不是 fail-open | "查不到"≠"没问题"；今天的事故正是 fail-open 造成的 |
| 3 | 豁免带到期日 | 与 evidence 豁免同纪律，避免新开一道自评后门 |
| 4 | 不自动 resolve | 机器替人签字等于没有签字（铁律 6 的精神） |

## 11. 交付记录（2026-12-13）

| 项 | 结果 |
|---|---|
| 新增文件 | `scripts/pr_review_check.py`、`tests/test_pr_review_check.py`（19 例）、`docs/reviews/{README.md,waivers.txt}` |
| 修改 | `.github/workflows/ci.yml`（新增 `pr-review` job，仅 `pull_request`，`pull-requests: read`） |
| 判定实现 | REST 分页（≤5 页，超限报错）+ GraphQL `reviewThreads.isResolved` + 线程归并 + 豁免（带到期日） |
| 无 token 行为 | 标 `UNKNOWN` 并按未处理算（fail-loud，有专门用例） |
| 验收 | `pytest` **1080 passed / 98.54%**；`ruff` 0；`mypy` 144 文件 0；`lint-imports` 8 kept |
| 已知限制 | 本门禁只判「有没有回应」，不判「回应是否有效」；有效性靠卡 6b 机读验收 + 人工 review |

**上线注意**：`pr-review` 首次要在某个 PR 上跑过一次，才会出现在 ruleset 的 required checks 候选里；
届时需在 Settings → Rules 手动加为第三个必填检查。

### 11.1 交付后事故与修正（PR #4，2026-12-13）

首跑 CI：`quality-gate` 与 `card-evidence` **双红**，`pr-review` 绿（7s）。根因与修法：

| 项 | 内容 |
|---|---|
| 现象 | 两个必填检查同时红；本地 Windows（3.15 / 3.11）全绿 |
| 根因 | 用例 `test_missing_pr_is_usage_error` 断言「缺 `--pr` → 退出码 2」，但 **CI 里 `GITHUB_EVENT_PATH` 恒存在**，脚本会从事件载荷读到 PR 号 → 实际返回 0 → 断言失败 → 全量 pytest 红 → `card-evidence` 内的 `pytest -q` 也红 |
| 证据 | 本地注入 `GITHUB_EVENT_PATH` 后再跑，`exit=0`（而非 `EXIT_USAGE=2`），与 CI 表现一致 |
| 修法 | 用例用 `monkeypatch.delenv` 隔离 `GITHUB_EVENT_PATH` / `GITHUB_REPOSITORY`，并在 docstring 写明为什么必须隔离 |
| 教训 | **凡是读取宿主环境变量的代码，其测试必须显式隔离环境**；否则「本地绿、CI 红」会成为常态 |

### 11.2 第二轮复审整改（PR #4 CodeRabbit，4 条）

首轮绿之后 CodeRabbit 对门禁本身提了 4 条，全部成立、全部已修（本条即"门禁审自己"）：

| # | 位置 | 严重度 | 问题 | 修法 |
|---|---|---|---|---|
| 1 | `.github/workflows/ci.yml` | **Major** | 触发面只有 `push`/`pull_request`/`dispatch`；**新增审查意见是独立事件**，旧成功状态会一直保留；回复后旧红也不会自动清除 | 增加 `pull_request_review`（submitted/edited/dismissed）与 `pull_request_review_comment`（created/edited/deleted）触发；job 条件放宽到 `startsWith(event_name, 'pull_request_review')`；授 `checks: write`，脚本在审查事件下把结论**回报到 PR head SHA**（`POST /repos/{repo}/check-runs`） |
| 2 | `pr_review_check.py:272` | Minor | GraphQL `reviewThreads(first: 100)` 无游标分页 → 第 101+ 个线程被误判 `UNRESOLVED` | 查询加 `after: $cursor` + `pageInfo{hasNextPage,endCursor}` 循环；超 `--max-pages` 显式失败 |
| 3 | `pr_review_check.py:257` | Minor | 多行纯命令（`/resolve` + `@coderabbitai ignore`）共 3 个词 → 被判实质回复 | 改为**逐行**判定：每行都是指令才算纯指令；含说明的正常回复仍算数 |
| 4 | `pr_review_check.py:302` | Minor | HTTP 200 也可能带顶层 `errors` + 部分 `data`，被当成功消费 | `graphql_data()` 先检查顶层 `errors`，非空即 `ApiError` |

新增 10 例回归测试（多行命令、命令+说明、GraphQL errors、两页游标、超上限、回报 head SHA、pull_request 事件不回报）。



