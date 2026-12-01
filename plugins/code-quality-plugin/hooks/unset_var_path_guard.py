#!/usr/bin/env python3
r"""PreToolUse(Bash) hook — 비어 있을 변수로 시작하는 쓰기 경로(`> $S/x`·`rm $S/x`)를 거부.

변수가 비면 `$S/x` 가 `/x` 가 되어 루트에 파일을 쓰거나 루트 경로를 지움
(2026-11-21~11-30 voiceguard 기록: `$TMPDIR` 미설정 6건, 배경 목록 대입 5건)

- R1: 환경에 비어 있지 않은 값이 없고 앞·같은 목록에서 대입되지 않은 변수.
  대입보다 먼저 쓴 경우 포함
- R2: `&` 로 끝난 이전 목록에서만 대입된 변수(`S=… && cmd & … > $S/x`).
  `&` 로 끝난 AND/OR 목록은 서브셸이라 뒤 전경에서는 비어 있음. 전경 대입도 있으면 통과
- 가리기(mask_command): 작은따옴표·`$'…'`·주석·heredoc 본문·산술식을 가리고, 큰따옴표와
  `${NAME연산…}` 안은 `$NAME`·`${NAME}`·`/`(와 `${NAME:=`·`${NAME:?`)만 남김. `"$(…)"` 안쪽은 명령으로
  읽음. 길이를 바꾸지 않아 위치로 원문을 찾을 수 있음
- 최상위 목록(split_lists): `;`·줄바꿈·`&` 로 끝남. `&& || | |&` 뒤 줄바꿈은 이어지고
  `( )`·`{ }` 안은 나누지 않음. `2>&1`·`>&2`·`&>`·`&>>`·`|&` 는 배경 `&` 가 아님
- 대입(넓게 인정): 단어 시작의 `NAME=`·`NAME+=`(위치 무관), `${NAME:=`·`${NAME:?`(비면 멈춤), for·select
  이름과 `((NAME=…))`, read·mapfile·readarray·getopts 뒤의 이름, `printf -v NAME`
- 쓰기 대상: 리다이렉트(`> >> >| &> &>> N>`), rm·mv·tee·touch·mkdir 인자, cp·ln·install·rsync
  의 `-t`·`--target-directory` 값, 없으면 마지막 인자(rsync 의 `-t` 는 시각 보존이라 뺌). `$VAR/`·
  `${VAR}/` 와 이를 큰따옴표로 감싼 꼴로 시작하는 단어만 봄. `${VAR:?}`·`${VAR:-…}` 는 대상 밖
- R1 통과: source·`.`·eval·conda·mamba·nvm·module 이 있음 / set -u·-o nounset 이 있음 / 함수 정의나
  do·done 이 있고 명령 어디든 대입이 있음. `[ -n "$S" ]` 검사는 인정하지 않음(따옴표가 없으면 참)
- 거부는 `permissionDecision: deny` 로만 표현함. allow 는 출력하지 않음
- 입력 해석 실패·예외는 모두 통과(exit 0, 출력 없음) — hook 고장이 작업을 막지 않게 함
- 한계(놓침): 스크립트·함수 인자로 넘긴 `"$S/x"`(`measure_guard.sh "$S/g.log"`), 접두 대입
  `S=/x touch $S/a`, `bash -c '…'` 안쪽, cd 뒤 상대 경로, 괄호 안 `&`·서브셸 안 대입,
  `((cmd) | cmd)` 처럼 `((` 로 시작하는 서브셸(산술식으로 봄), `if …; fi &`·`done &` 안 대입,
  접두 대입이 있으면 뒤 목록의 같은 이름, `\rm`
- 한계(오거부 가능): CLAUDE_ENV_FILE 이나 셸 시작 파일로만 설정된 변수, `export "S=/x"` 처럼
  따옴표로 감싼 대입·`S[0]=/x`, `[[ a > $S/b ]]`·`[[ a =~ b&c ]]`, `"$(case x in a) … esac)"` 의 닫는 괄호 오인
"""

from __future__ import annotations

import json
import os
import re
import string
import sys
from collections.abc import Collection, Iterator, Mapping
from typing import NamedTuple

_HIDDEN = "\x01"  # 가린 글자 — 단어는 이어지지만 이름·연산자·따옴표로 읽히지 않음
_BLANK = re.compile(r"[^\n]")
_SIMPLE_VAR = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})")
_PARAM_HEAD = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*(?::?[=?])?")
_HEREDOC_WORD_END = frozenset(" \t\n;&|<>()")
_ARITHMETIC_KEPT = frozenset(string.ascii_letters + string.digits + "_=+")
_COMMENT_BEFORE = frozenset(" \t\n;&|()`")

_TOKEN = re.compile(
    r"\n|;;&|;;|;&|;|&&|&>>|&>|&|\|\||\|&|\||<<<|<<-|<<|<&|<>|<|>>|>\||>&|>|[()`]"
    r"|[^ \t\n;&|<>()`]+"
)
_LIST_END = frozenset({";", ";;", ";&", ";;&", "\n", "&"})
_LIST_CONTINUES = frozenset({"&&", "||", "|", "|&"})
_COMMAND_END = _LIST_END | _LIST_CONTINUES | {"(", ")", "{", "}"}
_CLOSERS = {")": "(", "}": "{", "`": "`"}
_WRITE_REDIRECTS = frozenset({">", ">>", ">|", "&>", "&>>"})

_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\+?=")
_DEFAULT_ASSIGNMENT = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*):?[=?]")  # `:?` 는 비면 멈춤
_NAMED_AFTER = frozenset({"for", "select"})
# 이름을 인자로 받아 대입하는 명령과, 이름을 쓰지 않아도 함께 채워지는 변수
_NAMING_COMMANDS = {
    "read": "REPLY",
    "mapfile": "MAPFILE",
    "readarray": "MAPFILE",
    "getopts": "OPTARG",
}
_RESERVED = frozenset({"if", "then", "elif", "else", "while", "until", "do", "!"})
_FUNCTION_NAME = re.compile(r"[^$=\x01\"]+")  # `A=()`·`$()` 는 함수 정의가 아님
_HOISTING = frozenset({"do", "done", "function"})
# 다른 명령을 실행하는 명령 → 값이 따로 오는 짧은 옵션
_WRAPPERS = {
    "sudo": "ughpCrtTUDR",
    "env": "uCS",
    "xargs": "InPLdsaE",
    "timeout": "ks",
    "nice": "n",
    "time": "fo",
    "exec": "a",
    "command": "",
    "builtin": "",
    "nohup": "",
}
_ALL_ARGS_WRITTEN = frozenset({"rm", "mv", "tee", "touch", "mkdir"})
_LAST_ARG_WRITTEN = frozenset({"cp", "ln", "install", "rsync"})
_TARGET_OPTION = "--target-directory"
_SHORT_TARGET_OPTION = re.compile(r"-[A-Za-z]*t")
_NOUNSET_OPTION = re.compile(r"-[A-Za-z]*u[A-Za-z]*")
_VAR_PATH = re.compile(r'"?\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})"?/')
# 셸이 스스로 넣는 이름 중 경로 시작으로 쓸 만한 것
_SHELL_NAMES = frozenset({"HOME", "PWD", "OLDPWD", "USER", "LOGNAME", "HOSTNAME", "UID", "EUID"})
# 어떤 변수를 채우는지 알 수 없는 명령
_OPAQUE_ASSIGNERS = frozenset({"source", ".", "eval", "conda", "mamba", "nvm", "module"})
_HOOK_ONLY_NAMES = frozenset({"CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT"})
_MAX_SHOWN = 80


class Token(NamedTuple):
    """가린 텍스트의 단어 또는 연산자(위치는 원문과 같음)."""

    text: str
    start: int
    end: int


class TopList(NamedTuple):
    """최상위 목록 하나 — `background` 는 `&` 로 끝났는지 여부."""

    tokens: list[Token]
    background: bool


class Target(NamedTuple):
    """변수로 바로 시작하는 쓰기 대상."""

    name: str
    start: int
    end: int


class _Command:
    """단순 명령 — 리다이렉트를 뗀 단어와 쓰기 리다이렉트의 대상."""

    def __init__(self) -> None:
        self.words: list[Token] = []
        self.redirects: list[Token] = []

    def texts(self) -> list[str]:
        return [word.text for word in self.words]


class _ListFacts(NamedTuple):
    background: bool
    assigned: set[str]
    targets: list[Target]


class _Masker:
    """따옴표 상태를 스택으로 따라가는 한 번의 순회 — 글자 수를 유지한 채 명령이 아닌 글자를 가림.

    스택 값: `"` 큰따옴표, `{` 매개변수 확장, `+` 는 `$((…))`, `-` 는 `((…))` 의 괄호,
    `(`·백틱은 명령(빈 스택도 명령)
    """

    def __init__(self, text: str) -> None:
        self._text = text
        self._pos = 0
        self._out: list[str] = []
        self._stack: list[str] = []
        self._heredocs: list[tuple[str, bool]] = []  # (구분자, 앞 탭 무시) — 다음 줄부터 본문

    def run(self) -> str:
        modes = {
            '"': self._double_quoted,
            "{": self._parameter,
            "+": self._arithmetic,
            "-": self._arithmetic,
        }
        while self._pos < len(self._text):
            modes.get(self._stack[-1] if self._stack else "", self._code)()
        return "".join(self._out)

    def _keep(self, count: int) -> None:
        self._out.append(self._text[self._pos : self._pos + count])
        self._pos += count

    def _hide(self, count: int) -> None:
        end = min(self._pos + count, len(self._text))
        self._out.append(_HIDDEN * (end - self._pos))
        self._pos = end

    def _at(self, prefix: str) -> bool:
        return self._text.startswith(prefix, self._pos)

    def _push(self, *modes: str) -> None:
        self._stack.extend(modes)

    def _code(self) -> None:
        char = self._text[self._pos]
        if self._at("\\\n"):
            self._out.append("  ")
            self._pos += 2
        elif char == "\\":
            self._hide(2)
        elif char == "'":
            self._single_quoted()
        elif self._at("$'"):
            self._ansi_quoted()
        elif char == '"':
            self._keep(1)
            self._push('"')
        elif char == "#" and (not self._out or self._out[-1][-1] in _COMMENT_BEFORE):
            end = self._text.find("\n", self._pos)
            self._blank((len(self._text) if end < 0 else end) - self._pos)
        elif self._at("<<"):
            self._heredoc_operator()
        elif char == "\n":
            self._keep(1)
            self._heredoc_bodies()
        elif self._at("(("):
            self._blank(2)
            self._push("-", "-")
        elif char == "(":
            self._keep(1)
            self._push("(")
        elif char in ")`":
            self._keep(1)
            self._close(char)
        elif char == "$":
            self._dollar()
        else:
            self._keep(1)

    def _close(self, char: str) -> None:
        if self._stack and self._stack[-1] == _CLOSERS[char]:
            self._stack.pop()
        elif char == "`":
            self._push("`")

    def _blank(self, count: int) -> None:
        """공백으로 가림(줄바꿈은 남김). 0 글자면 아무것도 하지 않음."""
        if count > 0:
            self._out.append(_BLANK.sub(" ", self._text[self._pos : self._pos + count]))
            self._pos += count

    def _single_quoted(self) -> None:
        end = self._text.find("'", self._pos + 1)
        self._hide((len(self._text) if end < 0 else end + 1) - self._pos)

    def _ansi_quoted(self) -> None:
        end = self._pos + 2
        while end < len(self._text) and self._text[end] != "'":
            end += 2 if self._text[end] == "\\" else 1
        self._hide(end + 1 - self._pos)

    def _dollar(self) -> None:
        """명령·큰따옴표·매개변수 확장에서 같은 방식으로 읽는 `$…`."""
        if self._at("$(("):
            self._hide(3)
            self._push("+", "+")
        elif self._at("$("):
            self._keep(2)
            self._push("(")
        elif match := _SIMPLE_VAR.match(self._text, self._pos):
            self._keep(len(match.group()))
        elif match := _PARAM_HEAD.match(self._text, self._pos):
            self._keep(len(match.group()))
            self._push("{")
        elif self._at("${"):
            self._hide(2)
            self._push("{")
        elif self._stack and self._stack[-1] in '"{':
            self._hide(1)
        else:
            self._keep(1)

    def _double_quoted(self) -> None:
        char = self._text[self._pos]
        if char == "\\":
            self._hide(2)
        elif char == '"':
            self._keep(1)
            self._stack.pop()
        elif char == "`":
            self._keep(1)
            self._push("`")
        elif char == "$":
            self._dollar()
        elif char == "/":
            self._keep(1)
        else:
            self._hide(1)

    def _parameter(self) -> None:
        char = self._text[self._pos]
        if char == "}":
            self._hide(1)
            self._stack.pop()
        elif char == "\\":
            self._hide(2)
        elif char == "'" and self._stack[-2:-1] != ['"']:
            self._single_quoted()
        elif char in '"`':
            self._keep(1)
            self._push(char)
        elif char == "$":
            self._dollar()
        else:
            self._hide(1)

    def _arithmetic(self) -> None:
        """`$((…))` 는 단어의 일부라 붙여서, `((…))` 는 `NAME=` 꼴만 남기고 공백으로 가림."""
        char, mode = self._text[self._pos], self._stack[-1]
        if char == "(":
            self._push(mode)
        elif char == ")":
            self._stack.pop()
        if mode == "+":
            self._hide(1)
        else:
            self._out.append(char if char in _ARITHMETIC_KEPT else " ")
            self._pos += 1

    def _heredoc_operator(self) -> None:
        if self._at("<<<"):
            self._keep(3)
            return
        strip_tabs = self._at("<<-")
        self._keep(3 if strip_tabs else 2)
        while self._at(" ") or self._at("\t"):
            self._keep(1)
        start = self._pos
        delimiter: list[str] = []
        while self._pos < len(self._text) and self._text[self._pos] not in _HEREDOC_WORD_END:
            char = self._text[self._pos]
            if char in "'\"":
                end = self._text.find(char, self._pos + 1)
                end = len(self._text) if end < 0 else end
                delimiter.append(self._text[self._pos + 1 : end])
                self._hide(end + 1 - self._pos)
            elif char == "\\":
                delimiter.append(self._text[self._pos + 1 : self._pos + 2])
                self._hide(2)
            else:
                delimiter.append(char)
                self._hide(1)
        if self._pos > start:
            self._heredocs.append(("".join(delimiter), strip_tabs))

    def _heredoc_bodies(self) -> None:
        for delimiter, strip_tabs in self._heredocs:
            while self._pos < len(self._text):
                end = self._text.find("\n", self._pos)
                end = len(self._text) if end < 0 else end + 1
                line = self._text[self._pos : end].rstrip("\n")
                self._blank(end - self._pos)
                if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                    break
        self._heredocs.clear()


def mask_command(command: str) -> str:
    """명령이 아닌 글자(따옴표·주석·heredoc 본문·산술식)를 가린, 원문과 길이가 같은 텍스트."""
    return _Masker(command).run()


def _tokens(masked: str) -> Iterator[Token]:
    for match in _TOKEN.finditer(masked):
        yield Token(match.group(), match.start(), match.end())


def split_lists(masked: str) -> list[TopList]:
    """가린 텍스트를 최상위 목록으로 나눔(괄호·중괄호·백틱 안은 나누지 않음)."""
    lists: list[TopList] = []
    current: list[Token] = []
    nesting: list[str] = []
    for token in _tokens(masked):
        text = token.text
        closes = text in _CLOSERS and bool(nesting) and nesting[-1] == _CLOSERS[text]
        if closes:
            nesting.pop()
        elif text in ("(", "{", "`"):
            nesting.append(text)
        if closes or nesting or text not in _LIST_END:
            current.append(token)
        elif text == "\n" and current and current[-1].text in _LIST_CONTINUES:
            continue
        elif current:
            lists.append(TopList(current, text == "&"))
            current = []
    if current:
        lists.append(TopList(current, False))
    return lists


def _parse_commands(tokens: list[Token]) -> list[_Command]:
    """목록의 토큰을 단순 명령으로 나눔 — `$(…)`·`<(…)` 안쪽은 따로 나누고 바깥 명령을 이어 감."""
    commands: list[_Command] = []
    outer: list[tuple[str, _Command]] = []
    current = _Command()
    redirect = ""  # 대상을 기다리는 리다이렉트
    glued_at = -1  # 여기서 시작하는 단어는 앞 `$(…)` 에 붙은 뒷부분
    for token in tokens:
        text = token.text
        if text in (")", "`") and outer and outer[-1][0] == _CLOSERS[text]:
            commands.append(current)
            current = outer.pop()[1]
            redirect, glued_at = "", token.end
        elif text in ("(", "`"):
            outer.append((text, current))
            current, redirect = _Command(), ""
        elif text in _COMMAND_END:
            commands.append(current)
            current, redirect = _Command(), ""
        elif text[0] in "<>" or text in _WRITE_REDIRECTS:
            last = current.words[-1] if current.words else None
            if last and last.end == token.start and last.text.isdigit():
                current.words.pop()  # `2>/dev/null` 의 파일 디스크립터 번호
            redirect = text
        elif redirect:
            if redirect in _WRITE_REDIRECTS:
                current.redirects.append(token)
            redirect = ""
        elif token.start != glued_at:
            current.words.append(token)
    return [*commands, *(command for _, command in outer), current]


def _skip_wrapper(texts: list[str], index: int) -> int:
    """`sudo -u root`·`timeout -k 5 60` 처럼 다른 명령을 실행하는 명령과 그 옵션을 건너뛴 위치."""
    name = os.path.basename(texts[index])
    index += 1
    while index < len(texts) and texts[index].startswith("-"):
        takes_value = len(texts[index]) == 2 and texts[index][1] in _WRAPPERS[name]
        index += 2 if takes_value else 1
    return index + 1 if name == "timeout" else index


def _command_words(command: _Command) -> list[Token]:
    """예약어·접두 대입·sudo 류를 뗀, 실제 명령 이름부터의 단어."""
    texts = command.texts()
    index = 0
    while index < len(texts):
        if texts[index] in _RESERVED or _ASSIGNMENT.match(texts[index]):
            index += 1
        elif os.path.basename(texts[index]) in _WRAPPERS:
            index = _skip_wrapper(texts, index)
        else:
            break
    return command.words[index:]


def _assigned_names(command: _Command) -> set[str]:
    """명령 안에서 대입되는 이름(넓게 — 위치를 가리지 않음)."""
    names: set[str] = set()
    naming = False  # read·getopts 류 뒤 — 이름 꼴 단어를 모두 대입으로 봄
    previous = ""
    for text in command.texts():
        if naming or previous in _NAMED_AFTER or previous == "printf -v":
            names.update(_IDENTIFIER.findall(text) if _IDENTIFIER.fullmatch(text) else ())
        if match := _ASSIGNMENT.match(text):
            names.add(match.group(1))
        if text in _NAMING_COMMANDS:
            naming = True
            names.add(_NAMING_COMMANDS[text])
        previous = "printf -v" if (previous, text) == ("printf", "-v") else text
    for token in command.words + command.redirects:
        names.update(_DEFAULT_ASSIGNMENT.findall(token.text))
    return names


def _written_words(command: _Command) -> Iterator[Token]:
    """쓰기 대상 자리의 단어 — 리다이렉트 대상과 쓰기 명령의 인자."""
    yield from command.redirects
    words = _command_words(command)
    if not words:
        return
    name, args = os.path.basename(words[0].text), words[1:]
    if name in _ALL_ARGS_WRITTEN:
        yield from args
    elif name in _LAST_ARG_WRITTEN:
        # rsync 의 -t 는 시각 보존이고 대상 디렉터리 옵션이 없음
        directories = [] if name == "rsync" else list(_target_directories(args))
        yield from directories or [arg for arg in args if not arg.text.startswith("-")][-1:]


def _target_directories(args: list[Token]) -> Iterator[Token]:
    """`-t DIR`·`--target-directory DIR`·`--target-directory=DIR` 의 값."""
    for index, (text, start, end) in enumerate(args):
        if text == _TARGET_OPTION or _SHORT_TARGET_OPTION.fullmatch(text):
            yield from args[index + 1 : index + 2]
        elif text.startswith(_TARGET_OPTION + "="):
            offset = len(_TARGET_OPTION) + 1
            yield Token(text[offset:], start + offset, end)


def _targets(commands: list[_Command]) -> list[Target]:
    found: list[Target] = []
    for command in commands:
        for word in _written_words(command):
            if match := _VAR_PATH.match(word.text):
                found.append(Target(match.group(1) or match.group(2), word.start, word.end))
    return found


def _is_nounset(words: list[Token]) -> bool:
    """`set -u`·`-eu`·`-euo pipefail`·`-o nounset` 여부."""
    return (
        bool(words)
        and words[0].text == "set"
        and any(
            word.text == "nounset" or _NOUNSET_OPTION.fullmatch(word.text) for word in words[1:]
        )
    )


def _skips_unset_rule(commands: list[_Command]) -> bool:
    """R1 을 판정하지 않는 명령 — 대입을 알 수 없는 source·eval·conda 류, 빈 변수에서 멈추는 set -u."""
    named = [words for command in commands if (words := _command_words(command))]
    return any(words[0].text in _OPAQUE_ASSIGNERS or _is_nounset(words) for words in named)


def _runs_out_of_order(top: TopList, commands: list[_Command]) -> bool:
    """함수 정의나 반복문이 있어 적힌 순서와 실행 순서가 다를 수 있는지."""
    texts = [token.text for token in top.tokens]
    defines = any(
        texts[index + 1 : index + 3] == ["(", ")"] and _FUNCTION_NAME.fullmatch(text)
        for index, text in enumerate(texts)
    )
    return defines or any(c.words and c.words[0].text in _HOISTING for c in commands)


def _shown(command: str, target: Target) -> tuple[str, str]:
    """(원문 표기, 변수가 비었을 때의 경로)."""
    raw = " ".join(command[target.start : target.end].replace('"', "").split())
    path = raw.removeprefix(f"${{{target.name}}}").removeprefix(f"${target.name}")
    return raw[:_MAX_SHOWN], path[:_MAX_SHOWN]


def _unset_reason(name: str, raw: str, path: str) -> str:
    return (
        f"`{raw}` 의 변수 `{name}` 는 환경에도 없고 앞서 대입되지도 않아 비어 있고, "
        f"경로가 루트의 `{path}` 가 된다. `{name}=<절대 경로>;` 로 절대 경로를 먼저 대입하거나, "
        f"비었을 때 실행되지 않게 `${{{name}:?}}` 로 쓴다."
    )


def _background_reason(name: str, raw: str, path: str) -> str:
    return (
        f"`{raw}` 의 변수 `{name}` 는 `&` 로 끝난 앞 목록에서만 대입됐다. `{name}=… && cmd &` 는 "
        f"목록 전체가 배경 서브셸이라 그 뒤에서는 `{name}` 가 비어 경로가 루트의 `{path}` 가 된다. "
        f"`{name}=…;` 로 끊어 배경 명령보다 앞에 둔다."
    )


def verdict(command: str, environ: Mapping[str, str]) -> str | None:
    """거부 사유(거부 대상이 아니면 None). `environ` 은 명령이 실행될 셸의 환경."""
    facts: list[_ListFacts] = []
    skips_unset = out_of_order = False
    for top in split_lists(mask_command(command)):
        commands = _parse_commands(top.tokens)
        assigned = set().union(*(_assigned_names(c) for c in commands))
        facts.append(_ListFacts(top.background, assigned, _targets(commands)))
        skips_unset = skips_unset or _skips_unset_rule(commands)
        out_of_order = out_of_order or _runs_out_of_order(top, commands)
    known = _SHELL_NAMES.union(name for name, value in environ.items() if value)
    return _first_reason(command, facts, known, skips_unset, out_of_order)


def _first_reason(
    command: str,
    facts: list[_ListFacts],
    known: Collection[str],
    skips_unset: bool,
    out_of_order: bool,
) -> str | None:
    """목록을 차례로 보며 처음 만난 거부 사유."""
    later_foreground: set[str] = set()
    later_any: set[str] = set()
    if out_of_order:
        later_any = set().union(*(f.assigned for f in facts))
        later_foreground = set().union(*(f.assigned for f in facts if not f.background))
    foreground: set[str] = set()
    background: set[str] = set()
    for fact in facts:
        for target in fact.targets:
            name = target.name
            if any(name in names for names in (known, foreground, fact.assigned, later_foreground)):
                continue
            if name in background:
                return _background_reason(name, *_shown(command, target))
            if not (skips_unset or name in later_any):
                return _unset_reason(name, *_shown(command, target))
        (background if fact.background else foreground).update(fact.assigned)
    return None


def main() -> int:
    try:
        data = json.load(sys.stdin)
        tool_input = data.get("tool_input") if isinstance(data, dict) else None
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        if not isinstance(command, str):
            return 0
        environ = {k: v for k, v in os.environ.items() if k not in _HOOK_ONLY_NAMES}
        reason = verdict(command, environ)
    except Exception:  # noqa: BLE001 — hook 고장이 작업을 막지 않게 모든 예외를 통과시킴(pkill_guard 와 같은 방침)
        return 0
    if reason:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": reason,
                    }
                },
                ensure_ascii=False,
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
