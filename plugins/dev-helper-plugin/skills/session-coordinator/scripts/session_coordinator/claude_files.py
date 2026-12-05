"""Claude Code 세션 파일·대화 기록(jsonl) 판독과 snapshot 유휴 압축 표시(idle_compact_note).

경로: ~/.claude/sessions/<pid>.json (status·sessionId·cwd)
      ~/.claude/projects/<cwd 의 영숫자 아닌 글자를 - 로>/<sessionId>.jsonl
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

_EFFORT_NAME_RE = re.compile(r"<command-name>/effort</command-name>")
_COMMAND_ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.DOTALL)
SUMMARY_CHARS = 260
# Claude Code(2.1.337) 가 유휴 압축 판정에 쓰는 문맥 값 = 마지막 주 대화 응답 usage 네 키 합
_CONTEXT_KEYS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)


@dataclass(frozen=True)
class SessionInfo:
    pid: int
    session_id: str
    cwd: str
    status: str


@dataclass(frozen=True)
class JsonlSummary:
    last_text: str
    last_time: datetime | None
    effort: str | None
    last_compact: datetime | None = None  # 마지막 compact_boundary 시각(현지)
    compact_trigger: str | None = None  # auto · manual
    context_tokens: int | None = None  # 마지막 실제 응답 usage 네 키 합, 압축 뒤 = postTokens
    context_time: datetime | None = None  # context_tokens 가 정해진 시각(응답 또는 압축, 현지)


def _home(home: Path | None) -> Path:
    return home if home is not None else Path.home()


def project_dir_name(cwd: str) -> str:
    """Claude Code 가 프로젝트 기록 폴더 이름으로 쓰는 꼴."""
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


def read_session_file(pid: int, home: Path | None = None) -> SessionInfo | None:
    """세션 파일을 읽음. 없거나 깨졌거나 키가 빠졌으면 None."""
    path = _home(home) / ".claude" / "sessions" / f"{pid}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return SessionInfo(
            pid=pid,
            session_id=str(data["sessionId"]),
            cwd=str(data["cwd"]),
            status=str(data.get("status", "")),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def session_jsonl_path(info: SessionInfo, home: Path | None = None) -> Path:
    return (
        _home(home)
        / ".claude"
        / "projects"
        / project_dir_name(info.cwd)
        / f"{info.session_id}.jsonl"
    )


def _assistant_text(content: object) -> str:
    if not isinstance(content, list):
        return ""
    parts = [
        str(c.get("text", "")) for c in content if isinstance(c, dict) and c.get("type") == "text"
    ]
    return " ".join(parts).strip()


def _local_time(stamp: object) -> datetime | None:
    if not isinstance(stamp, str) or not stamp:
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def _context_tokens(usage: object) -> int | None:
    """usage 네 키 합. 합이 0(<synthetic> 응답)이거나 usage 가 아니면 None."""
    if not isinstance(usage, dict):
        return None
    values = (usage.get(key) for key in _CONTEXT_KEYS)
    total = sum(v for v in values if isinstance(v, int) and not isinstance(v, bool))
    return total or None


def summarize_jsonl(lines: Iterable[str]) -> JsonlSummary:
    """마지막 assistant 텍스트·시각(현지), 마지막 실제 `/effort` 명령 인자, 마지막 압축 경계.

    effort 는 명령 항목(command-name 태그)으로만 판정 — 본문에 「/effort ultracode」 글자가
    있어도 세지 않음. 압축은 `system/compact_boundary` 항목으로만 판정 — 로컬 명령
    (/reload-plugins 등) 뒤 상태줄 % 가 0 으로 보이는 것과 구분. 문맥 토큰은 하위 에이전트
    (isSidechain) 기록을 빼고, 압축 뒤에는 postTokens(없으면 모름)로 바꿈.
    """
    last_text, last_time, effort = "", None, None
    last_compact: datetime | None = None
    compact_trigger: str | None = None
    context_tokens: int | None = None
    context_time: datetime | None = None
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if not isinstance(rec, dict):
            continue
        message = rec.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if rec.get("type") == "system" and rec.get("subtype") == "compact_boundary":
            last_compact = _local_time(rec.get("timestamp"))
            meta = rec.get("compactMetadata")
            compact_trigger = str(meta.get("trigger")) if isinstance(meta, dict) else None
            post = meta.get("postTokens") if isinstance(meta, dict) else None
            valid_post = isinstance(post, int) and not isinstance(post, bool)
            context_tokens = post if valid_post else None
            context_time = last_compact
        elif (
            rec.get("type") == "user"
            and isinstance(content, str)
            and _EFFORT_NAME_RE.search(content)
        ):
            args = _COMMAND_ARGS_RE.search(content)
            effort = args.group(1).strip() if args else ""
        elif rec.get("type") == "assistant":
            text = _assistant_text(content)
            if text:
                last_text = " ".join(text.split())[:SUMMARY_CHARS]
                last_time = _local_time(rec.get("timestamp"))
            usage = message.get("usage") if isinstance(message, dict) else None
            tokens = None if rec.get("isSidechain") else _context_tokens(usage)
            if tokens is not None:
                context_tokens, context_time = tokens, _local_time(rec.get("timestamp"))
    return JsonlSummary(
        last_text=last_text,
        last_time=last_time,
        effort=effort,
        last_compact=last_compact,
        compact_trigger=compact_trigger,
        context_tokens=context_tokens,
        context_time=context_time,
    )


def idle_compact_note(summary: JsonlSummary, now: datetime, min_tokens: int) -> str:
    """snapshot 줄 꼬리 — 문맥(천 단위 내림)·유휴 분, 문맥 ≥ min_tokens 이면 ▲유휴압축.

    유휴 분 = now − context_time. Claude Code 의 기준(캐시 활동 시각)과 수 초~수 분 어긋나는
    근사값이고, 상태가 busy(도구 실행 중)면 유휴가 아님. 시계 차이로 음수면 0.
    """
    tokens = summary.context_tokens
    note = " 문맥=?" if tokens is None else f" 문맥={tokens // 1000}k"
    if summary.context_time is None:
        note += " 유휴=?"
    else:
        minutes = max(0, int((now - summary.context_time).total_seconds() // 60))
        note += f" 유휴={minutes}분"
    if tokens is not None and tokens >= min_tokens:
        note += " ▲유휴압축"
    return note


def read_jsonl_summary(info: SessionInfo, home: Path | None = None) -> JsonlSummary | None:
    path = session_jsonl_path(info, home)
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            return summarize_jsonl(handle)
    except OSError:
        return None
