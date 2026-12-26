"""DeepSeek 叙事层编排（卡 9-31；卡 9-34 加按需模式）：``data/packets`` → 调用 → 硬校验 → ``data/ai/<as_of>.json`` + ``.md``。

用法::

    uv run python scripts/ai_report.py --dry-run --json          # 不读 key、不调 API、不写 data/ai
    uv run python scripts/ai_report.py                            # 按需模式（默认，卡 9-34）：只调重点
    uv run python scripts/ai_report.py --mode full --focus-limit 12   # 9-31 三层口径（兼容）

口径（卡 9-31 D1..D9 + 卡 9-34 D1..D5）：

- key 只从环境变量 ``DEEPSEEK_API_KEY`` 读；只进请求头，日志/产物/异常文案永不出现；
- **按需模式（默认）**：规则概览表（0 token）+ 重点候选**合并 1 次**调用（+ 重点条目 ≥2 时才跨品种 1 次）；
  全缺（bars 与 ten_layer 都 MISSING）的品种**不进 prompt**；重点为空 → **零调用**（不读 key）；
  每日预算 ``DAILY_CALL_BUDGET=2``（state 落 ``<out-dir>/<北京日期>.state.json``，跨日重置、同品种每天 ≤1 次）；
- **full 模式（``--mode full``）**：9-31 原三层口径（概览 + 重点按资产 + 跨品种 1）；**概览层按批调用**
  （卡 9-37：每批 ≤ ``--overview-batch``，默认 30 条 → 80 品种 3 批；单批失败只缺该批，全批失败才算概览失败）；
- 单层/单组失败 → 该层记 ``error``，其余层继续；**三层全失败 → 退出码 1**；参数/输入/缺 key → 2；
- 产物：``data/ai/<as_of>.json`` + ``.md``（原子写；``data/ai/`` 已 gitignore）。
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Protocol

from structure_sentinel.models.errors import SnapshotValidationError
from structure_sentinel.services import DataSourceError
from structure_sentinel.services import ai_narrative as an
from structure_sentinel.services.sources.deepseek import (
    API_KEY_ENV,
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    Citation,
    DeepseekClient,
    DeepseekConfig,
    HttpxPostTransport,
)

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACKETS_DIR = ROOT / "data" / "packets"
DEFAULT_OUT_DIR = ROOT / "data" / "ai"
MANIFEST_NAME = "manifest.json"
EXIT_OK = 0
EXIT_ALL_FAILED = 1
EXIT_INPUT_ERROR = 2
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
TMP_SUFFIX = ".tmp"
ERROR_LIMIT = 160
DAY_LENGTH = 10
ONE_CALL = 1
MAX_OVERVIEW_BATCH = 200
ASSET_ORDER: tuple[str, ...] = ("crypto", "us", "commodity")


class ChatClient(Protocol):
    """聊天客户端端口（``DeepseekClient`` / 测试替身都满足）。"""

    def chat(self, messages: Sequence[Mapping[str, str]]) -> str: ...


ClientFactory = Callable[[str], ChatClient]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _dumps(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + TMP_SUFFIX)
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def _field(value: object) -> str:
    text = "" if value is None else str(value).strip()
    return text or "-"


def _symbol(packet: Mapping[str, object]) -> str:
    """packet 的 symbol（缺 → ``-``）。"""
    return _field(packet.get("symbol"))


def _read_budget(path: Path, day: str) -> an.CallBudget:
    """读预算 state：文件缺失/坏 → 当日空预算（不崩、不猜历史）。"""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return an.CallBudget(day=day)
    return an.parse_call_budget(text, day=day)


def _write_budget(path: Path, state: an.CallBudget) -> None:
    _write_atomic(path, an.dump_call_budget(state) + "\n")


def _planned_calls(focus_items: int) -> int:
    """计划调用次数（卡 9-34 D2）：重点 1 次（有候选才调）+ 重点条目 ≥2 时跨品种 1 次。"""
    if focus_items < 1:
        return 0
    return 1 + (1 if focus_items >= an.SUMMARY_MIN_FOCUS_ITEMS else 0)


def _items(payload: Mapping[str, object], key: str) -> list[Mapping[str, object]]:
    """从校验结果里取「对象数组」字段（缺失 / 非数组 → 空；非对象项丢弃）。"""
    value = payload.get(key)
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def _is_date(text: str) -> bool:
    if len(text) != DAY_LENGTH:
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def _read_manifest(packets_dir: Path) -> Mapping[str, object]:
    """读 9-30 manifest；不存在 / 坏 JSON / 非对象 → ``SnapshotValidationError``。"""
    manifest_path = packets_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        raise SnapshotValidationError(
            "ai_report.packets", f"manifest 不存在：{manifest_path}"
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SnapshotValidationError(
            "ai_report.packets", f"manifest 读不了：{type(exc).__name__}"
        ) from None
    if not isinstance(manifest, Mapping):
        raise SnapshotValidationError("ai_report.packets", "manifest 必须是 JSON 对象")
    return manifest


def _load_row(packets_dir: Path, row: object) -> dict[str, object] | None:
    """读一行 packet；坏行 / 坏 packet / 非对象 packet → ``None``（坏文件记 warning）。"""
    if not isinstance(row, Mapping):
        return None
    rel = row.get("path")
    if not isinstance(rel, str) or not rel.strip():
        return None
    try:
        packet = json.loads((packets_dir / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        LOGGER.warning("跳过坏 packet（%s）：%s", rel, type(exc).__name__)
        return None
    if isinstance(packet, Mapping):
        return dict(packet)
    LOGGER.warning("跳过非对象 packet：%s", rel)
    return None


def _load_packets(packets_dir: Path) -> tuple[list[dict[str, object]], str]:
    """读 9-30 的 manifest + 逐份 packet；manifest 读不了 → 报错，坏 packet 跳过（warning）。"""
    manifest = _read_manifest(packets_dir)
    rows = manifest.get("rows")
    if not isinstance(rows, list):
        raise SnapshotValidationError("ai_report.packets", "manifest.rows 必须是数组")
    packets = [
        packet for row in rows if (packet := _load_row(packets_dir, row)) is not None
    ]
    if not packets:
        raise SnapshotValidationError("ai_report.packets", "没有可用 packet")
    return packets, str(manifest.get("as_of", ""))


def _group_focus(
    packets: Sequence[Mapping[str, object]],
) -> list[tuple[str, list[Mapping[str, object]]]]:
    """按资产类分组（crypto → us → commodity → 其它字母序）。"""
    grouped: dict[str, list[Mapping[str, object]]] = {}
    for packet in packets:
        grouped.setdefault(_field(packet.get("asset")), []).append(packet)
    ordered = [asset for asset in ASSET_ORDER if asset in grouped]
    ordered.extend(sorted(asset for asset in grouped if asset not in ASSET_ORDER))
    return [(asset, grouped[asset]) for asset in ordered]


def _ask(
    client: ChatClient, messages: Sequence[Mapping[str, str]]
) -> tuple[str, tuple[Citation, ...], int]:
    """调一次模型：有 ``chat_with_evidence`` 就取引用/搜索次数，否则回落 ``chat()``（旧替身）。"""
    method = getattr(client, "chat_with_evidence", None)
    if callable(method):
        reply = method(messages)
        return reply.content, tuple(reply.citations), int(reply.searches)
    return client.chat(messages), (), 0


@dataclass(slots=True)
class _Evidence:
    """卡 9-59：一轮里累加的联网读数（搜索次数 + 引用；同 url 只留一条）。"""

    searches: int = 0
    citations: list[dict[str, str]] = field(default_factory=list)

    def add(self, citations: Sequence[Citation], searches: int) -> None:
        self.searches += searches
        seen = {item["url"] for item in self.citations}
        for citation in citations:
            if citation.url in seen:
                continue
            seen.add(citation.url)
            self.citations.append({"url": citation.url, "title": citation.title})


def _call_layer_evidence(
    client: ChatClient, messages: Sequence[Mapping[str, str]]
) -> tuple[Mapping[str, object] | None, str | None, tuple[Citation, ...], int]:
    """一次调用 + 解析 → ``(reply, error, citations, searches)``（错误文案截断、不含 key）。"""
    try:
        text, citations, searches = _ask(client, messages)
        reply = an.parse_reply(text)
    except (DataSourceError, SnapshotValidationError, OSError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {str(exc)[:ERROR_LIMIT]}", (), 0
    return reply, None, citations, searches


def _call_layer(
    client: ChatClient,
    messages: Sequence[Mapping[str, str]],
    *,
    evidence: _Evidence | None = None,
) -> tuple[Mapping[str, object] | None, str | None]:
    """一次调用 + 解析：成功 → ``(reply, None)``；失败 → ``(None, 错误文案)``（不含 key）。

    ``evidence`` 非空时把本次的引用/搜索次数累进去（卡 9-59）。
    """
    reply, error, citations, searches = _call_layer_evidence(client, messages)
    if evidence is not None:
        evidence.add(citations, searches)
    return reply, error


def _run_overview(
    client: ChatClient,
    packets: Sequence[Mapping[str, object]],
    batch_size: int,
    *,
    evidence: _Evidence | None = None,
) -> tuple[Mapping[str, object], list[str]]:
    """概览层分批调用（卡 9-37 D2/D4）：逐批 prompt → 校验 → 合并；单批失败只缺该批。"""
    chunks = an.chunk_packets(packets, batch_size)
    results: list[tuple[Mapping[str, object], tuple[str, ...]]] = []
    first_error: str | None = None
    for index, chunk in enumerate(chunks, start=1):
        reply, error = _call_layer(
            client, an.build_overview_prompt(chunk), evidence=evidence
        )
        if reply is None:
            first_error = first_error or error
            results.append(
                ({}, (f"overview: 批 {index}/{len(chunks)} 失败（{error}）",))
            )
            continue
        results.append(an.validate_overview(reply, chunk))
    payload, problems = an.merge_overview(results)
    overview: Mapping[str, object] = {
        "items": payload["items"],
        "batches": len(chunks),
        "error": first_error,
    }
    return overview, list(problems)


def _run_layers(
    client: ChatClient,
    overview_packets: Sequence[Mapping[str, object]],
    groups: Sequence[tuple[str, Sequence[Mapping[str, object]]]],
    *,
    overview_batch: int = an.OVERVIEW_BATCH_SIZE,
    evidence: _Evidence | None = None,
) -> tuple[Mapping[str, object], Mapping[str, object], Mapping[str, object], list[str]]:
    """跑三层（概览分批 → 重点分组 → 跨品种）；单层失败记 error 并继续。"""
    problems: list[str] = []
    overview, overview_problems = _run_overview(
        client, overview_packets, overview_batch, evidence=evidence
    )
    problems.extend(overview_problems)
    group_payloads: list[dict[str, object]] = []
    focus_items: list[Mapping[str, object]] = []
    for asset, packets in groups:
        reply, error = _call_layer(
            client, an.build_focus_prompt(asset, packets), evidence=evidence
        )
        if reply is None:
            group_payloads.append({"asset": asset, "items": [], "error": error})
            continue
        validated, layer_problems = an.validate_focus(reply, packets)
        problems.extend(layer_problems)
        items = _items(validated, "items")
        focus_items.extend(items)
        group_payloads.append({"asset": asset, "items": items, "error": None})
    overview_items = _items(overview, "items")
    reply, error = _call_layer(
        client,
        an.build_summary_prompt(overview_items, focus_items),
        evidence=evidence,
    )
    summary: Mapping[str, object] = {"observations": [], "error": error}
    if reply is not None:
        summary, layer_problems = an.validate_summary(reply)
        problems.extend(layer_problems)
    return overview, {"groups": group_payloads}, summary, problems


def _all_layers_failed(
    overview: Mapping[str, object],
    focus: Mapping[str, object],
    summary: Mapping[str, object],
) -> bool:
    """三层全失败才 True（重点层没候选不算失败）。"""
    groups = _items(focus, "groups")
    focus_ok = not groups or any(group.get("error") is None for group in groups)
    return not (
        overview.get("error") is None or focus_ok or summary.get("error") is None
    )


def _write_outputs(
    args: argparse.Namespace, as_of: str, result: Mapping[str, object]
) -> tuple[Path, Path]:
    """写 ``<as_of>.json`` + ``<as_of>.md``（原子写）；``--out`` 可覆盖 JSON 路径（md 同 stem）。"""
    out_json = args.out if args.out is not None else args.out_dir / f"{as_of}.json"
    out_md = out_json.with_suffix(".md")
    _write_atomic(out_json, _dumps(result))
    _write_atomic(out_md, an.render_markdown(result) + "\n")
    return out_json, out_md


def _emit(
    args: argparse.Namespace,
    result: Mapping[str, object],
    *,
    wrote: tuple[Path, Path] | None,
) -> None:
    """stdout：``--json`` → 结果 JSON；否则一行摘要（含产物路径）。"""
    if args.json:
        sys.stdout.write(_dumps(result))
        return
    lines = [_summary_line(result)]
    if wrote is not None:
        lines.append(f"json={wrote[0]}")
        lines.append(f"md={wrote[1]}")
    sys.stdout.write("\n".join(lines) + "\n")


def _summary_line(result: Mapping[str, object]) -> str:
    if result.get("mode") == an.MODE_FOCUS:
        focus = result.get("focus")
        items = focus.get("items") if isinstance(focus, Mapping) else None
        skipped = result.get("skipped")
        problems = result.get("problems")
        return " ".join(
            [
                f"packets={_field(result.get('packets'))}",
                f"focus_items={len(items) if isinstance(items, list) else 0}",
                f"skipped={len(skipped) if isinstance(skipped, list) else 0}",
                f"called={_field(result.get('called'))}",
                f"problems={len(problems) if isinstance(problems, list) else 0}",
            ]
        )
    overview = result.get("overview")
    focus = result.get("focus")
    problems = result.get("problems")
    overview_items = overview.get("items") if isinstance(overview, Mapping) else None
    groups = focus.get("groups") if isinstance(focus, Mapping) else None
    return " ".join(
        [
            f"packets={_field(result.get('packets'))}",
            f"overview_items={len(overview_items) if isinstance(overview_items, list) else 0}",
            f"focus_groups={len(groups) if isinstance(groups, list) else 0}",
            f"problems={len(problems) if isinstance(problems, list) else 0}",
        ]
    )


def _emit_dry_run(
    args: argparse.Namespace,
    overview_packets: Sequence[Mapping[str, object]],
    groups: Sequence[tuple[str, Sequence[Mapping[str, object]]]],
) -> int:
    """``--dry-run``：不调 API / 不读 key / 不写 data/ai，只打三层 prompt 的字节数、概览分批与分组。"""
    chunks = an.chunk_packets(overview_packets, args.overview_batch)
    batch_bytes = [
        len(
            json.dumps(an.build_overview_prompt(chunk), ensure_ascii=False).encode(
                "utf-8"
            )
        )
        for chunk in chunks
    ]
    overview_bytes = sum(batch_bytes)
    overview_chunks = [
        {"batch": index, "items": len(chunk), "bytes": size}
        for index, (chunk, size) in enumerate(
            zip(chunks, batch_bytes, strict=True), start=1
        )
    ]
    focus_summaries = [
        {
            "asset": asset,
            "items": len(packets),
            "bytes": len(
                json.dumps(
                    an.build_focus_prompt(asset, packets), ensure_ascii=False
                ).encode("utf-8")
            ),
        }
        for asset, packets in groups
    ]
    summary_bytes = len(
        json.dumps(an.build_summary_prompt([], []), ensure_ascii=False).encode("utf-8")
    )
    payload: dict[str, object] = {
        "dry_run": True,
        "model": args.model,
        "prompt_version": an.PROMPT_VERSION,
        "packets": len(overview_packets),
        "overview_bytes": overview_bytes,
        "overview_batches": len(chunks),
        "overview_chunks": overview_chunks,
        "focus_calls": len(groups),
        "focus": focus_summaries,
        "summary_bytes": summary_bytes,
    }
    if args.json:
        sys.stdout.write(_dumps(payload))
        return EXIT_OK
    lines = [
        f"dry-run: packets={len(overview_packets)} "
        f"overview_bytes={overview_bytes} overview_batches={len(chunks)} "
        f"focus_calls={len(groups)} "
        f"summary_bytes={summary_bytes} model={args.model} "
        f"prompt_version={an.PROMPT_VERSION}",
    ]
    lines.extend(
        f"  overview[{item['batch']}] items={item['items']} bytes={item['bytes']}"
        for item in overview_chunks
    )
    lines.extend(
        f"  focus[{item['asset']}] items={item['items']} bytes={item['bytes']}"
        for item in focus_summaries
    )
    sys.stdout.write("\n".join(lines) + "\n")
    return EXIT_OK


def _emit_dry_run_focus(
    args: argparse.Namespace,
    packets: Sequence[Mapping[str, object]],
    focus: Sequence[Mapping[str, object]],
    skipped: Sequence[Mapping[str, object]],
) -> int:
    """按需模式 ``--dry-run``：不调 API / 不读 key / 不写盘，只打分档与计划调用数。"""
    payload: dict[str, object] = {
        "dry_run": True,
        "mode": an.MODE_FOCUS,
        "model": args.model,
        "prompt_version": an.PROMPT_VERSION,
        "packets": len(packets),
        "focus_items": len(focus),
        "skipped_items": len(skipped),
        "calls_planned": _planned_calls(len(focus)),
        "focus_bytes": len(
            json.dumps(an.build_focus_batch_prompt(focus), ensure_ascii=False).encode(
                "utf-8"
            )
        ),
    }
    if args.json:
        sys.stdout.write(_dumps(payload))
        return EXIT_OK
    sys.stdout.write(
        f"dry-run(focus): packets={len(packets)} focus_items={len(focus)} "
        f"skipped_items={len(skipped)} calls_planned={payload['calls_planned']} "
        f"focus_bytes={payload['focus_bytes']} model={args.model} "
        f"prompt_version={an.PROMPT_VERSION}\n"
    )
    return EXIT_OK


@dataclass(frozen=True, slots=True)
class FocusOutcome:
    """按需模式一次执行的产物（卡 9-34；``called`` = 实际调用次数；卡 9-59 加联网读数）。"""

    items: tuple[dict[str, object], ...] = ()
    observations: tuple[str, ...] = ()
    problems: tuple[str, ...] = ()
    focus_error: str | None = None
    summary_error: str | None = None
    called: int = 0
    searches: int = 0
    citations: tuple[tuple[str, str], ...] = ()


def _skip_reason(
    focus: Sequence[Mapping[str, object]],
    fresh: Sequence[Mapping[str, object]],
    budget: an.CallBudget,
) -> str | None:
    """不调用 AI 的原因（``None`` = 该调）：重点为空 / 已覆盖 / 预算用尽（卡 9-34 D3）。"""
    if not focus:
        return "no_focus"
    if not fresh:
        return "already_covered"
    if not an.budget_allows(budget):
        return "budget_exhausted"
    return None


def _execute_focus(
    client: ChatClient,
    fresh: Sequence[Mapping[str, object]],
    *,
    budget: an.CallBudget,
    state_path: Path,
    stamp: str,
) -> tuple[FocusOutcome, an.CallBudget]:
    """重点层 1 次 + 条件跨品种 1 次（重点条目 ≥2 且预算仍允许）；每调一次立刻落预算 state。"""
    problems: list[str] = []
    evidence = _Evidence()
    reply, error = _call_layer(
        client, an.build_focus_batch_prompt(fresh), evidence=evidence
    )
    budget = an.spend_call(
        budget, symbols=[_symbol(packet) for packet in fresh], stamp=stamp
    )
    _write_budget(state_path, budget)
    if reply is None:
        return FocusOutcome(focus_error=error, called=ONE_CALL), budget
    validated, layer_problems = an.validate_focus(reply, fresh)
    problems.extend(layer_problems)
    items = [dict(item) for item in _items(validated, "items")]
    observations: list[str] = []
    summary_error: str | None = None
    called = ONE_CALL
    if len(items) >= an.SUMMARY_MIN_FOCUS_ITEMS and an.budget_allows(budget):
        reply2, error2 = _call_layer(
            client, an.build_summary_prompt([], items), evidence=evidence
        )
        budget = an.spend_call(budget, symbols=(), stamp=stamp)
        _write_budget(state_path, budget)
        called += ONE_CALL
        if reply2 is None:
            summary_error = error2
        else:
            validated2, problems2 = an.validate_summary(reply2)
            problems.extend(problems2)
            observations = list(validated2["observations"])
    outcome = FocusOutcome(
        items=tuple(items),
        observations=tuple(observations),
        problems=tuple(problems),
        summary_error=summary_error,
        called=called,
        searches=evidence.searches,
        citations=tuple((item["url"], item["title"]) for item in evidence.citations),
    )
    return outcome, budget


def _run_focus(  # noqa: PLR0913  # reason: 模式入口：输入 + 预算 + 客户端 + 时钟，逐项传参便于单测逐项替身
    args: argparse.Namespace,
    packets: list[dict[str, object]],
    *,
    now: datetime,
    stamp: str,
    as_of: str,
    client_factory: ClientFactory | None,
    env: Mapping[str, str] | None,
) -> int:
    """按需模式（卡 9-34）：规则概览表（0 token）+ 只对重点候选调 AI（重点 1 次 + 条件跨品种 1 次）。"""
    focus, skipped = an.classify_packets(packets, limit=args.focus_limit)
    if args.dry_run:
        return _emit_dry_run_focus(args, packets, focus, skipped)
    day = an.local_day(now)
    state_path = (
        args.budget_state
        if args.budget_state is not None
        else args.out_dir / f"{day}.state.json"
    )
    budget = _read_budget(state_path, day)
    covered = dict(budget.symbols) if budget.day == day else {}
    fresh = [packet for packet in focus if _symbol(packet) not in covered]
    reason = _skip_reason(focus, fresh, budget)
    skipped_budget = (
        [_symbol(packet) for packet in fresh] if reason == "budget_exhausted" else []
    )
    outcome = FocusOutcome()
    if reason is None:
        source = env if env is not None else os.environ
        api_key = (source.get(API_KEY_ENV) or "").strip()
        if not api_key:
            sys.stderr.write(f"缺少环境变量：{API_KEY_ENV}\n")
            return EXIT_INPUT_ERROR
        builder = (
            client_factory if client_factory is not None else _default_factory(args)
        )
        outcome, _budget = _execute_focus(
            builder(api_key), fresh, budget=budget, state_path=state_path, stamp=stamp
        )
    result = an.build_focus_result(
        generated_at=stamp,
        model=args.model,
        packets=len(packets),
        table=an.render_table(packets),
        focus={
            "items": [dict(item) for item in outcome.items],
            "error": outcome.focus_error,
        },
        summary={
            "observations": list(outcome.observations),
            "error": outcome.summary_error,
        },
        problems=list(outcome.problems),
        called=outcome.called,
        skipped=[_symbol(packet) for packet in skipped],
        skipped_budget=skipped_budget,
        reason=reason,
        web_search=not args.no_web,
        searches=outcome.searches,
        citations=[{"url": url, "title": title} for url, title in outcome.citations],
    )
    out_json = args.out if args.out is not None else args.out_dir / f"{as_of}.json"
    wrote: tuple[Path, Path] | None = None
    # 已覆盖（当日已调过、品种都送过了）+ 产物已在 → **不重写**（免得把当天好结果盖成空重点）
    if not (reason == "already_covered" and out_json.is_file()):
        wrote = _write_outputs(args, as_of, result)
    _emit(args, result, wrote=wrote)
    return EXIT_ALL_FAILED if outcome.focus_error is not None else EXIT_OK


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="DeepSeek 叙事层：packets → 三层分析 → data/ai/<as_of>.json/.md（卡 9-31）"
    )
    parser.add_argument(
        "--packets-dir", type=Path, default=DEFAULT_PACKETS_DIR, dest="packets_dir"
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, dest="out_dir")
    parser.add_argument(
        "--out", type=Path, default=None, help="JSON 产物路径（md 同 stem）"
    )
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--api-base", default=DEFAULT_BASE_URL, dest="api_base")
    parser.add_argument(
        "--focus-limit", type=int, default=an.FOCUS_LIMIT, dest="focus_limit"
    )
    parser.add_argument(
        "--max-symbols",
        type=int,
        default=None,
        dest="max_symbols",
        help="概览层最多送多少个品种（默认全部）",
    )
    parser.add_argument(
        "--mode",
        choices=(an.MODE_FOCUS, an.MODE_FULL),
        default=an.MODE_FOCUS,
        help="focus（默认，卡 9-34：只调重点）| full（9-31 三层口径）",
    )
    parser.add_argument(
        "--overview-batch",
        type=int,
        default=an.OVERVIEW_BATCH_SIZE,
        dest="overview_batch",
        help=f"full 模式概览层每批品种数（默认 {an.OVERVIEW_BATCH_SIZE}，卡 9-37）",
    )
    parser.add_argument(
        "--budget-state",
        type=Path,
        default=None,
        dest="budget_state",
        help="每日预算 state 路径（默认 <out-dir>/<北京日期>.state.json）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        dest="dry_run",
        help="不调 API / 不读 key / 不写 data/ai",
    )
    parser.add_argument(
        "--no-web",
        action="store_true",
        dest="no_web",
        help="关闭联网搜索（回落 9-34 口径：不声明 deepseek_web_search）",
    )
    parser.add_argument("--json", action="store_true", help="stdout 输出 JSON")
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    """按表检查参数，返回第一条不满足的约束文案（``None`` = 通过）。"""
    checks: tuple[tuple[bool, str], ...] = (
        (args.focus_limit < 1, "--focus-limit 必须 ≥ 1"),
        (
            args.max_symbols is not None and args.max_symbols < 1,
            "--max-symbols 必须 ≥ 1",
        ),
        (
            not 1 <= args.overview_batch <= MAX_OVERVIEW_BATCH,
            f"--overview-batch 必须在 1..{MAX_OVERVIEW_BATCH} 之间",
        ),
    )
    for failed, message in checks:
        if failed:
            return message
    return None


def _default_factory(args: argparse.Namespace) -> ClientFactory:
    config = DeepseekConfig(
        base_url=args.api_base,
        model=args.model,
        web_search=not args.no_web,
    )

    def _build(api_key: str) -> ChatClient:
        return DeepseekClient(api_key, HttpxPostTransport(), config=config)

    return _build


def main(
    argv: Sequence[str] | None = None,
    *,
    clock: Callable[[], datetime] = _utc_now,
    client_factory: ClientFactory | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    """跑一遍叙事层；退出码见模块 docstring。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    try:
        packets, manifest_as_of = _load_packets(args.packets_dir)
    except (SnapshotValidationError, OSError, ValueError) as exc:
        sys.stderr.write(f"{type(exc).__name__}: {exc}\n")
        return EXIT_INPUT_ERROR
    now = clock()
    stamp = now.strftime(STAMP_FORMAT)
    as_of = (
        manifest_as_of
        if _is_date(manifest_as_of)
        else now.astimezone(timezone.utc).date().isoformat()
    )
    if args.mode == an.MODE_FOCUS:
        return _run_focus(
            args,
            packets,
            now=now,
            stamp=stamp,
            as_of=as_of,
            client_factory=client_factory,
            env=env,
        )
    overview_packets = (
        packets if args.max_symbols is None else packets[: args.max_symbols]
    )
    groups = _group_focus(an.select_focus(packets, limit=args.focus_limit))
    if args.dry_run:
        return _emit_dry_run(args, overview_packets, groups)
    source = env if env is not None else os.environ
    api_key = (source.get(API_KEY_ENV) or "").strip()
    if not api_key:
        sys.stderr.write(f"缺少环境变量：{API_KEY_ENV}\n")
        return EXIT_INPUT_ERROR
    builder = client_factory if client_factory is not None else _default_factory(args)
    client = builder(api_key)
    evidence = _Evidence()
    overview, focus_payload, summary, problems = _run_layers(
        client,
        overview_packets,
        groups,
        overview_batch=args.overview_batch,
        evidence=evidence,
    )
    result = an.build_result(
        generated_at=stamp,
        model=args.model,
        packets=len(packets),
        overview=overview,
        focus=focus_payload,
        summary=summary,
        problems=problems,
        web_search=not args.no_web,
        searches=evidence.searches,
        citations=evidence.citations,
    )
    wrote = _write_outputs(args, as_of, result)
    _emit(args, result, wrote=wrote)
    return (
        EXIT_ALL_FAILED
        if _all_layers_failed(overview, focus_payload, summary)
        else EXIT_OK
    )


if __name__ == "__main__":
    raise SystemExit(main())
