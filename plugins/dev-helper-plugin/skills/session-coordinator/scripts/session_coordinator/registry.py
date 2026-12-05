"""세션 대장(JSON) 읽기·검증."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_PANE_RE = re.compile(r"^%\d+$")
IDLE_COMPACT_FLOOR = 100000  # Claude Code 는 max(100000, CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS) 를 씀


@dataclass(frozen=True)
class SessionEntry:
    name: str
    pane: str
    worktree: str
    step2: str | None
    cwd: str | None = None  # claude 의 cwd 가 worktree 와 다를 때(절대 경로로 다른 트리에서 일함)
    notes: str = ""

    @property
    def identity_cwd(self) -> str:
        """신원 확인에 쓰는 cwd — 지정이 없으면 worktree."""
        return self.cwd or self.worktree


@dataclass(frozen=True)
class Thresholds:
    notify_pct: int = 70
    remind_pct: int = 85
    defer_max_pct: int = 50
    idle_compact_min_tokens: int = 200000  # CLAUDE_CODE_IDLE_COMPACT_MIN_TOKENS 기본


@dataclass(frozen=True)
class Registry:
    coordinator: str
    approved: str
    sessions: tuple[SessionEntry, ...]
    thresholds: Thresholds
    forbidden_cmdline_patterns: tuple[str, ...]
    allow_cmdline_patterns: tuple[str, ...]
    protections: tuple[str, ...]

    def find(self, name: str) -> SessionEntry:
        for entry in self.sessions:
            if entry.name == name:
                return entry
        raise ValueError(f"대장에 없는 세션: {name}")


def _require(data: dict[str, Any], key: str, where: str) -> Any:
    if key not in data or data[key] in (None, ""):
        raise ValueError(f"{where}: 필수 키 없음 — {key}")
    return data[key]


def _strings(data: dict[str, Any], key: str) -> tuple[str, ...]:
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{key}: 문자열 목록이어야 함")
    return tuple(value)


def _session(raw: Any, index: int) -> SessionEntry:
    where = f"sessions[{index}]"
    if not isinstance(raw, dict):
        raise ValueError(f"{where}: 객체여야 함")
    pane = str(_require(raw, "pane", where))
    if not _PANE_RE.match(pane):
        raise ValueError(f"{where}: pane 은 tmux pane id(예: %2) — 받은 값 {pane}")
    worktree = str(_require(raw, "worktree", where))
    cwd = raw.get("cwd")
    for path in (worktree, cwd):
        if path is not None and not os.path.isabs(path):
            raise ValueError(f"{where}: 경로는 절대 경로 — {path}")
    step2 = raw.get("step2")
    return SessionEntry(
        name=str(_require(raw, "name", where)),
        pane=pane,
        worktree=worktree,
        step2=str(step2) if step2 else None,
        cwd=str(cwd) if cwd else None,
        notes=str(raw.get("notes", "")),
    )


def _thresholds(raw: Any) -> Thresholds:
    values = {**Thresholds().__dict__, **(raw or {})}
    t = Thresholds(**{k: int(values[k]) for k in Thresholds().__dict__})
    if not 0 < t.defer_max_pct < t.notify_pct < t.remind_pct <= 100:
        raise ValueError(
            f"thresholds: 0 < defer_max_pct < notify_pct < remind_pct <= 100 이어야 함 — {t}"
        )
    if t.idle_compact_min_tokens < IDLE_COMPACT_FLOOR:
        raise ValueError(
            f"thresholds: idle_compact_min_tokens 은 {IDLE_COMPACT_FLOOR} 이상(Claude Code 하한) — "
            f"{t.idle_compact_min_tokens}"
        )
    return t


def parse_registry(data: dict[str, Any]) -> Registry:
    """대장 dict 검증. 필수 키 없음·pane 형식·중복 이름/pane·문턱 순서 오류는 ValueError."""
    raw_sessions = _require(data, "sessions", "registry")
    if not isinstance(raw_sessions, list):
        raise ValueError("registry: sessions 는 목록이어야 함")
    sessions = tuple(_session(raw, i) for i, raw in enumerate(raw_sessions))
    for attr in ("name", "pane"):
        seen: set[str] = set()
        for entry in sessions:
            value = getattr(entry, attr)
            if value in seen:
                raise ValueError(f"registry: {attr} 중복 — {value}")
            seen.add(value)
    return Registry(
        coordinator=str(_require(data, "coordinator", "registry")),
        approved=str(data.get("approved", "")),
        sessions=sessions,
        thresholds=_thresholds(data.get("thresholds")),
        forbidden_cmdline_patterns=_strings(data, "forbidden_cmdline_patterns"),
        allow_cmdline_patterns=_strings(data, "allow_cmdline_patterns"),
        protections=_strings(data, "protections"),
    )


def load_registry(path: str | Path) -> Registry:
    return parse_registry(json.loads(Path(path).read_text(encoding="utf-8")))
