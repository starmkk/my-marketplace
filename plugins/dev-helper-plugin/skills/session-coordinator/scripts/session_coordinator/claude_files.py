"""Claude Code 세션 파일·대화 기록(jsonl) 판독.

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


def summarize_jsonl(lines: Iterable[str]) -> JsonlSummary:
    """마지막 assistant 텍스트·시각(현지), 마지막 실제 `/effort` 명령 인자, 마지막 압축 경계.

    effort 는 명령 항목(command-name 태그)으로만 판정 — 본문에 「/effort ultracode」 글자가
    있어도 세지 않음. 압축은 `system/compact_boundary` 항목으로만 판정 — 로컬 명령
    (/reload-plugins 등) 뒤 상태줄 % 가 0 으로 보이는 것과 구분.
    """
    last_text, last_time, effort = "", None, None
    last_compact: datetime | None = None
    compact_trigger: str | None = None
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
    return JsonlSummary(
        last_text=last_text,
        last_time=last_time,
        effort=effort,
        last_compact=last_compact,
        compact_trigger=compact_trigger,
    )


def read_jsonl_summary(info: SessionInfo, home: Path | None = None) -> JsonlSummary | None:
    path = session_jsonl_path(info, home)
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            return summarize_jsonl(handle)
    except OSError:
        return None
