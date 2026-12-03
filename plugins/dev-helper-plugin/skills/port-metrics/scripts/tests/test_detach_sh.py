"""단말 셸 pm_detach.sh 테스트(1.0.37 계획 §6.8 — 분리 실행·열 감독·금지 구문)."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any

import pm_run
from tests.fakes import kit

Obj = dict[str, Any]

ALLOWED_KILL = re.compile(r'\s*kill -(0|STOP|CONT) "\$\w+" 2>/dev/null( \|\| return 1)?')
# 배시 전용 문법·toybox/mksh 함정(주석을 뺀 본문에 0건이어야 함)
FORBIDDEN: dict[str, str] = {
    "/proc 를 필터에 리다이렉트": r"<\s*\"?/proc/",
    "서브셸 묶음": r"^\s*\(",
    "[[ ]]": r"\[\[",
    "(( )) 명령": r"(?<![$(])\(\(",
    "function 예약어": r"^\s*function\s",
    "local": r"\blocal\s",
    "here-string": r"<<<",
    "&> 리다이렉트": r"&>",
    "${var//} 치환": r"\$\{\w+//",
    "source": r"^\s*source\s",
    "== 비교": r"\s==\s",
    "배열": r"\w+=\(",
    "프로세스 치환": r"[<>]\(",
}
HAL_TEXT = """IsStatusOverride: false
Cached temperatures:
\tTemperature{mValue=50.0, mType=2, mName=battery, mStatus=0}
HAL Ready: true
Current temperatures from HAL:
\tTemperature{mValue=60.0, mType=3, mName=skin, mStatus=0}
\tTemperature{mValue=46.0, mType=2, mName=battery, mStatus=0}
Current cooling devices from HAL:
\tCoolingDevice{mValue=99.0, mType=2, mName=cpu}
"""


def script_body() -> list[str]:
    """pm_detach.sh 에서 주석 줄을 뺀 본문."""
    lines = kit.DETACH.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if not line.lstrip().startswith("#")]


@unittest.skipIf(shutil.which("dash") is None, "dash 없음 — 단말 셸 시험 불가")
class DetachTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.addCleanup(self.reap)
        self.dir = self.tmp / "pass"
        self.dir.mkdir()
        self.temp = self.tmp / "temp"
        self.log = self.tmp / "target.log"
        self.env = dict(os.environ)

    def reap(self) -> None:
        self.assertEqual(kit.reap(self.tmp), [], "시험 프로세스가 남음")

    def target(self, job_id: str, ticks: int, rc: int = 0) -> str:
        """가짜 측정 대상 작업 줄."""
        return f"{job_id} " + shlex.join(["sh", str(kit.TARGET), str(self.log), str(ticks), str(rc)])

    def launch(self, jobs: list[str], shell: str = "dash", **options: str) -> None:
        """감독 셸 발사(온도 원천 기본 = 온도 파일, 주기 0.05 s)."""
        (self.dir / "jobs.txt").write_text("".join(j + "\n" for j in jobs), encoding="utf-8")
        values = {"period": "0.05", "pause-c": "45", "resume-c": "38", "pause-max": "1800"}
        values.update(options)
        args = [shell, str(kit.DETACH), "launch", "--dir", str(self.dir)]
        args += ["--jobs", str(self.dir / "jobs.txt")]
        if "temp-dumpsys" in values:
            del values["temp-dumpsys"]
            args.append("--temp-dumpsys")
        else:
            args += ["--temp-file", str(self.temp), "--temp-scale", "1"]
        for key, value in values.items():
            args += [f"--{key}", value]
        done = subprocess.run(
            args,
            env=self.env | {"PM_SH": shell},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout, r"^pm-launch \d+\n$")

    def status(self, shell: str = "dash") -> str:
        done = subprocess.run(
            [shell, str(kit.DETACH), "status", "--dir", str(self.dir)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        return done.stdout.strip()

    def events(self) -> list[Obj]:
        path = self.dir / "thermal.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def names(self) -> list[str]:
        return [event["event"] for event in self.events()]

    def wait_done(self) -> None:
        self.assertTrue(kit.wait_for((self.dir / "done").is_file), "완료 표지가 생기지 않음")

    def rc(self, job_id: str) -> str:
        return (self.dir / "exit" / f"{job_id}.rc").read_text(encoding="utf-8")

    def target_log(self) -> list[list[str]]:
        return [line.split() for line in self.log.read_text(encoding="utf-8").splitlines()]

    def elapsed(self) -> float:
        """가짜 대상 1개의 실행 시간(초) — STOP 으로 멈춘 시간만큼 길어짐."""
        rows = {row[0]: row for row in self.target_log()}
        return float(rows["end"][2]) - float(rows["start"][2])

    def test_detach_thermal_pause_resume_logged(self) -> None:
        for shell in ("dash", "mksh"):
            if shutil.which(shell) is None:
                sys.stderr.write(f"건너뜀: {shell} 없음 — 열 정지·재개의 {shell} 변형\n")
                continue
            with self.subTest(shell=shell):
                self.dir = self.tmp / f"pass-{shell}"
                self.dir.mkdir()
                self.log = self.tmp / f"target-{shell}.log"
                self.temp.write_text("46\n", encoding="utf-8")
                self.launch([self.target("a", 6)], shell)
                self.assertTrue(kit.wait_for(lambda: self.names() == ["pause"]))
                time.sleep(0.4)
                self.assertEqual(self.status(shell), "pm-status running")
                self.assertFalse((self.dir / "exit" / "a.rc").exists())
                self.temp.write_text("37\n", encoding="utf-8")
                self.wait_done()
                events = self.events()
                self.assertEqual(self.names(), ["pause", "resume"])
                self.assertEqual([e["temp_c"] for e in events], [46.0, 37.0])
                self.assertGreaterEqual(events[1]["t_uptime"] - events[0]["t_uptime"], 0.4)
                self.assertEqual(self.rc("a"), "0\n")
                # 대상은 재개된 뒤에야 끝남(정지 동안 진행하지 않음)
                ended = float({row[0]: row for row in self.target_log()}["end"][2])
                self.assertGreaterEqual(ended, events[1]["t_uptime"])

    def test_detach_thermal_boundary_no_pause(self) -> None:
        self.temp.write_text("45\n", encoding="utf-8")
        self.launch([self.target("a", 4)])
        self.wait_done()
        self.assertEqual(self.events(), [])
        self.assertEqual(self.rc("a"), "0\n")

    def test_detach_pause_over_cap_resumes_and_completes(self) -> None:
        self.temp.write_text("46\n", encoding="utf-8")
        self.launch([self.target("a", 4), self.target("b", 2)], **{"pause-max": "0.3"})
        self.wait_done()
        # 상한을 넘기면 재개시키고, 계속 뜨거워도 다시 정지시키지 않음(뒤 작업 포함)
        self.assertEqual(self.names(), ["pause", "cap"])
        self.assertEqual((self.rc("a"), self.rc("b")), ("0\n", "0\n"))

    def test_detach_temp_read_failure_does_not_pause(self) -> None:
        self.assertFalse(self.temp.exists())
        self.launch([self.target("a", 6)])
        self.wait_done()
        self.assertEqual(self.events()[0]["temp_c"], None)
        self.assertEqual(self.names(), ["error"])
        self.assertEqual(self.rc("a"), "0\n")
        self.assertLess(self.elapsed(), 0.6)

    def test_detach_sends_only_stop_cont(self) -> None:
        kills = [line for line in script_body() if re.search(r"\bkill\b", line)]
        self.assertGreaterEqual(len(kills), 4)
        for line in kills:
            self.assertRegex(line, ALLOWED_KILL)
            self.assertIsNotNone(ALLOWED_KILL.fullmatch(line), line)
        body = "\n".join(script_body())
        self.assertIsNone(re.search(r"\b(pkill|killall)\b", body))
        # 신호 처리 변경은 HUP 무시 하나뿐(대상에도 상속 — adb 끊김에 죽지 않음)
        traps = [line.strip() for line in script_body() if re.search(r"\btrap\b", line)]
        self.assertEqual(traps, ["trap '' HUP"])
        runner = (kit.DETACH.parent.parent / "pm_run.py").read_text(encoding="utf-8")
        for banned in ("os.kill", "import signal", ".terminate(", ".kill(", "send_signal"):
            self.assertNotIn(banned, runner)
        # 실행 기록: 정지·재개를 겪은 대상이 받은 TERM·INT·HUP 0건
        self.temp.write_text("46\n", encoding="utf-8")
        self.launch([self.target("a", 4)])
        self.assertTrue(kit.wait_for(lambda: self.names() == ["pause"]))
        self.temp.write_text("30\n", encoding="utf-8")
        self.wait_done()
        self.assertEqual([row[0] for row in self.target_log()], ["start", "end"])

    def test_detach_writes_rc_atomically(self) -> None:
        body = script_body()
        direct = [line for line in body if re.search(r">\s*\"?[^|]*\.rc\b", line)]
        self.assertEqual(direct, [], "종료 코드 파일을 직접 쓰는 줄")
        self.assertTrue(any('write_atomic "$dir/exit/$job_id.rc"' in line for line in body))
        self.assertTrue(any('mv "$1.tmp" "$1"' in line for line in body))
        seen: list[str] = []
        stop = threading.Event()

        def watch() -> None:
            while not stop.is_set():
                for path in (self.dir / "exit").glob("*.rc"):
                    seen.append(path.read_text(encoding="utf-8"))

        self.temp.write_text("30\n", encoding="utf-8")
        (self.dir / "exit").mkdir()
        watcher = threading.Thread(target=watch)
        watcher.start()
        try:
            self.launch([self.target(f"j{n}", 1, n) for n in range(8)])
            self.wait_done()
        finally:
            stop.set()
            watcher.join()
        self.assertGreater(len(seen), 8)
        # 보이는 순간부터 완성된 내용(빈 파일·쓰다 만 파일이 관측되지 않음)
        self.assertEqual({text for text in seen if not re.fullmatch(r"\d+\n", text)}, set())
        self.assertEqual([self.rc(f"j{n}") for n in range(8)], [f"{n}\n" for n in range(8)])
        self.assertEqual(list((self.dir / "exit").glob("*.tmp")), [])

    def test_detach_liveness_on_vanished_pid(self) -> None:
        dead = subprocess.Popen(["true"])
        dead.wait()
        for text in (f"{dead.pid}\n", "garbage\n", ""):
            (self.dir / "supervisor.pid").write_text(text, encoding="utf-8")
            began = time.monotonic()
            self.assertEqual(self.status(), "pm-status gone")
            self.assertLess(time.monotonic() - began, 2.0)
        (self.dir / "supervisor.pid").write_text(f"{os.getpid()}\n", encoding="utf-8")
        self.assertEqual(self.status(), "pm-status running")
        (self.dir / "done").write_text("done\n", encoding="utf-8")
        self.assertEqual(self.status(), "pm-status done")

    def test_detach_static_forbidden_patterns(self) -> None:
        body = script_body()
        self.assertGreater(len(body), 100)
        for name, pattern in FORBIDDEN.items():
            hits = [line for line in body if re.search(pattern, line)]
            self.assertEqual(hits, [], name)
        # kill 은 명령 치환·파이프 안이 아니라 줄 머리의 단독 명령으로만(주 셸에서 실행)
        for line in body:
            if re.search(r"\bkill\b", line):
                self.assertIsNone(re.search(r"(?<!\|)\|(?!\|)|`|\$\(", line), line)
        self.assertEqual(kit.DETACH.read_text(encoding="utf-8").splitlines()[0], "#!/bin/sh")

    def test_detach_runs_under_dash_and_mksh(self) -> None:
        ran: list[str] = []
        for name in ("dash", "mksh", "busybox"):
            if shutil.which(name) is None:
                sys.stderr.write(f"건너뜀: {name} 없음 — pm_detach.sh 의 {name} 변형\n")
                continue
            shell = name
            if name == "busybox":
                # `busybox sh` 는 두 낱말이라 한 낱말 실행 파일로 감쌈
                wrapper = self.tmp / "busybox-sh"
                wrapper.write_text('#!/bin/sh\nexec busybox sh "$@"\n', encoding="utf-8")
                wrapper.chmod(0o755)
                shell = str(wrapper)
            with self.subTest(shell=name):
                self.dir = self.tmp / f"pass-{name}"
                self.dir.mkdir()
                self.temp.write_text("30\n", encoding="utf-8")
                jobs = [self.target("a", 2), self.target("b", 1, 3)]
                jobs.append("c env PM_X=7 sh -c 'echo \"$PM_X\"'")
                self.launch(jobs, shell)
                self.wait_done()
                self.assertEqual(self.status(shell), "pm-status done")
                self.assertEqual((self.rc("a"), self.rc("b"), self.rc("c")), ("0\n", "3\n", "0\n"))
                stdout = (self.dir / "stdout" / "c.txt").read_text(encoding="utf-8")
                self.assertEqual(stdout, "7\n")
                self.assertEqual(self.events(), [])
                supervisor = (self.dir / "supervisor.log").read_text(encoding="utf-8")
                self.assertEqual(supervisor, "")
                ran.append(name)
        self.assertIn("dash", ran)

    def fake_dumpsys(self, delay: str = "0") -> None:
        """PATH 앞에 가짜 dumpsys(HAL_TEXT 를 delay 초 뒤에 출력)를 둠."""
        fake_bin = self.tmp / "bin"
        fake_bin.mkdir()
        fake = fake_bin / "dumpsys"
        text = f"#!/bin/sh\nsleep {delay}\ncat <<'EOF'\n{HAL_TEXT}EOF\n"
        fake.write_text(text, encoding="utf-8")
        fake.chmod(0o755)
        self.env["PATH"] = f"{fake_bin}{os.pathsep}{self.env['PATH']}"

    def test_detach_pause_on_exited_target_is_closed(self) -> None:
        # 온도 판독(0.3 s)이 끝나기 전에 대상 a 가 끝남 → STOP 이 좀비에 감. 그 정지 상태가
        # 다음 작업 b 로 넘어가면 b 는 정지 없이 곧바로 cap 처리됨(사건 = pause, cap)
        self.fake_dumpsys("0.3")
        jobs = [self.target("a", 1), self.target("b", 20)]
        self.launch(jobs, **{"temp-dumpsys": "", "pause-max": "0.2"})
        self.wait_done()
        self.assertEqual(self.names(), ["pause", "resume", "pause", "cap"])
        self.assertEqual((self.rc("a"), self.rc("b")), ("0\n", "0\n"))

    def test_detach_dumpsys_reads_hal_battery(self) -> None:
        self.assertEqual(pm_run.parse_hal_battery(HAL_TEXT), 46.0)
        self.assertIsNone(pm_run.parse_hal_battery("Cached temperatures:\n" + HAL_TEXT[:80]))
        self.fake_dumpsys()
        self.launch([self.target("a", 2)], **{"temp-dumpsys": "", "pause-max": "0.2"})
        self.wait_done()
        # 실시간 절의 배터리 값(46.0)만 — Cached 절(50.0)·skin(60.0)·냉각 장치 줄을 쓰지 않음
        self.assertEqual(self.names(), ["pause", "cap"])
        self.assertEqual(self.events()[0]["temp_c"], 46.0)


if __name__ == "__main__":
    unittest.main()
