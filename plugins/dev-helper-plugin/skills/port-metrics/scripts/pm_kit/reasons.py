"""닫힌 사유 코드 도출 — 사실(PassFacts)과 동결 한도(validity)만 사용.

판정 도구가 아님: 패스를 재측정·제외할 근거 코드를 원자료에서 기계적으로 도출할 뿐이고,
pass/fail 은 생성기가 냄. 조건식은 여기 고정이며 프로젝트는 `enabled_codes`
(thresholds `remeasure.codes`)로 부분집합만 고름.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pm_kit.facts import DEVICE_STAGES, PassFacts
from port_metrics.schema import EXCLUDED_EXTRA_CODES, REMEASURE_CODES

TARGET_FAIL = "target_fail"
WARMUP = "warmup"
DEPENDENT = "D"
# 프로젝트가 켜고 끌 수 있는 재측정 코드(기본 = 전부) — 목록 정본은 생성기 스키마
DEFAULT_CODES = REMEASURE_CODES
# 끌 수 없는 코드(재측정 사유가 아닌 기록용)
ALWAYS_CODES = (TARGET_FAIL, WARMUP)
PRIORITY = (*ALWAYS_CODES, *DEFAULT_CODES)
# D 를 전파시키는 원인 코드
_PROPAGATING = ("R1", "R2", "R3", "R4", "R5")
_BASELINE_STAGE = "S1"
# 열 정지 합계 상한(초) — 정본 상수(참조 실행기의 pause_max_sec 기본값도 이 값을 씀)
PAUSE_MAX_SEC = 1800.0

if sorted(ALWAYS_CODES) != sorted(EXCLUDED_EXTRA_CODES) or DEPENDENT not in DEFAULT_CODES:
    raise ImportError("pm_kit.reasons 의 사유 코드가 port_metrics.schema 목록과 어긋남")


@dataclass(frozen=True)
class InputClasses:
    """입력 분류(입력 id). uncollected = 회수 못함(R5 후보)."""

    ok: tuple[str, ...]
    failed: tuple[str, ...]
    uncollected: tuple[str, ...]


@dataclass(frozen=True)
class Derivation:
    """패스 1개의 도출 결과. code None = 사유 없음(재측정 금지)."""

    code: str | None
    also: tuple[str, ...]
    evidence: tuple[str, ...]


def _boot_unchanged(facts: PassFacts) -> bool:
    return facts.boot_id_start is not None and facts.boot_id_start == facts.boot_id_end


def classify_inputs(facts: PassFacts) -> InputClasses:
    """입력을 정상·실패·회수 못함으로 분류.

    실패 = 종료 코드 ≠ 0·신호 종료 / 종료 코드 0 인데 필수 출력 누락(출력 존재를 확인한
    패스만 — outputs_checked) / 미회수인데 하네스 오류 기록 없음. 회수 못함 = 미회수 ∧ 하네스 오류 기록 있음 ∧ boot_id 시작 == 끝(변화·미획득이면
    실패로 셈). one_process 패스는 프로세스 종료 코드를 전 입력에 적용.
    """
    one_process = facts.inputs_mode == "one_process"
    recoverable = bool(facts.harness_errors) and _boot_unchanged(facts)
    ok: list[str] = []
    failed: list[str] = []
    uncollected: list[str] = []
    for item in facts.inputs:
        code = facts.process_exit_code if one_process else item.exit_code
        signaled = not one_process and item.signaled
        output_missing = facts.outputs_checked and not item.outputs_ok
        if code is None:
            (uncollected if recoverable else failed).append(item.id)
        elif code != 0 or signaled or output_missing:
            failed.append(item.id)
        else:
            ok.append(item.id)
    return InputClasses(tuple(ok), tuple(failed), tuple(uncollected))


def _limit(validity: Mapping[str, Any], key: str) -> float:
    value = validity.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"validity.{key}: 수여야 함(값 {value!r})")
    return float(value)


def _enabled(enabled_codes: Iterable[str] | None) -> frozenset[str]:
    if enabled_codes is None:
        return frozenset(PRIORITY)
    codes = list(enabled_codes)
    unknown = [code for code in codes if code not in DEFAULT_CODES]
    if unknown:
        raise ValueError(f"미지 사유 코드 {unknown!r}(허용 {list(DEFAULT_CODES)})")
    return frozenset(codes) | frozenset(ALWAYS_CODES)


def _shown(ids: Sequence[str], limit: int = 5) -> str:
    head = ", ".join(ids[:limit])
    return head if len(ids) <= limit else f"{head} 외 {len(ids) - limit}건"


def _input_conditions(facts: PassFacts) -> dict[str, list[str]]:
    """target_fail·R5·R6 조건(입력 분류 기반)."""
    out: dict[str, list[str]] = {}
    classes = classify_inputs(facts)
    if classes.failed:
        # S1 기준 실행체의 실패는 측정 대상의 실패가 아님 → R6(재실행 사유)
        code = "R6" if facts.stage == _BASELINE_STAGE else TARGET_FAIL
        out[code] = [f"실패 입력 {len(classes.failed)}건({_shown(classes.failed)})"]
    elif classes.uncollected:
        out["R5"] = [
            f"종료 코드 미회수 입력 {len(classes.uncollected)}건({_shown(classes.uncollected)})"
            f" ∧ 하네스 오류 기록 {len(facts.harness_errors)}건 ∧ boot_id 동일"
        ]
    return out


def _start_conditions(
    facts: PassFacts, validity: Mapping[str, Any]
) -> dict[str, list[str]]:
    """warmup·R1·R2 조건(시작 기록 기반)."""
    out: dict[str, list[str]] = {}
    start = facts.start
    device = facts.stage in DEVICE_STAGES
    if start is None:
        if device or facts.warmup or facts.abba is not None:
            raise ValueError(f"{facts.run_id}: 시작 기록(start) 없음 — 시작 조건을 도출할 수 없음")
        return out
    min_c = (
        _limit(validity, "abba_start_battery_min_c")
        if "abba_start_battery_min_c" in validity
        else None
    )
    below = min_c is not None and start.battery_c < min_c
    if facts.warmup:
        # 시작 전에 예열로 표시한 패스는 측정 회차가 아님 — 대역과 무관하게 warmup
        if min_c is None:
            band = "ABBA 하한 미동결(abba_start_battery_min_c 없음)"
        elif below:
            band = f"시작 배터리 {start.battery_c} < 하한 {min_c} degC"
        else:
            band = f"시작 배터리 {start.battery_c} ≥ 하한 {min_c} degC(하한 미만 아님)"
        out[WARMUP] = [f"예열 패스(시작 전 기록) — {band}"]
    elif below and facts.abba is not None:
        out["R2"] = [f"ABBA 시작 배터리 {start.battery_c} < 하한 {min_c} degC"]
    if device:
        max_c = _limit(validity, "start_battery_max_c")
        max_wait = _limit(validity, "wait_max_sec")
        found: list[str] = []
        if start.battery_c > max_c:
            found.append(f"시작 배터리 {start.battery_c} > 상한 {max_c} degC")
        if start.clock_restored is not True:
            found.append("상한 클럭 미복구")
        if start.wait_sec > max_wait:
            found.append(f"시작 대기 {start.wait_sec} s > 상한 {max_wait:g} s")
        if found:
            out["R1"] = found
    return out


def _pause_conditions(
    facts: PassFacts, validity: Mapping[str, Any]
) -> dict[str, list[str]]:
    """R3·R4 조건(열 정지 기록 기반, 단말 단계만)."""
    out: dict[str, list[str]] = {}
    if facts.stage not in DEVICE_STAGES:
        return out
    cap = PAUSE_MAX_SEC
    closed = [pause.sec for pause in facts.pauses if pause.sec is not None]
    total = sum(closed)
    unclosed = len(facts.pauses) - len(closed)
    found: list[str] = []
    if total > cap:
        found.append(f"열 정지 합계 {total:g} s > 상한 {cap:g} s")
    # 길이를 알 수 없는 정지·빠진 기록을 상한 이내로 치지 않음
    if unclosed:
        found.append(f"재개 기록 없는 열 정지 {unclosed}건(합계 산정 불가, 닫힌 합계 {total:g} s)")
    if facts.pause_capped:
        # 계획의 상한이 PAUSE_MAX_SEC 보다 작아도 놓치지 않음 — 상한 뒤 구간은 열 통제 밖
        found.append("정지 상한 도달 — 이후 열 보호 꺼짐")
    found += [f"열 기록 불완전({gap})" for gap in facts.thermal_gaps]
    if found:
        out["R3"] = found
    if facts.pacing == "realtime" and facts.pauses:
        out["R4"] = [f"실시간 패스의 열 정지 {len(facts.pauses)}건"]
    return out


def _sampler_conditions(
    facts: PassFacts, validity: Mapping[str, Any]
) -> dict[str, list[str]]:
    """R7 조건(sampler 회차만)."""
    if facts.run_kind != "sampler":
        return {}
    if facts.sampler is None:
        raise ValueError(f"{facts.run_id}: sampler 회차인데 품질 사실(sampler) 없음")
    min_n = _limit(validity, "sampler_min_n")
    max_gap = _limit(validity, "sampler_max_gap_ratio")
    found: list[str] = []
    if facts.sampler.n < min_n:
        found.append(f"표본 수 {facts.sampler.n} < {min_n:g}")
    if facts.sampler.max_gap_ratio is None:
        found.append("표본 간격 비 계산 불가")
    elif facts.sampler.max_gap_ratio > max_gap:
        found.append(f"표본 최대 간격 비 {facts.sampler.max_gap_ratio:g} > {max_gap:g}")
    return {"R7": found} if found else {}


def _build(
    conditions: Mapping[str, list[str]], enabled: frozenset[str], notes: Sequence[str]
) -> Derivation:
    codes = [code for code in PRIORITY if code in conditions and code in enabled]
    evidence = [f"{code}: {text}" for code in codes for text in conditions[code]]
    return Derivation(codes[0] if codes else None, tuple(codes[1:]), (*evidence, *notes))


def _notes(facts: PassFacts) -> list[str]:
    """코드와 무관하게 밝혀야 하는 사실(도출 근거의 한계)."""
    if facts.outputs_checked:
        return []
    return ["참고: 필수 출력 존재 미확인(outputs_checked=false) — 출력 누락은 분류하지 않음"]


def _own_conditions(
    facts: PassFacts, validity: Mapping[str, Any]
) -> dict[str, list[str]]:
    out = _input_conditions(facts)
    out.update(_start_conditions(facts, validity))
    out.update(_pause_conditions(facts, validity))
    out.update(_sampler_conditions(facts, validity))
    return out


def derive(
    facts: PassFacts,
    validity: Mapping[str, Any],
    enabled_codes: Iterable[str] | None = None,
) -> Derivation:
    """패스 1개의 사유 코드(D 제외 — 다른 패스가 필요한 D 는 derive_all).

    우선순위 target_fail > warmup > R1 > … > R7 로 하나를 code 에, 나머지 성립 코드는 also 에.
    enabled_codes 에 없는 코드는 내지 않음(target_fail·warmup 은 항상 냄). 한도는 validity 만
    사용(열 정지 상한만 상수 PAUSE_MAX_SEC). 시작 전 예열 표시가 있으면 대역과 무관하게 warmup,
    열 기록이 불완전하거나 정지 상한에 도달(cap 사건)했으면 R3. evidence 끝에는 코드와 무관한 「참고:」 줄이 붙을 수 있음.
    """
    return _build(_own_conditions(facts, validity), _enabled(enabled_codes), _notes(facts))


def _dependencies(
    item: PassFacts, passes: Sequence[PassFacts], own: Mapping[str, Derivation]
) -> list[str]:
    """item 이 종속되는 원인 패스의 근거 줄(D)."""
    out: list[str] = []
    for other in passes:
        if other.run_id == item.run_id or own[other.run_id].code not in _PROPAGATING:
            continue
        code = own[other.run_id].code
        same_pair = (
            item.abba is not None
            and other.abba is not None
            and (item.abba.block, item.abba.pair) == (other.abba.block, other.abba.pair)
        )
        bound_perf = (
            item.run_kind == "sampler"
            and other.run_kind == "perf"
            and item.nonce is not None
            and item.nonce == other.nonce
        )
        if same_pair:
            out.append(f"D({other.run_id}): ABBA 같은 쌍 상대가 {code}")
        elif bound_perf:
            out.append(f"D({other.run_id}): 결속 perf 가 {code}")
    return out


def derive_all(
    passes: Sequence[PassFacts],
    validity: Mapping[str, Any],
    enabled_codes: Iterable[str] | None = None,
) -> dict[str, Derivation]:
    """패스 묶음의 사유 코드(run_id → 결과). 종속 코드 D 전파 포함.

    D = (가) ABBA 같은 블록·같은 쌍의 상대가 R1~R5 (나) 같은 nonce 의 perf 가 R1~R5 인 sampler.
    원인은 상대의 대표 코드(code)만 보며, D 는 다시 전파되지 않음.
    """
    codes = None if enabled_codes is None else list(enabled_codes)
    enabled = _enabled(codes)
    ids = [item.run_id for item in passes]
    repeated = sorted({run_id for run_id in ids if ids.count(run_id) > 1})
    if repeated:
        raise ValueError(f"run_id 중복 {repeated!r}")
    own = {item.run_id: derive(item, validity, codes) for item in passes}
    if DEPENDENT not in enabled:
        return own
    out: dict[str, Derivation] = {}
    for item in passes:
        mine = own[item.run_id]
        found = _dependencies(item, passes, own)
        if not found:
            out[item.run_id] = mine
        elif mine.code is None:
            out[item.run_id] = Derivation(DEPENDENT, (), tuple(found))
        else:
            out[item.run_id] = Derivation(
                mine.code, (*mine.also, DEPENDENT), (*mine.evidence, *found)
            )
    return out
