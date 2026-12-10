"""服务层公开接口。

``structure_sentinel.api`` 只允许 import ``structure_sentinel.services``，因此领域异常也从这里导出，
避免接口层直接触碰 ``structure_sentinel.models``（由 import-linter 契约强制）。
"""

from __future__ import annotations

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services.sources import DataSourceError

__all__ = ["DataSourceError", "SnapshotValidationError"]
