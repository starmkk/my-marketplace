"""단말 실행기·단말 셸 시험 공용 도우미(가짜 경로·남은 프로세스 정리)."""

from __future__ import annotations

import os
import signal
import time
from collections.abc import Callable
from pathlib import Path

FAKES = Path(__file__).resolve().parent
FAKE_ADB = FAKES / "adb"
TARGET = FAKES / "target.sh"
DETACH = FAKES.parent.parent / "device" / "pm_detach.sh"
TICK_SEC = 0.05


def processes_under(root: Path) -> dict[int, str]:
    """명령줄에 root 경로가 든 프로세스(pid → 명령줄). 자기 자신 제외."""
    needle = str(root)
    out: dict[int, str] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        text = raw.replace(b"\0", b" ").decode("utf-8", errors="replace")
        if needle in text:
            out[int(entry.name)] = text.strip()
    return out


def wait_for(check: Callable[[], bool], timeout: float = 10.0) -> bool:
    """check 가 참이 될 때까지 짧게 폴링. 시간 안에 참이 되지 않으면 False."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(0.01)
    return check()


def reap(root: Path, timeout: float = 15.0) -> list[str]:
    """root 아래 시험 프로세스가 스스로 끝나길 기다리고, 남은 것의 명령줄을 반환.

    남은 프로세스는 시험 정리로만 종료시킴(CONT 뒤 KILL) — 제품 코드의 「측정 대상에 종료
    신호를 보내지 않음」 불변식과 무관한 시험 뒷정리.
    """
    wait_for(lambda: not processes_under(root), timeout)
    left = processes_under(root)
    for pid in left:
        for sig in (signal.SIGCONT, signal.SIGKILL):
            try:
                os.kill(pid, sig)
            except OSError:
                break
    return sorted(left.values())
