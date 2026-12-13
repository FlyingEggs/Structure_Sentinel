# 开发任务卡

## 1. 目标 (Objective)
[一句话描述要完成的功能，例如：为系统添加基于 JWT 的用户登录鉴权]

## 2. 修改范围 (In-Scope)
- [ ] 文件：`src/auth/jwt_handler.py` (新增)
- [ ] 文件：`src/api/routes.py` (修改路由)

## 3. 非任务范围 (Out-of-Scope) - 绝对不要碰
- [ ] 不要修改现有的数据库 User 模型
- [ ] 不要修改前端的请求拦截器
- [ ] **不要添加任何自动重试逻辑**

## 4. 实现约束 (Constraints)
- 必须使用 PyJWT 库
- 必须处理 Token 过期异常

## 5. 验收标准 (Acceptance Criteria)

> **机读语法（卡 6b 起强制）**：每条验收项后面加一个 HTML 注释 `<!-- check: 命令 -->`。
> 渲染时不可见，但 `scripts/card_check.py` 会执行它，**只看退出码**（0 = 通过）。
>
> ```markdown
> - [x] 单元测试通过 <!-- check: uv run pytest tests/test_auth.py -q -->
> - [x] 布局未被改动 <!-- check: git diff --quiet -- src/api/routes.py -->
> - [ ] 夜间变异全绿 ⚠️ BLOCKED: runner 资源不足 <!-- blocked-by: mutation.yml#run-123 -->
> ```
>
> 规则：
> 1. `- [x]` **必须**带 `check`；缺标注 = 卡片不合规（退出码 2）；
> 2. `- [ ]` 可以不带（尚未完成）；
> 3. 命令前缀必须是白名单：`uv run ` / `git diff ` / `git status ` / `git log ` / `python -c `；
> 4. 「零改动 / 未触碰 / 未新增」类**必须**用 `git diff --quiet -- <path>`
>    （`--stat` 恒返回 0，写它等于永不失败，会被判不合规）；
> 5. 做不了的项写 `⚠️ BLOCKED: 原因` + `<!-- blocked-by: 解除条件 -->`，
>    且该卡**不能**标 `✅ 已完成`。
> 6. 跑**子集**测试时必须带 `--no-cov`：本仓 `addopts` 带 `--cov-fail-under=80`，
>    只跑几个文件必然低于阈值而被判失败（`uv run pytest tests/test_a.py -q --no-cov`）。

- [ ] 提供对应的单元测试，覆盖正常流程和过期流程 <!-- check: uv run pytest tests/test_auth.py -q -->
- [ ] 通过本地的 `uv run pytest` 和 `uv run ruff check .` <!-- check: uv run pytest -q -->

## 6. 状态机（卡 6b 起）

| 状态 | 允许进入的条件（机器判定） | 禁止 |
|---|---|---|
| 📝 待批准 | 文件存在 | 写业务代码（AGENTS 硬门禁） |
| 🚧 进行中 | — | 声称完成 |
| ✅ 已完成 | `card_check.py --strict` 通过 + 证据已提交 + 无 BLOCKED 项 | 文字结账、挂后续卡 |
| ⛔ 阻塞 | 至少一条 BLOCKED 且 `blocked-by` 可解析 | 与 ✅ 同时出现 |

