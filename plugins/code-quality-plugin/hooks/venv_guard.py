#!/usr/bin/env python3
"""PreToolUse(Bash) hook — 프로젝트에 .venv 가 있는데 시스템 python 으로 pytest 를 실행하면 거부.

전역 CLAUDE.md 의 "검증은 .venv/bin/python" 규칙(리포트 규칙 C3)을 실행 시점에 강제함.
시스템 python 이나 오염된 PYTHONPATH 는 오류 없이 다른 대상을 측정하므로 사후 검출로는 늦음.

- 대상: `python`·`python3`·`python3.X`(경로에 `venv` 없음) 의 `-m pytest` 와 `pytest` 단독 실행
- 판정 디렉터리: 앞 세그먼트의 `cd <dir>`(`&&`·`;`·개행 뒤 포함)가 있으면 그 경로, 없으면 hook
  입력의 cwd. 그 디렉터리부터 저장소 루트(.git)까지 `.venv/bin/python` 이 있으면 거부, 없으면
  (venv 없는 프로젝트) 통과
- 명령 분할: heredoc 본문 제거 → `\\`+개행 줄 이음 삭제 → shell_parse.tokenize → 구분자 토큰
  (`; | & ( ) < >`·개행)마다 나눔. 따옴표 안 `|` 는 인자로 남고, heredoc 본문(파일 편집 코드 등)은
  판정하지 않음. 순서가 바뀌면 본문 끝 `\\` 가 종결자 줄을 붙여 뒤 명령까지 지워짐
- 한계(놓치거나 잘못 거부할 수 있는 형태)
  - 리다이렉트 뒤 단어가 새 명령 머리가 됨(`> pytest` 는 pytest 실행으로 봄)
  - 따옴표 안 `<<WORD` 도 heredoc 으로 보아 뒤 줄을 지울 수 있음
  - `$((x<<y))`·`<<EOF-X`·`<<\\EOF` 는 heredoc 판정이 어긋나 뒤 명령을 놓칠 수 있음
  - 토큰화 실패(닫히지 않은 따옴표, `# don't` 주석 등)는 명령 전체를 통과시킴
- 거부는 `permissionDecision: deny` 로만 표현함. allow 는 출력하지 않음
  (출력하면 모든 Bash 의 권한 확인이 사라짐)
- 입력 해석 실패·예외는 모두 통과(exit 0, 출력 없음) — hook 고장이 작업을 막지 않게 함
"""

from __future__ import annotations

import itertools
import json
import os
import re
import sys
from pathlib import Path

import shell_parse

_PYTHON = re.compile(r"^python(?:3(?:\.\d+)?)?$")
# heredoc 연산자 `<<WORD`·`<<-'WORD'`·`<<"WORD"`
# `<<<`(here-string)·숫자 피연산자 시프트(`$((1<<2))`)만 제외
_HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
_ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


_WRAPPERS = {"env": 0, "time": 0, "exec": 0, "nohup": 0, "nice": 0, "stdbuf": 0, "timeout": 1}


def _unwrap(tokens: list[str]) -> list[str]:
    """`VAR=1`·env·time·nohup·nice·timeout <n> 같은 실행 래퍼를 벗겨 실제 명령부터 남김."""
    while tokens:
        if _ENV_ASSIGN.match(tokens[0]):
            tokens = tokens[1:]
            continue
        if tokens[0] not in _WRAPPERS:
            break
        positional = _WRAPPERS[tokens[0]]
        tokens = tokens[1:]
        while tokens and tokens[0].startswith("-") and tokens[0] != "-m":
            takes_value = tokens[0] in ("-u", "--unset", "-n", "-k", "-s", "--signal")
            tokens = tokens[2:] if takes_value else tokens[1:]
        tokens = tokens[positional:]
    return tokens


def _strip_heredoc_bodies(command: str) -> str:
    """heredoc 본문 줄과 종결자 줄을 지움(연산자 줄은 남김). 종결자가 없으면 끝까지 본문(bash 와 같음)."""
    kept: list[str] = []
    pending: list[tuple[str, bool]] = []  # 본문을 기다리는 (종결자, <<- 여부) — 한 줄에 여럿이면 순서대로
    for line in command.split("\n"):
        if pending:
            delimiter, strip_tabs = pending[0]
            if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                pending.pop(0)
            continue
        kept.append(line)
        pending = [(m.group(3), m.group(1) == "-") for m in _HEREDOC.finditer(line)]
    return "\n".join(kept)


def _segments(command: str) -> list[list[str]]:
    """단순 명령별 토큰 목록(래퍼 제거). 토큰화 실패는 빈 목록(통과)."""
    text = _strip_heredoc_bodies(command).replace("\\\n", "")
    try:
        tokens = shell_parse.tokenize(text)
    except ValueError:
        return []
    parts: list[list[str]] = []
    current: list[str] = []
    for token in [*tokens, ";"]:
        if not shell_parse.is_punct(token):
            current.append(token)
            continue
        words = _unwrap(current)
        current = []
        if len(words) >= 3 and words[0] in ("bash", "sh") and words[1] == "-c":
            parts.extend(_segments(words[2]))  # bash -c '<명령>' 안쪽도 판정
        elif words:
            parts.append(words)
    return parts


def _system_pytest(tokens: list[str]) -> bool:
    exe = tokens[0]
    if "venv" in exe:
        return False
    if os.path.basename(exe) == "pytest":
        return True
    return bool(_PYTHON.match(os.path.basename(exe))) and any(
        a == "-m" and b == "pytest" for a, b in itertools.pairwise(tokens))


def _venv_dir(start: Path) -> Path | None:
    for directory in (start, *start.parents):
        if (directory / ".venv" / "bin" / "python").exists():
            return directory
        if (directory / ".git").exists():
            return None
    return None


def verdict(command: str, cwd: str) -> str | None:
    """거부 사유(거부 대상이 아니면 None)."""
    workdir = Path(cwd or ".")
    for tokens in _segments(command):
        if tokens[0] in ("source", ".") and len(tokens) > 1 and tokens[1].endswith("bin/activate"):
            return None  # venv 를 활성화한 뒤의 python·pytest 는 venv 것
        if tokens[0] == "cd" and len(tokens) > 1:
            target = Path(os.path.expanduser(tokens[1]))
            workdir = target if target.is_absolute() else workdir / target
            continue
        if _system_pytest(tokens):
            venv = _venv_dir(workdir.resolve())
            if venv is not None:
                return (f"이 프로젝트에는 {venv}/.venv 가 있어 시스템 python 으로 "
                        "pytest 를 실행하지 않는다. "
                        f"`{venv}/.venv/bin/python -m pytest ...` 로 다시 실행한다 "
                        "(시스템 python 은 오류 없이 다른 대상을 측정함).")
    return None


def main() -> int:
    try:
        data = json.load(sys.stdin)
        tool_input = data.get("tool_input") if isinstance(data, dict) else None
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        if not isinstance(command, str):
            return 0
        reason = verdict(command, str(data.get("cwd") or os.getcwd()))
    except Exception:
        return 0
    if reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
