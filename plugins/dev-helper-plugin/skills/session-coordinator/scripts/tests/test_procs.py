"""procs 모듈 시험(P1~P9) — 주입 조건 ④(그 세션 자신의 일·고아 작업 0) 판정."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from session_coordinator.procs import (
    DEFAULT_ALLOW_PATTERNS,
    Proc,
    find_blocking_procs,
    list_procs,
    other_sessions,
)

WT = "/w/repo-ui"
HOME_TREE = "/w/repo"

# 1 init ─ 10 tmux ─ 20 bash(pane) ─ 30 claude(대상) ─ 31 serena(MCP) ─ 32 java(언어 서버)
#                  │                              ├ 33 bash(백그라운드 셸, cwd 다른 곳)
#                  │                              └ 34 bash(MCP 셸 도구가 띄운 일 꼴) — 31 아님
#                  └ 40 -bash(pane) ─ 50 claude(다른 세션, cwd WT) ─ 51 bash ─ 52 python
# 60 python(측정 고아, cwd WT) · 70 python(이름이 비슷한 다른 폴더) · 80 tmux 클라이언트
# 81 /bin/sh · 82 bash -l · 83 VS Code 서버 · 84 bash 스크립트(일)
# 85 bash --init-file 뒤 스크립트(일) · 86 VS Code 확장의 pytest 실행(일)
# 90 python(고아, cwd HOME_TREE)
PROCS = [
    Proc(1, 0, "/", "init"),
    Proc(10, 1, "/", "tmux"),
    Proc(20, 10, WT, "-bash"),
    Proc(30, 20, WT, "claude --dangerously-skip-permissions"),
    Proc(31, 30, WT, "/usr/local/bin/serena start-mcp-server --project-from-cwd"),
    Proc(32, 31, WT, "/root/.serena/language_servers/static/jre/bin/java -jar x"),
    Proc(33, 30, "/tmp", "bash -c while true; do sleep 20; done"),
    Proc(35, 31, WT, "uv tool uvx --from pyright==1.1.403 pyright-langserver --stdio"),
    Proc(36, 35, WT, "/uv/x/bin/python /uv/x/bin/pyright-langserver --stdio"),
    Proc(34, 31, WT, "bash -c pytest -q"),
    Proc(40, 10, WT, "-bash"),
    Proc(50, 40, WT, "/root/.local/bin/claude"),
    Proc(51, 50, WT, "/bin/bash -c python3 measure.py"),
    Proc(52, 51, WT, "python3 measure.py"),
    Proc(60, 1, WT, "/w/repo-ui/.venv/bin/python scripts/measure.py --jobs 8"),
    Proc(70, 1, "/w/repo-ui2", "python3 other.py"),
    Proc(80, 1, WT, "tmux attach -t repo-ui"),
    Proc(81, 0, WT, "/bin/sh"),
    Proc(82, 1, WT, "bash -l"),
    Proc(83, 81, WT, "/root/.vscode-server/bin/abc/node server.js"),
    Proc(84, 82, WT, "bash scripts/device_loop.sh"),
    Proc(85, 1, WT, "bash --init-file env.sh loop.sh"),
    Proc(
        86, 1, WT, "/usr/bin/python3 /root/.vscode-server/extensions/ms-python/run_pytest_script.py"
    ),
    Proc(90, 1, HOME_TREE, "python3 orphan.py"),
]
CLAUDES = frozenset({30, 50})


def blocking(roots: tuple[str, ...] = (WT,), exclude: frozenset[int] = frozenset()) -> list[int]:
    found = find_blocking_procs(PROCS, roots, 30, CLAUDES, DEFAULT_ALLOW_PATTERNS, exclude)
    return sorted(p.pid for p in found)


class FindBlockingProcsTest(unittest.TestCase):
    def test_p1_own_work_and_orphans_exact(self) -> None:
        self.assertEqual(blocking(), [33, 34, 60, 84, 85, 86])

    def test_p2_claude_ancestors_and_mcp_servers_excluded(self) -> None:
        for pid in (1, 10, 20, 30, 31, 32, 35, 36):
            self.assertNotIn(pid, blocking())

    def test_p2b_bare_clangd_language_server_excluded(self) -> None:
        # Claude Code LSP 가 PATH 의 clangd 를 경로 없이 띄운 꼴(2026-12-13 main-web 재개 점검 48 연속 실패).
        # 명령줄 첫 토큰이 clangd 일 때만 서버로 보고, 셸이 돌리는 clangd 일회 점검은 일로 셈
        procs = [
            *PROCS,
            Proc(37, 30, WT, "clangd --background-index"),
            Proc(38, 30, WT, "/usr/bin/clangd --background-index"),
            Proc(39, 30, WT, "bash -c clangd --check=src/a.cc"),
        ]
        found = find_blocking_procs(procs, (WT,), 30, CLAUDES, DEFAULT_ALLOW_PATTERNS)
        pids = {p.pid for p in found}
        self.assertNotIn(37, pids)
        self.assertNotIn(38, pids)
        self.assertIn(39, pids)

    def test_p3_other_claude_session_trees_excluded(self) -> None:
        for pid in (40, 50, 51, 52):
            self.assertNotIn(pid, blocking())

    def test_p6_terminal_infrastructure_excluded(self) -> None:
        for pid in (80, 81, 82, 83):
            self.assertNotIn(pid, blocking())

    def test_p8_identity_cwd_tree_also_scanned(self) -> None:
        self.assertIn(90, blocking(roots=(WT, HOME_TREE)))
        self.assertNotIn(90, blocking())

    def test_p8b_exclude_pids(self) -> None:
        self.assertNotIn(60, blocking(exclude=frozenset({60})))


class OtherSessionsTest(unittest.TestCase):
    def test_p7_other_claude_with_working_count(self) -> None:
        got = other_sessions(PROCS, (WT,), 30, CLAUDES, DEFAULT_ALLOW_PATTERNS)
        self.assertEqual([(p.pid, n) for p, n in got], [(50, 2)])

    def test_p7b_excluded_session_not_reported(self) -> None:
        got = other_sessions(PROCS, (WT,), 30, CLAUDES, DEFAULT_ALLOW_PATTERNS, frozenset({50}))
        self.assertEqual(got, [])


class ListProcsTest(unittest.TestCase):
    def test_p9_stat_with_paren_in_comm_and_cwd_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = root / "123"
            entry.mkdir()
            (entry / "stat").write_text("123 (we) ird) S 77 123 123 0 -1", encoding="utf-8")
            (entry / "cmdline").write_bytes(b"python3\0run.py\0")
            os.symlink(tmp, entry / "cwd")
            (root / "self").mkdir()
            got = list_procs(root)
        self.assertEqual(got, [Proc(123, 77, tmp, "python3 run.py")])


if __name__ == "__main__":
    unittest.main()
