"""骨架冒烟测试：确认分层包可被正常导入，防止打包与路径配置回归。"""

from __future__ import annotations

import importlib

import pytest

LAYER_PACKAGES: tuple[str, ...] = (
    "structure_sentinel.api",
    "structure_sentinel.models",
    "structure_sentinel.services",
)


@pytest.mark.parametrize("package_name", LAYER_PACKAGES)
def test_layer_package_is_importable(package_name: str) -> None:
    """每个分层都必须是可独立导入的子包。"""
    module = importlib.import_module(package_name)
    assert module.__name__ == package_name
