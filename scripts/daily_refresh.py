"""每日预处理编排（卡 9-35）：``bars → 十层日报 → packets → 按需 AI`` 四步子进程。

用法::

    uv run python scripts/daily_refresh.py                      # 全流程（当天已成功则直接 0）
    uv run python scripts/daily_refresh.py --dry-run --json     # 只打计划，不执行
    uv run python scripts/daily_refresh.py --steps packets,ai   # 只跑某几步（按固定顺序）
    uv run python scripts/daily_refresh.py --force              # 忽略「今天已完成」

口径（卡 9-35 D1..D6）：

- 固定顺序 ``bars → watchlist → packets → ai``；任一步 ``rc != 0`` **立即停**（后续步不跑），退出码 1；
- 计划任务每天 08:20 跑 → 08:50 首封邮件就有当天 AI；当天其余轮次复用 ``data/ai/<北京日期>.json``；
- 状态落 ``data/state/daily_refresh.json``（原子写）：``{version, day, generated_at, ok, steps:{name:{rc, seconds, stderr}}}``；
- 默认全量跑时，若「北京今天」已 ``ok=true`` → 直接 0（``--force`` 强制）；``--steps`` 显式子集不看该标记；
- 不含密钥/请求头；stdout 是产品输出（脚本层允许 ``sys.stdout``）。
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from pathlib import Path

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
STATE_FILE = ROOT / "data" / "state" / "daily_refresh.json"
TMP_SUFFIX = ".tmp"
EXIT_OK = 0
EXIT_FAIL = 1
EXIT_INPUT_ERROR = 2
STATE_VERSION = 1
STAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
CST_OFFSET_HOURS = 8
DEFAULT_TIMEOUT_S = 900.0
STDERR_TAIL = 200
TIMEOUT_RC = 124
IO_ENCODING = "utf-8"
STEP_NAMES: tuple[str, ...] = ("bars", "watchlist", "packets", "ai")
STEPS: dict[str, tuple[str, ...]] = {
    "bars": ("scripts/batch_bars.py", "--workers", "4"),
    "watchlist": (
        "scripts/watchlist_report.py",
        "--out-json",
        "data/state/latest.json",
    ),
    "packets": (
        "scripts/build_packets.py",
        "--watchlist-json",
        "data/state/latest.json",
    ),
    "ai": ("scripts/ai_report.py",),
}

Runner = Callable[[tuple[str, ...], float], tuple[int, str]]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def local_day(now: datetime) -> str:
    """北京时间日期（``YYYY-MM-DD``；固定 +8，不依赖机器本地时区）。"""
    return (
        (now.astimezone(timezone.utc) + timedelta(hours=CST_OFFSET_HOURS))
        .date()
        .isoformat()
    )


def _command(step: str) -> tuple[str, ...]:
    return STEPS[step]


def _default_runner(command: tuple[str, ...], timeout_s: float) -> tuple[int, str]:
    """子进程跑一步（venv 的 ``sys.executable``，cwd=仓库根）；超时 → ``(124, TimeoutExpired)``。

    子进程强制 ``PYTHONIOENCODING=utf-8``：否则 Windows 控制台按 GBK 输出，这里按 UTF-8 解码会得到乱码。
    """
    try:
        completed = subprocess.run(
            [sys.executable, *command],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding=IO_ENCODING,
            errors="replace",
            timeout=timeout_s,
            check=False,
            env={**os.environ, "PYTHONIOENCODING": IO_ENCODING},
        )
    except subprocess.TimeoutExpired:
        LOGGER.warning("步骤超时（%s s）：%s", timeout_s, command[0])
        return TIMEOUT_RC, "TimeoutExpired"
    return completed.returncode, (completed.stderr or "")[-STDERR_TAIL:]


def _read_state(path: Path) -> Mapping[str, object]:
    """读状态文件：缺失 / 坏 JSON / 非对象 → 空映射（不崩、不猜历史）。"""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, Mapping) else {}


def _write_state(path: Path, payload: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + TMP_SUFFIX)
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    tmp.write_text(text, encoding="utf-8", newline="\n")
    tmp.replace(path)


def _today_done(state: Mapping[str, object], day: str) -> bool:
    """今天**全量**跑成功过？（``--steps`` 子集成功不算完成，免得挡住当天的全量跑）"""
    return (
        state.get("day") == day
        and state.get("ok") is True
        and state.get("partial") is not True
    )


def _parse_steps(raw: str | None) -> list[str]:
    """``--steps`` 文本 → 固定顺序的步骤表（未知名 / 空 → ``ValueError``）。"""
    if raw is None:
        return list(STEP_NAMES)
    picked = [part.strip() for part in raw.split(",") if part.strip()]
    unknown = [name for name in picked if name not in STEPS]
    if not picked or unknown:
        raise ValueError(f"未知或空的 --steps：{raw!r}")
    return [name for name in STEP_NAMES if name in picked]


def _parse(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="每日预处理：bars → 十层日报 → packets → 按需 AI（卡 9-35）",
        epilog=(
            "步骤：bars=scripts/batch_bars.py · watchlist=scripts/watchlist_report.py · "
            "packets=scripts/build_packets.py · ai=scripts/ai_report.py"
        ),
    )
    parser.add_argument("--dry-run", action="store_true", dest="dry_run")
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--steps",
        default=None,
        help="逗号分隔子集（bars,watchlist,packets,ai）；缺省全部（按固定顺序）",
    )
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--timeout-s",
        type=float,
        default=DEFAULT_TIMEOUT_S,
        dest="timeout_s",
        help="每一步的子进程超时（秒）",
    )
    return parser.parse_args(argv)


def _validate(args: argparse.Namespace) -> str | None:
    if args.timeout_s <= 0.0:
        return "--timeout-s 必须 > 0"
    return None


def _safe_write(text: str) -> None:
    """写 stdout：Windows 控制台（GBK 等）遇到不可编码字符时**降级替换**，不让整个进程崩。"""
    try:
        sys.stdout.write(text)
    except UnicodeEncodeError:
        encoding = sys.stdout.encoding or IO_ENCODING
        sys.stdout.write(
            text.encode(encoding, errors="replace").decode(encoding, errors="replace")
        )


def _emit(payload: Mapping[str, object], *, as_json: bool) -> None:
    if as_json:
        _safe_write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return
    steps = payload.get("steps")
    if payload.get("dry_run"):
        lines = ["dry-run: 计划步骤（按序执行）"]
        for item in steps if isinstance(steps, list) else []:
            if isinstance(item, Mapping):
                command = " ".join(str(part) for part in item.get("command", []))
                lines.append(f"  {item.get('name')}: {command}")
        _safe_write("\n".join(lines) + "\n")
        return
    lines = [f"daily_refresh: day={payload.get('day')} ok={payload.get('ok')}"]
    if isinstance(steps, Mapping):
        for name, detail in steps.items():
            info = detail if isinstance(detail, Mapping) else {}
            lines.append(
                f"  {name}: rc={info.get('rc')} seconds={info.get('seconds')} "
                f"stderr={info.get('stderr') or '-'}"
            )
    _safe_write("\n".join(lines) + "\n")


def _dry_run_payload(steps: Sequence[str]) -> dict[str, object]:
    return {
        "dry_run": True,
        "steps": [{"name": name, "command": list(_command(name))} for name in steps],
    }


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Runner | None = None,
    clock: Callable[[], datetime] = _utc_now,
) -> int:
    """按序跑预处理四步；退出码 0 全成功 / 1 某步失败 / 2 参数非法。"""
    args = _parse(sys.argv[1:] if argv is None else argv)
    refusal = _validate(args)
    if refusal is not None:
        sys.stderr.write(refusal + "\n")
        return EXIT_INPUT_ERROR
    try:
        steps = _parse_steps(args.steps)
    except ValueError as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_INPUT_ERROR
    if args.dry_run:
        _emit(_dry_run_payload(steps), as_json=args.json)
        return EXIT_OK
    now = clock()
    day = local_day(now)
    state = _read_state(STATE_FILE)
    if args.steps is None and not args.force and _today_done(state, day):
        _emit(
            {"day": day, "ok": True, "steps": {}, "skipped": "today_done"},
            as_json=args.json,
        )
        return EXIT_OK
    run = runner if runner is not None else _default_runner
    results: dict[str, dict[str, object]] = {}
    ok = True
    for name in steps:
        started = time.monotonic()
        rc, tail = run(_command(name), args.timeout_s)
        results[name] = {
            "rc": rc,
            "seconds": round(time.monotonic() - started, 1),
            "stderr": tail,
        }
        if rc != 0:
            ok = False
            LOGGER.warning("步骤失败（%s）：rc=%s %s", name, rc, tail)
            break
    payload: dict[str, object] = {
        "version": STATE_VERSION,
        "day": day,
        "generated_at": now.strftime(STAMP_FORMAT),
        "ok": ok,
        "partial": args.steps is not None,
        "steps": results,
    }
    _write_state(STATE_FILE, payload)
    _emit(payload, as_json=args.json)
    return EXIT_OK if ok else EXIT_FAIL


if __name__ == "__main__":
    raise SystemExit(main())
