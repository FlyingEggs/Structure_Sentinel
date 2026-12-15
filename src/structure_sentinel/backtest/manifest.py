"""回测审计清单：把「数据 + 参数 + 阈值 + 引擎版本」压成一个可核对的 ``backtest_id``。

为什么要 canonical 序列化：同一份输入必须得到同一个 id，否则"可复现"就是空话。
规则：键排序、``separators=(",", ":")``、``ensure_ascii=False``、float 用 Python ``repr``（json 默认行为）。

引擎版本用**源码内容哈希**而不是手写版本号：引擎改一个字符，id 就变，
避免"忘了 bump 版本号"导致两份不同逻辑的回测共用同一个 id。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from structure_sentinel.models.contracts import (
    Bar,
    EngineInput,
    InstrumentParams,
    Manifest,
)
from structure_sentinel.services.thresholds import Thresholds

ENGINE_PACKAGE = Path(__file__).resolve().parents[1] / "engine"
ENGINE_GLOB = "*.py"
ENCODING = "utf-8"
CANONICAL_OPTIONS: dict[str, Any] = {
    "sort_keys": True,
    "separators": (",", ":"),
    "ensure_ascii": False,
}


def canonical_json(payload: Any) -> str:
    """稳定的 JSON 文本（键排序 + 紧凑分隔符）。"""
    return json.dumps(payload, **CANONICAL_OPTIONS)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode(ENCODING)).hexdigest()


def data_hash(bars: Sequence[Bar]) -> str:
    """K 线的内容哈希（时间 + OHLCV 全参与）。"""
    return sha256_text(canonical_json([asdict(bar) for bar in bars]))


def inputs_hash(engine_inputs: Sequence[EngineInput]) -> str:
    """引擎输入（清算区/资金/事件/质量…）的内容哈希。

    为什么必须单独算：清算区换了就是另一份回测，只哈希 K 线会让两次结果不同、
    ``backtest_id`` 却相同——那等于把"可复现"做成了假的。
    """
    return sha256_text(canonical_json([asdict(item) for item in engine_inputs]))


def combined_data_hash(
    bars: Sequence[Bar], engine_inputs: Sequence[EngineInput]
) -> str:
    """K 线与引擎输入的联合哈希（回测清单用这个）。"""
    return sha256_text(
        canonical_json(
            {
                "bars": data_hash(bars),
                "inputs": inputs_hash(engine_inputs),
            }
        )
    )


def engine_version() -> str:
    """引擎源码指纹：``engine/`` 下所有 ``.py`` 的排序内容哈希。"""
    return sha256_text(canonical_json(_engine_files()))


def build_manifest(
    *, data_hash: str, params: InstrumentParams, thresholds: Thresholds
) -> Manifest:
    """组装清单并给出 ``backtest_id``。"""
    params_hash = sha256_text(canonical_json(asdict(params)))
    thresholds_hash = sha256_text(canonical_json(asdict(thresholds)))
    version = engine_version()
    backtest_id = sha256_text(
        canonical_json(
            {
                "data": data_hash,
                "params": params_hash,
                "thresholds": thresholds_hash,
                "engine": version,
            }
        )
    )
    return Manifest(
        backtest_id=backtest_id,
        data_hash=data_hash,
        params_hash=params_hash,
        thresholds_hash=thresholds_hash,
        engine_version=version,
    )


def _engine_files() -> list[list[str]]:
    """``engine/`` 下每个文件的 (相对路径, 内容) 对；缺失时返回空列表而不是崩。"""
    if not ENGINE_PACKAGE.is_dir():
        return []
    return [
        [path.relative_to(ENGINE_PACKAGE).as_posix(), path.read_text(ENCODING)]
        for path in sorted(ENGINE_PACKAGE.rglob(ENGINE_GLOB))
    ]
