"""프로세스 트리 판독 — 주입 조건 ④(그 세션 자신의 일·worktree 의 고아 작업 0).

/clear 가 그 세션이 하던 일을 끊지 않게 하려는 검사라서, 다른 claude 세션의 일과
터미널 기반 프로세스(셸·tmux·편집기 서버)는 세지 않음.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

# MCP·언어 서버만 좁게 — `python` 같은 넓은 패턴은 측정 프로세스를 숨김.
# 서버의 자손은 따로 빼지 않으므로(MCP 셸 도구가 띄운 일은 셈) 서버 프로세스마다 패턴이 필요
DEFAULT_ALLOW_PATTERNS: tuple[str, ...] = (
    r"start-mcp-server",
    r"/language_servers/",
    r"langserver\.index\.js",
    r"\bpyright-langserver\b",
    r"-language-server\b",
    r"@modelcontextprotocol/",
    r"\bmcp-server-",
    # Claude Code LSP 는 PATH 의 clangd 를 경로 없이 띄움(/language_servers/ 밖) — 첫 토큰만 봄
    r"^(\S*/)?clangd(\s|$)",
)

# 터미널 기반 — 인자 없는 셸·로그인 셸·편집기 터미널 셸·tmux 클라이언트·편집기 서버.
# argv[0] 기준으로만 봄. 인자를 가진 셸(`bash x.sh`, `bash --init-file env.sh x.sh`)과
# 편집기 확장이 띄운 python 은 일로 셈
TERMINAL_PATTERNS: tuple[str, ...] = (
    r"^-?(\S*/)?(ba|z|da)?sh$",
    r"^(\S*/)?(ba|z)?sh (-l|-i|--login)$",
    r"^(\S*/)?bash --init-file \S+$",
    r"^(\S*/)?tmux( |$)",
    r"^\S*/\.vscode-server/",
)


@dataclass(frozen=True)
class Proc:
    pid: int
    ppid: int
    cwd: str | None
    cmdline: str


def list_procs(proc_root: Path = Path("/proc")) -> list[Proc]:
    """현재 프로세스 목록(읽을 수 없는 항목은 건너뜀)."""
    procs: list[Proc] = []
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text(encoding="utf-8", errors="replace")
            ppid = int(stat[stat.rindex(")") + 2 :].split()[1])
            raw = (entry / "cmdline").read_bytes()
            cmdline = raw.replace(b"\0", b" ").decode("utf-8", errors="replace").strip()
        except (OSError, ValueError, IndexError):
            continue
        try:
            cwd: str | None = os.readlink(entry / "cwd")
        except OSError:
            cwd = None
        procs.append(Proc(pid=int(entry.name), ppid=ppid, cwd=cwd, cmdline=cmdline))
    return procs


def _children(procs: Iterable[Proc]) -> dict[int, list[int]]:
    tree: dict[int, list[int]] = {}
    for p in procs:
        tree.setdefault(p.ppid, []).append(p.pid)
    return tree


def descendants(procs: list[Proc], root: int) -> set[int]:
    tree, found, stack = _children(procs), set(), [root]
    while stack:
        for child in tree.get(stack.pop(), []):
            if child not in found:
                found.add(child)
                stack.append(child)
    return found


def ancestor_chain(procs: list[Proc], pid: int) -> list[int]:
    """부모부터 위로 올라간 조상 목록(pid 0 제외, 순환 방지)."""
    parent = {p.pid: p.ppid for p in procs}
    chain: list[int] = []
    while pid in parent and parent[pid] > 0 and parent[pid] not in chain:
        pid = parent[pid]
        chain.append(pid)
    return chain


def _under(path: str | None, roots: Iterable[str]) -> bool:
    if not path:
        return False
    real = os.path.realpath(path)
    for root in roots:
        base = os.path.realpath(root)
        if real == base or real.startswith(base + os.sep):
            return True
    return False


def _compile(patterns: Iterable[str]) -> list[re.Pattern[str]]:
    return [re.compile(p) for p in patterns]


def _working(procs: list[Proc], pids: set[int], allow_res: list[re.Pattern[str]]) -> list[Proc]:
    """pids 중 명령줄이 있고 허용 패턴(MCP·언어 서버)이 아닌 것."""
    return [
        p
        for p in procs
        if p.pid in pids and p.cmdline and not any(r.search(p.cmdline) for r in allow_res)
    ]


def find_blocking_procs(
    procs: list[Proc],
    roots: Iterable[str],
    claude_pid: int,
    claude_pids: frozenset[int],
    allow_patterns: Iterable[str],
    exclude_pids: frozenset[int] = frozenset(),
) -> list[Proc]:
    """그 세션 자신의 일(claude 자손)과 roots(worktree·cwd)를 cwd 로 둔 고아 작업.

    뺌: claude 자신·조상, 허용 패턴(MCP·언어 서버 자신 — 그 자손은 셈), 다른 claude 세션
    (claude_pids)의 트리, roots 쪽 후보 중 터미널 기반, exclude_pids(판독 스크립트 자신 등).
    """
    root_list = list(roots)
    allow_res = _compile(allow_patterns)
    terminal_res = _compile(TERMINAL_PATTERNS)
    skip = {claude_pid, *ancestor_chain(procs, claude_pid), *exclude_pids}
    mine = descendants(procs, claude_pid) - skip
    others: set[int] = set()
    for pid in claude_pids - {claude_pid}:
        others |= {pid} | descendants(procs, pid)
    found = _working(procs, mine, allow_res)
    for p in _working(procs, {q.pid for q in procs} - skip - mine - others, allow_res):
        if _under(p.cwd, root_list) and not any(r.search(p.cmdline) for r in terminal_res):
            found.append(p)
    return sorted(found, key=lambda p: p.pid)


def other_sessions(
    procs: list[Proc],
    roots: Iterable[str],
    claude_pid: int,
    claude_pids: frozenset[int],
    allow_patterns: Iterable[str],
    exclude_pids: frozenset[int] = frozenset(),
) -> list[tuple[Proc, int]]:
    """같은 roots 를 cwd 로 둔 다른 claude 세션과 그 세션이 하는 일(자손) 개수.

    개수가 0 이 아니면 주입 전에 확인할 대상.
    """
    root_list = list(roots)
    allow_res = _compile(allow_patterns)
    result: list[tuple[Proc, int]] = []
    for p in procs:
        if (
            p.pid in claude_pids
            and p.pid != claude_pid
            and p.pid not in exclude_pids
            and _under(p.cwd, root_list)
        ):
            result.append((p, len(_working(procs, descendants(procs, p.pid), allow_res))))
    return result
