#!/usr/bin/env python3
"""PreCompact·SessionStart(compact) hook — 압축 요약에서 빠진 조건을 파일로 되찾게 함.

PreCompact: 요약 끝에 「다시 확인할 것」 절을 두라는 지시(평문)를 냄.
SessionStart(compact): 다시 읽을 handoff 경로를, 조율 세션이면 조율 상태 파일 내용까지 문맥에 넣음.
다시 읽을 파일은 그 세션의 전사(transcript_path)에서만 찾음. 못 찾으면 경로를 지어내지 않고
일반 안내만 냄.
압축을 막지 않도록 모든 경로 exit 0, 로그 없음 — 안내 둘째 줄 `판정:` 으로 동작을 확인함.
전사 형식이 바뀌면 함께 볼 것: session-coordinator 스킬의 session_coordinator/claude_files.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime

STATE_NAME = "coordination-state.md"
STATE_CHARS = 6000
PRECOMPACT_CHARS = 3000
RESTART_CHARS = 8000

_HANDOFF_RE = re.compile(r"/docs/(?:superpowers/)?handoffs/(?!\._)[^/\n]+-handoff\.md")
# 글 속 경로의 끝 — 조사·문장부호는 붙어도 되지만 `.md.bak`·`.mdx` 처럼 이름이 이어지면 다른 파일임
_HANDOFF_END_RE = re.compile(r"-handoff\.md(?![A-Za-z0-9_/-]|\.[A-Za-z0-9])")
_PATH_DELIMITER_RE = re.compile(r"[\s\"'`<>()\[\]{}「」『』“”\u2018\u2019→|,;:=*]")
_PATH_CHARS = 4096
_LINE_MARKS = (b"-handoff.md", STATE_NAME.encode())
_COORDINATOR_RE = re.compile(r"조율 세션:\s*(\S.*)")

_PRECOMPACT_HEAD = """\
[compact-guard] 요약 지시
요약 맨 끝에 `## 압축 뒤 다시 확인할 것` 절을 두고 아래 7 항목을 번호 그대로 적을 것.
해당 없는 항목은 지우지 말고 「없음」 으로 적음(빠뜨린 것과 구분).
조건·경로·이름은 줄이지 말고 원문대로 옮김.
① 진행 단계와 다음 한 걸음
② 사용자 결정과 승인 범위
③ 열린 보류·금지·차례 — 누가 · 무엇을 · 해제 조건
④ 답 대기 — 누구의 무슨 답 · 답이 오면 할 일
⑤ 실행 중인 작업과 결과 경로
⑥ 다시 읽을 파일의 절대 경로"""
_PRECOMPACT_TAIL = "⑦ 이 세션의 역할(조율·작업·일반)과 조율 세션 주소"

_RESTART_COMMON = """\
- 요약에서 보류·금지·답 대기가 빠졌을 수 있음. 되돌리기 어려운 행동(측정·빌드·단말 명령·/clear·
  주입·커밋·push) 전에 파일·git·프로세스로 실제 상태를 확인할 것.
  받은 보류가 불확실하면 조율 세션에 물을 것
- 조율 세션인데 아래에 상태 파일 내용이 안 보이면 상태 파일을 직접 읽을 것"""
_STATE_RULE = (
    "- 주입·해제·차례 통지 전에 이 파일과 실제 상태로 확인, 다르면 파일부터 고침. "
    "규약이 흐리면 session-coordinator 스킬을 다시 부름"
)
_STATE_CONDITION = (
    "- 조율 세션 이름을 확인하지 못함 — 아래 상태 파일은 "
    "이 세션이 조율 세션일 때만 따름, 아니면 이 파일을 고치지 말 것"
)


@dataclass(frozen=True)
class SessionFiles:
    """전사에서 찾은 절대 경로 — 지금 파일이 있는지는 출력할 때 확인함."""

    own_handoff: str | None  # 이 세션이 마지막으로 Write·Edit 한 handoff
    entry_handoff: str | None  # 사람 입력 속 첫 handoff(지금 있을 때), 아니면 첫 Read
    state_file: str | None  # 마지막으로 Read·Write·Edit 한 조율 상태 파일


@dataclass(frozen=True)
class StateText:
    text: str
    truncated: bool
    mtime: float


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def is_handoff_path(path: str) -> bool:
    """절대 경로이고 `…/docs/[superpowers/]handoffs/<이름>-handoff.md` 꼴."""
    text = _nfc(path)
    match = _HANDOFF_RE.search(text)
    return text.startswith("/") and match is not None and match.end() == len(text)


def is_state_path(path: str) -> bool:
    return path.startswith("/") and os.path.basename(path) == STATE_NAME


def _resolve(path: str, cwd: object) -> str:
    """`~`·상대 경로를 절대 경로로. 절대 경로는 존재 확인에 쓰므로 글자를 바꾸지 않음."""
    expanded = os.path.expanduser(path)
    if os.path.isabs(expanded) or not isinstance(cwd, str):
        return expanded
    return os.path.normpath(os.path.join(cwd, expanded))


def _first_handoff_in_text(text: str, cwd: object) -> str | None:
    for match in _HANDOFF_END_RE.finditer(text):
        end = match.start() + len("-handoff.md")
        raw = _PATH_DELIMITER_RE.split(text[max(0, end - _PATH_CHARS) : end])[-1].lstrip("@")
        path = _resolve(raw, cwd)
        if is_handoff_path(path):
            return path
    return None


def _human_text(record: dict[str, object]) -> str:
    """사람이 친 입력 글 — 일하는 중에 친 입력은 attachment(queued_command)로 남음."""
    if record.get("type") == "user":
        holder, source = record.get("message"), record
        key = "content"
    elif record.get("type") == "attachment":
        holder = record.get("attachment")
        if not isinstance(holder, dict) or holder.get("type") != "queued_command":
            return ""
        source, key = holder, "prompt"
    else:
        return ""
    origin = source.get("origin")
    if not isinstance(holder, dict) or not isinstance(origin, dict):
        return ""
    if origin.get("kind") != "human":
        return ""
    content = holder.get(key)
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "\n".join(
        str(block.get("text", ""))
        for block in content
        if isinstance(block, dict) and block.get("type") == "text"
    )


def _file_tools(record: dict[str, object]) -> Iterator[tuple[str, str]]:
    """assistant 줄의 (도구 이름, 절대 경로) — REPL 이 부른 것(isVirtual)도 같은 모양임."""
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if record.get("type") != "assistant" or not isinstance(content, list):
        return
    for block in content:
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        name, args = block.get("name"), block.get("input")
        path = args.get("file_path") if isinstance(args, dict) else None
        if name in ("Read", "Write", "Edit") and isinstance(path, str):
            yield str(name), _resolve(path, record.get("cwd"))


def _records(path: str) -> Iterator[dict[str, object]]:
    """경로 글자가 든 줄만 해석함. 깨진 줄은 건너뜀."""
    with open(path, "rb") as handle:
        for line in handle:
            if not any(mark in line for mark in _LINE_MARKS):
                continue
            try:
                record = json.loads(line.decode("utf-8"))
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict) and not record.get("isSidechain"):
                yield record


def scan_transcript(path: str) -> SessionFiles:
    """전사에서 이 세션이 다룬 handoff·조율 상태 파일을 찾음. 못 읽으면 빈 결과."""
    own = human_entry = read_entry = state = None
    try:
        for record in _records(path):
            if human_entry is None:
                human_entry = _first_handoff_in_text(_human_text(record), record.get("cwd"))
            for name, target in _file_tools(record):
                if is_state_path(target):
                    state = target
                elif is_handoff_path(target):
                    if name != "Read":
                        own = target
                    elif read_entry is None:
                        read_entry = target
    except (OSError, ValueError):
        return SessionFiles(None, None, None)
    # 사람이 준 상대 경로는 cwd 와 기준이 달라 없는 파일로 풀릴 수 있음 → 있을 때만 앞세움
    entry = human_entry if human_entry and os.path.isfile(human_entry) else read_entry
    return SessionFiles(own, entry, state)


def read_state(path: str, limit: int) -> StateText | None:
    """상태 파일 앞 limit 자. 일반 파일이 아니거나 못 읽으면 None."""
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as handle:
            text = handle.read(limit + 1)
            mtime = os.fstat(handle.fileno()).st_mtime
    except OSError:
        return None
    return StateText(text[:limit], len(text) > limit, mtime)


def coordinator_name(text: str) -> str | None:
    """상태 파일 머리 첫 줄 `조율 세션: <이름>` 의 이름. 첫 줄이 그 꼴이 아니면 None."""
    match = _COORDINATOR_RE.fullmatch(text.lstrip().partition("\n")[0].strip())
    return _nfc(match.group(1)) if match else None


def format_mtime(mtime: float) -> str:
    return datetime.fromtimestamp(mtime).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


def _handoff_lines(files: SessionFiles) -> list[str]:
    """지금 있는 handoff 만 한 줄씩. 자기 것과 진입이 같은 파일이면 한 번만."""
    own, entry = files.own_handoff, files.entry_handoff
    lines = []
    if own and os.path.isfile(own):
        lines.append(f"이 세션이 마지막으로 쓴 handoff: {own}")
    if entry and os.path.isfile(entry) and not (own and _nfc(own) == _nfc(entry)):
        lines.append(f"이 대화에 나온 handoff — 이 세션의 것인지 먼저 확인: {entry}")
    return lines


def build_precompact(files: SessionFiles, in_subagent: bool) -> str:
    """압축 요약 지시. 서브에이전트면 전사가 자기 것이 아닐 수 있어 경로를 넣지 않음."""
    lines = [] if in_subagent else _handoff_lines(files)
    if not in_subagent and files.state_file and os.path.isfile(files.state_file):
        lines.append(f"조율 상태 파일(이 세션이 조율 세션일 때만 고침): {files.state_file}")
    found = "".join(f"\n   - {line}" for line in lines)
    text = f"{_PRECOMPACT_HEAD}{found}\n{_PRECOMPACT_TAIL}"
    # 잘린 경로는 틀린 경로이므로, 넘치면 경로를 통째로 뺌
    return text if len(text) <= PRECOMPACT_CHARS else f"{_PRECOMPACT_HEAD}\n{_PRECOMPACT_TAIL}"


def build_restart(files: SessionFiles, state: StateText | None, session_title: str | None) -> str:
    """압축 직후 안내. 조율 = 상태 파일을 다룸 ∧ 세션 이름이 상태 파일 머리의 이름과 같음.

    두 이름 중 하나를 모르면 「미확인」 으로 내고, 상태 파일 내용에 조건문을 붙임.
    """
    handoffs = _handoff_lines(files)
    role = "작업" if handoffs else "일반"
    if files.own_handoff and os.path.isfile(files.own_handoff):
        reason = "직접 쓴 handoff 가 있음"
    elif handoffs:
        reason = "대화에 나온 handoff 만 있음"
    else:
        reason = "전사에서 지금 있는 handoff 를 못 찾음"
    details = [f"- 다시 읽을 것 — {line}" for line in handoffs]
    embed = False
    if state is not None:
        title = _nfc(session_title.strip()) if session_title else ""
        name = coordinator_name(state.text)
        if title and name and title != name:
            reason += f" · 상태 파일의 조율 세션 「{name}」 ≠ 이 세션 「{title}」"
        else:
            embed = True
            if title and name:
                role = "조율"
                reason = f"상태 파일을 다뤘고 조율 세션 이름이 같음(「{name}」)"
            else:
                role = "미확인"
                missing = "상태 파일 머리의 조율 세션 이름" if title else "이 세션의 이름"
                reason = f"상태 파일을 다뤘으나 {missing}을 모름"
                details.append(_STATE_CONDITION)
            details.append(_STATE_RULE)
    elif files.state_file:
        kind = "읽지 못함" if os.path.lexists(files.state_file) else "없음"
        details.append(f"- 상태 파일 {kind}: {files.state_file}")
    head = ["[compact-guard] 압축 직후 안내", f"판정: {role} · 근거: {reason}", _RESTART_COMMON]
    text = "\n".join(head + details)
    if state is None or not embed:
        return text[:RESTART_CHARS]
    text += f"\n- 상태 파일: {files.state_file} (수정 {format_mtime(state.mtime)})\n"
    begin, end = "--- 상태 파일 내용 시작 ---\n", "\n--- 상태 파일 내용 끝 ---"
    cut_mark = "\n--- 여기서 잘림 — 나머지는 파일을 읽을 것 ---"
    room = max(0, RESTART_CHARS - len(text) - len(begin) - len(cut_mark))
    truncated = state.truncated or len(state.text) > room
    return (text + begin + state.text[:room] + (cut_mark if truncated else end))[:RESTART_CHARS]


def _dispatch(data: dict[str, object]) -> str:
    event, transcript = data.get("hook_event_name"), data.get("transcript_path")
    is_restart = event == "SessionStart" and data.get("source") == "compact"
    if event != "PreCompact" and not is_restart:
        return ""
    in_subagent = not is_restart and bool(data.get("agent_id"))
    files = SessionFiles(None, None, None)
    if isinstance(transcript, str) and not in_subagent:
        files = scan_transcript(transcript)
    if not is_restart:
        return build_precompact(files, in_subagent)
    state = read_state(files.state_file, STATE_CHARS) if files.state_file else None
    title = data.get("session_title")
    context = build_restart(files, state, title if isinstance(title, str) else None)
    return json.dumps(
        {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}
    )


def run(stdin_text: str) -> str:
    """훅 입력 JSON → stdout 문자열(빈 문자열 = 출력 없음). 예외를 밖으로 내지 않음."""
    try:
        data = json.loads(stdin_text)
        return _dispatch(data) if isinstance(data, dict) else ""
    except Exception:  # 훅 실패가 압축·세션 재개를 막지 않게 함
        return ""


def main() -> int:
    try:
        output = run(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
        # 로캘과 무관하게 UTF-8 로, 다 만든 뒤 한 번에 씀
        sys.stdout.buffer.write(output.encode("utf-8", errors="replace"))
        sys.stdout.buffer.flush()
    except OSError:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
