"""卡 6f：测试环境隔离的契约测试（默认不应看到宿主注入的环境变量）。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
THIS_FILE = Path(__file__).resolve()
CHILD_TARGET = f"{THIS_FILE}::test_denylist_is_cleared"
CHILD_TIMEOUT_S = 120

# 覆盖「精确名」与「前缀匹配」两类，以及 PR #4 的两个直接肇事者
SAMPLED_NAMES: tuple[str, ...] = (
    "CI",
    "GITHUB_EVENT_PATH",
    "GITHUB_REPOSITORY",
    "GITHUB_TOKEN",
    "COINGLASS_API_KEY",
    "FRED_API_KEY",
)


def test_samples_cover_both_kinds() -> None:
    """采样必须同时覆盖「精确名」与「GITHUB_ 前缀」——否则隔离可能只测到一半。"""
    assert "CI" in SAMPLED_NAMES
    assert any(name.startswith("GITHUB_") for name in SAMPLED_NAMES)


@pytest.mark.parametrize("name", SAMPLED_NAMES)
def test_denylist_is_cleared(name: str) -> None:
    """无论宿主是否设置，测试内一律看不到这些变量。"""
    assert name not in os.environ


def test_case_can_opt_in_via_monkeypatch(monkeypatch: pytest.MonkeyPatch) -> None:
    """隔离只删不封：用例可以显式设置，明确表达「我需要这个变量」。"""
    monkeypatch.setenv("COINGLASS_API_KEY", "test-key")
    monkeypatch.setenv("GITHUB_EVENT_PATH", "/tmp/event.json")

    assert os.environ["COINGLASS_API_KEY"] == "test-key"
    assert os.environ["GITHUB_EVENT_PATH"] == "/tmp/event.json"


def test_subprocess_proof_of_wiring(tmp_path: Path) -> None:
    """子进程里注入 GITHUB_EVENT_PATH / CI，隔离 fixture 仍必须把它们清掉。

    只断言「变量不在」证明不了 fixture 生效（宿主可能本来就没有）；
    这里把变量硬塞给子进程，再让子进程跑同一组断言——真正验证接线。
    """
    event = tmp_path / "event.json"
    event.write_text('{"pull_request": {"number": 4}}', encoding="utf-8")
    child_env = {
        **os.environ,
        "GITHUB_EVENT_PATH": str(event),
        "GITHUB_REPOSITORY": "owner/repo",
        "CI": "true",
    }

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            CHILD_TARGET,
            "-q",
            "--no-cov",
            "-p",
            "no:cacheprovider",
        ],
        cwd=ROOT,
        env=child_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=CHILD_TIMEOUT_S,
        check=False,
    )

    assert result.returncode == 0, result.stdout[-2000:]
