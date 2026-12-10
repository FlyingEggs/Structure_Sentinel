"""领域异常：输入不合法时抛结构化错误，由接口层转成返回码。"""

from __future__ import annotations


class SnapshotValidationError(ValueError):
    """快照或阈值输入不合法。

    Attributes:
        field: 出错字段的路径，例如 ``snapshot.zones[0].notional_usd``。
        detail: 人类可读的原因说明。
    """

    def __init__(self, field: str, detail: str) -> None:
        self.field = field
        self.detail = detail
        super().__init__(f"{field}: {detail}")
