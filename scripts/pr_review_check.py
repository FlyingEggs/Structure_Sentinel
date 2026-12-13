"""卡 6e：审查闭环门禁——PR 上存在「未回应的 review 意见」就判红。

判定规则（与卡 6e §4 一致）::

    线程 = 顶层评论 + 所有 in_reply_to_id 指向它的回复
    已处理 ⇔ (a) 线程内有非 bot 的实质回复  或  (b) 线程状态为 resolved
    未处理 ⇔ 两者都不成立

纪律：
- **不自动回复、不自动 resolve**（机器替人签字等于没有签字）；
- REST 不暴露 thread 的 resolved 状态，只能走 GraphQL；**没有 token 时标 UNKNOWN 并按未处理算**
  （"查不到" ≠ "没问题"，这正是 PR #2 事故的成因）；
- 豁免必须带到期日，过期即失败。

用法::

    uv run python scripts/pr_review_check.py                 # CI：从 GITHUB_* 环境读仓库与 PR 号
    uv run python scripts/pr_review_check.py --pr 2 --repo FlyingEggs/Structure_Sentinel
    uv run python scripts/pr_review_check.py --pr 2 --json

退出码：0 全部已处理/已豁免 / 1 存在未处理线程 / 2 用法错误 / 3 豁免过期或 API 失败
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Any, NoReturn, Protocol

import httpx

API_ROOT = "https://api.github.com"
GRAPHQL_URL = f"{API_ROOT}/graphql"
DEFAULT_WAIVERS = Path("docs") / "reviews" / "waivers.txt"
PAGE_SIZE = 100
DEFAULT_MAX_PAGES = 5
TIMEOUT_S = 20.0
HTTP_OK = 200
MIN_REPLY_CHARS = 10
COMMAND_PREFIXES = ("/", "@")
COMMAND_MAX_WORDS = 2
WAIVER_COLUMNS = 3
CHECK_NAME = "pr-review"

EXIT_OK = 0
EXIT_PENDING = 1
EXIT_USAGE = 2
EXIT_FAIL = 3

STATUS_REPLIED = "REPLIED"
STATUS_RESOLVED = "RESOLVED"
STATUS_WAIVED = "WAIVED"
STATUS_UNRESOLVED = "UNRESOLVED"
STATUS_UNKNOWN = "UNKNOWN"

WHERE = "pr_review"


class ApiError(RuntimeError):
    """GitHub API 不可用或响应结构不符——绝不能当成"没有问题"。"""


class Transport(Protocol):
    """最小传输端口：只读 GET 与 GraphQL POST，便于测试注入。"""

    def get_json(self, url: str, *, headers: Mapping[str, str]) -> Any:
        """GET 并返回解析后的 JSON。"""
        ...

    def post_json(
        self, url: str, *, payload: Mapping[str, object], headers: Mapping[str, str]
    ) -> Any:
        """POST JSON（GraphQL 用）。"""
        ...


class HttpxTransport:
    """默认传输：带超时；任何非 200 都抛 :class:`ApiError`。"""

    def __init__(self, timeout: float = TIMEOUT_S) -> None:
        self._timeout = timeout

    def get_json(self, url: str, *, headers: Mapping[str, str]) -> Any:
        response = httpx.get(url, headers=dict(headers), timeout=self._timeout)
        return _json_of(response)

    def post_json(
        self, url: str, *, payload: Mapping[str, object], headers: Mapping[str, str]
    ) -> Any:
        response = httpx.post(
            url, json=dict(payload), headers=dict(headers), timeout=self._timeout
        )
        return _json_of(response)


def _json_of(response: httpx.Response) -> Any:
    if response.status_code != HTTP_OK:
        raise ApiError(f"GitHub API 返回 {response.status_code}：{response.text[:200]}")
    try:
        return response.json()
    except ValueError as exc:  # 保底：非 JSON 响应
        raise ApiError(f"响应不是合法 JSON：{exc}") from exc


@dataclass(frozen=True, slots=True)
class ReviewComment:
    """一条 review 评论（顶层或回复）。"""

    comment_id: int
    path: str
    body: str
    login: str
    is_bot: bool
    in_reply_to_id: int | None
    created_at: str


@dataclass(frozen=True, slots=True)
class Thread:
    """一个评论线程：顶层评论 + 它的回复。"""

    root: ReviewComment
    replies: tuple[ReviewComment, ...]


@dataclass(frozen=True, slots=True)
class Waiver:
    """豁免：必须带到期日。"""

    comment_id: int
    until: date
    reason: str


@dataclass(frozen=True, slots=True)
class Outcome:
    """单个线程的判定结果。"""

    comment_id: int
    path: str
    status: str
    detail: str

    @property
    def ok(self) -> bool:
        """REPLIED / RESOLVED / WAIVED 都算已处理。"""
        return self.status in {STATUS_REPLIED, STATUS_RESOLVED, STATUS_WAIVED}


def _headers(token: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _text(raw: Mapping[str, object], key: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str):
        raise ApiError(f"字段 {key} 必须是字符串")
    return value


def _optional_int(raw: Mapping[str, object], key: str) -> int | None:
    value = raw.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ApiError(f"字段 {key} 必须是整数或 null")
    return value


def parse_comment(raw: object) -> ReviewComment:
    """把 API 返回的一条评论解析成 :class:`ReviewComment`。"""
    if not isinstance(raw, Mapping):
        raise ApiError("评论必须是 JSON 对象")
    user = raw.get("user")
    if not isinstance(user, Mapping):
        raise ApiError("评论缺少 user 字段")
    login = _text(user, "login")
    user_type = user.get("type")
    is_bot = user_type == "Bot" or login.endswith("[bot]")
    return ReviewComment(
        comment_id=_optional_int(raw, "id") or 0,
        path=_text(raw, "path"),
        body=_text(raw, "body"),
        login=login,
        is_bot=is_bot,
        in_reply_to_id=_optional_int(raw, "in_reply_to_id"),
        created_at=_text(raw, "created_at"),
    )


def fetch_comments(
    transport: Transport,
    repo: str,
    pr: int,
    *,
    token: str | None,
    max_pages: int = DEFAULT_MAX_PAGES,
) -> tuple[ReviewComment, ...]:
    """分页拉取全部 review 评论；超过分页上限直接报错（不静默截断）。"""
    headers = _headers(token)
    collected: list[ReviewComment] = []
    for page in range(1, max_pages + 1):
        url = (
            f"{API_ROOT}/repos/{repo}/pulls/{pr}/comments"
            f"?per_page={PAGE_SIZE}&page={page}"
        )
        batch = transport.get_json(url, headers=headers)
        if not isinstance(batch, Sequence) or isinstance(batch, (str, bytes)):
            raise ApiError("评论列表必须是数组")
        collected.extend(parse_comment(item) for item in batch)
        if len(batch) < PAGE_SIZE:
            return tuple(collected)
    raise ApiError(f"评论数量超过分页上限（{max_pages * PAGE_SIZE} 条）")


def build_threads(comments: tuple[ReviewComment, ...]) -> tuple[Thread, ...]:
    """按 ``in_reply_to_id`` 归并线程（回复按创建时间排序）。"""
    known = {comment.comment_id for comment in comments}
    replies: dict[int, list[ReviewComment]] = {}
    roots: list[ReviewComment] = []
    for comment in comments:
        parent = comment.in_reply_to_id
        if parent is not None and parent in known:
            replies.setdefault(parent, []).append(comment)
        else:
            roots.append(comment)
    return tuple(
        Thread(
            root=root,
            replies=tuple(
                sorted(
                    replies.get(root.comment_id, []), key=lambda item: item.created_at
                )
            ),
        )
        for root in roots
    )


def _is_command_line(line: str) -> bool:
    """单行是否为纯指令（``/resolve``、``@coderabbitai ignore``）。"""
    return line.startswith(COMMAND_PREFIXES) and len(line.split()) <= COMMAND_MAX_WORDS


def _is_command(body: str) -> bool:
    """整段是否由纯指令组成。

    卡 6e 复审：只看「总词数 ≤ 2」会把多行纯命令（``/resolve`` + ``@x ignore``，
    三个词）漏判成实质回复；改为**逐行**判定：每一行都是指令才算纯指令。
    """
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    return not lines or all(_is_command_line(line) for line in lines)


def is_substantive(body: str) -> bool:
    """实质回应：够长、且不是纯指令。"""
    text = body.strip()
    if len(text) < MIN_REPLY_CHARS:
        return False
    return not _is_command(text)


RESOLVED_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes {
          isResolved
          comments(first: 1) { nodes { databaseId } }
        }
      }
    }
  }
}
"""


def _first_error(errors: object) -> str:
    if isinstance(errors, Sequence) and not isinstance(errors, (str, bytes)):
        for item in errors:
            if isinstance(item, Mapping):
                message = item.get("message")
                if isinstance(message, str) and message:
                    return message
    return str(errors)[:200]


def graphql_data(payload: object) -> object:
    """取 GraphQL 的 ``data``；**顶层 errors 非空即视为失败**。

    卡 6e 复审：HTTP 200 也可能带 ``errors`` + 部分 ``data``（例如 ``databaseId`` 取回 null），
    若继续消费，会把"API 出错"误当成"没有问题"。
    """
    if not isinstance(payload, Mapping):
        raise ApiError("GraphQL 响应必须是 JSON 对象")
    errors = payload.get("errors")
    if errors:
        raise ApiError(f"GraphQL 返回 errors：{_first_error(errors)}")
    return payload.get("data")


def fetch_resolved(
    transport: Transport,
    repo: str,
    pr: int,
    *,
    token: str | None,
    max_pages: int = DEFAULT_MAX_PAGES,
) -> dict[int, bool]:
    """取「线程是否 resolved」；按游标分页，超过上限显式失败。

    无 token 时返回空表（调用方据此标 UNKNOWN）；不做无 token 的 GraphQL 调用。
    """
    if not token:
        return {}
    owner, _, name = repo.partition("/")
    if not owner or not name:
        raise ApiError(f"仓库格式必须是 owner/name，收到：{repo}")
    mapping: dict[int, bool] = {}
    cursor: str | None = None
    for _ in range(max_pages):
        payload: dict[str, object] = {
            "query": RESOLVED_QUERY,
            "variables": {
                "owner": owner,
                "name": name,
                "number": pr,
                "cursor": cursor,
            },
        }
        raw = transport.post_json(GRAPHQL_URL, payload=payload, headers=_headers(token))
        nodes, has_next, next_cursor = _threads_page(graphql_data(raw))
        mapping.update(_resolved_of(nodes))
        if not has_next:
            return mapping
        cursor = next_cursor
        if cursor is None:
            raise ApiError("reviewThreads 报 hasNextPage 却没有 endCursor")
    raise ApiError(f"reviewThreads 超过分页上限（{max_pages} 页）")


def _threads_page(data: object) -> tuple[list[object], bool, str | None]:
    """解析一页：节点 + 是否有下一页 + 下一页游标。"""
    nodes = _dig(data, ("repository", "pullRequest", "reviewThreads", "nodes"))
    page_info = _dig_mapping(
        data, ("repository", "pullRequest", "reviewThreads", "pageInfo")
    )
    has_next = page_info.get("hasNextPage") is True
    cursor = page_info.get("endCursor")
    return nodes, has_next, cursor if isinstance(cursor, str) else None


def _resolved_of(nodes: Sequence[object]) -> dict[int, bool]:
    mapping: dict[int, bool] = {}
    for node in nodes:
        if not isinstance(node, Mapping):
            continue
        comments = node.get("comments")
        first_nodes = comments.get("nodes") if isinstance(comments, Mapping) else None
        comment_id = _comment_id(first_nodes)
        if comment_id is None:
            continue
        mapping[comment_id] = node.get("isResolved") is True
    return mapping


def _comment_id(nodes: object) -> int | None:
    if not isinstance(nodes, Sequence) or isinstance(nodes, (str, bytes)) or not nodes:
        return None
    first = nodes[0]
    if not isinstance(first, Mapping):
        return None
    value = first.get("databaseId")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _dig(data: object, keys: Sequence[str]) -> list[object]:
    current = _dig_value(data, keys)
    if not isinstance(current, Sequence) or isinstance(current, (str, bytes)):
        raise ApiError(f"GraphQL 字段 {keys[-1]} 必须是数组")
    return list(current)


def _dig_mapping(data: object, keys: Sequence[str]) -> Mapping[str, object]:
    current = _dig_value(data, keys)
    if not isinstance(current, Mapping):
        raise ApiError(f"GraphQL 字段 {keys[-1]} 必须是对象")
    return current


def _dig_value(data: object, keys: Sequence[str]) -> object:
    current: object = data
    for key in keys:
        if not isinstance(current, Mapping):
            raise ApiError(f"GraphQL 响应缺少 {'.'.join(keys)}")
        current = current.get(key)
    return current


def parse_waiver(line: str) -> Waiver | None:
    """解析制表符三列：``<comment_id><TAB><YYYY-MM-DD><TAB><理由>``。"""
    parts = line.split("\t")
    if len(parts) != WAIVER_COLUMNS:
        return None
    raw_id, raw_until, reason = (part.strip() for part in parts)
    try:
        comment_id = int(raw_id)
        until = date.fromisoformat(raw_until)
    except ValueError:
        return None
    if comment_id <= 0 or not reason:
        return None
    return Waiver(comment_id=comment_id, until=until, reason=reason)


def load_waivers(path: Path) -> dict[int, Waiver]:
    """读豁免表；坏行忽略（不静默生效一条错日期）。"""
    if not path.is_file():
        return {}
    waivers: dict[int, Waiver] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        waiver = parse_waiver(line)
        if waiver is not None:
            waivers[waiver.comment_id] = waiver
    return waivers


def judge(
    thread: Thread,
    *,
    resolved: Mapping[int, bool],
    waivers: Mapping[int, Waiver],
    today: date,
    has_token: bool,
) -> Outcome:
    """单线程判定：豁免 → resolved → 人工回复 → 未知/未处理。"""
    comment = thread.root
    waiver = waivers.get(comment.comment_id)
    if waiver is not None:
        return Outcome(
            comment_id=comment.comment_id,
            path=comment.path,
            status=STATUS_WAIVED,
            detail=f"豁免至 {waiver.until.isoformat()}：{waiver.reason}",
        )
    if resolved.get(comment.comment_id) is True:
        return Outcome(
            comment_id=comment.comment_id,
            path=comment.path,
            status=STATUS_RESOLVED,
            detail="线程已 resolved",
        )
    if any(not reply.is_bot and is_substantive(reply.body) for reply in thread.replies):
        return Outcome(
            comment_id=comment.comment_id,
            path=comment.path,
            status=STATUS_REPLIED,
            detail="线程内有非 bot 的实质回复",
        )
    if not has_token:
        return Outcome(
            comment_id=comment.comment_id,
            path=comment.path,
            status=STATUS_UNKNOWN,
            detail="无 GITHUB_TOKEN：无法判断是否 resolved，按未处理计算",
        )
    return Outcome(
        comment_id=comment.comment_id,
        path=comment.path,
        status=STATUS_UNRESOLVED,
        detail="既无人工回复，线程也未 resolved",
    )


def _expired(waivers: Mapping[int, Waiver], today: date) -> tuple[Waiver, ...]:
    return tuple(waiver for waiver in waivers.values() if waiver.until < today)


def run(  # noqa: PLR0913  # reason: 纯逻辑入口，5 个业务输入 + 传输 + 分页上限，便于测试逐项注入
    transport: Transport,
    *,
    repo: str,
    pr: int,
    token: str | None,
    waivers: Mapping[int, Waiver],
    today: date,
    max_pages: int = DEFAULT_MAX_PAGES,
) -> tuple[Outcome, ...]:
    """拉取 → 归并 → 逐线程判定（喂给 ``emit`` 之前的纯逻辑层）。"""
    comments = fetch_comments(transport, repo, pr, token=token, max_pages=max_pages)
    threads = build_threads(comments)
    resolved = fetch_resolved(transport, repo, pr, token=token)
    return tuple(
        judge(
            thread,
            resolved=resolved,
            waivers=waivers,
            today=today,
            has_token=token is not None,
        )
        for thread in threads
    )


def _pr_from_event(path: Path) -> int | None:
    """从 GitHub Actions 事件载荷里取 PR 号。"""
    payload = _event_payload(path)
    if payload is None:
        return None
    pull_request = payload.get("pull_request")
    if not isinstance(pull_request, Mapping):
        return None
    number = pull_request.get("number")
    return number if isinstance(number, int) and not isinstance(number, bool) else None


def _event_payload(path: Path) -> Mapping[str, object] | None:
    if not path.is_file():
        return None
    try:
        payload: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, Mapping) else None


def head_sha_from_event(path: Path) -> str | None:
    """取 PR 的 head SHA（审查事件下用它把检查状态回报到 PR 当前提交）。"""
    payload = _event_payload(path)
    if payload is None:
        return None
    pull_request = payload.get("pull_request")
    if not isinstance(pull_request, Mapping):
        return None
    head = pull_request.get("head")
    if not isinstance(head, Mapping):
        return None
    sha = head.get("sha")
    return sha if isinstance(sha, str) and sha else None


def should_publish() -> bool:
    """只在「审查事件」触发时回报检查状态。

    ``pull_request`` 事件本身跑在 merge ref 上，其检查已挂到 PR；
    而 ``pull_request_review*`` 事件跑在默认分支，必须显式把结果回报到 head SHA，
    否则新增/回复意见都不会改变 PR 上的旧状态（卡 6e 复审意见 1）。
    """
    return os.environ.get("GITHUB_EVENT_NAME", "").startswith("pull_request_review")


def publish_check(  # noqa: PLR0913  # reason: 回报检查状态需要 repo/sha/结论/明细/token/name 六项
    transport: Transport,
    *,
    repo: str,
    head_sha: str,
    code: int,
    outcomes: tuple[Outcome, ...],
    token: str | None,
    name: str = CHECK_NAME,
) -> None:
    """把本次判定写成 head SHA 上的 check run（成功/失败）。"""
    pending = [item for item in outcomes if not item.ok]
    conclusion = "success" if code == EXIT_OK else "failure"
    payload: dict[str, object] = {
        "name": name,
        "head_sha": head_sha,
        "status": "completed",
        "conclusion": conclusion,
        "output": {
            "title": f"审查闭环：{len(pending)} 个线程未处理",
            "summary": "\n".join(
                f"[{item.status}] {item.path} #{item.comment_id}"
                for item in (pending or outcomes)
            )[:60000],
        },
    }
    transport.post_json(
        f"{API_ROOT}/repos/{repo}/check-runs", payload=payload, headers=_headers(token)
    )


def _emit(outcomes: tuple[Outcome, ...], *, as_json: bool) -> None:
    if as_json:
        payload = {"threads": [asdict(outcome) for outcome in outcomes]}
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return
    for outcome in outcomes:
        sys.stdout.write(
            f"[{outcome.status}] {outcome.path} #{outcome.comment_id} — {outcome.detail}\n"
        )
    pending = [item for item in outcomes if not item.ok]
    sys.stdout.write(
        f"小结：{len(outcomes)} 个线程 / 已处理 {len(outcomes) - len(pending)} / 待处理 {len(pending)}\n"
    )


def _status_code(outcomes: tuple[Outcome, ...]) -> int:
    return EXIT_OK if all(outcome.ok for outcome in outcomes) else EXIT_PENDING


class _Parser(argparse.ArgumentParser):
    """用法错误统一返回 2（与既有脚本一致）。"""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        logging.error("参数错误：%s", message)
        raise SystemExit(EXIT_USAGE)


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = _Parser(description="PR 审查闭环门禁：存在未回应的 review 意见即判红")
    parser.add_argument(
        "--pr", type=int, default=None, help="PR 号（默认读 GitHub 事件）"
    )
    parser.add_argument(
        "--repo", default=os.environ.get("GITHUB_REPOSITORY"), help="owner/name"
    )
    parser.add_argument(
        "--token", default=os.environ.get("GITHUB_TOKEN"), help="读取 resolved 状态所需"
    )
    parser.add_argument(
        "--waivers",
        default=str(DEFAULT_WAIVERS),
        help=f"豁免表路径（默认 {DEFAULT_WAIVERS}）",
    )
    parser.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
    parser.add_argument("--json", action="store_true", help="机器可读输出")
    return parser.parse_args(argv)


def _resolve_pr(args: argparse.Namespace) -> int | None:
    explicit = args.pr
    if isinstance(explicit, int) and not isinstance(explicit, bool):
        return explicit
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        return None
    return _pr_from_event(Path(event_path))


def main(
    argv: Sequence[str] | None = None, *, transport: Transport | None = None
) -> int:
    """入口：返回退出码（便于测试注入 transport）。"""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = parse_args(argv)
    pr = _resolve_pr(args)
    if pr is None:
        logging.error(
            "缺少 PR 号：请传 --pr，或在 GitHub Actions 的 pull_request 事件中运行"
        )
        return EXIT_USAGE
    if not args.repo or "/" not in args.repo:
        logging.error("缺少仓库：请传 --repo owner/name 或设置 GITHUB_REPOSITORY")
        return EXIT_USAGE

    today = date.today()
    waivers = load_waivers(Path(args.waivers))
    expired = _expired(waivers, today)
    if expired:
        for waiver in expired:
            logging.error(
                "豁免已过期 #%s（%s）：%s",
                waiver.comment_id,
                waiver.until.isoformat(),
                waiver.reason,
            )
        return EXIT_FAIL

    active = expiry_filter(waivers, today)
    client = transport or HttpxTransport()
    try:
        outcomes = run(
            client,
            repo=args.repo,
            pr=pr,
            token=args.token,
            waivers=active,
            today=today,
            max_pages=args.max_pages,
        )
    except ApiError as exc:
        logging.error("GitHub API 不可用：%s", exc)
        return EXIT_FAIL

    _emit(outcomes, as_json=args.json)
    code = _status_code(outcomes)
    override = _maybe_publish(args, client, outcomes, code)
    return code if override is None else override


def _maybe_publish(
    args: argparse.Namespace,
    transport: Transport,
    outcomes: tuple[Outcome, ...],
    code: int,
) -> int | None:
    """审查事件下把结论回报到 head SHA；返回覆盖用的退出码（None 表示不覆盖）。"""
    if not should_publish():
        return None
    head_sha = _head_sha()
    if head_sha is None:
        logging.error("审查事件缺少 PR head SHA，无法回报检查状态")
        return EXIT_FAIL
    try:
        publish_check(
            transport,
            repo=args.repo,
            head_sha=head_sha,
            code=code,
            outcomes=outcomes,
            token=args.token,
        )
    except ApiError as exc:
        logging.error("回报检查状态失败：%s", exc)
        return EXIT_FAIL
    return None


def _head_sha() -> str | None:
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        return None
    return head_sha_from_event(Path(event_path))


def expiry_filter(waivers: Mapping[int, Waiver], today: date) -> dict[int, Waiver]:
    """只保留未过期的豁免（过期已在调用前判失败）。"""
    return {
        comment_id: waiver
        for comment_id, waiver in waivers.items()
        if waiver.until >= today
    }


if __name__ == "__main__":
    raise SystemExit(main())
