#!/usr/bin/env python3
"""port-metrics 리포트 생성기 CLI(파일 I/O 전담).

종료 코드: 0 = 판정 대상 ≥ 1 건 ∧ 전부 pass 또는 사전 등록 예상 fail /
1 = 예상 밖 fail·invalid·not_established 또는 판정 대상 0 건 / 2 = 형식 오류 / 3 = 예외.
preflight 도 같은 뜻: 0 = 측정 시작 가능 / 1 = 검사 불통과 / 2 = 형식 오류 / 3 = 예외.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

from port_metrics import pin, render, schema
from port_metrics.catalog import Catalog, load_catalog
from port_metrics.report import ReportModel, build_report, rule_label
from port_metrics.schema import FormatError

SKILL_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = SKILL_ROOT / "assets" / "catalog.json"
CATALOG_MD_PATH = SKILL_ROOT / "references" / "metric-catalog.md"
# 동결 파일 기본 위치(프로젝트 루트 = 실행 cwd 기준). 이 위치를 쓰면 프로젝트별 포인터가 필요 없음
DEFAULT_THRESHOLDS = pin.THRESHOLDS_DIR / pin.THRESHOLDS_NAME

Obj = dict[str, Any]
# preflight 문제 1건: (검사 번호, 종료 코드, 설명)
Problem = tuple[str, int, str]


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise FormatError(f"{path}: 입력 파일을 읽지 못함({exc})") from exc


def _decode(raw: bytes, path: Path) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise FormatError(f"{path}: UTF-8 이 아님({exc})") from exc


def _catalog() -> Catalog:
    try:
        return load_catalog(CATALOG_PATH)
    except (OSError, ValueError) as exc:
        raise FormatError(f"{CATALOG_PATH}: {exc}") from exc


def _fail_if(problems: list[str], path: Path) -> None:
    if problems:
        shown = "\n  ".join(problems[:50])
        raise FormatError(f"{path}: 형식 오류 {len(problems)} 건\n  {shown}")


def _generator_sha() -> str:
    """실행 중인 생성기의 목록 sha."""
    try:
        return pin.generator_sha256(SKILL_ROOT)
    except OSError as exc:
        raise FormatError(f"{SKILL_ROOT}: 생성기 파일을 읽지 못함({exc})") from exc


def _binding_problem(thresholds: Obj, path: Path) -> str | None:
    """동결 파일의 generator 키와 실행 중 생성기가 다르면 그 설명(키 없음·일치 = None)."""
    generator = thresholds.get("generator")
    if generator is None:
        return None
    frozen: str = generator["files_sha256"]
    running = _generator_sha()
    if frozen == running:
        return None
    copy = pin.copy_dir_for(path) / "scripts" / "make_report.py"
    return (
        f"생성기 결속 불일치 — 동결 판본 {generator['skill_version']} (sha256 {frozen[:12]}) "
        f"≠ 실행 판본 {pin.skill_version(SKILL_ROOT)} (sha256 {running[:12]}). "
        f"동결 때 남긴 사본으로 실행: python3 {copy} …"
    )


def load_thresholds(path: Path, catalog: Catalog) -> tuple[Obj, str]:
    """thresholds.json 적재·검증. (객체, 파일 바이트 sha256) 반환.

    generator 키가 있으면 실행 중 생성기와 대조 — 다르면 FormatError(우회 없음).
    """
    raw = _read_bytes(path)
    obj = schema.parse_json(_decode(raw, path))
    _fail_if(schema.validate_thresholds(obj, catalog), path)
    assert isinstance(obj, dict)
    problem = _binding_problem(obj, path)
    if problem is not None:
        raise FormatError(f"{path}: {problem}")
    return obj, hashlib.sha256(raw).hexdigest()


def load_rows(path: Path) -> list[Obj]:
    """jsonl 원자료 행 적재(빈 줄 무시, NaN 거부)."""
    rows: list[Obj] = []
    text = _decode(_read_bytes(path), path)
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = schema.parse_json(line)
        except FormatError as exc:
            raise FormatError(f"{path}:{number}: {exc}") from exc
        if not isinstance(row, dict):
            raise FormatError(f"{path}:{number}: 행은 객체여야 함")
        rows.append(row)
    return rows


def load_model(
    results_path: Path, thresholds_path: Path, partial: list[str] | None
) -> ReportModel:
    """results·thresholds 를 읽어 리포트 모델 생성(형식 오류는 FormatError)."""
    catalog = _catalog()
    thresholds, sha = load_thresholds(thresholds_path, catalog)
    results = schema.parse_json(_decode(_read_bytes(results_path), results_path))
    problems = schema.validate_results(results, catalog, thresholds["scope"], partial)
    _fail_if(problems, results_path)
    assert isinstance(results, dict)
    base = results_path.parent

    def rows_of(relative: str) -> list[Obj]:
        return load_rows(base / relative)

    model = build_report(results, thresholds, sha, catalog, rows_of, partial)
    # load_thresholds 가 실행 생성기와 대조를 끝냈으므로 여기서만 결속 표시를 채움
    recorded = thresholds.get("generator")
    return dataclasses.replace(
        model,
        thresholds_path=str(thresholds_path.resolve()),
        generator=None
        if recorded is None
        else (recorded["skill_version"], recorded["files_sha256"]),
    )


def _emit(text: str, output: str | None) -> None:
    if output is None or output == "-":
        sys.stdout.write(text)
    else:
        Path(output).write_text(text, encoding="utf-8")


def _split(value: str) -> list[str]:
    return [part.strip() for part in value.split(",") if part.strip()]


def _git_ignored(path: Path) -> bool:
    """path 가 git 저장소 안에서 .gitignore 대상인지(저장소 밖·git 없음 = False)."""
    target = path.resolve()
    try:
        done = subprocess.run(
            ["git", "check-ignore", "-q", str(target)],
            cwd=target.parent,
            capture_output=True,
            check=False,
        )
    except OSError:
        return False
    return done.returncode == 0


def _thresholds_path(args: argparse.Namespace) -> Path:
    """--thresholds·--campaign 인자 또는 후보가 하나뿐인 동결 파일."""
    if args.thresholds is not None and args.campaign is not None:
        raise FormatError("--thresholds 와 --campaign 은 함께 쓸 수 없음")
    if args.campaign is not None:
        return pin.campaign_thresholds(args.campaign)
    if args.thresholds is not None:
        return Path(args.thresholds)
    return pin.resolve_thresholds()


def _note_thresholds(path: Path, sha: str, bound: bool) -> None:
    """사용한 동결 파일(절대 경로·sha)을 stderr 에 알림 — 엉뚱한 파일 사용을 드러냄."""
    sys.stderr.write(f"임계 파일: {path.resolve()} (sha256 {sha[:12]})\n")
    if not bound:
        sys.stderr.write("생성기 결속: 미기록\n")


def _init_output(args: argparse.Namespace) -> Path | None:
    """init-thresholds 출력 경로(None = stdout)."""
    if args.campaign is not None:
        if args.output is not None:
            raise FormatError("--campaign 과 -o 는 함께 쓸 수 없음")
        return pin.campaign_thresholds(args.campaign)
    if args.output == "-":
        return None
    return DEFAULT_THRESHOLDS if args.output is None else Path(args.output)


def _rotate_frozen(out: Path, copy_dir: Path) -> None:
    """재동결: 이전 동결 파일과 생성기 사본을 같은 번호의 .bak 으로 보관."""
    # 번호를 늘려 보관 — 재동결을 반복해도 이전 판본을 덮어쓰지 않음
    number = 1
    while out.with_name(f"{out.name}.{number}.bak").exists():
        number += 1
    backup = out.with_name(f"{out.name}.{number}.bak")
    copy_backup = copy_dir.with_name(f"{copy_dir.name}.{number}.bak")
    if copy_dir.exists() and copy_backup.exists():
        raise FormatError(
            f"{copy_backup.resolve()}: 이전 사본 보관 자리가 이미 있음 — 정리 후 재실행"
        )
    out.replace(backup)
    sys.stderr.write(f"이전 동결 파일 보관: {backup.resolve()}\n")
    if copy_dir.exists():
        copy_dir.replace(copy_backup)
        sys.stderr.write(f"이전 생성기 사본 보관: {copy_backup.resolve()}\n")


def cmd_init_thresholds(args: argparse.Namespace) -> int:
    """scope 로 카탈로그 기본 규칙을 펼친 미동결 thresholds.json 생성.

    기본 출력 = DEFAULT_THRESHOLDS, `-o -` = stdout. 기존 파일은 --force 없이 덮어쓰지 않음.
    파일로 낼 때는 그 옆 generator/ 에 생성기 사본을 남김(동결 뒤 명령은 사본으로 실행).
    """
    catalog = _catalog()
    out = _init_output(args)
    scope: Obj = {
        "stages": _split(args.stages),
        "purposes": _split(args.purposes),
        "model_types": _split(args.model_types),
        "input_kind": args.input_kind,
    }
    probe: Obj = dict(schema.default_thresholds(catalog, scope), scope=scope)
    _fail_if(schema.validate_thresholds(probe, catalog), Path("<scope 인자>"))
    thresholds = schema.default_thresholds(catalog, scope)
    thresholds["generator"] = {
        "skill_version": pin.skill_version(SKILL_ROOT),
        "files_sha256": _generator_sha(),
        "method": schema.GENERATOR_METHODS[0],
    }
    text = json.dumps(thresholds, ensure_ascii=False, indent=2) + "\n"
    if out is None:
        sys.stdout.write(text)
        sys.stderr.write("stdout 출력 — 생성기 사본(generator/)은 만들지 않음\n")
        return 0
    copy_dir = pin.copy_dir_for(out)
    existed = out.exists()
    if not existed and copy_dir.exists():
        raise FormatError(
            f"{copy_dir.resolve()}: 동결 파일 없이 생성기 사본만 남아 있음 — 덮어쓰지 않음"
            "(잔재를 확인·정리한 뒤 재실행)"
        )
    if existed and not args.force:
        raise FormatError(
            f"{out.resolve()}: 동결 파일이 이미 있어 덮어쓰지 않음 — 기존 파일을 쓰거나, "
            "재동결이면 사용자 승인 후 --force(이전 회차는 sha 불일치로 invalid, "
            "이전 판본은 .bak·git 이력에 남음)"
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    if existed:
        _rotate_frozen(out, copy_dir)
    with out.open("x", encoding="utf-8") as handle:
        handle.write(text)
    pin.copy_generator(SKILL_ROOT, copy_dir)
    sys.stderr.write(
        f"생성: {out.resolve()} — limit null 채우기·frozen_at 기록 후 커밋\n"
        f"생성기 사본: {copy_dir.resolve()} — 동결 파일과 함께 커밋, "
        "checklist·report·preflight 는 사본의 scripts/make_report.py 로 실행\n"
    )
    if _git_ignored(out):
        sys.stderr.write(
            f"경고: {out.resolve()} 는 .gitignore 대상 — 커밋되지 않으면 동결 근거가 남지 않음"
            "(.gitignore 예외 추가 또는 -o 로 추적 경로 지정)\n"
        )
    return 0


def cmd_checklist(args: argparse.Namespace) -> int:
    """thresholds scope 기준 측정 체크리스트 출력."""
    catalog = _catalog()
    path = _thresholds_path(args)
    thresholds, sha = load_thresholds(path, catalog)
    _note_thresholds(path, sha, "generator" in thresholds)
    _emit(render.render_checklist(catalog, thresholds), args.output)
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    """리포트 생성. 종료 코드 = 판정 결과."""
    partial = None if args.partial is None else _split(args.partial)
    thresholds_path = _thresholds_path(args)
    model = load_model(Path(args.results), thresholds_path, partial)
    _note_thresholds(thresholds_path, model.thresholds_sha, model.generator is not None)
    _emit(render.render_report(model), args.output)
    return model.exit_code


def cmd_catalog_md(args: argparse.Namespace) -> int:
    """metric-catalog.md 생성 구간 출력(--write 면 문서 갱신)."""
    table = render.render_catalog_table(_catalog())
    if not args.write:
        sys.stdout.write(table)
        return 0
    text = _decode(_read_bytes(CATALOG_MD_PATH), CATALOG_MD_PATH)
    try:
        updated = render.replace_generated(text, table)
    except ValueError as exc:
        raise FormatError(f"{CATALOG_MD_PATH}: {exc}") from exc
    if updated != text:
        CATALOG_MD_PATH.write_text(updated, encoding="utf-8")
    return 0


def cmd_generator_sha(args: argparse.Namespace) -> int:
    """실행 중인 생성기의 목록 sha 출력(--json = 판본·파일별 sha 포함)."""
    try:
        listing = pin.generator_listing(SKILL_ROOT)
    except OSError as exc:
        raise FormatError(f"{SKILL_ROOT}: 생성기 파일을 읽지 못함({exc})") from exc
    total = pin.listing_sha256(listing)
    if not args.json:
        sys.stdout.write(total + "\n")
        return 0
    out: Obj = {
        "skill_version": pin.skill_version(SKILL_ROOT),
        "files_sha256": total,
        "files": [{"path": name, "sha256": sha} for name, sha in listing],
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes] | None:
    """repo 에서 git 실행(읽기 명령만). git 을 실행하지 못하면 None."""
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, check=False
        )
    except OSError:
        return None


def _git_text(repo: Path, *args: str) -> str | None:
    """git 출력 1줄(실패 = None)."""
    done = _git(repo, *args)
    if done is None or done.returncode != 0:
        return None
    return done.stdout.decode("utf-8", "replace").strip()


def _head_bytes(top: Path, path: Path) -> bytes | None:
    """HEAD 에 든 path 의 바이트(저장소 밖·HEAD 에 없음 = None)."""
    try:
        relative = path.resolve().relative_to(top)
    except ValueError:
        return None
    done = _git(top, "show", f"HEAD:{relative.as_posix()}")
    if done is None or done.returncode != 0:
        return None
    return done.stdout


def _frozen_problems(
    thresholds: Obj, path: Path, now: datetime
) -> tuple[list[Problem], list[Path]]:
    """F1(동결 시각)·F2·F3 문제와, F4 에서 HEAD 와 대조할 사본 파일 목록."""
    out: list[Problem] = []
    frozen_at = schema.parse_datetime(thresholds["frozen_at"])
    if frozen_at is None:
        out.append(("F1", 1, "frozen_at 이 null — 미동결"))
    elif frozen_at > now:
        out.append(("F1", 1, f"frozen_at {thresholds['frozen_at']} 이 현재보다 미래"))
    unset = [
        rule_label(rule)
        for rule in thresholds["rules"]
        if rule["op"] != "record" and rule["limit"] is None
    ]
    if unset:
        shown = ", ".join(unset[:10])
        out.append(("F2", 1, f"판정 규칙 limit null {len(unset)} 건: {shown}"))
    generator = thresholds.get("generator")
    if generator is None:
        return out, []
    mismatch = _binding_problem(thresholds, path)
    if mismatch is not None:
        out.append(("F3", 2, mismatch))
    copy_dir = pin.copy_dir_for(path)
    if not copy_dir.is_dir():
        out.append(("F3", 1, f"{copy_dir}: 생성기 사본 없음"))
        return out, []
    try:
        copied = pin.generator_sha256(copy_dir)
    except OSError as exc:
        out.append(("F3", 1, f"{copy_dir}: 생성기 사본을 읽지 못함({exc})"))
        return out, []
    if copied != generator["files_sha256"]:
        out.append(
            ("F3", 1, f"{copy_dir}: 생성기 사본이 동결 기록과 다름(sha256 {copied[:12]})")
        )
    return out, [copy_dir / name for name in pin.generator_files(copy_dir)]


def _committed_problems(top: Path, files: list[Path]) -> list[Problem]:
    """F4: 파일마다 HEAD 에 있고 바이트가 같은지."""
    out: list[Problem] = []
    for path in (item.resolve() for item in files):
        head = _head_bytes(top, path)
        if head is None:
            out.append(("F4", 1, f"{path}: git 추적 대상이 아니거나 HEAD 에 없음"))
            continue
        try:
            same = path.read_bytes() == head
        except OSError as exc:
            out.append(("F4", 1, f"{path}: 읽지 못함({exc})"))
            continue
        if not same:
            out.append(("F4", 1, f"{path}: HEAD 와 다름(커밋되지 않은 변경)"))
    return out


def cmd_preflight(args: argparse.Namespace) -> int:
    """패스 시작 전 검사(F1~F6). 전부 수행한 뒤 모아서 JSON 1개로 보고."""
    catalog = _catalog()
    path = _thresholds_path(args)
    now = datetime.now().astimezone()
    problems: list[Problem] = []
    thresholds_sha: str | None = None
    tracked_files = [path]
    try:
        raw = _read_bytes(path)
        thresholds_sha = hashlib.sha256(raw).hexdigest()
        thresholds = schema.parse_json(_decode(raw, path))
        _fail_if(schema.validate_thresholds(thresholds, catalog), path)
    except FormatError as exc:
        problems.append(("F1", 2, str(exc)))
    else:
        assert isinstance(thresholds, dict)
        _note_thresholds(path, thresholds_sha, "generator" in thresholds)
        found, copied = _frozen_problems(thresholds, path, now)
        problems += found
        tracked_files += copied

    repo = Path(args.repo)
    top_text = _git_text(repo, "rev-parse", "--show-toplevel")
    git_sha: str | None = None
    git_dirty: bool | None = None
    if top_text is None:
        problems.append(("F6", 2, f"{repo.resolve()}: git 저장소가 아님(또는 git 실행 불가)"))
    else:
        top = Path(top_text).resolve()
        git_sha = _git_text(top, "rev-parse", "--verify", "HEAD")
        problems += _committed_problems(top, tracked_files)
        status = _git_text(top, "status", "--porcelain", "--untracked-files=no")
        git_dirty = status is None or status != ""
        if git_dirty:
            shown = "; ".join((status or "git status 실패").splitlines()[:10])
            problems.append(("F5", 1, f"git_dirty — 추적 파일에 미커밋 변경: {shown}"))
        if args.json_out is not None:
            target = str(Path(args.json_out).resolve())
            listed = _git(top, "ls-files", "--error-unmatch", "--", target)
            if listed is not None and listed.returncode == 0:
                problems.append(
                    ("json-out", 2, f"{target}: git 추적 경로 — 진행 기록은 무시 파일에만")
                )

    out: Obj = {
        "ok": not problems,
        "checked_at": now.isoformat(timespec="seconds"),
        "thresholds_path": str(path.resolve()),
        "thresholds_sha256": thresholds_sha,
        "generator_sha256": _generator_sha(),
        "skill_version": pin.skill_version(SKILL_ROOT),
        "git_sha": git_sha,
        "git_dirty": git_dirty,
        "problems": [
            {"check": check, "rc": rc, "message": message}
            for check, rc, message in problems
        ],
    }
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    sys.stdout.write(text)
    for check, _, message in problems:
        sys.stderr.write(f"preflight 불통과 [{check}]: {message}\n")
    if args.json_out is not None and not any(c == "json-out" for c, _, _ in problems):
        Path(args.json_out).write_text(text, encoding="utf-8")
    return max((rc for _, rc, _ in problems), default=0)


def build_parser() -> argparse.ArgumentParser:
    """CLI 인자 정의."""
    parser = argparse.ArgumentParser(description="port-metrics 리포트 생성기")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init-thresholds", help="미동결 thresholds.json 생성")
    init.add_argument("--stages", required=True, help="예: S1,S2,S3,S4,S5")
    init.add_argument("--purposes", default="", help="convert,regress,optimize,ship")
    init.add_argument("--model-types", default="", help="streaming,llm,classifier")
    init.add_argument("--input-kind", required=True, choices=("audio", "other"))
    init.add_argument(
        "-o", "--output", default=None, help=f"기본 {DEFAULT_THRESHOLDS}, '-' = stdout"
    )
    init.add_argument(
        "--campaign",
        default=None,
        help=f"캠페인 이름 → {pin.THRESHOLDS_DIR}/<이름>/{pin.THRESHOLDS_NAME}(-o 와 함께 못 씀)",
    )
    init.add_argument(
        "--force",
        action="store_true",
        help="기존 동결 파일 덮어쓰기(재동결, 사용자 승인 후)",
    )
    init.set_defaults(func=cmd_init_thresholds)

    thresholds_help = f"동결 파일(생략 = {pin.THRESHOLDS_DIR} 아래 후보가 하나일 때 그 파일)"
    campaign_help = f"캠페인 이름({pin.THRESHOLDS_DIR}/<이름>/{pin.THRESHOLDS_NAME} 의 축약)"
    checklist = sub.add_parser("checklist", help="측정 전 체크리스트")
    checklist.add_argument("--thresholds", default=None, help=thresholds_help)
    checklist.add_argument("--campaign", default=None, help=campaign_help)
    checklist.add_argument("-o", "--output", default=None)
    checklist.set_defaults(func=cmd_checklist)

    report = sub.add_parser("report", help="리포트 생성")
    report.add_argument("results")
    report.add_argument("--thresholds", default=None, help=thresholds_help)
    report.add_argument("--campaign", default=None, help=campaign_help)
    report.add_argument("--partial", default=None, help="필수 검사 축소: S1,S2")
    report.add_argument("-o", "--output", default=None)
    report.set_defaults(func=cmd_report)

    catalog_md = sub.add_parser("catalog-md", help="카탈로그 생성 표")
    catalog_md.add_argument("--write", action="store_true")
    catalog_md.set_defaults(func=cmd_catalog_md)

    preflight = sub.add_parser("preflight", help="패스 시작 전 검사(동결·결속·git)")
    preflight.add_argument("--thresholds", default=None, help=thresholds_help)
    preflight.add_argument("--campaign", default=None, help=campaign_help)
    preflight.add_argument("--repo", default=".", help="git 저장소(기본 cwd)")
    preflight.add_argument("--json-out", default=None, help="같은 JSON 을 쓸 git 무시 파일")
    preflight.set_defaults(func=cmd_preflight)

    generator_sha = sub.add_parser("generator-sha", help="실행 중 생성기의 목록 sha")
    generator_sha.add_argument("--json", action="store_true")
    generator_sha.set_defaults(func=cmd_generator_sha)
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
