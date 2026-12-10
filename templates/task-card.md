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
- [ ] 提供对应的单元测试，覆盖正常流程和过期流程
- [ ] 通过本地的 `uv run pytest` 和 `uv run ruff check .`
