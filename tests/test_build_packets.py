"""卡 9-30：`scripts/build_packets.py` —— 池 + 缓存 + 十层行 → packet.json / manifest。"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts import build_packets as script
from structure_sentinel.services.bars_pool import BarPoint, PoolEntry, dump_bars

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
STAMP = "2026-12-21T12:00:00Z"
BAR_A = BarPoint("2026-12-18", 1.0, 2.0, 0.5, 1.5, 10.0)
BAR_B = BarPoint("2026-12-19", 1.5, 2.5, 1.0, 2.0, 20.0)
US = PoolEntry(asset="us", symbol="NVDA", market=105)
CRYPTO = PoolEntry(asset="crypto", symbol="ETHUSDT")
COMMODITY = PoolEntry(asset="commodity", symbol="RB")
POOL_PAYLOAD: dict[str, object] = {
    "version": 1,
    "assets": {
        "crypto": [{"symbol": "ETHUSDT"}],
        "us": [{"symbol": "NVDA", "market": 105}],
        "commodity": [{"symbol": "RB"}],
    },
}
WATCHLIST_PAYLOAD: dict[str, object] = {
    "meta": {"title": "全品种十层日报 · 2026-12-21", "generated_at": STAMP},
    "instruments": [
        {
            "tier": "WAIT",
            "symbol": "NVDA",
            "decision": "WAIT_CONFIRMATION",
            "direction": "LONG",
            "reasoning": {"layer_0_trend": "UP"},
            "extra": "ignored",
        }
    ],
    "notes": [],
}
TWO = 2
THREE = 3


def _seed_pool(tmp_path: Path, payload: object = None) -> Path:
    path = tmp_path / "pool.json"
    path.write_text(
        json.dumps(POOL_PAYLOAD if payload is None else payload), encoding="utf-8"
    )
    return path


def _seed_bars(bars_dir: Path, entry: PoolEntry, bars: tuple[BarPoint, ...]) -> None:
    path = bars_dir / entry.asset / f"{entry.symbol}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        dump_bars(entry, bars, source="eastmoney", fetched_at="2026-12-21T04:28:37Z"),
        encoding="utf-8",
    )


def _seed_watchlist(tmp_path: Path, payload: object = None) -> Path:
    path = tmp_path / "watchlist.json"
    path.write_text(
        json.dumps(WATCHLIST_PAYLOAD if payload is None else payload), encoding="utf-8"
    )
    return path


def _run(*argv: str) -> int:
    return script.main(list(argv), clock=lambda: NOW)


def _base_args(tmp_path: Path) -> list[str]:
    return [
        "--pool",
        str(_seed_pool(tmp_path)),
        "--bars-dir",
        str(tmp_path / "bars"),
        "--out-dir",
        str(tmp_path / "packets"),
    ]


# --------------------------------------------------------------------- 端到端写盘


def test_main_writes_packets_and_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_bars(tmp_path / "bars", US, (BAR_A, BAR_B))
    watchlist = _seed_watchlist(tmp_path)

    rc = _run(*_base_args(tmp_path), "--watchlist-json", str(watchlist), "--json")

    assert rc == script.EXIT_OK
    out_dir = tmp_path / "packets"
    nvda = json.loads((out_dir / "us" / "NVDA.json").read_text(encoding="utf-8"))
    assert nvda["version"] == 1
    assert nvda["generated_at"] == STAMP
    assert nvda["pool"] == {"asset": "us", "symbol": "NVDA", "market": 105}
    assert nvda["bars"]["status"] == "OK"
    assert nvda["bars"]["count"] == TWO
    assert nvda["bars"]["stale_days"] == TWO
    assert isinstance(nvda["ten_layer"], dict)
    assert nvda["ten_layer"]["tier"] == "WAIT"
    assert "extra" not in nvda["ten_layer"]
    assert nvda["data_gaps"] == []
    eth = json.loads((out_dir / "crypto" / "ETHUSDT.json").read_text(encoding="utf-8"))
    assert eth["bars"] == {"status": "MISSING"}
    assert eth["ten_layer"] == "MISSING"
    assert eth["data_gaps"] == ["bars", "ten_layer"]
    manifest_text = (out_dir / "manifest.json").read_text(encoding="utf-8")
    manifest = json.loads(manifest_text)
    assert manifest["version"] == 1
    assert manifest["generated_at"] == STAMP
    assert manifest["as_of"] == "2026-12-21"
    assert manifest["pool_size"] == THREE
    assert manifest["written"] == THREE
    assert manifest["with_bars"] == 1
    assert manifest["with_ten_layer"] == 1
    assert [row["path"] for row in manifest["rows"]] == [
        "crypto/ETHUSDT.json",
        "us/NVDA.json",
        "commodity/RB.json",
    ]
    assert capsys.readouterr().out == manifest_text
    assert list(tmp_path.rglob("*.tmp")) == []


def test_main_table_output_all_missing_still_returns_0(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = _run(*_base_args(tmp_path))

    assert rc == script.EXIT_OK
    assert capsys.readouterr().out.splitlines() == [
        script.TABLE_HEADER,
        "crypto ETHUSDT MISSING 0 0 0 false bars,ten_layer",
        "us NVDA MISSING 0 0 0 false bars,ten_layer",
        "commodity RB MISSING 0 0 0 false bars,ten_layer",
    ]


def test_main_filter_by_asset_and_symbols(tmp_path: Path) -> None:
    rc = _run(*_base_args(tmp_path), "--asset", "us", "--symbols", "nvda")

    assert rc == script.EXIT_OK
    manifest = json.loads(
        (tmp_path / "packets" / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["pool_size"] == 1
    assert [row["symbol"] for row in manifest["rows"]] == ["NVDA"]


def test_main_dry_run_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = _run(*_base_args(tmp_path), "--dry-run", "--json")

    assert rc == script.EXIT_OK
    assert not (tmp_path / "packets").exists()
    manifest = json.loads(capsys.readouterr().out)
    assert manifest["written"] == THREE
    assert manifest["with_bars"] == 0


def test_main_out_overrides_manifest_path(tmp_path: Path) -> None:
    custom = tmp_path / "elsewhere" / "custom-manifest.json"

    rc = _run(*_base_args(tmp_path), "--out", str(custom))

    assert rc == script.EXIT_OK
    assert custom.is_file()
    assert not (tmp_path / "packets" / "manifest.json").exists()


# ------------------------------------------------------------------ 参数 / 输入错误


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (("--tail", "0"), "--tail 必须 ≥ 1"),
        (("--symbols", "NVDA"), "--symbols 需要同时给 --asset"),
    ],
)
def test_main_rejects_bad_args(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    extra: tuple[str, ...],
    message: str,
) -> None:
    rc = _run(*_base_args(tmp_path), *extra)

    assert rc == script.EXIT_INPUT_ERROR
    captured = capsys.readouterr()
    assert message in captured.err
    assert captured.out == ""


def test_main_missing_pool_returns_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = _run("--pool", str(tmp_path / "nope.json"), "--out-dir", str(tmp_path / "p"))

    assert rc == script.EXIT_INPUT_ERROR
    assert "品种池文件不存在" in capsys.readouterr().err


def test_main_bad_pool_json_returns_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pool = _seed_pool(tmp_path, payload={"assets": "x"})

    rc = _run("--pool", str(pool), "--out-dir", str(tmp_path / "p"))

    assert rc == script.EXIT_INPUT_ERROR
    assert "assets 必须是 JSON 对象" in capsys.readouterr().err


def test_main_filter_without_match_returns_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = _run(*_base_args(tmp_path), "--asset", "crypto", "--symbols", "NOPE")

    assert rc == script.EXIT_INPUT_ERROR
    assert "筛选后没有品种" in capsys.readouterr().err


def test_main_watchlist_missing_file_returns_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = _run(*_base_args(tmp_path), "--watchlist-json", str(tmp_path / "nope.json"))

    assert rc == script.EXIT_INPUT_ERROR
    assert "build_packets.watchlist" in capsys.readouterr().err


def test_main_watchlist_bad_json_returns_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "watchlist.json"
    path.write_text("{", encoding="utf-8")

    rc = _run(*_base_args(tmp_path), "--watchlist-json", str(path))

    assert rc == script.EXIT_INPUT_ERROR
    assert "build_packets.watchlist" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "十层日报 JSON 必须是对象"),
        ({"instruments": {}}, "instruments 必须是数组"),
    ],
)
def test_main_watchlist_bad_shape_returns_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    payload: object,
    message: str,
) -> None:
    path = _seed_watchlist(tmp_path, payload=payload)

    rc = _run(*_base_args(tmp_path), "--watchlist-json", str(path))

    assert rc == script.EXIT_INPUT_ERROR
    assert message in capsys.readouterr().err


# ---------------------------------------------------------------- 坏缓存 / 写盘失败


def test_main_bad_cache_is_treated_as_missing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    cache = tmp_path / "bars" / "us" / "NVDA.json"
    cache.parent.mkdir(parents=True)
    cache.write_text("{", encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger="scripts.build_packets"):
        rc = _run(*_base_args(tmp_path))

    assert rc == script.EXIT_OK
    assert any("缓存不可用" in record.getMessage() for record in caplog.records)
    nvda = json.loads(
        (tmp_path / "packets" / "us" / "NVDA.json").read_text(encoding="utf-8")
    )
    assert nvda["bars"] == {"status": "MISSING"}


def test_main_write_failure_returns_1_when_everything_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    blocked = tmp_path / "blocked"
    blocked.write_text("not a directory", encoding="utf-8")

    with caplog.at_level(logging.WARNING, logger="scripts.build_packets"):
        rc = script.main(
            [
                "--pool",
                str(_seed_pool(tmp_path)),
                "--bars-dir",
                str(tmp_path / "bars"),
                "--out-dir",
                str(blocked),
            ],
            clock=lambda: NOW,
        )

    assert rc == script.EXIT_EMPTY
    assert capsys.readouterr().err.count("manifest 写盘失败") == 1
    assert any("写包失败" in record.getMessage() for record in caplog.records)


# ------------------------------------------------------------------------ 小部件


def test_watchlist_index_keeps_first_symbol_and_skips_bad_rows() -> None:
    index = script._watchlist_index(
        {
            "instruments": [
                {"symbol": " nvda ", "tier": "A"},
                {"symbol": "NVDA", "tier": "B"},
                {"tier": "C"},
                "junk",
            ]
        }
    )

    assert index == {"NVDA": {"symbol": " nvda ", "tier": "A"}}


def test_read_cache_handles_missing_and_wrong_symbol(tmp_path: Path) -> None:
    assert script._read_cache(tmp_path / "absent.json", US) is None
    wrong = tmp_path / "wrong.json"
    wrong.write_text(
        dump_bars(CRYPTO, (BAR_A,), source="eastmoney", fetched_at=STAMP),
        encoding="utf-8",
    )

    assert script._read_cache(wrong, US) is None


def test_relpath_is_posix_relative() -> None:
    assert script._relpath(US) == "us/NVDA.json"
    assert script._relpath(CRYPTO) == "crypto/ETHUSDT.json"
