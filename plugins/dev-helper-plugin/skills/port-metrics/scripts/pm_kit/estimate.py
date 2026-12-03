"""캠페인 계획(`port-metrics-campaign/1`) → 시간 추정·필요한 하네스 기능·ABBA 순서.

순수 함수만(파일 읽기·출력은 pm_plan.py). 추정은 계획 단계의 비용 안내이며 판정과 무관.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pm_kit.facts import DEVICE_STAGES
from port_metrics.catalog import RUN_KINDS
from port_metrics.schema import ABBA_MIN_PAIRS, PACINGS

CAMPAIGN_SCHEMA = "port-metrics-campaign/1"
# 보정값이 없을 때의 가정(출력에 `미보정 추정` 과 함께 밝힘)
DEFAULT_RTF_MAX = 1.0
DEFAULT_LOAD_SEC = 0.0
DEFAULT_COOLDOWN_SEC: dict[str, float] = {"max": 600.0, "realtime": 0.0}
DEFAULT_WARMUP_PER_BLOCK = (0, 0)
DEFAULT_WARMUP_SEC = 0.0

Obj = Mapping[str, Any]


class PlanError(ValueError):
    """캠페인 계획 형식 오류(종료 코드 2)."""


@dataclass(frozen=True)
class Range:
    """하한~상한(초)."""

    low: float
    high: float

    def __add__(self, other: Range) -> Range:
        return Range(self.low + other.low, self.high + other.high)

    def scaled(self, factor: float) -> Range:
        """두 끝에 factor 를 곱한 구간."""
        return Range(self.low * factor, self.high * factor)


@dataclass(frozen=True)
class PassEstimate:
    """계획 패스 1줄의 추정. run_sec = 1회(로드 포함), cooldown_sec = 냉각 합계."""

    id: str
    stage: str
    run_kind: str
    pacing: str
    manifest: str
    judged: bool
    device: bool
    runs: int
    run_sec: float
    cooldown_sec: float
    warmup_low_sec: float
    warmup_high_sec: float
    low_sec: float
    high_sec: float


@dataclass(frozen=True)
class Estimate:
    """캠페인 추정. judged·aux·device = 단말(S4·S5) 시간, host_sec = S1~S3 합계."""

    campaign: str
    calibrated: bool
    assumptions: tuple[str, ...]
    rows: tuple[PassEstimate, ...]
    judged: Range
    aux: Range
    device: Range
    host_sec: float
    margin_pct: float
    device_with_margin: Range


@dataclass(frozen=True)
class Feature:
    """필요한 하네스 기능 1건.

    key = 기능 식별 이름, section = measurement-control.md 절, runner = 참조 실행기 충족도.
    """

    key: str
    section: str
    title: str
    why: str
    runner: str


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def abba_order(pairs: int) -> list[str]:
    """쌍 수 → 실행 순서 A B B A A B …(홀수 번째 쌍 = A B, 짝수 번째 쌍 = B A)."""
    if not _is_count(pairs) or pairs < ABBA_MIN_PAIRS:
        raise ValueError(f"ABBA 쌍 수 {pairs!r} — {ABBA_MIN_PAIRS} 이상의 정수여야 함")
    out: list[str] = []
    for index in range(pairs):
        out += ["A", "B"] if index % 2 == 0 else ["B", "A"]
    return out


def _calibrated(plan: Obj) -> bool:
    calibration = plan.get("calibration")
    if not isinstance(calibration, Mapping):
        return False
    source = calibration.get("source")
    return isinstance(source, str) and source != ""


def _calibration_problems(plan: Obj) -> list[str]:
    calibration = plan.get("calibration")
    if calibration is None:
        return []
    if not isinstance(calibration, Mapping):
        return ["calibration: 객체여야 함"]
    out: list[str] = []
    source = calibration.get("source")
    if source is not None and (not isinstance(source, str) or not source):
        out.append("calibration.source: 문자열 또는 null 이어야 함")
    for key in ("rtf_max", "cooldown_sec"):
        table = calibration.get(key, {})
        if not isinstance(table, Mapping):
            out.append(f"calibration.{key}: 객체여야 함")
            continue
        out += [
            f"calibration.{key}.{name}: 0 이상의 수여야 함"
            for name, value in table.items()
            if not _is_number(value) or value < 0
        ]
    for key in ("load_sec", "warmup_sec"):
        value = calibration.get(key, 0)
        if not _is_number(value) or value < 0:
            out.append(f"calibration.{key}: 0 이상의 수여야 함")
    span = calibration.get("warmup_per_block", list(DEFAULT_WARMUP_PER_BLOCK))
    span_ok = (
        isinstance(span, list)
        and len(span) == 2
        and all(_is_count(v) and v >= 0 for v in span)
        and span[0] <= span[1]
    )
    if not span_ok:
        out.append("calibration.warmup_per_block: [하한, 상한] 0 이상의 정수 2개여야 함")
    return out


def _manifest_problems(plan: Obj, audio: bool) -> list[str]:
    manifests = plan.get("manifests")
    if not isinstance(manifests, Mapping):
        return ["manifests: 객체여야 함"]
    out: list[str] = []
    for name, manifest in manifests.items():
        if not isinstance(manifest, Mapping):
            out.append(f"manifests.{name}: 객체여야 함")
            continue
        seconds = manifest.get("audio_sec")
        if audio and (not _is_number(seconds) or seconds <= 0):
            out.append(f"manifests.{name}.audio_sec: 0 보다 큰 수여야 함(오디오 입력)")
    return out


def _abba_problems(abba: object, where: str, frozen_pairs: object) -> list[str]:
    if not isinstance(abba, Mapping):
        return [f"{where}.abba: 객체여야 함"]
    out: list[str] = []
    if not isinstance(abba.get("block"), str) or not abba.get("block"):
        out.append(f"{where}.abba.block: 문자열이어야 함")
    pairs = abba.get("pairs")
    if not _is_count(pairs) or pairs < ABBA_MIN_PAIRS:
        out.append(f"{where}.abba.pairs: {ABBA_MIN_PAIRS} 이상의 정수여야 함(값 {pairs!r})")
    elif frozen_pairs is not None and pairs != frozen_pairs:
        out.append(
            f"{where}.abba.pairs {pairs} ≠ 동결 validity.abba_pairs {frozen_pairs}"
        )
    if "noise" in abba and not isinstance(abba["noise"], bool):
        out.append(f"{where}.abba.noise: bool 이어야 함")
    return out


def _pass_problems(item: object, where: str, plan: Obj, thresholds: Obj) -> list[str]:
    if not isinstance(item, Mapping):
        return [f"{where}: 객체여야 함"]
    required = ("id", "stage", "run_kind", "manifest", "repeat", "judged")
    out = [f"{where}.{key}: 필수 키 없음" for key in required if key not in item]
    if out:
        return out
    scope: Obj = thresholds.get("scope") or {}
    validity: Obj = thresholds.get("validity") or {}
    if not isinstance(item["id"], str) or not item["id"]:
        out.append(f"{where}.id: 문자열이어야 함")
    if item["stage"] not in (scope.get("stages") or []):
        out.append(f"{where}.stage: {item['stage']!r} 가 동결 scope.stages 밖")
    if item["run_kind"] not in RUN_KINDS:
        out.append(f"{where}.run_kind: {list(RUN_KINDS)} 중 하나여야 함")
    manifests = plan.get("manifests")
    if not isinstance(manifests, Mapping) or item["manifest"] not in manifests:
        out.append(f"{where}.manifest: 미지 manifest {item['manifest']!r}")
    if not _is_count(item["repeat"]) or item["repeat"] < 1:
        out.append(f"{where}.repeat: 1 이상의 정수여야 함")
    if not isinstance(item["judged"], bool):
        out.append(f"{where}.judged: bool 이어야 함")
    pacing = item.get("pacing")
    if pacing is None and item["run_kind"] == "perf":
        out.append(f"{where}.pacing: perf 패스의 필수 키")
    elif pacing is not None and pacing not in PACINGS:
        out.append(f"{where}.pacing: {list(PACINGS)} 중 하나여야 함")
    if "abba" in item:
        out += _abba_problems(item["abba"], where, validity.get("abba_pairs"))
    wall = item.get("wall_sec_est")
    if scope.get("input_kind") != "audio" and wall is None:
        out.append(f"{where}.wall_sec_est: 비오디오 입력의 필수 키(패스 1회 예상 시간, 초)")
    elif wall is not None and (not _is_number(wall) or wall <= 0):
        out.append(f"{where}.wall_sec_est: 0 보다 큰 수여야 함")
    return out


def plan_problems(plan: object, thresholds: Obj) -> list[str]:
    """캠페인 계획 형식 문제 목록(빈 목록 = 정상). thresholds = 동결(또는 초안) 객체."""
    if not isinstance(plan, Mapping):
        return ["campaign: 최상위는 객체여야 함"]
    if plan.get("schema") != CAMPAIGN_SCHEMA:
        return [f"schema: {CAMPAIGN_SCHEMA!r} 여야 함(값 {plan.get('schema')!r})"]
    out = [
        f"{key}: 필수 키 없음"
        for key in ("campaign", "manifests", "passes")
        if key not in plan
    ]
    if out:
        return out
    scope: Obj = thresholds.get("scope") or {}
    if not isinstance(plan["campaign"], str) or not plan["campaign"]:
        out.append("campaign: 문자열이어야 함")
    out += _manifest_problems(plan, scope.get("input_kind") == "audio")
    out += _calibration_problems(plan)
    margin = plan.get("incident_margin_pct", 0)
    if not _is_number(margin) or margin < 0:
        out.append("incident_margin_pct: 0 이상의 수여야 함")
    passes = plan["passes"]
    if not isinstance(passes, list) or not passes:
        return [*out, "passes: 1개 이상의 목록이어야 함"]
    for index, item in enumerate(passes):
        out += _pass_problems(item, f"passes[{index}]", plan, thresholds)
    ids = [item.get("id") for item in passes if isinstance(item, Mapping)]
    out += [f"passes: id {name!r} 중복" for name in sorted({i for i in ids if ids.count(i) > 1})]
    return out


@dataclass(frozen=True)
class _Calibration:
    rtf_max: Mapping[str, float]
    load_sec: float
    cooldown_sec: Mapping[str, float]
    warmup_per_block: tuple[int, int]
    warmup_sec: float


def _load_calibration(plan: Obj) -> _Calibration:
    given: Obj = plan.get("calibration") or {}
    span = given.get("warmup_per_block", DEFAULT_WARMUP_PER_BLOCK)
    return _Calibration(
        rtf_max=dict(given.get("rtf_max", {})),
        load_sec=float(given.get("load_sec", DEFAULT_LOAD_SEC)),
        cooldown_sec=DEFAULT_COOLDOWN_SEC | dict(given.get("cooldown_sec", {})),
        warmup_per_block=(int(span[0]), int(span[1])),
        warmup_sec=float(given.get("warmup_sec", DEFAULT_WARMUP_SEC)),
    )


def _assumptions(plan: Obj, audio: bool) -> tuple[str, ...]:
    """계획에 없어 기본값으로 채운 보정 항목(출력에 밝힘)."""
    given: Obj = plan.get("calibration") or {}
    passes = plan["passes"]
    out: list[str] = []
    rtf = given.get("rtf_max", {})
    stages = sorted(
        {p["stage"] for p in passes if p.get("pacing", "max") == "max" and p["stage"] not in rtf}
    )
    if audio and stages:
        out.append(f"rtf_max({', '.join(stages)}) = {DEFAULT_RTF_MAX:g} 가정")
    if "load_sec" not in given:
        out.append(f"load_sec = {DEFAULT_LOAD_SEC:g} 가정")
    device_max = any(
        p["stage"] in DEVICE_STAGES and p.get("pacing", "max") == "max" for p in passes
    )
    if device_max and "max" not in given.get("cooldown_sec", {}):
        out.append(f"cooldown_sec.max = {DEFAULT_COOLDOWN_SEC['max']:g} 가정")
    has_block = any("abba" in p and p["stage"] in DEVICE_STAGES for p in passes)
    if has_block and ("warmup_per_block" not in given or "warmup_sec" not in given):
        out.append("예열(warmup_per_block·warmup_sec) = 0 가정")
    return tuple(out)


def _run_sec(item: Obj, plan: Obj, audio: bool, calibration: _Calibration) -> float:
    """패스 1회 시간(로드 포함)."""
    if not audio:
        return float(item["wall_sec_est"]) + calibration.load_sec
    audio_sec = float(plan["manifests"][item["manifest"]]["audio_sec"])
    if item.get("pacing", "max") == "realtime":
        return audio_sec + calibration.load_sec
    rtf = float(calibration.rtf_max.get(item["stage"], DEFAULT_RTF_MAX))
    return audio_sec * rtf + calibration.load_sec


def estimate(plan: Obj, scope: Obj) -> Estimate:
    """캠페인 계획 → 패스별·합계 시간 추정. 형식 문제는 PlanError.

    패스 1회 = 실시간 audio_sec / 최대 속도 audio_sec × rtf_max[stage] / 비오디오 wall_sec_est,
    각 + load_sec. 실행 횟수 = repeat(ABBA 는 쌍 수 × 2 × repeat). 단말 패스는 실행마다
    cooldown_sec[pacing] 을 더하고, ABBA 블록마다 예열 warmup_per_block × warmup_sec(하한~상한).
    S1~S3 은 host_sec 에만 합산(냉각·예열 없음).
    """
    problems = plan_problems(plan, {"scope": scope})
    if problems:
        raise PlanError("; ".join(problems))
    audio = scope.get("input_kind") == "audio"
    calibration = _load_calibration(plan)
    rows: list[PassEstimate] = []
    warmed: set[str] = set()
    for item in plan["passes"]:
        device = item["stage"] in DEVICE_STAGES
        pacing = item.get("pacing") or "max"
        abba = item.get("abba")
        runs = item["repeat"] * (abba["pairs"] * 2 if abba else 1)
        run_sec = _run_sec(item, plan, audio, calibration)
        cooldown = runs * calibration.cooldown_sec[pacing] if device else 0.0
        warm_low = warm_high = 0.0
        if device and abba and abba["block"] not in warmed:
            warmed.add(abba["block"])
            warm_low = calibration.warmup_per_block[0] * calibration.warmup_sec
            warm_high = calibration.warmup_per_block[1] * calibration.warmup_sec
        base = runs * run_sec + cooldown
        rows.append(
            PassEstimate(
                id=item["id"],
                stage=item["stage"],
                run_kind=item["run_kind"],
                pacing=pacing,
                manifest=item["manifest"],
                judged=item["judged"],
                device=device,
                runs=runs,
                run_sec=run_sec,
                cooldown_sec=cooldown,
                warmup_low_sec=warm_low,
                warmup_high_sec=warm_high,
                low_sec=base + warm_low,
                high_sec=base + warm_high,
            )
        )

    def total(judged: bool) -> Range:
        chosen = [row for row in rows if row.device and row.judged is judged]
        return Range(sum(r.low_sec for r in chosen), sum(r.high_sec for r in chosen))

    judged_total, aux_total = total(True), total(False)
    device_total = judged_total + aux_total
    margin = float(plan.get("incident_margin_pct", 0))
    return Estimate(
        campaign=plan["campaign"],
        calibrated=_calibrated(plan),
        assumptions=_assumptions(plan, audio),
        rows=tuple(rows),
        judged=judged_total,
        aux=aux_total,
        device=device_total,
        host_sec=sum(row.low_sec for row in rows if not row.device),
        margin_pct=margin,
        device_with_margin=device_total.scaled(1 + margin / 100),
    )


def required_features(plan: Obj, thresholds: Obj) -> list[Feature]:
    """계획이 요구하는 하네스 기능(measurement-control.md 절 번호 순).

    S4·S5 패스 → §1·§2·§10 / ABBA → §3 / sampler 회차 → §4 / thresholds `remeasure` → §8 /
    streaming ∧ 실시간 패스 → §9. 단말 패스가 없으면 빈 목록.
    """
    passes = [p for p in plan["passes"] if p["stage"] in DEVICE_STAGES]
    if not passes:
        return []
    scope: Obj = thresholds.get("scope") or {}
    out = [
        Feature("identity", "§1", "측정 신원 수집", "S4·S5 패스", "충족(identity.json)"),
        Feature("thermal", "§2", "단말 열 통제(시작 판정·회차 중 정지/재개)", "S4·S5 패스", "충족"),
    ]
    if any("abba" in p for p in passes):
        out.append(
            Feature(
                "abba",
                "§3",
                "같은 세션 ABBA(순서·시작 대역·예열)",
                "ABBA 블록",
                "일부(시작 대역·예열 표시 — 순서 진행은 래퍼가 abba_order() 로)",
            )
        )
    if any(p["run_kind"] == "sampler" for p in passes):
        out.append(
            Feature("sampler_split", "§4", "perf ↔ sampler 회차 분리·nonce 결속", "sampler 회차", "없음(프로젝트 구현)")
        )
    if "remeasure" in thresholds:
        out.append(
            Feature(
                "remeasure",
                "§8",
                "재측정 사유 도출·대체 회차 기록",
                "thresholds remeasure 동결",
                "일부(pm_kit.reasons 로 도출 — 조립은 프로젝트)",
            )
        )
    streaming = "streaming" in (scope.get("model_types") or [])
    if streaming and any(p.get("pacing") == "realtime" for p in passes):
        out.append(
            Feature("realtime_t0", "§9", "실시간 투입 lag 기준 시각(t0)", "streaming ∧ 실시간 패스", "없음(프로젝트 어댑터)")
        )
    out.append(
        Feature("detach", "§10", "분리 실행·종료 코드 회수·boot_id 기록", "S4·S5 패스", "충족")
    )
    return out
