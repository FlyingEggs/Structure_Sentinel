"""FINRA 每日卖空量（卡 8-16）：日文件解析 + 日文件客户端 + 镜像读取。

日文件（合并 NMS，免费）：``https://cdn.finra.org/equity/regsho/daily/CNMSshvolYYYYMMDD.txt``
- 竖线分隔文本，表头 ``Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market``；``Date`` 为 ``YYYYMMDD``；
- 本机被 Cloudflare / 重定向环挡（卡 8-14 调研）⇒ 由 GitHub Actions 每日镜像：
  ``.github/workflows/finra-short-volume.yml`` + ``scripts/mirror_finra_short_volume.py``
  → 把 ``finra/short_volume/latest.json`` 推到 ``data/finra`` 分支；
- 本机只读镜像 ``latest.json``（``MIRROR_URL`` / env ``FINRA_MIRROR_URL``）。

口径：``short_ratio = short_volume ÷ total_volume``；``total_volume <= 0`` → ``None``（不拿 0 冒充）。
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from structure_sentinel.services.sources import DataSourceError
from structure_sentinel.services.sources.http import HttpTextTransport, HttpTransport

DAILY_URL_TEMPLATE = "https://cdn.finra.org/equity/regsho/daily/CNMSshvol{day}.txt"
DAILY_HEADER = "Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market"
DAILY_DATE_FORMAT = "%Y%m%d"
ISO_DATE_LENGTH = 10
FIELD_COUNT = 6
REQUEST_HEADERS: dict[str, str] = {
    "Accept": "text/plain",
    "User-Agent": "StructureSentinel/1.0 (research)",
}
MIRROR_HEADERS: dict[str, str] = {"Accept": "application/json"}
MIRROR_URL_ENV = "FINRA_MIRROR_URL"
MIRROR_URL = (
    "https://raw.githubusercontent.com/FlyingEggs/Structure_Sentinel/"
    "data/finra/finra/short_volume/latest.json"
)


@dataclass(frozen=True, slots=True)
class ShortVolumeRow:
    """日文件的一行（只留卖空占比相关列）。"""

    day: str
    symbol: str
    short_volume: float
    short_exempt_volume: float
    total_volume: float
    short_ratio: float | None


@dataclass(frozen=True, slots=True)
class ShortVolumeFact:
    """镜像里的单标的事实。"""

    short_volume: float
    short_exempt_volume: float
    total_volume: float
    short_ratio: float | None


@dataclass(frozen=True, slots=True)
class MirrorPayload:
    """``latest.json`` 解析结果（交易日 + 逐 symbol 事实）。"""

    day: str
    symbols: dict[str, ShortVolumeFact]


def parse_daily_file(text: str) -> tuple[ShortVolumeRow, ...]:
    """解析 FINRA 日文件文本（表头必须逐字相符；坏行 → ``DataSourceError``）。"""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines or lines[0].strip() != DAILY_HEADER:
        raise DataSourceError(f"finra 日文件表头不符（期望 {DAILY_HEADER}）")
    return tuple(
        _row_of(line, number) for number, line in enumerate(lines[1:], start=2)
    )


def mirror_url() -> str:
    """镜像地址：env ``FINRA_MIRROR_URL`` 优先，缺省 ``MIRROR_URL``（``data/finra`` 分支）。"""
    value = os.environ.get(MIRROR_URL_ENV)
    return value or MIRROR_URL


class FinraShortVolumeClient:
    """FINRA 每日卖空量日文件客户端（文本端口，卡 8-16）。"""

    def __init__(
        self, transport: HttpTextTransport, *, url_template: str = DAILY_URL_TEMPLATE
    ) -> None:
        self._transport = transport
        self._url_template = url_template

    def fetch_daily(self, day: date) -> tuple[ShortVolumeRow, ...]:
        """取某交易日的日文件并解析（取不到 → ``DataSourceError``）。"""
        url = self._url_template.format(day=day.strftime(DAILY_DATE_FORMAT))
        text = self._transport.get_text(url, params={}, headers=REQUEST_HEADERS)
        return parse_daily_file(text)


class FinraMirrorClient:
    """读 ``latest.json`` 镜像（JSON 端口）。"""

    def __init__(self, transport: HttpTransport, *, url: str | None = None) -> None:
        self._transport = transport
        self._url = url or mirror_url()

    def fetch_latest(self) -> MirrorPayload:
        """取并解析镜像（缺失 / 坏结构 → ``DataSourceError``）。"""
        payload = self._transport.get_json(self._url, params={}, headers=MIRROR_HEADERS)
        return parse_mirror(payload)


def parse_mirror(payload: Mapping[str, Any]) -> MirrorPayload:
    """解析镜像 JSON（``{"date": "...", "symbols": {"<SYM>": {...}}}``）。"""
    day = payload.get("date")
    if not isinstance(day, str) or not _is_iso_day(day):
        raise DataSourceError("finra 镜像 date 必须是 YYYY-MM-DD 字符串")
    symbols_raw = payload.get("symbols")
    if not isinstance(symbols_raw, Mapping):
        raise DataSourceError("finra 镜像 symbols 必须是对象")
    symbols = {
        str(key).upper(): _fact_of(value, f"finra 镜像 symbols.{key}")
        for key, value in symbols_raw.items()
    }
    return MirrorPayload(day=day, symbols=symbols)


def _is_iso_day(text: str) -> bool:
    if len(text) != ISO_DATE_LENGTH:
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _fact_of(value: Any, where: str) -> ShortVolumeFact:
    if not isinstance(value, Mapping):
        raise DataSourceError(f"{where} 必须是 JSON 对象")
    return ShortVolumeFact(
        short_volume=_mirror_number(value, "short_volume", where),
        short_exempt_volume=_mirror_number(value, "short_exempt_volume", where),
        total_volume=_mirror_number(value, "total_volume", where),
        short_ratio=_mirror_ratio(value, where),
    )


def _mirror_number(mapping: Mapping[str, Any], key: str, where: str) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataSourceError(f"{where}.{key} 必须是数字")
    return float(value)


def _mirror_ratio(mapping: Mapping[str, Any], where: str) -> float | None:
    value = mapping.get("short_ratio")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DataSourceError(f"{where}.short_ratio 必须是数字或 null")
    return float(value)


def _row_of(line: str, number: int) -> ShortVolumeRow:
    where = f"finra 第 {number} 行"
    parts = line.split("|")
    if len(parts) != FIELD_COUNT:
        raise DataSourceError(f"{where} 必须是 {FIELD_COUNT} 列")
    day_text, symbol, short_text, exempt_text, total_text, market = parts
    day = _iso_day_of(day_text, where)
    if not symbol.strip() or not market.strip():
        raise DataSourceError(f"{where} 缺 symbol 或 market")
    short_volume = _daily_number(short_text, where, "ShortVolume")
    short_exempt = _daily_number(exempt_text, where, "ShortExemptVolume")
    total_volume = _daily_number(total_text, where, "TotalVolume")
    return ShortVolumeRow(
        day=day,
        symbol=symbol.strip(),
        short_volume=short_volume,
        short_exempt_volume=short_exempt,
        total_volume=total_volume,
        short_ratio=None if total_volume <= 0.0 else short_volume / total_volume,
    )


def _iso_day_of(text: str, where: str) -> str:
    try:
        parsed = datetime.strptime(text.strip(), DAILY_DATE_FORMAT)
    except ValueError as error:
        raise DataSourceError(f"{where} 日期不合法：{text}") from error
    return parsed.date().isoformat()


def _daily_number(text: str, where: str, name: str) -> float:
    try:
        value = float(text.strip())
    except ValueError as error:
        raise DataSourceError(f"{where} {name} 必须是数字") from error
    if value < 0.0:
        raise DataSourceError(f"{where} {name} 不能为负")
    return value
