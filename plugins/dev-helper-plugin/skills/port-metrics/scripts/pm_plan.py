#!/usr/bin/env python3
"""port-metrics 계획 도구 CLI(파일 I/O·출력 전담) — 비용 추정·A↔A 쌍 수 사전 산정.

판정 도구가 아님(pass/fail 은 make_report.py 만 냄).
종료 코드: 0 = 산출 / 1 = noise 의 허용폭 부족 / 2 = 형식 오류 / 3 = 예외.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import traceback
from pathlib import Path
from typing import Any

from pm_kit import estimate as est
from pm_kit import noise as nz
from port_metrics import pin, schema
from port_metrics.catalog import load_catalog
from port_metrics.schema import FormatError

SKILL_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = SKILL_ROOT / "assets" / "catalog.json"
HOUR_SEC = 3600.0

Obj = dict[str, Any]


def _read_text(path: Path) -> str:
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise FormatError(f"{path}: 입력 파일을 읽지 못함({exc})") from exc


def _fail_if(problems: list[str], path: Path) -> None:
    if problems:
        shown = "\n  ".join(problems[:50])
        raise FormatError(f"{path}: 형식 오류 {len(problems)} 건\n  {shown}")


def _thresholds_path(args: argparse.Namespace) -> Path:
    """--thresholds·--campaign 또는 프로젝트 기본 위치(make_report.py 와 같은 해석)."""
    if args.thresholds is not None:
        return Path(args.thresholds)
    if args.campaign is not None:
        return pin.campaign_thresholds(args.campaign)
    return pin.resolve_thresholds()


def _load_thresholds(path: Path) -> Obj:
    """동결 파일 또는 동결 전 초안 적재·형식 검증(읽기만 — 생성기 결속은 대조하지 않음)."""
    try:
        catalog = load_catalog(CATALOG_PATH)
    except (OSError, ValueError) as exc:
        raise FormatError(f"{CATALOG_PATH}: {exc}") from exc
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise FormatError(f"{path}: 입력 파일을 읽지 못함({exc})") from exc
    try:
        obj = schema.parse_json(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise FormatError(f"{path}: UTF-8 이 아님({exc})") from exc
    except FormatError as exc:
        raise FormatError(f"{path}: {exc}") from exc
    _fail_if(schema.validate_thresholds(obj, catalog), path)
    assert isinstance(obj, dict)
    sha = hashlib.sha256(raw).hexdigest()
    sys.stderr.write(f"임계 파일: {path.resolve()} (sha256 {sha[:12]})\n")
    return obj


def _emit(text: str, output: str | None) -> None:
    if output is None or output == "-":
        sys.stdout.write(text)
    else:
        Path(output).write_text(text, encoding="utf-8")


def _hours(seconds: float) -> str:
    return f"{seconds / HOUR_SEC:.2f}"


def _span(low: float, high: float, unit: str = " h") -> str:
    """하한~상한 시간 표기(같으면 값 하나)."""
    if _hours(low) == _hours(high):
        return f"{_hours(low)}{unit}"
    return f"{_hours(low)}~{_hours(high)}{unit}"


def _range(value: est.Range) -> str:
    return _span(value.low, value.high)


def _pass_table(rows: list[est.PassEstimate], device: bool) -> list[str]:
    head = "| 패스 | 단계 | 회차 | pacing | 입력 | 판정 | 실행 횟수 | 1회(s) |"
    rule = "|---|---|---|---|---|---|---|---|"
    if device:
        head += " 냉각 합(s) | 예열(s) |"
        rule += "---|---|"
    out = [head + " 합계(h) |", rule + "---|"]
    for row in rows:
        cells = [row.id, row.stage, row.run_kind, row.pacing, row.manifest]
        cells += ["대상" if row.judged else "보조", str(row.runs), f"{row.run_sec:g}"]
        if device:
            warmup = f"{row.warmup_low_sec:g}~{row.warmup_high_sec:g}"
            cells += [f"{row.cooldown_sec:g}", warmup]
        cells.append(_span(row.low_sec, row.high_sec, ""))
        out.append("| " + " | ".join(cells) + " |")
    return out


def render_estimate(model: est.Estimate, features: list[est.Feature]) -> str:
    """추정 결과 markdown(단말 시간 추정·필요한 하네스 기능·위험)."""
    factor = 1 + model.margin_pct / 100
    lines = [f"# port-metrics 캠페인 비용 추정 — {model.campaign}", ""]
    if not model.calibrated:
        lines += ["> **미보정 추정** — 실측 보정값(`calibration.source`) 없음. 오차가 큼", ""]
    if model.assumptions:
        lines += [f"- 계획에 없어 기본값으로 둔 항목: {' · '.join(model.assumptions)}", ""]
    lines += ["## 단말 시간 추정", ""]
    device_rows = [row for row in model.rows if row.device]
    host_rows = [row for row in model.rows if not row.device]
    if device_rows:
        lines += [*_pass_table(device_rows, device=True), ""]
    margin_head = f"사고 여유 {model.margin_pct:g} % 포함(h)"
    lines += [f"| 합계 | 하한~상한(h) | {margin_head} |", "|---|---|---|"]
    totals = (("판정 대상", model.judged), ("보조(판정 밖)", model.aux), ("단말 전체", model.device))
    for name, value in totals:
        with_margin = _span(value.low * factor, value.high * factor, "")
        lines.append(f"| {name} | {_span(value.low, value.high, '')} | {with_margin} |")
    lines.append("")
    if host_rows:
        lines += [
            f"- 호스트(S1~S3) 합계 {_hours(model.host_sec)} h — 단말 합계에 넣지 않음",
            "",
            *_pass_table(host_rows, device=False),
            "",
        ]
    lines += ["## 필요한 하네스 기능", ""]
    if features:
        lines += ["| measurement-control.md | 기능 | 필요한 이유 | 참조 실행기(`pm_run.py pass`) |"]
        lines += ["|---|---|---|---|"]
        lines += [f"| {f.section} | {f.title} | {f.why} | {f.runner} |" for f in features]
    else:
        lines.append("- 단말(S4·S5) 패스 없음 — 단말 하네스 기능 불필요")
    lines += ["", "## 위험", ""]
    lines += [
        "- 무효 1건(`git_dirty`·동결 sha 불일치 등) = 캠페인 전체 재측정 — 추가 비용 = 위 전체 합계 "
        f"{_range(model.device)}(사고 여유 포함 {_range(model.device_with_margin)})",
        "- 패스 시작 전마다 `make_report.py preflight` rc 0 확인, 측정 중 진행 기록은 git 무시 파일에만",
    ]
    if not model.calibrated:
        lines.append(
            "- 미보정: 본 측정 전 보정 단계(대표 패스 1~2개 + 예열 1회 소규모 열 실측)로 "
            "`rtf_max`·`cooldown_sec`·`warmup_*` 를 채우고 `calibration.source` 기입 뒤 재실행"
        )
    return "\n".join(lines) + "\n"


def cmd_estimate(args: argparse.Namespace) -> int:
    """캠페인 계획의 시간 추정·기능 목록·위험 출력."""
    plan_path = Path(args.plan)
    try:
        plan = schema.parse_json(_read_text(plan_path))
    except FormatError as exc:
        raise FormatError(f"{plan_path}: {exc}") from exc
    thresholds = _load_thresholds(_thresholds_path(args))
    _fail_if(est.plan_problems(plan, thresholds), plan_path)
    assert isinstance(plan, dict)
    try:
        model = est.estimate(plan, thresholds["scope"])
    except est.PlanError as exc:
        raise FormatError(f"{plan_path}: {exc}") from exc
    _emit(render_estimate(model, est.required_features(plan, thresholds)), args.output)
    return 0


def _read_deltas(path: Path) -> list[float]:
    """쌍별 Δ% 1줄 1값(빈 줄 무시)."""
    out: list[float] = []
    for number, line in enumerate(_read_text(path).splitlines(), start=1):
        if not line.strip():
            continue
        try:
            out.append(float(line))
        except ValueError as exc:
            raise FormatError(f"{path}:{number}: 수가 아님({line.strip()!r})") from exc
    return out


def _noise_limit(args: argparse.Namespace) -> float:
    """허용폭 = --limit-pct 또는 thresholds(초안)의 abba_limits_pct[metric]."""
    if args.limit_pct is not None:
        return float(args.limit_pct)
    if args.thresholds is None and args.campaign is None:
        raise FormatError("허용폭 없음 — --thresholds·--campaign·--limit-pct 중 하나를 지정")
    path = _thresholds_path(args)
    limits = _load_thresholds(path)["abba_limits_pct"]
    if args.metric not in limits:
        raise FormatError(f"{path}: abba_limits_pct 에 {args.metric} 없음")
    return float(limits[args.metric])


def render_noise(metric: str, plan: nz.NoisePlan) -> str:
    """사전 산정 결과 markdown(쌍 수별 성립 확률·최소 k)."""
    lines = [
        f"# A↔A 쌍 수 사전 산정 — {metric}",
        "",
        f"- 파일럿 {plan.n_deltas}쌍, 허용폭 ±{plan.limit_pct:g} %, 신뢰 수준 {plan.confidence:g}",
        "",
        "| k(쌍) | \\|k쌍 중앙값\\| ≤ 허용폭 성립 확률 |",
        "|---|---|",
    ]
    lines += [f"| {row.k} | {float(row.probability):.4f} |" for row in plan.rows]
    lines.append("")
    if plan.min_k is None:
        lines.append(
            "- 허용폭 부족 — 어느 k 도 신뢰 수준 미달. 동결 전에 허용폭을 넓히거나 "
            "그 지표를 `record` 로"
        )
    else:
        lines.append(f"- 최소 k = {plan.min_k} → `validity.abba_pairs` 에 동결(근거를 규칙 reason 에 인용)")
    return "\n".join(lines) + "\n"


def cmd_noise(args: argparse.Namespace) -> int:
    """A↔A 파일럿 Δ% 로 쌍 수별 성립 확률·최소 k 출력. 허용폭 부족 = 1."""
    limit = _noise_limit(args)
    deltas = _read_deltas(Path(args.deltas))
    try:
        plan = nz.plan_pairs(deltas, limit, args.confidence)
    except ValueError as exc:
        raise FormatError(f"{args.deltas}: {exc}") from exc
    sys.stdout.write(render_noise(args.metric, plan))
    return 0 if plan.min_k is not None else 1


def build_parser() -> argparse.ArgumentParser:
    """CLI 인자 정의."""
    parser = argparse.ArgumentParser(description="port-metrics 계획 도구(추정·사전 산정)")
    sub = parser.add_subparsers(dest="command", required=True)
    thresholds_help = f"동결 파일(기본 {pin.THRESHOLDS_DIR / pin.THRESHOLDS_NAME})"

    estimate = sub.add_parser("estimate", help="캠페인 비용 추정")
    estimate.add_argument("--plan", required=True, help="port-metrics-campaign/1 계획 파일")
    where = estimate.add_mutually_exclusive_group()
    where.add_argument("--thresholds", default=None, help=thresholds_help)
    where.add_argument("--campaign", default=None, help="캠페인 이름(동결 위치 축약)")
    estimate.add_argument("-o", "--output", default=None)
    estimate.set_defaults(func=cmd_estimate)

    noise = sub.add_parser("noise", help="A↔A 쌍 수 사전 산정")
    noise.add_argument("--deltas", required=True, help="쌍별 Δ%% 1줄 1값(6쌍 이상)")
    noise.add_argument("--metric", required=True, help="지표 ID(예: SPD.rtf_max)")
    limit = noise.add_mutually_exclusive_group()
    limit.add_argument("--thresholds", default=None, help="동결 전 초안(abba_limits_pct)")
    limit.add_argument("--campaign", default=None, help="캠페인 이름(동결 위치 축약)")
    limit.add_argument("--limit-pct", type=float, default=None, help="허용폭(%%)")
    noise.add_argument("--confidence", type=float, default=0.95)
    noise.set_defaults(func=cmd_noise)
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
