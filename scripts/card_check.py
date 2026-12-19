"""卡片即代码：把「任务卡完成」变成机器可判定的布尔值。

问题：卡片的验收项原本是散文，「完成」靠人肉声明——写不出命令的条目也能标 ✅，
于是「变异挂卡 5」这类债务可以无限延期（卡 4-7/4-8/4-9 已发生）。

本脚本把每条验收项绑到一个命令上（``<!-- check: ... -->``），**只认退出码**，
并把结果写成 ``docs/evidence/<card>.md``；卡片一改，证据自动失效（stale）。

用法::

    uv run python scripts/card_check.py --card docs/task-cards/card-6b-evidence-gate.md
    uv run python scripts/card_check.py --card <card> --strict --list-checks
    uv run python scripts/card_check.py --card <card> --write-evidence
    uv run python scripts/card_check.py --all --strict            # CI 门禁

退出码（契约，见卡 6b §5.2）::

    0 全绿 / 1 有 check 失败 / 2 卡片不合规 / 3 证据缺失或过期 / 4 用法错误

多张卡同时出错时按 ``4 > 2 > 3 > 1`` 取最严重者。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[1]
CARDS_DIR = ROOT / "docs" / "task-cards"
EVIDENCE_DIR = ROOT / "docs" / "evidence"
EXEMPTIONS = EVIDENCE_DIR / "exemptions.txt"

TOOL_VERSION = 1
DEFAULT_TIMEOUT_S = 600.0
HEAD_LINES = 3
TIMEOUT_EXIT = 124

EXIT_OK = 0
EXIT_CHECK_FAILED = 1
EXIT_INCOMPLIANT = 2
EXIT_STALE = 3
EXIT_USAGE = 4

# 白名单按前缀匹配：卡片是文本文件，任意命令执行有风险
ALLOWED_PREFIXES: tuple[str, ...] = (
    "uv run ",
    "git diff ",
    "git status ",
    "git log ",
    "python -c ",
)
# 「应当无改动」类断言必须用 git diff --quiet；--stat 恒返回 0，等于永不失败
STAT_FLAG = "--stat"
NO_CHANGE_WORDS: tuple[str, ...] = ("零改动", "零 diff", "未触碰", "未新增")
# 阻塞只在「状态位」上生效：⚠️ BLOCKED: xxx 或 BLOCKED：xxx
BLOCKED_RE = re.compile(r"(⚠️\s*BLOCKED|⛔\s*BLOCKED|BLOCKED\s*[:：])")

CHECK_RE = re.compile(r"<!--\s*check:\s*(?P<command>.+?)\s*-->")
BLOCKED_BY_RE = re.compile(r"<!--\s*blocked-by:\s*(?P<target>.+?)\s*-->")
ITEM_RE = re.compile(r"^-\s+\[(?P<mark>[ xX])\]\s+(?P<text>.*)$")
STATUS_RE = re.compile(r"^-\s+\*\*状态\*\*\s*[:：]\s*(?P<status>.+)$", re.M)
SECTION_RE = re.compile(r"^##\s", re.M)
BACKTICK_RE = re.compile(r"`([^`]+)`")
EXEMPTION_COLUMNS = 3

SHA_RE = re.compile(r"^-\s+card_sha256:\s*(?P<sha>[0-9a-f]{64})\s*$", re.M)

# 流程产物不受 §2 白名单约束（卡片本身与证据文件随每次改动一起变）
PROCESS_PREFIXES: tuple[str, ...] = ("docs/task-cards/", "docs/evidence/")
# 递归保护：卡片里可能引用「再跑一次本脚本」的验收项，子进程必须自我短路
DEPTH_ENV = "SS_CARD_CHECK_DEPTH"
SELF_MARKER = "scripts/card_check.py"

_SEVERITY: dict[int, int] = {
    EXIT_USAGE: 4,
    EXIT_INCOMPLIANT: 3,
    EXIT_STALE: 2,
    EXIT_CHECK_FAILED: 1,
    EXIT_OK: 0,
}


@dataclass(frozen=True, slots=True)
class AcceptanceItem:
    """一条验收项：原文、是否勾选、绑定命令、阻塞解除条件。"""

    line_no: int
    text: str
    checked: bool
    command: str | None
    blocked_target: str | None

    @property
    def blocked(self) -> bool:
        """是否被声明为阻塞。

        只认两种写法：显式 ``<!-- blocked-by: ... -->``，或状态位上的
        ``⚠️ BLOCKED:`` / ``BLOCKED：``。**不能**用裸词匹配——正文里
        「新增 BLOCKED 写法说明」这种描述不应被当成阻塞项。
        """
        if self.blocked_target is not None:
            return True
        return BLOCKED_RE.search(self.text) is not None


@dataclass(frozen=True, slots=True)
class CheckResult:
    """一次 check 的执行结果。"""

    item: AcceptanceItem
    exit_code: int
    output_sha: str
    head: tuple[str, ...]

    @property
    def passed(self) -> bool:
        """退出码 0 才算通过。"""
        return self.exit_code == EXIT_OK


@dataclass(frozen=True, slots=True)
class Card:
    """一张任务卡的解析结果。"""

    path: Path
    status: str
    items: tuple[AcceptanceItem, ...]
    sha256: str

    @property
    def done(self) -> bool:
        """状态行含 ✅ 才算「已完成」。"""
        return "✅" in self.status


@dataclass(frozen=True, slots=True)
class CardReport:
    """单张卡的判定结果（供文本/JSON 输出）。"""

    card: Path
    code: int
    problems: tuple[str, ...]
    results: tuple[CheckResult, ...]
    planned: tuple[AcceptanceItem, ...] = ()
    note: str | None = None


@dataclass(frozen=True, slots=True)
class Options:
    """一次运行的全部开关（集中传递，避免长参数列表）。"""

    strict: bool = False
    write_evidence: bool = False
    list_checks: bool = False
    json_output: bool = False
    scope_base: str | None = None
    evidence_only: bool = False
    timeout: float = DEFAULT_TIMEOUT_S
    exemptions: Path = EXEMPTIONS


@dataclass(frozen=True, slots=True)
class Exemption:
    """回填期豁免：必须有到期日，过期即判失败。"""

    card: str
    until: date
    reason: str


def sha256_text(text: str) -> str:
    """文本的 sha256（证据里用十六进制字符串，跨平台稳定）。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_card(path: Path) -> Card:
    """解析卡片：状态行 + 全部验收项 + 文件指纹。

    指纹基于**规范化后的文本**（``read_text`` 已把 CRLF 收敛为 LF），
    这样 Windows 本地与 Linux runner 生成同一份证据，不会因换行符抖动。
    """
    text = path.read_text(encoding="utf-8")
    return Card(
        path=path,
        status=_status_of(text),
        items=parse_items(text),
        sha256=sha256_text(text),
    )


def _status_of(text: str) -> str:
    """取 ``- **状态**：...`` 那一行的内容；缺失视为未完成。"""
    match = STATUS_RE.search(text)
    return match.group("status").strip() if match is not None else ""


def parse_items(text: str) -> tuple[AcceptanceItem, ...]:
    """抽取验收项；**忽略围栏代码块**，否则卡里的示例会被当成真验收项。"""
    items: list[AcceptanceItem] = []
    in_fence = False
    for line_no, raw in enumerate(text.splitlines(), start=1):
        stripped = raw.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = ITEM_RE.match(stripped)
        if match is not None:
            items.append(_build_item(line_no, match))
    return tuple(items)


def _build_item(line_no: int, match: re.Match[str]) -> AcceptanceItem:
    """把一行 Markdown 清单转成验收项（文案里剔除机读注释）。"""
    text = match.group("text").strip()
    check = CHECK_RE.search(text)
    blocked = BLOCKED_BY_RE.search(text)
    return AcceptanceItem(
        line_no=line_no,
        text=BLOCKED_BY_RE.sub("", CHECK_RE.sub("", text)).strip(),
        checked=match.group("mark") in {"x", "X"},
        command=check.group("command").strip() if check is not None else None,
        blocked_target=blocked.group("target").strip() if blocked is not None else None,
    )


def compliance_problems(card: Card, *, strict: bool) -> tuple[str, ...]:
    """卡片合规性（与命令是否通过无关）：缺标注、非白名单、BLOCKED 与 ✅ 矛盾。"""
    problems: list[str] = []
    for item in card.items:
        problems.extend(_item_problems(card, item, strict=strict))
    return tuple(problems)


def _item_problems(card: Card, item: AcceptanceItem, *, strict: bool) -> list[str]:
    where = f"{card.path.name}:{item.line_no}"
    if item.blocked and card.done:
        return [f"{where} 卡片已标 ✅ 但仍存在 BLOCKED 项：{item.text}"]
    if item.command is None:
        if strict and item.checked and not item.blocked:
            return [f"{where} [x] 缺少 <!-- check: ... --> 标注：{item.text}"]
        return []
    return _command_problems(where, item)


def _command_problems(where: str, item: AcceptanceItem) -> list[str]:
    command = item.command or ""
    problems: list[str] = []
    if not command.startswith(ALLOWED_PREFIXES):
        problems.append(f"{where} 命令不在白名单：{command}")
    if STAT_FLAG in command and any(word in item.text for word in NO_CHANGE_WORDS):
        problems.append(
            f"{where} 「无改动」类验收必须用 git diff --quiet，禁止 {STAT_FLAG}：{command}"
        )
    return problems


def sanitize(text: str) -> str:
    """把仓库绝对路径换成 ``<root>``、CRLF 归一：证据才能跨机器复现。"""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    for form in (ROOT.as_posix(), str(ROOT)):
        normalized = normalized.replace(form, "<root>")
    return normalized


def head_lines(text: str, *, limit: int = HEAD_LINES) -> tuple[str, ...]:
    """取前 N 条非空行（证据里只留摘要，完整内容靠 sha256 校验）。"""
    lines = [line.strip() for line in sanitize(text).splitlines() if line.strip()]
    return tuple(lines[:limit])


def run_item(
    item: AcceptanceItem, *, timeout: float = DEFAULT_TIMEOUT_S
) -> CheckResult:
    """执行一条 check：``shell=False`` + 强制超时，只认退出码。"""
    command = item.command or ""
    try:
        completed = subprocess.run(  # 命令来自仓库内受审查的卡片，且已过前缀白名单
            shlex.split(command),
            cwd=ROOT,
            shell=False,
            timeout=timeout,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            env={**os.environ, DEPTH_ENV: str(_depth() + 1)},
        )
    except subprocess.TimeoutExpired:
        return _timeout_result(item, timeout)
    except OSError as error:  # 可执行文件缺失等环境问题，不能当成“通过”
        return CheckResult(
            item=item,
            exit_code=EXIT_USAGE,
            output_sha=sha256_text(str(error)),
            head=(f"无法执行：{error}",),
        )
    combined = f"{completed.stdout or ''}{completed.stderr or ''}"
    head = head_lines(combined)
    return CheckResult(
        item=item,
        exit_code=completed.returncode,
        # 指纹只覆盖**摘要行**：全量输出里含耗时（"999 passed in 5.49s"）等易变量，
        # 直接哈希会让同一状态重跑出不同证据（实测踩过）。
        output_sha=sha256_text("\n".join(head)),
        head=head,
    )


def _timeout_result(item: AcceptanceItem, timeout: float) -> CheckResult:
    message = f"超时（>{timeout:g}s）"
    return CheckResult(
        item=item,
        exit_code=TIMEOUT_EXIT,
        output_sha=sha256_text(message),
        head=(message,),
    )


def run_checks(
    card: Card,
    *,
    timeout: float = DEFAULT_TIMEOUT_S,
    memo: dict[str, CheckResult] | None = None,
) -> tuple[CheckResult, ...]:
    """按卡片顺序执行**已勾选**条目的 check（顺序稳定 → 证据可复现）。

    - 未勾选（``- [ ]``）的条目一律不执行：它们代表"还没做"，不该在生成证据时
      被偷偷跑起来（卡 6c 实测踩过：未勾选的变异批次被拉起，空跑十几分钟，
      还顺手把 `pyproject.toml` 冲回原样）；
    - 卡片可能写着「用本脚本再校验一次自己」，若不加保护会无限递归；
      因此子进程里（``DEPTH_ENV`` 存在）跳过这类自引用命令；
    - ``memo``（卡 8-18）：同一次运行内**跨卡**复用同一条命令的结果。
      ``--all --strict`` 下 52 张 ✅ 卡共 423 条 check，其中 227 条是同命令重复
      （``uv run pytest -q`` 就重复 43 次），CI 因此撞上 10 分钟 job 超时。
      ``memo=None``（单卡 ``--card``）时行为与改动前逐字相同。
    """
    results: list[CheckResult] = []
    for item in card.items:
        if item.command is None or not item.checked:
            continue
        if _depth() > 0 and SELF_MARKER in item.command:
            results.append(_skipped_result(item))
            continue
        results.append(_run_or_reuse(item, timeout=timeout, memo=memo))
    return tuple(results)


def _run_or_reuse(
    item: AcceptanceItem, *, timeout: float, memo: dict[str, CheckResult] | None
) -> CheckResult:
    """执行一条 check；``memo`` 命中同命令时复用结果（卡 8-18）。

    复用时必须把 ``item`` 换成**当前卡片**的验收项（D2）：``CheckResult.item``
    带着「哪张卡的哪条验收项」，直接复用会把首卡文案写进别卡的证据。
    """
    command = item.command or ""
    cached = None if memo is None else memo.get(command)
    if cached is not None:
        return replace(cached, item=item)
    result = run_item(item, timeout=timeout)
    if memo is not None:
        memo[command] = result
    return result


def _depth() -> int:
    """当前进程的递归层级（0 = 顶层调用）。"""
    try:
        return int(os.environ.get(DEPTH_ENV, "0"))
    except ValueError:
        return 0


def _skipped_result(item: AcceptanceItem) -> CheckResult:
    message = "self-check 递归保护：子进程中不重复执行"
    return CheckResult(
        item=item,
        exit_code=EXIT_OK,
        output_sha=sha256_text(message),
        head=(message,),
    )


def evidence_path(card: Card) -> Path:
    """证据文件路径固定：``docs/evidence/<card-stem>.md``。"""
    return EVIDENCE_DIR / f"{card.path.stem}.md"


def render_evidence(card: Card, results: tuple[CheckResult, ...]) -> str:
    """渲染证据文件（**禁止时间戳/绝对路径**，同状态重跑必须字节相同）。"""
    overall = "pass" if all(result.passed for result in results) else "fail"
    lines = [
        "<!-- generated: do not edit by hand; run: "
        f"uv run python scripts/card_check.py --card {relative(card.path)} --write-evidence -->",
        f"# 证据 · {card.path.stem}",
        "",
        f"- card: {relative(card.path)}",
        f"- card_sha256: {card.sha256}",
        f"- tool_version: {TOOL_VERSION}",
        f"- result: {overall}",
        "",
        "| # | 验收项 | 命令 | 退出码 | 结论 | 输出 sha256 |",
        "|---|---|---|---|---|---|",
    ]
    for index, result in enumerate(results, start=1):
        lines.append(
            f"| {index} | {_cell(result.item.text)} | `{_cell(result.item.command or '')}` | "
            f"{result.exit_code} | {'pass' if result.passed else 'fail'} | "
            f"{result.output_sha[:16]} |"
        )
    lines.extend(["", "## 输出摘要", ""])
    for index, result in enumerate(results, start=1):
        lines.append(f"### {index}. {result.item.text}")
        lines.append(f"- exit: {result.exit_code}")
        lines.append(f"- sha256: {result.output_sha}")
        lines.extend(f"- {line}" for line in result.head)
        lines.append("")
    return "\n".join(lines)


def _cell(text: str) -> str:
    """表格单元转义：竖线会破坏 Markdown 表格。"""
    return text.replace("|", "\\|").strip()


def relative(path: Path) -> str:
    """仓库内相对路径（posix 形式）；仓库外返回原样。"""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def write_evidence(card: Card, results: tuple[CheckResult, ...]) -> Path:
    """写出证据文件（覆盖式，内容确定性）。"""
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    path = evidence_path(card)
    path.write_text(render_evidence(card, results), encoding="utf-8", newline="\n")
    return path


def evidence_problem(card: Card) -> str | None:
    """证据缺失或过期（``card_sha256`` 不匹配）时返回原因。"""
    path = evidence_path(card)
    if not path.is_file():
        return f"证据缺失：{relative(path)}"
    match = SHA_RE.search(path.read_text(encoding="utf-8"))
    if match is None:
        return f"证据文件没有 card_sha256 行：{relative(path)}"
    if match.group("sha") != card.sha256:
        return f"证据已过期（卡片已改动）：{relative(path)}"
    return None


def parse_exemption(line: str) -> Exemption | None:
    """解析制表符三列：``card-stem<TAB>YYYY-MM-DD<TAB>原因``。"""
    parts = line.split("\t")
    if len(parts) != EXEMPTION_COLUMNS:
        return None
    name, until, reason = (part.strip() for part in parts)
    try:
        deadline = date.fromisoformat(until)
    except ValueError:
        return None
    return Exemption(card=name, until=deadline, reason=reason)


def load_exemptions(path: Path) -> dict[str, Exemption]:
    """读取豁免表；坏行**忽略**（不静默生效一条错日期）。"""
    if not path.is_file():
        return {}
    entries: dict[str, Exemption] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        entry = parse_exemption(line)
        if entry is not None:
            entries[entry.card] = entry
    return entries


def _section_two(text: str) -> str:
    """取「## 2. 修改范围」到下一个二级标题之间的正文。"""
    start = text.find("## 2.")
    if start < 0:
        return ""
    following = SECTION_RE.search(text, start + len("## 2."))
    end = following.start() if following is not None else len(text)
    return text[start:end]


def declared_paths(card: Card) -> tuple[str, ...]:
    """卡片 §2 里声明的文件路径（反引号里的、含 ``/`` 的 token）。"""
    section = _section_two(card.path.read_text(encoding="utf-8"))
    tokens = [token.strip() for token in BACKTICK_RE.findall(section)]
    return tuple(token for token in tokens if "/" in token and " " not in token)


def changed_files(base: str) -> tuple[str, ...] | None:
    """``git diff --name-only base...HEAD``；失败返回 ``None``（不静默当成空）。"""
    completed = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=ACMRT", f"{base}...HEAD"],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if completed.returncode != 0:
        return None
    return tuple(
        line.strip() for line in (completed.stdout or "").splitlines() if line.strip()
    )


def _covered(path: str, declared: tuple[str, ...]) -> bool:
    for token in declared:
        if token.endswith("/") and path.startswith(token):
            return True
        if token.endswith("**") and path.startswith(token[:-2]):
            return True
        if path == token:
            return True
    return False


def scope_problems(card: Card, base: str) -> tuple[str, ...]:
    """改动文件必须落在卡片 §2 声明范围内（流程产物除外）。"""
    changed = changed_files(base)
    if changed is None:
        return (f"无法计算改动范围（git diff {base}...HEAD 失败）",)
    declared = declared_paths(card)
    if not declared:
        return (f"{card.path.name} §2 未声明任何文件路径",)
    return tuple(
        f"越界改动：{path}"
        for path in changed
        if not path.startswith(PROCESS_PREFIXES) and not _covered(path, declared)
    )


def worst(codes: tuple[int, ...]) -> int:
    """多张卡取最严重的退出码：``4 > 2 > 3 > 1 > 0``。"""
    if not codes:
        return EXIT_OK
    return max(codes, key=lambda code: _SEVERITY.get(code, 4))


def process_card(
    card_path: Path,
    options: Options,
    *,
    memo: dict[str, CheckResult] | None = None,
) -> CardReport:
    """单卡流水线：解析 → 合规 → 证据新鲜度 → 执行 → （可选）写证据。

    ``memo`` 只有 ``--all`` 才传（卡 8-18）：跨卡复用同命令的结果；单卡调用传 ``None``。
    """
    try:
        card = parse_card(card_path)
    except FileNotFoundError:
        return CardReport(card_path, EXIT_USAGE, (f"卡片不存在：{card_path}",), ())
    problems = list(compliance_problems(card, strict=options.strict))
    if options.scope_base is not None:
        problems.extend(scope_problems(card, options.scope_base))
    if problems:
        return CardReport(card_path, EXIT_INCOMPLIANT, tuple(problems), ())
    if options.list_checks:
        planned = tuple(
            item for item in card.items if item.command is not None and item.checked
        )
        return CardReport(card_path, EXIT_OK, (), (), planned=planned)
    if card.done and not options.write_evidence:
        problem = evidence_problem(card)
        if problem is not None:
            return CardReport(card_path, EXIT_STALE, (problem,), ())
    if options.evidence_only:
        return CardReport(card_path, EXIT_OK, (), ())
    results = run_checks(card, timeout=options.timeout, memo=memo)
    if options.write_evidence:
        write_evidence(card, results)
    code = EXIT_OK if all(result.passed for result in results) else EXIT_CHECK_FAILED
    return CardReport(card_path, code, (), results)


def process_done_cards(options: Options, today: date) -> tuple[CardReport, ...]:
    """``--all``：只审 ✅ 卡；豁免期内跳过，豁免过期即失败。

    同一次运行内共享一份 ``memo``（卡 8-18）：423 条 check 里 227 条是同命令重复，
    跨卡复用后只跑 196 条（CI job 才能回到 10 分钟内；超时也一并上调到 30 分钟）。
    """
    exemptions = load_exemptions(options.exemptions)
    memo: dict[str, CheckResult] = {}
    reports: list[CardReport] = []
    for path in sorted(CARDS_DIR.glob("card-*.md")):
        if not parse_card(path).done:
            continue
        exemption = exemptions.get(path.stem)
        if exemption is None:
            reports.append(process_card(path, options, memo=memo))
            continue
        reports.append(_exemption_report(path, exemption, today))
    return tuple(reports)


def _exemption_report(path: Path, exemption: Exemption, today: date) -> CardReport:
    if exemption.until >= today:
        note = f"豁免至 {exemption.until.isoformat()}：{exemption.reason}"
        return CardReport(path, EXIT_OK, (), (), note=note)
    problem = f"豁免已过期（{exemption.until.isoformat()}）：{exemption.reason}"
    return CardReport(path, EXIT_STALE, (problem,), ())


def emit(reports: tuple[CardReport, ...], *, as_json: bool) -> None:
    """输出：默认人类可读；``--json`` 给后续脚本用。"""
    if as_json:
        payload = json.dumps(_as_payload(reports), ensure_ascii=False, indent=2)
        sys.stdout.write(payload + "\n")
        return
    for report in reports:
        _emit_text(report)


def _as_payload(reports: tuple[CardReport, ...]) -> dict[str, object]:
    return {
        "cards": [
            {
                "card": relative(report.card),
                "code": report.code,
                "problems": list(report.problems),
                "note": report.note,
                "checks": [
                    {
                        "text": result.item.text,
                        "command": result.item.command,
                        "exit": result.exit_code,
                        "passed": result.passed,
                        "sha256": result.output_sha,
                    }
                    for result in report.results
                ],
            }
            for report in reports
        ]
    }


def _emit_text(report: CardReport) -> None:
    label = relative(report.card)
    if report.note is not None:
        sys.stdout.write(f"[{label}] SKIP {report.note}\n")
        return
    if report.planned:
        sys.stdout.write(f"[{label}] 计划执行 {len(report.planned)} 条 check：\n")
        for item in report.planned:
            sys.stdout.write(f"  - {item.command}\n")
        return
    for problem in report.problems:
        logging.error("[%s] %s", label, problem)
    for result in report.results:
        verdict = "PASS" if result.passed else "FAIL"
        sys.stdout.write(
            f"[{label}] {verdict} exit={result.exit_code} {result.item.command}\n"
        )
    sys.stdout.write(
        f"[{label}] code={report.code} checks={len(report.results)} "
        f"problems={len(report.problems)}\n"
    )


class _Parser(argparse.ArgumentParser):
    """argparse 默认用法错误退出 2，会与「卡片不合规」混淆，这里改为 4。"""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        logging.error("参数错误：%s", message)
        raise SystemExit(EXIT_USAGE)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """命令行定义（独立函数便于测试）。"""
    parser = _Parser(description="卡片即代码：执行验收项绑定的命令并生成证据")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--card", help="校验单张卡（相对仓库根或绝对路径）")
    group.add_argument("--all", action="store_true", help="校验所有 ✅ 卡（CI 用）")
    parser.add_argument(
        "--strict", action="store_true", help="[x] 无 check 标注即判不合规"
    )
    parser.add_argument(
        "--write-evidence",
        action="store_true",
        help="执行并生成 docs/evidence/<card-stem>.md",
    )
    parser.add_argument("--list-checks", action="store_true", help="只打印命令，不执行")
    parser.add_argument(
        "--evidence-only",
        action="store_true",
        help="只校验卡片合规与证据新鲜度，不执行任何命令（秒级，供 pre-commit 用）",
    )
    parser.add_argument("--scope", action="store_true", help="断言改动 ⊆ 卡片 §2 声明")
    parser.add_argument("--base", default="origin/main", help="--scope 的比较基线")
    parser.add_argument(
        "--timeout", type=float, default=DEFAULT_TIMEOUT_S, help="单条命令超时（秒）"
    )
    parser.add_argument("--json", action="store_true", help="机器可读输出")
    return parser.parse_args(argv)


def collect(
    args: argparse.Namespace, options: Options, today: date
) -> tuple[CardReport, ...]:
    """按 ``--card`` / ``--all`` 选卡；路径相对仓库根解析。"""
    if args.card is not None:
        target = Path(args.card)
        if not target.is_absolute():
            target = ROOT / target
        return (process_card(target, options),)
    return process_done_cards(options, today)


def main(argv: list[str] | None = None) -> int:
    """入口：返回退出码（不调用 ``sys.exit``，便于测试）。"""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = parse_args(argv)
    if args.write_evidence and args.evidence_only:
        # 卡 6d：两者同传会「既没校验也没生成」并返回 0（假绿），必须互斥
        logging.error("--write-evidence 与 --evidence-only 互斥")
        return EXIT_USAGE
    options = Options(
        strict=args.strict,
        write_evidence=args.write_evidence,
        list_checks=args.list_checks,
        json_output=args.json,
        scope_base=args.base if args.scope else None,
        evidence_only=args.evidence_only,
        timeout=args.timeout,
        exemptions=EXEMPTIONS,
    )
    reports = collect(args, options, date.today())
    emit(reports, as_json=options.json_output)
    return worst(tuple(report.code for report in reports))


if __name__ == "__main__":
    raise SystemExit(main())
