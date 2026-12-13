"""架构铁律：引擎层与 services 顶层不得出现品种名（加品种只能靠适配器）。

注意：本测试扫描**真实仓库源码**而不是 ``__file__`` 相对路径。
mutmut 的沙箱（``mutants/``）会同时写入所有变异体（例如 ``"btc"`` 的大写变异 ``"BTC"``），
若按相对路径扫描会在沙箱内恒失败、导致变异测试无法收集统计。
"""

from __future__ import annotations

from pathlib import Path

SKIP_DIR_NAME = "mutants"


def _repo_root() -> Path:
    """向上找到第一个含 ``pyproject.toml`` 且不是 mutmut 沙箱的目录。"""
    for candidate in Path(__file__).resolve().parents:
        if candidate.name != SKIP_DIR_NAME and (candidate / "pyproject.toml").is_file():
            return candidate
    raise AssertionError("无法定位仓库根目录：未找到 pyproject.toml")


PACKAGE_ROOT = _repo_root() / "src" / "structure_sentinel"
ENGINE_DIR = PACKAGE_ROOT / "engine"
# 数据层与适配层本身就是品种相关代码，允许出现品种名
ALLOWED_DIRS: tuple[Path, ...] = (
    PACKAGE_ROOT / "services" / "adapters",
    PACKAGE_ROOT / "services" / "sources",
)
INSTRUMENT_TOKENS = (
    "BTC",
    "ETH",
    "NVDA",
    "MSFT",
    "GOOGL",
    "TSLA",
    "XAU",
    "RB2",
    "螺纹",
    "豆粕",
    "黄金",
    "白银",
)


def _scanned_files() -> list[Path]:
    """services 顶层模块 + engine 全目录（白名单目录除外）。"""
    files = sorted((PACKAGE_ROOT / "services").glob("*.py"))
    if ENGINE_DIR.is_dir():
        files.extend(sorted(ENGINE_DIR.rglob("*.py")))
    # 卡 6c：组合根同样不许出现品种名（它只做装配，更不该有品种分支）
    app_dir = PACKAGE_ROOT / "app"
    if app_dir.is_dir():
        files.extend(sorted(app_dir.rglob("*.py")))
    return [
        path
        for path in files
        if not any(allowed in path.parents for allowed in ALLOWED_DIRS)
    ]


def test_engine_layer_has_no_instrument_names() -> None:
    """引擎层出现品种名，说明品种逻辑泄漏了。"""
    offenders = []
    for path in _scanned_files():
        text = path.read_text(encoding="utf-8")
        leaked = [token for token in INSTRUMENT_TOKENS if token in text]
        if leaked:
            offenders.append(f"{path.name}: {leaked}")

    assert offenders == []


def test_scan_covers_services_and_engine() -> None:
    """自检：扫描范围不能为空，否则上面那条测试会永远通过。"""
    names = {path.name for path in _scanned_files()}

    assert "pipeline.py" in names
    assert "panel.py" in names


OUTER_LAYER_IMPORTS = (
    "services.adapters",
    "services.sources",
    "structure_sentinel.execution",
    "structure_sentinel.api",
)


def test_engine_does_not_import_outer_layers() -> None:
    """engine 不得依赖适配层/数据层/执行层/接口层（import-linter 的单测版）。"""
    offenders = []
    for path in sorted(ENGINE_DIR.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        leaked = [token for token in OUTER_LAYER_IMPORTS if token in text]
        if leaked:
            offenders.append(f"{path.relative_to(ENGINE_DIR)}: {leaked}")

    assert offenders == []


def test_engine_scan_is_not_empty() -> None:
    """自检：engine 目录必须有层文件，否则上面那条会空转。"""
    assert (ENGINE_DIR / "layers").is_dir()
    assert (ENGINE_DIR / "pipeline.py").is_file()


BACKTEST_DIR = PACKAGE_ROOT / "backtest"
# 回测只能复用引擎判定，禁止把阈值/判定逻辑复制一份（否则回测与实盘分叉）
FORBIDDEN_BACKTEST_TOKENS = (
    "asymmetry_tolerance",
    "adx_trend_threshold",
    "odds_threshold",
    "priced_probability",
)


def test_backtest_reuses_engine_instead_of_copying_thresholds() -> None:
    """回测子包不得出现任何判定阈值名。"""
    offenders = []
    for path in sorted(BACKTEST_DIR.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        leaked = [token for token in FORBIDDEN_BACKTEST_TOKENS if token in text]
        if leaked:
            offenders.append(f"{path.name}: {leaked}")

    assert offenders == []


def test_backtest_calls_run_pipeline() -> None:
    """自检：runner 必须真的调用引擎，否则上面的断言会空转。"""
    runner = BACKTEST_DIR / "runner.py"
    assert runner.is_file()
    assert "run_pipeline" in runner.read_text(encoding="utf-8")
