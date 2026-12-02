"""tmux capture-pane 화면 판독(순수 함수).

상태줄의 컨텍스트 %, 질문 대화 상자, 사용 한도 문구, 입력란 상태를 읽는다.
"""

from __future__ import annotations

import re
from typing import Literal

InputState = Literal["empty", "suggestion", "typed", "unknown"]

_PCT_RE = re.compile(r"(\d+|null)% \|")
_DIALOG_MARKERS = ("Enter to select", "Esc to cancel")
_LIMIT_RE = re.compile(r"(weekly|usage|session) limit", re.IGNORECASE)
_SGR_RE = re.compile(r"\x1b\[([0-9;]*)m")
_PROMPT_CHAR = "❯"


def strip_ansi(text: str) -> str:
    """SGR 이스케이프를 지운 글자."""
    return _SGR_RE.sub("", text)


def parse_context_pct(text: str) -> int | None:
    """상태줄의 마지막 `N% |` 값. `null%` 이거나 없으면 None."""
    matches = _PCT_RE.findall(strip_ansi(text))
    if not matches or matches[-1] == "null":
        return None
    return int(matches[-1])


def has_dialog(text: str) -> bool:
    """질문·선택 대화 상자가 열려 있는지."""
    plain = strip_ansi(text)
    return any(marker in plain for marker in _DIALOG_MARKERS)


def has_usage_limit(text: str, tail_lines: int = 15) -> bool:
    """화면 마지막 몇 줄에 사용 한도 문구가 있는지(지난 출력의 문구는 무시)."""
    tail = strip_ansi(text).splitlines()[-tail_lines:]
    return any(_LIMIT_RE.search(line) for line in tail)


def _dim_after(codes: str, dim: bool) -> bool:
    """SGR 매개변수 하나를 적용한 뒤의 흐린 글씨 상태."""
    for code in codes.split(";") if codes else ["0"]:
        if code == "2":
            dim = True
        elif code in ("0", "22"):
            dim = False
    return dim


def input_state(raw: str) -> InputState:
    """마지막 `❯` 줄의 입력란 상태.

    empty = 빈칸, suggestion = 흐린(SGR 2) 자동 추천만 있음, typed = 사람이 친 글,
    unknown = `❯` 줄이 없음(대화 상자 등으로 판독 불가).
    """
    for line in reversed(raw.splitlines()):
        if not strip_ansi(line).lstrip().startswith(_PROMPT_CHAR):
            continue
        rest = line[line.index(_PROMPT_CHAR) + len(_PROMPT_CHAR) :]
        dim = False
        pos = 0
        while pos < len(rest):
            match = _SGR_RE.match(rest, pos)
            if match:
                dim = _dim_after(match.group(1), dim)
                pos = match.end()
                continue
            if not rest[pos].isspace():
                return "suggestion" if dim else "typed"
            pos += 1
        return "empty"
    return "unknown"
