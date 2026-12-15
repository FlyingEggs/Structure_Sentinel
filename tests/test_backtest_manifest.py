"""审计清单：canonical 序列化、内容哈希与 ``backtest_id`` 的确定性。"""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path

import pytest

from structure_sentinel.backtest.manifest import (
    build_manifest,
    canonical_json,
    combined_data_hash,
    data_hash,
    engine_version,
    inputs_hash,
    sha256_text,
)
from structure_sentinel.models.contracts import Bar, EngineInput, Manifest
from structure_sentinel.models.market import LiquidationZone, MarketSnapshot
from structure_sentinel.services.adapters.btc import BTC_PARAMS
from structure_sentinel.services.thresholds import DEFAULT_THRESHOLDS

HEX_LENGTH = 64
BARS = (
    Bar(
        timestamp="2026-01-01T00:00:00+00:00",
        open=100.0,
        high=101.0,
        low=99.0,
        close=100.5,
        volume=10.0,
    ),
    Bar(
        timestamp="2026-01-01T01:00:00+00:00",
        open=100.5,
        high=101.5,
        low=99.5,
        close=101.0,
        volume=12.0,
    ),
)


def test_canonical_json_sorts_keys() -> None:
    """同一份内容必须得到同一段文本（否则 id 会随插入顺序漂移）。"""
    assert canonical_json({"b": 1, "a": [2, 3]}) == '{"a":[2,3],"b":1}'


def test_canonical_json_keeps_chinese_un_escaped() -> None:
    """中文不转义：清单哈希的文本口径必须与快照一致（不是 `\\uXXXX`）。"""
    assert canonical_json({"k": "中"}) == '{"k":"中"}'


def test_sha256_text_is_hex64() -> None:
    assert len(sha256_text("x")) == HEX_LENGTH


def test_data_hash_detects_any_change() -> None:
    """K 线任一字段变化都要改变哈希（否则无法证明"数据没被换过"）。"""
    base = data_hash(BARS)
    changed = data_hash((BARS[0], replace(BARS[1], volume=99.0)))

    assert len(base) == HEX_LENGTH
    assert base == data_hash(BARS)
    assert base != changed


def test_engine_version_is_content_hash() -> None:
    """引擎版本是源码内容哈希：稳定、非空、不是手写字符串。"""
    first = engine_version()

    assert len(first) == HEX_LENGTH
    assert first == engine_version()
    assert first != sha256_text("0.1.0")


def test_engine_version_handles_missing_engine_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """引擎目录缺失时也要给出确定值（不是崩），便于在裁剪环境里跑回测。"""
    monkeypatch.setattr(
        "structure_sentinel.backtest.manifest.ENGINE_PACKAGE", tmp_path / "none"
    )

    version = engine_version()

    assert len(version) == HEX_LENGTH
    assert version == sha256_text("[]")


def test_engine_version_hashes_sorted_file_contents(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """引擎版本 = 「(相对路径, 内容) 列表」的 canonical JSON 哈希（路径与内容都参与）。"""
    package = tmp_path / "engine"
    (package / "nested").mkdir(parents=True)
    (package / "b.py").write_text("x = 2\n", encoding="utf-8")
    (package / "nested" / "a.py").write_text("y = 1\n", encoding="utf-8")
    (package / "readme.txt").write_text("忽略非 .py 文件", encoding="utf-8")
    monkeypatch.setattr("structure_sentinel.backtest.manifest.ENGINE_PACKAGE", package)

    version = engine_version()

    assert version == sha256_text(
        canonical_json([["b.py", "x = 2\n"], ["nested/a.py", "y = 1\n"]])
    )


def test_build_manifest_is_deterministic() -> None:
    """同输入 ⇒ 同 id（可复现的最低要求）。"""
    first = build_manifest(
        data_hash=data_hash(BARS), params=BTC_PARAMS, thresholds=DEFAULT_THRESHOLDS
    )
    second = build_manifest(
        data_hash=data_hash(BARS), params=BTC_PARAMS, thresholds=DEFAULT_THRESHOLDS
    )

    assert first == second
    assert first.backtest_id == first.backtest_id
    assert first.backtest_id != first.data_hash


def test_manifest_changes_when_engine_inputs_change() -> None:
    """清算区变了就是另一份回测：``backtest_id`` 必须跟着变。"""
    inputs = (
        EngineInput(
            market=MarketSnapshot(as_of="2026-01-01T00:00:00+00:00", price=100.0)
        ),
    )
    other = (
        EngineInput(
            market=MarketSnapshot(
                as_of="2026-01-01T00:00:00+00:00",
                price=100.0,
                zones=(LiquidationZone(price=98.0, notional_usd=1e8, side="long"),),
            )
        ),
    )

    assert combined_data_hash(BARS, inputs) != combined_data_hash(BARS, other)
    base = build_manifest(
        data_hash=combined_data_hash(BARS, inputs),
        params=BTC_PARAMS,
        thresholds=DEFAULT_THRESHOLDS,
    )
    changed = build_manifest(
        data_hash=combined_data_hash(BARS, other),
        params=BTC_PARAMS,
        thresholds=DEFAULT_THRESHOLDS,
    )
    assert base.backtest_id != changed.backtest_id


def test_manifest_changes_when_params_or_thresholds_change() -> None:
    """参数或阈值变化必须换 id，否则两次不同逻辑的回测会共用同一张身份证。"""
    base = build_manifest(
        data_hash=data_hash(BARS), params=BTC_PARAMS, thresholds=DEFAULT_THRESHOLDS
    )
    other_params = build_manifest(
        data_hash=data_hash(BARS),
        params=replace(BTC_PARAMS, stop_distance_pct=0.03),
        thresholds=DEFAULT_THRESHOLDS,
    )
    other_thresholds = build_manifest(
        data_hash=data_hash(BARS),
        params=BTC_PARAMS,
        thresholds=replace(DEFAULT_THRESHOLDS, odds_threshold=1.8),
    )

    assert base.backtest_id != other_params.backtest_id
    assert base.backtest_id != other_thresholds.backtest_id
    assert base.params_hash != other_params.params_hash
    assert base.thresholds_hash != other_thresholds.thresholds_hash


def test_combined_data_hash_uses_named_sections() -> None:
    """联合哈希的键名固定为 bars / inputs（键被改写会悄悄换掉 id）。"""
    inputs = (
        EngineInput(
            market=MarketSnapshot(as_of="2026-01-01T00:00:00+00:00", price=100.0)
        ),
    )

    expected = sha256_text(
        canonical_json({"bars": data_hash(BARS), "inputs": inputs_hash(inputs)})
    )

    assert combined_data_hash(BARS, inputs) == expected


def test_build_manifest_returns_exact_fields() -> None:
    """清单字段逐项钉死：五个 hash 都要对上，id 由字面键名重算。"""
    data = data_hash(BARS)
    params_hash = sha256_text(canonical_json(asdict(BTC_PARAMS)))
    thresholds_hash = sha256_text(canonical_json(asdict(DEFAULT_THRESHOLDS)))
    version = engine_version()
    expected_id = sha256_text(
        canonical_json(
            {
                "data": data,
                "params": params_hash,
                "thresholds": thresholds_hash,
                "engine": version,
            }
        )
    )

    manifest = build_manifest(
        data_hash=data, params=BTC_PARAMS, thresholds=DEFAULT_THRESHOLDS
    )

    assert manifest == Manifest(
        backtest_id=expected_id,
        data_hash=data,
        params_hash=params_hash,
        thresholds_hash=thresholds_hash,
        engine_version=version,
    )
