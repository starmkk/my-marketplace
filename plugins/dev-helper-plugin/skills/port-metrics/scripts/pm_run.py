#!/usr/bin/env python3
"""port-metrics 참조 단말 실행기 — 패스 1개(`pm_run.py pass`).

호스트 실행기의 책임 = preflight·단말 신원 수집·시작 판정·발사·폴링 회수뿐. 회차 중 열 감독과
측정 대상 실행은 단말 셸(device/pm_detach.sh)이 맡고, 실행기는 측정 대상에 신호를 보내지 않음.
자동 재시도·예열 루프·재개 없음 — 패스 순서는 프로젝트 래퍼가 정함.

종료 코드: 0 = 패스 실행 ∧ 회수 완료(측정 대상의 종료 코드는 exit/ 파일에 — 실패 판단은 조립 몫)
/ 4 = 시작 안 함(회차 아님 — preflight 불통과·시작 조건 불충족·ABBA 시작 대역 하한 미만·발사 전
adb 실패) / 5 = 종료 코드 미회수·boot_id 변화·회수 상한 초과(사유 코드 대상) / 2 = 형식 오류
/ 3 = 예외.

산출 `<out>/<run_id>/` 의 형식 정본 = pm_kit/facts.py 모듈 설명.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from pm_kit.facts import DEVICE_STAGES, INPUTS_MODES, PROCESS_RC_NAME
from pm_kit.reasons import PAUSE_MAX_SEC
from port_metrics import pin
from port_metrics.catalog import RUN_KINDS
from port_metrics.schema import PACINGS, FormatError

PASS_SCHEMA = "port-metrics-pass/1"
MAX_REMOTE_BYTES = 32768
RC_NOT_STARTED = 4
RC_NOT_COLLECTED = 5
SCRIPTS = Path(__file__).resolve().parent
DETACH_SH = SCRIPTS / "device" / "pm_detach.sh"
INSTALLED_GENERATOR = SCRIPTS / "make_report.py"
PROBE_TIMEOUT_SEC = 30.0
TRANSFER_TIMEOUT_SEC = 600.0
PREFLIGHT_TIMEOUT_SEC = 120.0
COLLECT_TRIES = 3
GONE_CONFIRMATIONS = 2
TEMP_SCALES = (1, 0.1, 0.01, 0.001)
DEFAULT_PAUSE_C = 45.0
DEFAULT_RESUME_C = 38.0
DEFAULT_PERIOD_SEC = 5.0
DEFAULT_POLL_SEC = 60.0
PROCESS_JOB_ID = PROCESS_RC_NAME.removesuffix(".rc")
BOOT_ID_CMD = "cat /proc/sys/kernel/random/boot_id"
CLOCK_CMD = (
    "for p in /sys/devices/system/cpu/cpufreq/policy*; do "
    'echo "$(cat "$p/scaling_max_freq") $(cat "$p/cpuinfo_max_freq")"; done'
)
IDENTITY_PROPS = ("ro.product.model", "ro.soc.model", "ro.build.version.release")
IDENTITY_CMD = (
    "; ".join(f"getprop {name}" for name in IDENTITY_PROPS)
    + "; grep Cpus_allowed_list /proc/self/status"
)
DUMPSYS_CMD = "dumpsys thermalservice"
WARMUP_HINT = "예열 패스를 `warmup: true` 계획으로 따로 실행"
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_ENV_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_HAL_TEMP_RE = re.compile(r"mValue=([0-9.]+),.*mType=2\D")

Obj = dict[str, Any]


class NotStarted(Exception):
    """패스를 시작하지 않음(종료 코드 4 — 회차가 아님)."""


@dataclass(frozen=True)
class PassPlan:
    """검증된 패스 계획(`port-metrics-pass/1`)."""

    raw: Obj
    run_id: str
    stage: str
    run_kind: str
    pacing: str | None
    nonce: str
    device_dir: str
    command: tuple[str, ...]
    env: dict[str, str]
    inputs: tuple[tuple[str, str], ...]
    inputs_path: Path
    inputs_mode: str
    push: tuple[tuple[Path, str], ...]
    pull: tuple[str, ...]
    thresholds: Path
    warmup: bool
    abba: bool
    required_outputs: tuple[str, ...]
    pause_c: float
    resume_c: float
    pause_max_sec: float
    period_sec: float
    temp_file: str | None
    temp_scale: float
    poll_sec: float
    collect_max_sec: float


@dataclass
class Session:
    """실행 1회의 상태(산출 폴더·단말 폴더·하네스 오류 기록)."""

    plan: PassPlan
    out_dir: Path
    device_pass_dir: str
    errors: list[Obj] = field(default_factory=list)

    def error(self, message: str) -> None:
        """하네스 오류 1건 기록(harness-errors.jsonl 과 stderr)."""
        self.errors.append({"t": _now_text(), "error": message})
        sys.stderr.write(f"하네스 오류: {message}\n")

    def device(self, name: str) -> str:
        """단말 패스 폴더 안 경로."""
        return f"{self.device_pass_dir}/{name}"


class Adb:
    """adb 호출부 — argv 목록으로만, 호출마다 타임아웃, stdin = /dev/null."""

    def __init__(self, executable: str, serial: str | None) -> None:
        self._prefix = [executable] if serial is None else [executable, "-s", serial]

    def run(self, args: list[str], timeout: float = PROBE_TIMEOUT_SEC) -> str | None:
        """adb 1회 호출. 성공 = stdout, 실패(종료 코드 ≠ 0·타임아웃·실행 불가) = None.

        원소 1개가 MAX_REMOTE_BYTES 를 넘으면 실행하지 않고 FormatError.
        """
        for arg in args:
            size = len(arg.encode("utf-8"))
            if size > MAX_REMOTE_BYTES:
                raise FormatError(
                    f"원격 명령 원소 {size} B > 상한 {MAX_REMOTE_BYTES} B — 실행하지 않음"
                    "(긴 값은 파일로 push)"
                )
        try:
            done = subprocess.run(
                [*self._prefix, *args],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            sys.stderr.write(f"adb 실패({args[0]}): {exc}\n")
            return None
        if done.returncode != 0:
            return None
        return done.stdout.decode("utf-8", errors="replace")

    def shell(self, command: str, timeout: float = PROBE_TIMEOUT_SEC) -> str | None:
        """원격 셸 명령 1개(문자열 원소 1개로 전달)."""
        return self.run(["shell", command], timeout)


def _now_text() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _write_json(path: Path, obj: Obj) -> None:
    """JSON 파일을 임시 파일 → rename 으로 기록."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FormatError(f"{path}: {what} 을(를) 읽지 못함({exc})") from exc


# ---------------------------------------------------------------- 계획 검증


def _thermal_problems(thermal: object) -> list[str]:
    if not isinstance(thermal, dict):
        return ["thermal: 객체여야 함"]
    out: list[str] = []
    for key in ("pause_c", "resume_c", "pause_max_sec", "period_sec"):
        if key in thermal and (not _is_number(thermal[key]) or thermal[key] < 0):
            out.append(f"thermal.{key}: 0 이상의 수여야 함")
    if "period_sec" in thermal and thermal["period_sec"] == 0:
        out.append("thermal.period_sec: 0 보다 커야 함")
    if not out and thermal.get("resume_c", DEFAULT_RESUME_C) >= thermal.get(
        "pause_c", DEFAULT_PAUSE_C
    ):
        out.append("thermal.resume_c: pause_c 보다 낮아야 함")
    source = thermal.get("source")
    if not isinstance(source, dict):
        return [*out, "thermal.source: 객체여야 함(mode = file|dumpsys)"]
    mode = source.get("mode")
    if mode == "file":
        path = source.get("path")
        if not isinstance(path, str) or not path.startswith("/") or "\n" in path:
            out.append("thermal.source.path: 단말 절대 경로여야 함")
        if not _is_number(source.get("scale")) or source["scale"] not in TEMP_SCALES:
            out.append(f"thermal.source.scale: {list(TEMP_SCALES)} 중 하나여야 함")
    elif mode != "dumpsys":
        out.append(f"thermal.source.mode: file|dumpsys 여야 함(값 {mode!r})")
    return out


def _command_problems(plan: Obj) -> list[str]:
    command = plan.get("command")
    if not isinstance(command, list) or not command:
        return ["command: 1개 이상의 문자열 목록(argv)이어야 함"]
    if not all(isinstance(arg, str) and "\n" not in arg for arg in command):
        return ["command: 원소는 줄바꿈 없는 문자열이어야 함"]
    mode = plan.get("inputs_mode")
    wanted = {"one_process": "{input_list}", "per_input": "{input}"}.get(str(mode))
    if wanted is not None and not any(wanted in arg for arg in command):
        return [
            f"command: inputs_mode {mode} 는 자리표시 {wanted} 가 있어야 함"
            "(command 는 exec 로 이어지는 단일 프로세스 — 자식을 띄우는 래퍼 금지)"
        ]
    return []


def _list_problems(plan: Obj) -> list[str]:
    out: list[str] = []
    env = plan.get("env", {})
    env_ok = isinstance(env, dict) and all(
        isinstance(k, str) and _ENV_RE.fullmatch(k) and isinstance(v, str) and "\n" not in v
        for k, v in env.items()
    )
    if not env_ok:
        out.append("env: {이름: 문자열} 객체여야 함(이름 = [A-Za-z_][A-Za-z0-9_]*)")
    push = plan.get("push", [])
    push_ok = isinstance(push, list) and all(
        isinstance(item, dict)
        and isinstance(item.get("host"), str)
        and isinstance(item.get("device"), str)
        and item["device"].startswith("/")
        for item in push
    )
    if not push_ok:
        out.append("push: [{host, device(단말 절대 경로)}] 목록이어야 함")
    for key in ("pull", "required_outputs"):
        values = plan.get(key, [])
        if not isinstance(values, list) or not all(
            isinstance(v, str) and v and "\n" not in v for v in values
        ):
            out.append(f"{key}: 줄바꿈 없는 문자열 목록이어야 함")
    return out


def plan_problems(plan: object) -> list[str]:
    """패스 계획 형식 문제 목록(빈 목록 = 정상).

    형식으로 검사할 수 없는 규칙: command 는 exec 로 이어지는 단일 프로세스여야 함 — 열 정지
    (STOP·CONT)는 그 pid 하나에만 가므로 측정 대상이 띄운 자식 프로세스는 멈추지 않음.
    """
    if not isinstance(plan, dict):
        return ["pass: 최상위는 객체여야 함"]
    if plan.get("schema") != PASS_SCHEMA:
        return [f"schema: {PASS_SCHEMA!r} 여야 함(값 {plan.get('schema')!r})"]
    required = ("run_id", "stage", "run_kind", "nonce", "device_dir", "command", "inputs")
    required += ("inputs_mode", "thresholds", "thermal", "required_outputs", "collect_max_sec")
    out = [f"{key}: 필수 키 없음" for key in required if key not in plan]
    if out:
        return out
    if not isinstance(plan["run_id"], str) or _ID_RE.fullmatch(plan["run_id"]) is None:
        out.append("run_id: [A-Za-z0-9][A-Za-z0-9._-]* 이어야 함")
    if plan["stage"] not in DEVICE_STAGES:
        out.append(f"stage: {list(DEVICE_STAGES)} 중 하나여야 함(참조 실행기는 단말 단계만)")
    if plan["run_kind"] not in RUN_KINDS:
        out.append(f"run_kind: {list(RUN_KINDS)} 중 하나여야 함")
    pacing = plan.get("pacing")
    if pacing is None and plan["run_kind"] == "perf":
        out.append("pacing: perf 패스의 필수 키")
    elif pacing is not None and pacing not in PACINGS:
        out.append(f"pacing: {list(PACINGS)} 중 하나여야 함")
    if not isinstance(plan["nonce"], str) or not plan["nonce"]:
        out.append("nonce: 문자열이어야 함")
    device_dir = plan["device_dir"]
    if not isinstance(device_dir, str) or not device_dir.startswith("/") or "\n" in device_dir:
        out.append("device_dir: 단말 절대 경로여야 함")
    if plan["inputs_mode"] not in INPUTS_MODES:
        out.append(f"inputs_mode: {list(INPUTS_MODES)} 중 하나여야 함")
    for key in ("inputs", "thresholds"):
        if not isinstance(plan[key], str) or not plan[key]:
            out.append(f"{key}: 호스트 파일 경로(문자열)여야 함")
    if not isinstance(plan.get("warmup", False), bool):
        out.append("warmup: bool 이어야 함")
    abba = plan.get("abba")
    if abba is not None and not (
        isinstance(abba, dict) and all(key in abba for key in ("block", "pair", "side"))
    ):
        out.append("abba: {block, pair, side} 객체여야 함")
    if not _is_number(plan.get("poll_sec", DEFAULT_POLL_SEC)) or plan.get("poll_sec", 1) <= 0:
        out.append("poll_sec: 0 보다 큰 수여야 함")
    if not _is_number(plan["collect_max_sec"]) or plan["collect_max_sec"] <= 0:
        out.append("collect_max_sec: 0 보다 큰 수여야 함")
    return out + _command_problems(plan) + _list_problems(plan) + _thermal_problems(plan["thermal"])


def read_inputs(path: Path) -> tuple[tuple[str, str], ...]:
    """입력 목록 파일 → (id, 입력) 목록. 1줄 = `<id>` 또는 `<id><탭><입력>`, 빈 줄 무시."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise FormatError(f"{path}: 입력 목록을 읽지 못함({exc})") from exc
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        input_id, _, value = line.partition("\t")
        if _ID_RE.fullmatch(input_id) is None:
            raise FormatError(
                f"{path}:{number}: 입력 id {input_id!r} — [A-Za-z0-9][A-Za-z0-9._-]* 이어야 함"
            )
        if input_id in seen:
            raise FormatError(f"{path}:{number}: 입력 id {input_id!r} 중복")
        seen.add(input_id)
        out.append((input_id, value or input_id))
    if not out:
        raise FormatError(f"{path}: 입력이 없음")
    return tuple(out)


def load_plan(path: Path) -> PassPlan:
    """패스 계획 파일 적재·검증. 형식 위반은 FormatError."""
    raw = _read_json(path, "패스 계획")
    problems = plan_problems(raw)
    if problems:
        shown = "\n  ".join(problems)
        raise FormatError(f"{path}: 형식 오류 {len(problems)} 건\n  {shown}")
    thermal: Obj = raw["thermal"]
    source: Obj = thermal["source"]
    inputs_path = Path(raw["inputs"])
    plan = PassPlan(
        raw=raw,
        run_id=raw["run_id"],
        stage=raw["stage"],
        run_kind=raw["run_kind"],
        pacing=raw.get("pacing"),
        nonce=raw["nonce"],
        device_dir=raw["device_dir"].rstrip("/") or "/",
        command=tuple(raw["command"]),
        env=dict(raw.get("env", {})),
        inputs=read_inputs(inputs_path),
        inputs_path=inputs_path,
        inputs_mode=raw["inputs_mode"],
        push=tuple((Path(item["host"]), item["device"]) for item in raw.get("push", [])),
        pull=tuple(raw.get("pull", [])),
        thresholds=Path(raw["thresholds"]),
        warmup=raw.get("warmup", False),
        abba=raw.get("abba") is not None,
        required_outputs=tuple(raw["required_outputs"]),
        pause_c=float(thermal.get("pause_c", DEFAULT_PAUSE_C)),
        resume_c=float(thermal.get("resume_c", DEFAULT_RESUME_C)),
        pause_max_sec=float(thermal.get("pause_max_sec", PAUSE_MAX_SEC)),
        period_sec=float(thermal.get("period_sec", DEFAULT_PERIOD_SEC)),
        temp_file=source["path"] if source["mode"] == "file" else None,
        temp_scale=float(source.get("scale", 1)),
        poll_sec=float(raw.get("poll_sec", DEFAULT_POLL_SEC)),
        collect_max_sec=float(raw["collect_max_sec"]),
    )
    for host, _ in plan.push:
        if not host.is_file():
            raise FormatError(f"{path}: push 호스트 파일 없음 {host}")
    # 계획에서 온 값이 원격 명령에 실리는 곳은 단말 경로뿐 — 발사 전에 상한을 확인(실행 0)
    remote = [plan.device_dir, *(device for _, device in plan.push), *plan.pull]
    remote += [plan.temp_file or ""]
    for value in remote:
        size = len(value.encode("utf-8")) + len(plan.run_id) + 256
        if size > MAX_REMOTE_BYTES:
            raise FormatError(
                f"{path}: 원격 명령 원소가 상한 {MAX_REMOTE_BYTES} B 를 넘음"
                f"(단말 경로 {len(value.encode('utf-8'))} B) — 실행하지 않음"
            )
    return plan


# ---------------------------------------------------------------- 단말 파일 준비


def _fill(template: str, values: dict[str, str]) -> str:
    out = template
    for key, value in values.items():
        out = out.replace("{" + key + "}", value)
    return out


def job_lines(plan: PassPlan, device_pass_dir: str) -> list[str]:
    """단말 셸이 실행할 작업 줄(`<id> <셸 인용된 명령>`). one_process = 1줄."""
    common = {"out": f"{device_pass_dir}/out", "input_list": f"{device_pass_dir}/inputs.list"}
    prefix = ["env", *(f"{k}={v}" for k, v in plan.env.items())] if plan.env else []
    jobs: list[tuple[str, dict[str, str]]]
    if plan.inputs_mode == "one_process":
        jobs = [(PROCESS_JOB_ID, common)]
    else:
        jobs = [(i, common | {"input": value, "id": i}) for i, value in plan.inputs]
    out: list[str] = []
    for job_id, values in jobs:
        argv = [*prefix, *(_fill(arg, values) for arg in plan.command)]
        out.append(f"{job_id} {shlex.join(argv)}")
    return out


def required_paths(plan: PassPlan, device_pass_dir: str) -> dict[str, str]:
    """필수 출력의 단말 경로 → 입력 id(`{id}`·`{input}`·`{out}` 자리표시)."""
    out: dict[str, str] = {}
    for input_id, value in plan.inputs:
        values = {"id": input_id, "input": value, "out": f"{device_pass_dir}/out"}
        for template in plan.required_outputs:
            out[_fill(template, values)] = input_id
    return out


def launch_command(plan: PassPlan, device_pass_dir: str) -> str:
    """감독 셸 발사 원격 명령(길이는 입력 수와 무관 — 목록은 파일로 push)."""
    args = ["sh", f"{device_pass_dir}/pm_detach.sh", "launch", "--dir", device_pass_dir]
    args += ["--jobs", f"{device_pass_dir}/jobs.txt", "--period", f"{plan.period_sec:g}"]
    args += ["--pause-c", f"{plan.pause_c:g}", "--resume-c", f"{plan.resume_c:g}"]
    args += ["--pause-max", f"{plan.pause_max_sec:g}"]
    if plan.temp_file is None:
        args.append("--temp-dumpsys")
    else:
        args += ["--temp-file", plan.temp_file, "--temp-scale", f"{plan.temp_scale:g}"]
    return shlex.join(args)


def stage_files(session: Session) -> list[tuple[Path, str]]:
    """단말에 올릴 파일을 산출 폴더 `push/` 에 만들고 (호스트, 단말) 목록 반환."""
    plan = session.plan
    staging = session.out_dir / "push"
    staging.mkdir(exist_ok=True)
    (staging / "jobs.txt").write_text(
        "".join(line + "\n" for line in job_lines(plan, session.device_pass_dir)),
        encoding="utf-8",
    )
    (staging / "inputs.list").write_bytes(plan.inputs_path.read_bytes())
    (staging / "required.list").write_text(
        "".join(p + "\n" for p in required_paths(plan, session.device_pass_dir)),
        encoding="utf-8",
    )
    (staging / "pm_detach.sh").write_bytes(DETACH_SH.read_bytes())
    names = ("pm_detach.sh", "jobs.txt", "inputs.list", "required.list")
    return [(staging / name, session.device(name)) for name in names] + list(plan.push)


# ---------------------------------------------------------------- 단계별 실행


def run_preflight(plan: PassPlan, generator: Path, out_dir: Path) -> Obj:
    """① preflight(생성기 하위 프로세스). 불통과 = NotStarted, 형식 오류 = FormatError."""
    command = [sys.executable, str(generator), "preflight", "--thresholds", str(plan.thresholds)]
    done = subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=PREFLIGHT_TIMEOUT_SEC,
        check=False,
    )
    try:
        report: Obj = json.loads(done.stdout)
    except json.JSONDecodeError:
        report = {}
    if report:
        _write_json(out_dir / "preflight.json", report)
    shown = "; ".join(
        f"[{p.get('check')}] {p.get('message')}" for p in report.get("problems", [])
    ) or done.stderr.strip()
    if done.returncode == 1:
        raise NotStarted(f"preflight 불통과 — {shown}")
    if done.returncode == 2:
        raise FormatError(f"preflight 형식 오류 — {shown}")
    if done.returncode != 0 or not report:
        raise RuntimeError(f"preflight 종료 코드 {done.returncode}: {done.stderr.strip()}")
    return report


def collect_identity(adb: Adb, session: Session, preflight: Obj) -> Obj:
    """② 단말 신원 수집 + 파일 push·단말 sha256 대조. adb 실패 = NotStarted."""
    plan = session.plan
    if adb.run(["get-state"]) is None:
        raise NotStarted("adb get-state 실패 — 단말 연결 없음")
    lines = (adb.shell(IDENTITY_CMD) or "").splitlines()
    if len(lines) != len(IDENTITY_PROPS) + 1:
        raise NotStarted("단말 신원 수집 실패(getprop·Cpus_allowed_list)")
    if adb.shell(f"mkdir -p {shlex.quote(session.device_pass_dir)}") is None:
        raise NotStarted(f"단말 폴더 생성 실패 {session.device_pass_dir}")
    pushed: list[Obj] = []
    for host, device in stage_files(session):
        if adb.run(["push", str(host), device], TRANSFER_TIMEOUT_SEC) is None:
            raise NotStarted(f"push 실패 {host} → {device}")
        remote = (adb.shell(f"sha256sum {shlex.quote(device)}") or "").split()
        if not remote:
            raise NotStarted(f"단말 sha256sum 실패 {device}")
        local = _sha256(host)
        if remote[0] != local:
            raise FormatError(
                f"push sha256 불일치 {device}: 단말 {remote[0][:12]} ≠ 호스트 {local[:12]}"
            )
        pushed.append({"host": str(host), "device": device, "sha256": local})
    return {
        "run_id": plan.run_id,
        "nonce": plan.nonce,
        "device_model": lines[0].strip(),
        "soc": lines[1].strip(),
        "android": lines[2].strip(),
        "cpus_allowed": lines[3].partition(":")[2].strip(),
        "thresholds_path": str(plan.thresholds.resolve()),
        "thresholds_sha256": _sha256(plan.thresholds),
        "generator_sha256": preflight.get("generator_sha256"),
        "git_sha": preflight.get("git_sha"),
        "device_pass_dir": session.device_pass_dir,
        "pushed": pushed,
    }


def ensure_not_busy(adb: Adb, session: Session) -> None:
    """발사 전 확인: device_dir 아래에 아직 도는 앞 패스가 있으면 NotStarted.

    회수하지 못하고 끝낸 앞 패스(rc 5)의 측정 대상이 살아 있는 채로 다음 패스를 겹쳐 띄우지 않음.
    """
    command = shlex.join(
        ["sh", session.device("pm_detach.sh"), "busy", "--root", session.plan.device_dir]
    )
    lines = (adb.shell(command) or "").splitlines()
    if not lines or not lines[-1].startswith("pm-busy-checked "):
        raise NotStarted("앞 패스 생존 확인 실패(단말 busy 응답 없음)")
    alive = [line.removeprefix("pm-busy ") for line in lines[:-1]]
    if alive:
        raise NotStarted(f"앞 패스가 아직 도는 중 — 끝난 뒤 시작: {', '.join(alive)}")


def warn_thermal_overrides(plan: PassPlan) -> None:
    """열 정지 값이 기본과 다르면 stderr 에 알림(값은 pass.json 에 그대로 남음)."""
    given = {"pause_c": plan.pause_c, "resume_c": plan.resume_c}
    given["pause_max_sec"] = plan.pause_max_sec
    default = {"pause_c": DEFAULT_PAUSE_C, "resume_c": DEFAULT_RESUME_C}
    default["pause_max_sec"] = PAUSE_MAX_SEC
    changed = [f"{k} {v:g}(기본 {default[k]:g})" for k, v in given.items() if v != default[k]]
    if changed:
        sys.stderr.write(f"경고: 열 정지 값이 기본값과 다름 — {', '.join(changed)}\n")


def parse_hal_battery(text: str) -> float | None:
    """`dumpsys thermalservice` 의 HAL 실시간 절에서 배터리(mType=2) 온도. 없으면 None."""
    inside = False
    for line in text.splitlines():
        if line.startswith("Current temperatures from HAL:"):
            inside = True
        elif inside and line[:1].isupper() and line.rstrip().endswith(":"):
            break
        elif inside:
            found = _HAL_TEMP_RE.search(line)
            if found is not None:
                return float(found.group(1))
    return None


def read_battery_c(adb: Adb, plan: PassPlan) -> float | None:
    """배터리 온도(degC) 실시간 값 — 회차 중 감독과 같은 원천. 판독 실패 = None."""
    if plan.temp_file is None:
        text = adb.shell(DUMPSYS_CMD)
        return None if text is None else parse_hal_battery(text)
    text = adb.shell(f"cat {shlex.quote(plan.temp_file)}")
    try:
        return None if text is None else round(float(text.strip()) * plan.temp_scale, 3)
    except ValueError:
        return None


def read_clock_restored(adb: Adb) -> bool:
    """전 cpufreq policy 의 scaling_max_freq == cpuinfo_max_freq. 판독 실패 = False."""
    rows = [line.split() for line in (adb.shell(CLOCK_CMD) or "").splitlines() if line.strip()]
    return bool(rows) and all(
        len(row) == 2 and row[0].isdigit() and row[0] == row[1] for row in rows
    )


def judge_start(adb: Adb, plan: PassPlan, validity: Obj) -> Obj:
    """③ 시작 판정. 통과 = {battery_c, clock_restored, wait_sec}, 불충족 = NotStarted.

    배터리 ≤ 상한 ∧ 클럭 복구까지 poll_sec 간격으로 wait_max_sec 동안 폴링. ABBA 패스(예열
    아님)가 하한 미만이면 기다리지 않고 즉시 NotStarted(열원 없이 기다려도 오르지 않음).
    """
    max_c = float(validity["start_battery_max_c"])
    wait_max = float(validity["wait_max_sec"])
    min_c = validity.get("abba_start_battery_min_c")
    lower_bound = plan.abba and not plan.warmup and min_c is not None
    began = time.monotonic()
    while True:
        battery = read_battery_c(adb, plan)
        clock = read_clock_restored(adb)
        waited = round(time.monotonic() - began, 3)
        if battery is not None and lower_bound and battery < float(min_c):
            raise NotStarted(
                f"ABBA 시작 배터리 {battery} < 하한 {min_c} degC — {WARMUP_HINT}"
            )
        if battery is not None and battery <= max_c and clock:
            return {"battery_c": battery, "clock_restored": True, "wait_sec": waited}
        if waited + plan.poll_sec > wait_max:
            raise NotStarted(
                f"시작 조건 불충족(대기 {waited} s, 상한 {wait_max:g} s) — 배터리 {battery} degC"
                f"(상한 {max_c}), 클럭 복구 {clock}"
            )
        time.sleep(plan.poll_sec)


def read_boot_id(adb: Adb) -> str | None:
    """단말 boot_id. 판독 실패 = None."""
    text = (adb.shell(BOOT_ID_CMD) or "").strip()
    return text or None


def poll_until_end(adb: Adb, session: Session, boot_start: str) -> tuple[str, str | None]:
    """⑥ 폴링. (끝난 까닭 done|gone|reboot|timeout, 그때 읽은 boot_id) 반환.

    종료 조건 = 완료 표지 / boot_id 변화 / 감독 소멸 연속 2회 확인(+ 회수 상한 초과).
    adb 실패(끊김)는 판독 실패로 보고 계속 폴링 — 측정 대상은 단말에서 분리돼 돎.
    """
    plan = session.plan
    status_cmd = shlex.join(
        ["sh", session.device("pm_detach.sh"), "status", "--dir", session.device_pass_dir]
    )
    began = time.monotonic()
    gone = 0
    while True:
        boot = read_boot_id(adb)
        if boot is not None and boot != boot_start:
            return "reboot", boot
        words = (adb.shell(status_cmd) or "").split()
        state = words[1] if len(words) == 2 and words[0] == "pm-status" else None
        if state == "done":
            return "done", boot
        gone = gone + 1 if state == "gone" else 0
        if gone >= GONE_CONFIRMATIONS:
            return "gone", boot
        if time.monotonic() - began > plan.collect_max_sec:
            return "timeout", boot
        time.sleep(plan.poll_sec)


def _retry(session: Session, call: Any) -> Any:
    """회수 단계 adb 호출을 COLLECT_TRIES 번까지 시도(끊김 직후 복구 대비). 실패 = None."""
    for attempt in range(COLLECT_TRIES):
        result = call()
        if result is not None:
            return result
        if attempt + 1 < COLLECT_TRIES:
            time.sleep(session.plan.poll_sec)
    return None


def pull_outputs(adb: Adb, session: Session) -> bool:
    """⑧ 단말 패스 폴더를 `device/` 로 받아 exit·stdout·stderr·thermal.jsonl 을 제자리에 둠."""
    out_dir = session.out_dir
    pulled = out_dir / "device"
    done = _retry(
        session,
        lambda: adb.run(["pull", session.device_pass_dir, str(pulled)], TRANSFER_TIMEOUT_SEC),
    )
    if done is None:
        session.error(f"단말 폴더 회수 실패 {session.device_pass_dir}")
        return False
    # adb 판본에 따라 대상 폴더 안에 한 겹 더 생김
    nested = pulled / Path(session.device_pass_dir).name
    root = nested if nested.is_dir() else pulled
    for name in ("exit", "stdout", "stderr", "thermal.jsonl"):
        if (root / name).exists():
            (root / name).replace(out_dir / name)
    if not (out_dir / "thermal.jsonl").is_file():
        session.error("thermal.jsonl 회수 실패")
    ok = True
    for index, device_path in enumerate(session.plan.pull):
        source = _fill(device_path, {"out": session.device("out")})
        target = out_dir / "pull" / f"{index}-{Path(source).name}"
        target.parent.mkdir(exist_ok=True)

        def one(source: str = source, target: Path = target) -> str | None:
            return adb.run(["pull", source, str(target)], TRANSFER_TIMEOUT_SEC)

        if _retry(session, one) is None:
            session.error(f"pull 실패 {source}")
            ok = False
    return ok


def check_outputs(adb: Adb, session: Session) -> tuple[bool, list[str]]:
    """필수 출력 존재를 단말에서 확인. (확인 여부, 출력이 없는 입력 id 목록) 반환."""
    paths = required_paths(session.plan, session.device_pass_dir)
    if not paths:
        return False, []
    command = shlex.join(
        ["sh", session.device("pm_detach.sh"), "check", "--list", session.device("required.list")]
    )

    def one() -> list[str] | None:
        lines = (adb.shell(command) or "").splitlines()
        if not lines or lines[-1] != f"pm-checked {len(paths)}":
            return None
        return [line.removeprefix("pm-missing ") for line in lines[:-1]]

    missing = _retry(session, one)
    if missing is None:
        session.error("필수 출력 확인 실패(단말 check 응답 없음)")
        return False, []
    ids = {paths[path] for path in missing if path in paths}
    return True, [input_id for input_id, _ in session.plan.inputs if input_id in ids]


def missing_exit_files(session: Session) -> list[str]:
    """종료 코드 파일이 회수되지 않은 작업 id."""
    plan = session.plan
    one_process = plan.inputs_mode == "one_process"
    ids = [PROCESS_JOB_ID] if one_process else [input_id for input_id, _ in plan.inputs]
    return [i for i in ids if not (session.out_dir / "exit" / f"{i}.rc").is_file()]


def dry_run(plan: PassPlan, out: Path) -> int:
    """계획만 출력(adb·preflight 호출 없음, 파일 기록 없음)."""
    device_pass_dir = f"{plan.device_dir}/{plan.run_id}-ATTEMPT"
    jobs = job_lines(plan, device_pass_dir)
    summary: Obj = {
        "run_id": plan.run_id,
        "out_dir": str(out / plan.run_id),
        "device_pass_dir": device_pass_dir,
        "inputs": len(plan.inputs),
        "inputs_mode": plan.inputs_mode,
        "jobs": len(jobs),
        "first_job": jobs[0][:400],
        "push": [device for _, device in plan.push],
        "launch": launch_command(plan, device_pass_dir),
        "required_outputs": len(required_paths(plan, device_pass_dir)),
        "warmup": plan.warmup,
    }
    sys.stdout.write(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    return 0


def _prepare_out_dir(out: Path, run_id: str) -> Path:
    """산출 폴더 준비. 이미 발사된 패스(start.json 있음)는 덮어쓰지 않음."""
    out_dir = out / run_id
    if (out_dir / "start.json").exists():
        raise FormatError(
            f"{out_dir}: 이미 발사된 패스의 산출 폴더 — 덮어쓰지 않음(새 run_id 또는 새 --out)"
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    # 시작하지 않은 앞 시도(rc 4)의 표지는 이번 시도 결과와 섞이지 않게 지움(준비 파일은 덮어씀)
    (out_dir / "not-started.json").unlink(missing_ok=True)
    return out_dir


def run_pass(args: argparse.Namespace) -> int:
    """패스 1개 실행. 종료 코드 반환."""
    plan = load_plan(Path(args.plan))
    if args.dry_run:
        return dry_run(plan, Path(args.out))
    out_dir = _prepare_out_dir(Path(args.out), plan.run_id)
    attempt = f"{plan.run_id}-{time.strftime('%Y%m%dT%H%M%S', time.gmtime())}-{os.getpid()}"
    session = Session(plan, out_dir, f"{plan.device_dir}/{attempt}")
    try:
        return _run_started(args, session)
    except NotStarted as exc:
        _write_json(out_dir / "not-started.json", {"t": _now_text(), "reason": str(exc)})
        sys.stderr.write(f"시작 안 함(rc {RC_NOT_STARTED}): {exc}\n")
        return RC_NOT_STARTED


def _generator_path(args: argparse.Namespace, plan: PassPlan) -> Path:
    if args.generator is not None:
        return Path(args.generator)
    copy = pin.copy_dir_for(plan.thresholds) / "scripts" / "make_report.py"
    return copy if copy.is_file() else INSTALLED_GENERATOR


def _run_started(args: argparse.Namespace, session: Session) -> int:
    plan, out_dir = session.plan, session.out_dir
    _write_json(out_dir / "pass.json", plan.raw)
    warn_thermal_overrides(plan)
    preflight = run_preflight(plan, _generator_path(args, plan), out_dir)
    thresholds: Obj = _read_json(plan.thresholds, "동결 파일")
    adb = Adb(args.adb, args.serial)
    identity = collect_identity(adb, session, preflight)
    if args.serial is not None:
        identity["serial"] = args.serial
    _write_json(out_dir / "identity.json", identity)
    ensure_not_busy(adb, session)
    start = judge_start(adb, plan, thresholds["validity"])
    boot_start = read_boot_id(adb)
    if boot_start is None:
        raise NotStarted("boot_id 판독 실패")
    start |= {
        "warmup": plan.warmup,
        "boot_id": boot_start,
        "input_ids": [input_id for input_id, _ in plan.inputs],
        "started_at": _now_text(),
        "device_pass_dir": session.device_pass_dir,
    }
    # 발사 전에 기록 — 이 파일이 있으면 그 패스는 발사된 것으로 봄
    _write_json(out_dir / "start.json", start)

    launched = adb.shell(launch_command(plan, session.device_pass_dir)) or ""
    if not launched.startswith("pm-launch "):
        session.error("발사 응답 없음(pm-launch) — 감독 셸 상태를 폴링으로 확인")
    reason, boot_end = poll_until_end(adb, session, boot_start)
    if reason != "reboot":
        boot_end = _retry(session, lambda: read_boot_id(adb))
    if reason == "reboot":
        session.error(f"boot_id 변화 {boot_start} → {boot_end}(도중 재부팅)")
    elif reason == "gone":
        session.error(f"감독 셸 소멸 연속 {GONE_CONFIRMATIONS}회 확인 — 완료 표지 없음")
    elif reason == "timeout":
        session.error(f"회수 상한 {plan.collect_max_sec:g} s 초과 — 완료 표지 없음")
    pulled = pull_outputs(adb, session)
    lost = missing_exit_files(session)
    if lost and reason == "done":
        session.error(f"종료 코드 미회수 {len(lost)}건({', '.join(lost[:5])})")
    checked, missing = (False, [])
    if reason == "done" and not lost:
        checked, missing = check_outputs(adb, session)
    complete = reason == "done" and pulled and not lost and boot_end == boot_start
    complete = complete and (checked or not plan.required_outputs)
    if reason == "done" and boot_end != boot_start:
        session.error(f"끝 boot_id 미획득·불일치({boot_start} → {boot_end})")
    end: Obj = {
        "boot_id_start": boot_start,
        "boot_id_end": boot_end,
        "ended_at": _now_text(),
        "end_reason": reason,
        "outputs_checked": checked,
        "outputs_missing": missing,
        "runner_rc": 0 if complete else RC_NOT_COLLECTED,
    }
    if session.errors:
        (out_dir / "harness-errors.jsonl").write_text(
            "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in session.errors),
            encoding="utf-8",
        )
    _write_json(out_dir / "end.json", end)
    return 0 if complete else RC_NOT_COLLECTED


def build_parser() -> argparse.ArgumentParser:
    """CLI 인자 정의."""
    parser = argparse.ArgumentParser(description="port-metrics 참조 단말 실행기")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("pass", help="패스 1개 실행·회수")
    one.add_argument("--plan", required=True, help="port-metrics-pass/1 계획 파일")
    one.add_argument("--out", required=True, help="산출 상위 폴더(git 무시 경로)")
    one.add_argument("--serial", default=None, help="단말 serial(adb -s)")
    one.add_argument("--adb", default="adb", help="adb 실행 파일")
    one.add_argument(
        "--generator",
        default=None,
        help="preflight 를 돌릴 make_report.py(기본 = 동결 파일 옆 사본, 없으면 설치본)",
    )
    one.add_argument("--dry-run", action="store_true", help="계획만 출력(adb 호출 없음)")
    one.set_defaults(func=run_pass)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI 진입점. 종료 코드 반환."""
    args = build_parser().parse_args(argv)
    try:
        code: int = args.func(args)
        return code
    except FormatError as exc:
        sys.stderr.write(f"형식 오류: {exc}\n")
        return 2
    except Exception:  # 예상 밖 예외는 종료 코드 3 으로 구분
        traceback.print_exc()
        return 3


if __name__ == "__main__":
    sys.exit(main())
