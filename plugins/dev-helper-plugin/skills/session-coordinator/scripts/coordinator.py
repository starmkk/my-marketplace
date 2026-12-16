#!/usr/bin/env python3
"""session-coordinator 판독·검사 CLI — tmux 입력은 보내지 않음.

  snapshot --registry R                       감시 회차 1회 판독(보고용, 항상 exit 0)
  check    --registry R --session S --expect-head SHA [--wait SEC]
                                              주입 조건 ②③④ 검사(통과 0 · 불통과 1) — --wait 면
                                              풀릴 수 있는 불통과만 SEC 초까지 5초마다 재검사
  extract  HANDOFF --header H -o OUT          §10 프롬프트 + 머리 줄을 파일로
대장·인자 오류는 exit 2.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from session_coordinator import claude_files, screen
from session_coordinator.gate import Observation, evaluate
from session_coordinator.handoff import build_resume_input, extract_resume_prompt
from session_coordinator.procs import (
    DEFAULT_ALLOW_PATTERNS,
    Proc,
    ancestor_chain,
    descendants,
    find_blocking_procs,
    list_procs,
    other_sessions,
)
from session_coordinator.registry import Registry, SessionEntry, load_registry
from session_coordinator.wait import TARGET_CHANGED, Probe, wait_for_pass

TIMEOUT_S = 10
WAIT_INTERVAL_S = 5.0
SESSIONS_DIR = Path.home() / ".claude" / "sessions"


def _run(args: list[str]) -> str | None:
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def _capture(pane: str) -> str:
    return _run(["tmux", "capture-pane", "-p", "-e", "-t", pane]) or ""


def _claude_pids(procs: list[Proc]) -> frozenset[int]:
    """세션 파일(~/.claude/sessions/<pid>.json)이 있는 살아 있는 pid — claude 판별 기준 하나."""
    try:
        names = {f.stem for f in SESSIONS_DIR.glob("*.json")}
    except OSError:
        return frozenset()
    return frozenset(p.pid for p in procs if str(p.pid) in names)


def _pane_claude(
    pane: str, procs: list[Proc], claude_pids: frozenset[int]
) -> claude_files.SessionInfo | None:
    """pane 프로세스 자신이나 그 자식 중 claude 세션."""
    out = _run(["tmux", "display", "-p", "-t", pane, "#{pane_pid}"])
    if not out or not out.strip().isdigit():
        return None
    pane_pid = int(out.strip())
    for pid in [pane_pid, *(p.pid for p in procs if p.ppid == pane_pid)]:
        if pid in claude_pids:
            return claude_files.read_session_file(pid)
    return None


def _git_head(worktree: str) -> str | None:
    out = _run(["git", "-C", worktree, "rev-parse", "HEAD"])
    return out.strip() if out else None


def _self_exclusion(procs: list[Proc], claude_pids: frozenset[int]) -> frozenset[int]:
    """이 스크립트·조상과, 조상 중 claude(조율 세션)의 트리 전부."""
    me = os.getpid()
    chain = {me, *ancestor_chain(procs, me)}
    tree: set[int] = set()
    for pid in chain & claude_pids:
        tree |= {pid} | descendants(procs, pid)
    return frozenset(chain | tree)


def cmd_snapshot(reg: Registry) -> int:
    procs = list_procs()
    claude_pids = _claude_pids(procs)
    t = reg.thresholds
    now = datetime.now().astimezone()
    for entry in reg.sessions:
        raw = _capture(entry.pane)
        pct = screen.parse_context_pct(raw)
        info = _pane_claude(entry.pane, procs, claude_pids)
        summary = claude_files.read_jsonl_summary(info) if info else None
        flag = ""
        if pct is not None and pct >= t.remind_pct:
            flag = " ▲재촉"
        elif pct is not None and pct >= t.notify_pct:
            flag = " ▲통지"
        when = summary.last_time.strftime("%H:%M") if summary and summary.last_time else "-"
        state = f"{info.status} {info.session_id[:8]}" if info else "CLAUDE 없음"
        effort = "?" if summary is None else (summary.effort or "기본")
        compacted = ""
        if summary and summary.last_compact:
            stamp = summary.last_compact.strftime("%m-%d %H:%M:%S")
            compacted = f" 압축={stamp}({summary.compact_trigger or '?'})"
        idle = (
            claude_files.idle_compact_note(summary, now, t.idle_compact_min_tokens)
            if summary
            else ""
        )
        print(
            f"{entry.pane} {entry.name} {pct if pct is not None else '?'}%{flag} "
            f"| dlg={int(screen.has_dialog(raw))} lim={int(screen.has_usage_limit(raw))} "
            f"input={screen.input_state(raw)} | {state} effort={effort}{compacted}{idle} "
            f"{when} | {summary.last_text if summary else ''}"
        )
    return 0


def _roots(entry: SessionEntry) -> tuple[str, ...]:
    return tuple(dict.fromkeys((entry.worktree, entry.identity_cwd)))


def _probe(reg: Registry, entry: SessionEntry, expected_head: str) -> Probe:
    """한 회차 관측 — 프로세스·세션·화면·HEAD 를 매번 새로 읽고 [정보] 줄도 같은 스냅숏에서 만듦."""
    procs = list_procs()
    claude_pids = _claude_pids(procs)
    allow = (*DEFAULT_ALLOW_PATTERNS, *reg.allow_cmdline_patterns)
    exclude = _self_exclusion(procs, claude_pids)
    info = _pane_claude(entry.pane, procs, claude_pids)
    blocking = (
        None
        if info is None
        else find_blocking_procs(procs, _roots(entry), info.pid, claude_pids, allow, exclude)
    )
    obs = Observation(
        session=info,
        screen_raw=_capture(entry.pane),
        head=_git_head(entry.worktree),
        blocking=blocking,
    )
    notes: list[str] = []
    if info is not None:
        for other, working in other_sessions(
            procs, _roots(entry), info.pid, claude_pids, allow, exclude
        ):
            mark = "확인 필요 — 주입 전에 그 세션의 일인지 확인" if working else "일 0"
            notes.append(
                f"[정보] 같은 트리의 다른 claude 세션 pid {other.pid}: 하는 일 {working}개 ({mark})"
            )
    return Probe(
        results=evaluate(obs, entry, expected_head, reg.approved),
        notes=notes,
        target=f"{info.pid}:{info.session_id}" if info else None,
    )


def cmd_check(reg: Registry, name: str, expected_head: str, wait_s: int) -> int:
    entry = reg.find(name)
    outcome = wait_for_pass(lambda: _probe(reg, entry, expected_head), wait_s, WAIT_INTERVAL_S)
    for r in outcome.probe.results:
        print(f"[{'OK' if r.ok else 'FAIL'}] {r.name}: {r.detail}")
    for line in outcome.probe.notes:
        print(line)
    if wait_s > 0:
        reason = outcome.reason
        if reason == TARGET_CHANGED:
            reason += f"({outcome.first_target} → {outcome.probe.target})"
        print(f"[대기] 확인 {outcome.rounds}회 · {outcome.elapsed_s:.0f}s — {reason}")
    print("[주의] 조건 ①([준비됨] 통지)은 검사하지 않음 — 메시지로 확인")
    return 0 if outcome.passed else 1


def cmd_extract(handoff: Path, header: str, out: Path) -> int:
    prompt = extract_resume_prompt(handoff.read_text(encoding="utf-8"))
    out.write_text(build_resume_input(header, prompt.body), encoding="utf-8")
    count = prompt.end_line - prompt.start_line + 1
    print(
        f"§10 블록 = 펜스 포함 {prompt.start_line - 1}~{prompt.end_line + 1}행 · 본문 "
        f"{prompt.start_line}~{prompt.end_line}행({count}줄) + 머리 줄 → {out}"
    )
    print("[주의] [준비됨] 통지의 줄 범위와 다르면 주입하지 말고 멈출 것")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    sub = parser.add_subparsers(dest="command", required=True)
    snap = sub.add_parser("snapshot", help="감시 회차 1회 판독")
    snap.add_argument("--registry", required=True)
    check = sub.add_parser("check", help="주입 조건 ②③④ 검사")
    check.add_argument("--registry", required=True)
    check.add_argument("--session", required=True)
    check.add_argument("--expect-head", required=True)
    check.add_argument(
        "--wait",
        type=int,
        default=0,
        metavar="SEC",
        help="풀릴 수 있는 불통과만 SEC 초까지 재검사(기본 0 = 1회)",
    )
    ext = sub.add_parser("extract", help="§10 프롬프트를 주입 파일로")
    ext.add_argument("handoff", type=Path)
    ext.add_argument("--header", required=True)
    ext.add_argument("-o", "--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "check" and args.wait < 0:
        parser.error("--wait 는 0 이상의 정수 초")
    try:
        if args.command == "extract":
            return cmd_extract(args.handoff, args.header, args.out)
        reg = load_registry(args.registry)
        if args.command == "snapshot":
            return cmd_snapshot(reg)
        return cmd_check(reg, args.session, args.expect_head, args.wait)
    except (OSError, ValueError) as err:
        print(f"오류: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
