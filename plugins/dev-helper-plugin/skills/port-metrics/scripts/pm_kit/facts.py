"""패스 1개의 사실(PassFacts) — 참조 실행기 산출 폴더에서 읽음.

산출 폴더 `<out>/<run_id>/` 에서 읽는 파일과 키(이 밖의 키는 읽지 않음):

- `pass.json`(필수): `run_id`(폴더 이름과 같아야 함)·`stage`·`run_kind`·`inputs_mode`
  (`one_process`|`per_input`), 선택 `pacing`·`nonce`·`abba`{`block`, `pair`, `side`}.
  `stage`·`run_kind`·`pacing` 값은 생성기 허용 목록 안이어야 함. `abba.pair` 는 정수·문자열
  어느 쪽이든 문자열로 읽음
- `start.json`(필수, 발사 전에 기록): `battery_c`·`clock_restored`·`wait_sec`·`warmup`·
  `boot_id`(미획득 = null)·`input_ids`(입력 id 목록, 1개 이상 — 미회수 입력을 가리는 기준)
- `end.json`(필수): `boot_id_end`(미획득 = null)·`outputs_checked`(bool)·`outputs_missing`
  (필수 출력이 없는 입력 id 목록). 실행기는 패스 계획 `required_outputs`(입력별 경로 틀 목록,
  `{id}` 자리표시)의 존재를 단말에서 확인해 `outputs_missing` 을 쓰고, `required_outputs` 가
  빈 목록이면 `outputs_checked: false`(이때 `outputs_missing` 은 빈 목록이어야 함)
- `exit/<입력 id>.rc`(`per_input`) 또는 `exit/_process.rc`(`one_process`): 종료 코드 정수 1개.
  파일 없음 = 미회수. 128 초과 = 신호 종료(셸 관례 128 + 신호 번호)
- `thermal.jsonl`: `{t_uptime, event: pause|resume|cap|error, temp_c}`. `error` 사건(온도
  판독 실패)이 있거나, 파일이 없고 `harness-errors.jsonl` 에 기록이 있으면(회수 실패) 열 기록
  불완전(`thermal_gaps`)으로 읽음. 파일도 오류 기록도 없으면 오류. `cap` 사건(정지 누계가
  계획의 상한을 넘어 재개 — 그 뒤로는 정지시키지 않음)이 하나라도 있으면 `pause_capped`
- `harness-errors.jsonl`(선택): 1줄 1객체. 파일 없음 = 오류 기록 0건

sampler 품질(`sampler`)은 산출 폴더에 없음 — samples 를 읽는 프로젝트 어댑터가
`dataclasses.replace(facts, sampler=SamplerFacts(...))` 로 채움.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from port_metrics.catalog import RUN_KINDS, STAGES
from port_metrics.schema import PACINGS

DEVICE_STAGES = ("S4", "S5")
INPUTS_MODES = ("one_process", "per_input")
PROCESS_RC_NAME = "_process.rc"
SIGNAL_EXIT_BASE = 128
_THERMAL_EVENTS = ("pause", "resume", "cap", "error")

Obj = dict[str, Any]


class FactsError(ValueError):
    """산출 폴더가 형식에 맞지 않음(없는 파일·키를 기본값으로 채우지 않음)."""


@dataclass(frozen=True)
class StartFacts:
    """시작 판정 시점 기록."""

    battery_c: float
    clock_restored: bool
    wait_sec: float


@dataclass(frozen=True)
class Pause:
    """열 정지 1건(단말 uptime 초). end 가 None = 재개 기록 없음."""

    start: float
    end: float | None

    @property
    def sec(self) -> float | None:
        """정지 길이(초). 재개 기록이 없으면 None."""
        return None if self.end is None else self.end - self.start


@dataclass(frozen=True)
class InputFacts:
    """입력 1건. exit_code None = 종료 코드 미회수."""

    id: str
    exit_code: int | None
    signaled: bool
    outputs_ok: bool


@dataclass(frozen=True)
class SamplerFacts:
    """sampler 회차 품질(표본 수·최대 간격 ÷ 명목 주기)."""

    n: int
    max_gap_ratio: float | None


@dataclass(frozen=True)
class AbbaFacts:
    """ABBA 블록 안 자리."""

    block: str
    pair: str
    side: str


@dataclass(frozen=True)
class PassFacts:
    """패스 1개의 사실. 사유 도출(reasons)의 유일한 입력.

    inputs_mode 가 one_process 면 종료 코드는 process_exit_code 하나이고 전 입력에 적용됨
    (inputs[].exit_code 는 쓰지 않음). start 는 호스트 단계(S1~S3)에서만 None 가능.
    thermal_gaps = 열 기록이 불완전한 까닭(빈 튜플 = 온전) — 정지가 없었다고 볼 수 없음.
    outputs_checked False = 필수 출력 존재를 확인하지 않음(inputs[].outputs_ok 는 뜻 없음).
    pause_capped True = 정지 상한에 도달해 그 뒤로 열 보호(정지)가 꺼진 채 돈 패스.
    """

    run_id: str
    stage: str
    run_kind: str
    pacing: str | None
    warmup: bool
    start: StartFacts | None
    pauses: tuple[Pause, ...]
    inputs: tuple[InputFacts, ...]
    harness_errors: tuple[str, ...]
    boot_id_start: str | None
    boot_id_end: str | None
    sampler: SamplerFacts | None = None
    abba: AbbaFacts | None = None
    nonce: str | None = None
    inputs_mode: str = "per_input"
    process_exit_code: int | None = None
    thermal_gaps: tuple[str, ...] = ()
    outputs_checked: bool = True
    pause_capped: bool = False


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise FactsError(f"{path}: 읽지 못함({exc})") from exc


def _read_object(path: Path) -> Obj:
    try:
        obj = json.loads(_read_text(path))
    except json.JSONDecodeError as exc:
        raise FactsError(f"{path}: JSON 파싱 오류({exc})") from exc
    if not isinstance(obj, dict):
        raise FactsError(f"{path}: 최상위는 객체여야 함")
    return obj


def _read_rows(path: Path) -> list[Obj]:
    rows: list[Obj] = []
    for number, line in enumerate(_read_text(path).splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise FactsError(f"{path}:{number}: JSON 파싱 오류({exc})") from exc
        if not isinstance(row, dict):
            raise FactsError(f"{path}:{number}: 행은 객체여야 함")
        rows.append(row)
    return rows


def _need(obj: Obj, key: str, kind: str, path: Path) -> Any:
    """필수 키 값. kind = str|bool|number|list|str? (? = null 허용)."""
    if key not in obj:
        raise FactsError(f"{path}: 필수 키 {key} 없음")
    value = obj[key]
    if kind.endswith("?") and value is None:
        return None
    checks = {
        "str": isinstance(value, str) and value != "",
        "bool": isinstance(value, bool),
        "number": _is_number(value),
        "list": isinstance(value, list),
    }
    if not checks[kind.rstrip("?")]:
        raise FactsError(f"{path}: {key} 는 {kind} 이어야 함(값 {value!r})")
    return value


def _input_ids(start: Obj, path: Path) -> list[str]:
    ids = _need(start, "input_ids", "list", path)
    if not ids:
        raise FactsError(f"{path}: input_ids 가 빈 목록")
    seen: set[str] = set()
    for item in ids:
        bad_name = not isinstance(item, str) or not item or "/" in item
        if bad_name or item.startswith((".", "_")):
            raise FactsError(
                f"{path}: input_ids 원소 {item!r} — 파일 이름으로 쓸 수 있는 문자열이어야 함"
                "('/' 없음, '.'·'_' 로 시작하지 않음)"
            )
        if item in seen:
            raise FactsError(f"{path}: input_ids 에 {item!r} 중복")
        seen.add(item)
    return list(ids)


def _exit_code(path: Path) -> int | None:
    """종료 코드 파일 값. 파일 없음 = None(미회수), 정수가 아니면 오류."""
    if not path.is_file():
        return None
    text = _read_text(path).strip()
    try:
        code = int(text)
    except ValueError as exc:
        raise FactsError(f"{path}: 종료 코드가 정수가 아님({text!r})") from exc
    if code < 0:
        raise FactsError(f"{path}: 종료 코드가 음수({code})")
    return code


def _pauses(rows: list[Obj], path: Path) -> tuple[Pause, ...]:
    """thermal.jsonl 사건 → 정지 구간. cap = 상한 초과로 재개(구간을 닫음)."""
    out: list[Pause] = []
    opened: float | None = None
    for number, row in enumerate(rows, start=1):
        where = Path(f"{path}:{number}")
        event = row.get("event")
        if event not in _THERMAL_EVENTS:
            raise FactsError(f"{where}: 미지 event {event!r}")
        if event == "error":
            continue
        at = float(_need(row, "t_uptime", "number", where))
        if event == "pause":
            if opened is not None:
                raise FactsError(f"{where}: 재개 없이 pause 가 이어짐")
            opened = at
        elif opened is not None:
            if at < opened:
                raise FactsError(f"{where}: t_uptime 이 pause 보다 앞섬")
            out.append(Pause(start=opened, end=at))
            opened = None
        elif event == "resume":
            raise FactsError(f"{where}: pause 없는 resume")
    if opened is not None:
        out.append(Pause(start=opened, end=None))
    return tuple(out)


def _abba(value: object, path: Path) -> AbbaFacts | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise FactsError(f"{path}: abba 는 객체여야 함")
    block = _need(value, "block", "str", path)
    side = _need(value, "side", "str", path)
    pair = value.get("pair")
    if isinstance(pair, bool) or not isinstance(pair, (int, str)) or pair == "":
        raise FactsError(f"{path}: abba.pair 는 정수 또는 문자열이어야 함")
    return AbbaFacts(block=block, pair=str(pair), side=side)


def _optional_str(obj: Obj, key: str, path: Path) -> str | None:
    value = obj.get(key)
    if value is not None and (not isinstance(value, str) or not value):
        raise FactsError(f"{path}: {key} 는 문자열이어야 함(값 {value!r})")
    return value


def _one_of(obj: Obj, key: str, allowed: tuple[str, ...], path: Path, optional: bool) -> Any:
    """허용 목록 안의 문자열 값(optional 이면 없음·null = None)."""
    value = obj.get(key) if optional else _need(obj, key, "str", path)
    if value is None and optional:
        return None
    if value not in allowed:
        raise FactsError(f"{path}: {key} {value!r} — {list(allowed)} 중 하나여야 함")
    return value


def _thermal_gaps(rows: list[Obj] | None) -> tuple[str, ...]:
    """열 기록이 불완전한 까닭(rows None = thermal.jsonl 미회수)."""
    if rows is None:
        return ("thermal.jsonl 미회수",)
    failed = sum(row.get("event") == "error" for row in rows)
    return (f"온도 판독 실패 {failed}건",) if failed else ()


def from_pass_dir(pass_dir: Path) -> PassFacts:
    """참조 실행기 산출 폴더 1개 → PassFacts. 형식 위반은 FactsError."""
    pass_dir = Path(pass_dir)
    plan_path, start_path, end_path = (
        pass_dir / name for name in ("pass.json", "start.json", "end.json")
    )
    for path in (plan_path, start_path, end_path):
        if not path.is_file():
            raise FactsError(f"{path}: 필수 파일 없음")
    plan, start, end = (_read_object(p) for p in (plan_path, start_path, end_path))

    run_id = _need(plan, "run_id", "str", plan_path)
    if run_id != pass_dir.resolve().name:
        raise FactsError(f"{plan_path}: run_id {run_id!r} ≠ 폴더 이름 {pass_dir.resolve().name!r}")
    mode = _need(plan, "inputs_mode", "str", plan_path)
    if mode not in INPUTS_MODES:
        raise FactsError(f"{plan_path}: 미지 inputs_mode {mode!r}")

    errors_path = pass_dir / "harness-errors.jsonl"
    errors = _read_rows(errors_path) if errors_path.is_file() else []
    thermal_path = pass_dir / "thermal.jsonl"
    pauses: tuple[Pause, ...] = ()
    capped = False
    if thermal_path.is_file():
        thermal_rows = _read_rows(thermal_path)
        pauses = _pauses(thermal_rows, thermal_path)
        gaps = _thermal_gaps(thermal_rows)
        capped = any(row.get("event") == "cap" for row in thermal_rows)
    elif errors:
        gaps = _thermal_gaps(None)
    else:
        raise FactsError(
            f"{thermal_path}: 필수 파일 없음(회수 실패라면 harness-errors.jsonl 에 기록이 있어야 함)"
        )

    ids = _input_ids(start, start_path)
    checked = _need(end, "outputs_checked", "bool", end_path)
    missing = _need(end, "outputs_missing", "list", end_path)
    if missing and not checked:
        raise FactsError(f"{end_path}: outputs_checked 가 false 인데 outputs_missing 이 비지 않음")
    unknown = [item for item in missing if item not in ids]
    if unknown:
        raise FactsError(f"{end_path}: outputs_missing 에 input_ids 밖 id {unknown!r}")
    exit_dir = pass_dir / "exit"
    per_input = mode == "per_input"
    inputs: list[InputFacts] = []
    for input_id in ids:
        code = _exit_code(exit_dir / f"{input_id}.rc") if per_input else None
        signaled = code is not None and code > SIGNAL_EXIT_BASE
        inputs.append(InputFacts(input_id, code, signaled, input_id not in missing))

    return PassFacts(
        run_id=run_id,
        stage=_one_of(plan, "stage", STAGES, plan_path, optional=False),
        run_kind=_one_of(plan, "run_kind", RUN_KINDS, plan_path, optional=False),
        pacing=_one_of(plan, "pacing", PACINGS, plan_path, optional=True),
        warmup=_need(start, "warmup", "bool", start_path),
        start=StartFacts(
            battery_c=_need(start, "battery_c", "number", start_path),
            clock_restored=_need(start, "clock_restored", "bool", start_path),
            wait_sec=_need(start, "wait_sec", "number", start_path),
        ),
        pauses=pauses,
        inputs=tuple(inputs),
        harness_errors=tuple(
            json.dumps(row, ensure_ascii=False, sort_keys=True) for row in errors
        ),
        boot_id_start=_need(start, "boot_id", "str?", start_path),
        boot_id_end=_need(end, "boot_id_end", "str?", end_path),
        abba=_abba(plan.get("abba"), plan_path),
        nonce=_optional_str(plan, "nonce", plan_path),
        inputs_mode=mode,
        process_exit_code=None if per_input else _exit_code(exit_dir / PROCESS_RC_NAME),
        thermal_gaps=gaps,
        outputs_checked=checked,
        pause_capped=capped,
    )
