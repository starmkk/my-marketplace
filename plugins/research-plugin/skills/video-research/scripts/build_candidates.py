"""캡처 후보와 설명을 이미지가 내장된 HTML 한 장으로 묶는다.

사용법: python3 build_candidates.py <작업 폴더>

<작업 폴더>/cuts.json 과 captures/cut-<id>-<slug>.jpg 를 읽어 capture-candidates.html 을 만든다.

cuts.json 형식:
{
  "title": "영상 제목", "source": "만든 곳, 길이", "url": "https://www.youtube.com/watch?v=...",
  "sections": [{"title": "A. 왜 필요한가", "cuts": [
    {"id": "01", "slug": "errors", "seconds": 33, "recommended": true,
     "title": "컷 제목", "description": "컷 설명"}]}]
}
"""
import base64
import json
import math
import re
import sys
from html import escape
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
ID_PATTERN = re.compile(r"[0-9]{2}[a-z]?")
SLUG_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")

STYLE = """
body{font-family:-apple-system,'Apple SD Gothic Neo',sans-serif;max-width:1100px;margin:auto;
padding:24px;line-height:1.6;color:#222;background:#fff;word-break:keep-all}
.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:24px}
figure{margin:0}img{width:100%;border-radius:8px;display:block}h2{margin-top:40px}
h3{font-size:17px;margin:10px 0 4px}p{margin:0 0 4px}
.p,.o{font-size:12px;padding:2px 8px;border-radius:9px;background:#1d6b3a;color:#fff}
.o{background:#e4e4e4;color:#333}
"""


def is_youtube(url):
    return urlsplit(url).hostname in YOUTUBE_HOSTS


def timestamp_url(url, seconds):
    """유튜브 주소에는 재생 시각을 붙이고, 다른 사이트 주소는 그대로 돌려준다."""
    if not is_youtube(url):
        return url
    parts = urlsplit(url)
    query = [(key, value) for key, value in parse_qsl(parts.query) if key not in ("t", "start")]
    query.append(("t", f"{math.floor(seconds)}s"))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def capture_name(cut):
    return f"cut-{cut['id']}-{cut['slug']}.jpg"


def _require_text(item, keys, where):
    for key in keys:
        value = item.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{where}: '{key}' 글자가 필요합니다")


def _validate_cut(cut, where):
    _require_text(cut, ("id", "slug", "title", "description"), where)
    if not ID_PATTERN.fullmatch(cut["id"]):
        raise ValueError(f"{where}: id 는 '01' 또는 '10b' 형식이어야 합니다")
    if not SLUG_PATTERN.fullmatch(cut["slug"]):
        raise ValueError(f"{where}: slug 는 영문 소문자·숫자·하이픈만 씁니다")
    seconds = cut.get("seconds")
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError(f"{where}: seconds 는 0 이상의 숫자여야 합니다")
    if type(cut.get("recommended")) is not bool:
        raise ValueError(f"{where}: recommended 는 true 또는 false 여야 합니다")


def validate_data(data):
    """형식을 검사하고 전체 컷을 순서대로 돌려준다."""
    if not isinstance(data, dict):
        raise ValueError("cuts.json: 객체 형식이어야 합니다")
    _require_text(data, ("title", "source", "url"), "cuts.json")
    parts = urlsplit(data["url"])
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("cuts.json: url 은 http(s) 주소여야 합니다")
    cuts = []
    for section in data.get("sections") or []:
        _require_text(section, ("title",), "section")
        if not section.get("cuts"):
            raise ValueError(f"section '{section['title']}': 컷이 없습니다")
        for cut in section["cuts"]:
            _validate_cut(cut, f"컷 {cut.get('id')}")
            cuts.append(cut)
    if not cuts:
        raise ValueError("cuts.json: 컷이 없습니다")
    ids = [cut["id"] for cut in cuts]
    duplicates = sorted({cut_id for cut_id in ids if ids.count(cut_id) > 1})
    if duplicates:
        raise ValueError(f"id 가 겹칩니다: {', '.join(duplicates)}")
    return cuts


def read_images(captures_dir, cuts):
    """목록과 캡처 폴더가 정확히 일치하는지 확인하고 이미지를 읽는다."""
    expected = {capture_name(cut) for cut in cuts}
    actual = {path.name for path in captures_dir.glob("cut-*.jpg")}
    if expected != actual:
        raise ValueError(
            f"캡처와 목록이 다릅니다. 없는 파일: {sorted(expected - actual)}, "
            f"목록에 없는 파일: {sorted(actual - expected)}")
    images = {name: (captures_dir / name).read_bytes() for name in expected}
    broken = sorted(name for name, body in images.items() if not body.startswith(b"\xff\xd8"))
    if broken:
        raise ValueError(f"JPEG 파일이 아닙니다: {broken}")
    return images


def _render_cut(cut, url, image):
    title = escape(cut["title"])
    badge = "<b class=p>추천</b>" if cut["recommended"] else "<b class=o>선택</b>"
    whole = math.floor(cut["seconds"])
    link = timestamp_url(url, whole)
    clock = f"{whole // 60}:{whole % 60:02d}"
    label = f"영상 {clock}에서 보기" if is_youtube(url) else f"영상 열기(직접 {clock}으로 이동)"
    encoded = base64.b64encode(image).decode()
    return (
        f'<figure><img alt="{title}" src="data:image/jpeg;base64,{encoded}"><figcaption>'
        f"<h3>{cut['id']}. {title} {badge}</h3><p>{escape(cut['description'])}</p>"
        f'<a href="{escape(link)}">{label}</a></figcaption></figure>')


def render_html(data, cuts, images):
    heading = f"캡처 후보 {len(cuts)}컷"
    body = []
    for section in data["sections"]:
        figures = (_render_cut(cut, data["url"], images[capture_name(cut)])
                   for cut in section["cuts"])
        body.append(f"<h2>{escape(section['title'])}</h2><div class=g>{''.join(figures)}</div>")
    return (
        "<!DOCTYPE html><html lang=ko><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{heading}</title><style>{STYLE}</style><h1>{heading}</h1>"
        f"<p>영상: {escape(data['title'])} ({escape(data['source'])}). "
        "설명은 영상의 자막과 화면을 바탕으로 정리했습니다. 효과에 관한 내용은 영상 제작자의 "
        f"설명이며, 따로 실험해 확인한 것은 아닙니다.</p>{''.join(body)}</html>")


def main(argv):
    if len(argv) != 2:
        print("사용법: python3 build_candidates.py <작업 폴더>", file=sys.stderr)
        return 2
    work_dir = Path(argv[1]).expanduser()
    try:
        data = json.loads((work_dir / "cuts.json").read_text(encoding="utf-8"))
        cuts = validate_data(data)
        html = render_html(data, cuts, read_images(work_dir / "captures", cuts))
        output = work_dir / "capture-candidates.html"
        output.write_text(html, encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"오류: {error}", file=sys.stderr)
        return 1
    recommended = sum(cut["recommended"] for cut in cuts)
    print(f"{output} — 전체 {len(cuts)}컷, 추천 {recommended}컷")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
