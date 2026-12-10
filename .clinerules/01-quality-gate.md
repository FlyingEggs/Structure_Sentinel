# Quality Gate — Cline Workspace Rules (Python)

本项目的工程底线以根目录 `AGENTS.md` 为唯一事实来源。以下规则是对 `AGENTS.md` 中**最容易被 AI 绕过**的条款的强化声明。

## 测试失败的修复方式
当 `pytest` 失败时，允许的修复方式是：**修正实现代码**，或**修正测试中确实写错的期望值**。
**禁止**通过以下方式让测试“变绿”：
- 添加 `@pytest.mark.skip` 或 `pytest.skip()`
- 删除或弱化 `assert` 断言
- 使用 `unittest.mock.patch` 直接替换被测的真实核心逻辑

如果测试失败的原因不明确，先停下来向用户说明，而不是自行“修复”。

## 类型检查的处理
当 `mypy` 报错时，应当修正类型注解。如果遇到第三方库没有 stub 文件等客观原因必须忽略，**必须**使用 `# type: ignore[错误代码]` 并在后面加上 `# reason: 说明原因`，禁止使用裸的 `# type: ignore`。

## 云端双重审查意识
本项目启用了 CodeRabbit 和 Greptile 作为云端门禁。
你在本地修改代码时，必须提前模拟 Greptile 的全局视角：**如果修改了公共函数、接口或数据结构，请主动检查所有调用方和依赖方，确保不会造成跨文件的逻辑断裂。**

## Python 实现质量硬规则
1. 类型提示：禁止 typing.List/Dict/Optional，必须用 list/dict/X | None。
2. 数据建模：内部模型用 @dataclass(frozen=True, slots=True)；仅外部输入用 Pydantic 且 strict=True。
3. 资源管理：禁止手写 acquire/release 配对，必须用 @contextmanager 或 with。
4. 测试写法：结构相似的测试必须用 @pytest.mark.parametrize；共享 setup 必须抽 fixture。
5. 分支逻辑：多字段分发优先用 match/case，禁止 3 层以上 if/elif 嵌套。

## 强制规格先行 (HARD-GATE)
在任何涉及新增文件或跨文件修改的任务中，你**必须**先输出一份符合 `templates/task-card.md` 的「开发任务卡」。
在我明确回复“批准”之前，**严禁**写任何业务代码。如果你擅自扩大修改范围，视为任务失败。
