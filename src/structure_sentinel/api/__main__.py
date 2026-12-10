"""支持 ``python -m structure_sentinel.api`` 直接运行面板。"""

from __future__ import annotations

import sys

from structure_sentinel.api.cli import main

if __name__ == "__main__":
    sys.exit(main())
