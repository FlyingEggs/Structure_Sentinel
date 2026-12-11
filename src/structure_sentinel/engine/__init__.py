"""引擎层：十层决策流水线（零 I/O、零品种名）。

依赖方向：``engine`` 只能依赖 ``models`` 与 ``services`` 的判定函数，
**不得**依赖适配层、数据层、执行层或接口层（import-linter 契约 + 架构测试双保险）。
"""

from __future__ import annotations

__all__ = ["run_pipeline"]

from structure_sentinel.engine.pipeline import run_pipeline
