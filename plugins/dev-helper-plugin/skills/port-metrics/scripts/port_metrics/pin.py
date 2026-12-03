"""생성기 판본 고정(파일 목록·sha·사본)과 동결 파일 위치 해석.

목록 함수 generator_files 하나가 sha 범위와 사본 범위의 정본 — 둘이 어긋날 수 없음.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

from port_metrics.schema import FormatError

# 프로젝트 루트 기준 동결 폴더·파일 이름
THRESHOLDS_DIR = Path("experiments") / "port-metrics"
THRESHOLDS_NAME = "thresholds.json"
# 동결 파일 옆 생성기 사본 폴더 이름(재동결 때 이전 사본 = generator.<N>.bak)
COPY_DIR_NAME = "generator"
_CAMPAIGN_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
_ENTRY = "scripts/make_report.py"
_PACKAGE = "scripts/port_metrics"
_CATALOG = "assets/catalog.json"


def generator_files(root: Path) -> list[str]:
    """판정에 쓰이는 생성기 파일의 상대 경로 목록(root = 스킬 루트 또는 사본 폴더).

    순서 = make_report.py, port_metrics/*.py(이름 바이트 오름차순), catalog.json.
    `._*`(AppleDouble)·하위 폴더(__pycache__)는 제외.
    """
    names = [
        path.name
        for path in (root / _PACKAGE).glob("*.py")
        if path.is_file() and not path.name.startswith(".")
    ]
    modules = [f"{_PACKAGE}/{name}" for name in sorted(names, key=str.encode)]
    return [_ENTRY, *modules, _CATALOG]


def file_sha256(path: Path) -> str:
    """파일 바이트 sha256(소문자 16진)."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generator_listing(root: Path) -> list[tuple[str, str]]:
    """(상대 경로, sha256) 목록. 목록의 파일을 못 읽으면 OSError."""
    return [(name, file_sha256(root / name)) for name in generator_files(root)]


def listing_sha256(listing: list[tuple[str, str]]) -> str:
    """`<sha256>  <상대 경로>\\n` 줄을 이은 텍스트의 sha256(sha256sum 출력 형식)."""
    text = "".join(f"{sha}  {name}\n" for name, sha in listing)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def generator_sha256(root: Path) -> str:
    """생성기 목록 sha — 스킬 루트에서 아래 셸 명령을 돌린 값과 같음.

    LC_ALL=C sha256sum scripts/make_report.py scripts/port_metrics/*.py assets/catalog.json
    | sha256sum
    """
    return listing_sha256(generator_listing(root))


def copy_generator(root: Path, dst: Path) -> None:
    """생성기 파일을 같은 상대 배치로 dst 에 복사. dst 가 이미 있으면 FileExistsError."""
    dst.mkdir(parents=True)
    for name in generator_files(root):
        target = dst / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)


def copy_dir_for(thresholds_path: Path) -> Path:
    """동결 파일 옆 생성기 사본 폴더(절대 경로) — 사본 위치 규칙의 정본."""
    return thresholds_path.resolve().parent / COPY_DIR_NAME


def skill_version(root: Path) -> str:
    """plugin.json 의 version(표시용). 못 읽으면 'unknown'."""
    path = root.parent.parent / ".claude-plugin" / "plugin.json"
    try:
        version = json.loads(path.read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return "unknown"
    return version if isinstance(version, str) and version else "unknown"


def campaign_thresholds(name: str, project_root: Path = Path()) -> Path:
    """캠페인 이름 → 그 캠페인의 동결 파일 경로. 이름 규칙 위반은 FormatError."""
    if _CAMPAIGN_RE.fullmatch(name) is None:
        raise FormatError(f"--campaign {name!r}: 이름은 [a-z0-9][a-z0-9-]* 이어야 함")
    if name.startswith(COPY_DIR_NAME):
        # 생성기 사본 폴더와 겹치는 이름은 후보 탐색에서 빠지므로 받지 않음
        raise FormatError(f"--campaign {name!r}: '{COPY_DIR_NAME}' 로 시작하는 이름은 쓸 수 없음")
    return project_root / THRESHOLDS_DIR / name / THRESHOLDS_NAME


def _is_campaign_dir(path: Path) -> bool:
    name = path.name
    if name.startswith(".") or name.endswith(".bak") or name.startswith(COPY_DIR_NAME):
        return False
    return path.is_dir()


def threshold_candidates(project_root: Path = Path()) -> list[Path]:
    """동결 파일 후보: 기본 파일 + 캠페인 폴더의 파일(이름 오름차순)."""
    base = project_root / THRESHOLDS_DIR
    found = [base / THRESHOLDS_NAME]
    if base.is_dir():
        campaigns = sorted(p.name for p in base.iterdir() if _is_campaign_dir(p))
        found += [base / name / THRESHOLDS_NAME for name in campaigns]
    return [path for path in found if path.is_file()]


def resolve_thresholds(project_root: Path = Path()) -> Path:
    """--thresholds·--campaign 생략 시 쓸 동결 파일. 후보가 1개가 아니면 FormatError."""
    found = threshold_candidates(project_root)
    if not found:
        default = project_root / THRESHOLDS_DIR / THRESHOLDS_NAME
        raise FormatError(
            f"{default.resolve()}: 기본 위치에 동결 파일 없음 — 프로젝트 루트에서 실행하거나 "
            "init-thresholds 로 만들거나 --thresholds 로 지정"
        )
    if len(found) > 1:
        listed = "".join(f"\n  {path}" for path in found)
        raise FormatError(
            f"동결 파일 후보 {len(found)} 개 — --thresholds 또는 --campaign 으로 지정:{listed}"
        )
    return found[0]
