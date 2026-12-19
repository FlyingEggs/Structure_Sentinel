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
    """services 顶层 + engine 全目录 + app 全目录 + execution 全目录 + backtest 全目录。

    卡 6a：把 ``execution`` / ``backtest`` 纳入扫描（此前它们是盲区：
    品种名或判定阈值被复制进去，没有任何测试会红）。
    """
    files = sorted((PACKAGE_ROOT / "services").glob("*.py"))
    for package in ("engine", "app", "execution", "backtest"):
        directory = PACKAGE_ROOT / package
        if directory.is_dir():
            files.extend(sorted(directory.rglob("*.py")))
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
    """自检：扫描范围不能为空，且必须覆盖 execution / backtest（卡 6a 扩面）。"""
    names = {path.name for path in _scanned_files()}

    assert "pipeline.py" in names
    assert "panel.py" in names
    assert "order_translator.py" in names  # execution
    assert "runner.py" in names  # backtest


# —— 卡 8-6：燃料相关模块只能按「燃料形态」分支，不能按 asset_class / 品种名分支 ——
FUEL_SCOPE: tuple[Path, ...] = (
    *sorted((ENGINE_DIR / "layers").glob("*.py")),
    PACKAGE_ROOT / "services" / "anchor.py",
    PACKAGE_ROOT / "services" / "fuel_structure.py",
)
# 定向禁词：不能把 asset_class 加进全局 INSTRUMENT_TOKENS ——
# `services/decision.py::data_gaps` 本来就带 asset_class 参数名
FUEL_BRANCH_TOKENS = ("asset_class", *INSTRUMENT_TOKENS)


def test_fuel_modules_have_no_asset_class_branch() -> None:
    """L3 燃料层不得按资产类别/品种名分支（只能按 fuel_type 形态分支）。"""
    names = {path.name for path in FUEL_SCOPE}
    assert "fuel_structure.py" in names  # 自检：确实扫到了 L3 模块
    offenders = []
    for path in FUEL_SCOPE:
        text = path.read_text(encoding="utf-8")
        leaked = [token for token in FUEL_BRANCH_TOKENS if token in text]
        if leaked:
            offenders.append(f"{path.name}: {leaked}")

    assert offenders == []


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
