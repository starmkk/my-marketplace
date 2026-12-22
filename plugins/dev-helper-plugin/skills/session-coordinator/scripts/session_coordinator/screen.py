"""tmux capture-pane 화면 판독(순수 함수).

상태줄의 컨텍스트 %, 질문 대화 상자, 사용 한도 문구, 입력란 상태를 읽는다.
"""

from __future__ import annotations

import re
from typing import Literal, NamedTuple

InputState = Literal["empty", "suggestion", "typed", "unknown"]

_PCT_RE = re.compile(r"(\d+|null)% \|")
_DIALOG_MARKERS = ("Enter to select", "Esc to cancel")
_LIMIT_RE = re.compile(r"(weekly|usage|session) limit", re.IGNORECASE)
_SGR_RE = re.compile(r"\x1b\[([0-9;]*)m")
_PROMPT_CHAR = "❯"
_EXTENDED_COLOR_CODES = frozenset({"38", "48", "58"})
_COLOR_VALUE_COUNT = {"5": 1, "2": 3}  # 확장색 방식 코드 뒤에 오는 색 값 개수
# 회색(90)을 끝내는 전경색 코드 — 기본·확장(38)·기본값(39)·밝은 색
_OTHER_FG_CODES = frozenset(str(n) for n in (*range(30, 40), *range(91, 98)))


def strip_ansi(text: str) -> str:
    """SGR 이스케이프를 지운 글자."""
    return _SGR_RE.sub("", text)


def parse_context_pct(text: str) -> int | None:
    """맨 아래 `N% |` 줄의 첫 값 — 뒤에 이어지는 5H·7D 사용률은 문맥이 아님.

    그 값이 `null%` 이거나 그런 줄이 없으면 None(본문의 옛 % 로 거슬러 올라가지 않음).
    """
    for line in reversed(strip_ansi(text).splitlines()):
        match = _PCT_RE.search(line)
        if match:
            return None if match.group(1) == "null" else int(match.group(1))
    return None


def has_dialog(text: str) -> bool:
    """질문·선택 대화 상자가 열려 있는지."""
    plain = strip_ansi(text)
    return any(marker in plain for marker in _DIALOG_MARKERS)


def has_usage_limit(text: str, tail_lines: int = 15) -> bool:
    """화면 마지막 몇 줄에 사용 한도 문구가 있는지(지난 출력의 문구는 무시)."""
    tail = strip_ansi(text).splitlines()[-tail_lines:]
    return any(_LIMIT_RE.search(line) for line in tail)


class _Style(NamedTuple):
    """자동 추천을 그리는 두 방식 — 흐림(SGR 2)과 회색 전경(SGR 90)."""

    faint: bool = False
    gray: bool = False


def _style_after(codes: str, style: _Style) -> _Style:
    """SGR 이스케이프 하나를 적용한 뒤의 글자 모양.

    확장색(38·48·58)의 `5;N`·`2;R;G;B` 는 색 값이므로 SGR 코드로 읽지 않고 건너뜀.
    """
    faint, gray = style
    params = iter(codes.split(";"))
    for code in params:
        if code in ("", "0"):
            faint = gray = False
        elif code == "2":
            faint = True
        elif code == "22":
            faint = False
        elif code == "90":
            gray = True
        elif code in _OTHER_FG_CODES:
            gray = False
        if code in _EXTENDED_COLOR_CODES:
            for _ in range(_COLOR_VALUE_COUNT.get(next(params, ""), 0)):
                next(params, None)
    return _Style(faint, gray)


def input_state(raw: str) -> InputState:
    """마지막 `❯` 줄의 입력란 상태.

    empty = 빈칸, suggestion = 보이는 글자가 모두 흐리거나 회색(자동 추천만 있음),
    typed = 그 밖의 글자가 하나라도 있음(사람이 친 글), unknown = `❯` 줄이 없음(대화
    상자 등으로 판독 불가). `❯` 앞의 색은 이어받지 않음 — 지난 입력 줄은 `❯` 앞이 회색임.
    """
    for line in reversed(raw.splitlines()):
        if not strip_ansi(line).lstrip().startswith(_PROMPT_CHAR):
            continue
        rest = line[line.index(_PROMPT_CHAR) + len(_PROMPT_CHAR) :]
        style = _Style()
        state: InputState = "empty"
        pos = 0
        while pos < len(rest):
            match = _SGR_RE.match(rest, pos)
            if match:
                style = _style_after(match.group(1), style)
                pos = match.end()
                continue
            if not rest[pos].isspace():
                if not any(style):
                    return "typed"
                state = "suggestion"
            pos += 1
        return state
    return "unknown"
