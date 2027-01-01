"""build_candidates 의 정상·경계·오류 동작을 확인한다."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

import build_candidates as target

JPEG = b"\xff\xd8\xff\xe0test"
CUT = {"id": "01", "slug": "errors", "seconds": 83.9, "recommended": True,
       "title": "오류 <세 가지>", "description": "A & B"}
DATA = {"title": "강의", "source": "채널, 6분", "url": "https://www.youtube.com/watch?v=abc",
        "sections": [{"title": "A. 이유", "cuts": [CUT]}]}


class TimestampUrlTest(unittest.TestCase):
    def test_youtube_addresses_get_exactly_one_time(self):
        cases = {
            "https://www.youtube.com/watch?v=abc": "https://www.youtube.com/watch?v=abc&t=83s",
            "https://www.youtube.com/watch?v=abc&t=5s#x": "https://www.youtube.com/watch?v=abc&t=83s",
            "https://youtu.be/abc": "https://youtu.be/abc?t=83s",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(target.timestamp_url(url, 83.9), expected)

    def test_other_site_is_unchanged(self):
        self.assertEqual(target.timestamp_url("https://example.com/v?x=1", 9),
                         "https://example.com/v?x=1")


class ValidateDataTest(unittest.TestCase):
    def assert_cut_rejected(self, **changes):
        data = copy.deepcopy(DATA)
        data["sections"][0]["cuts"][0].update(changes)
        with self.assertRaises(ValueError):
            target.validate_data(data)

    def test_bad_cut_values_are_rejected(self):
        for changes in ({"recommended": "false"}, {"recommended": 1}, {"seconds": -1},
                        {"seconds": True}, {"seconds": "33"}, {"slug": "../x"}, {"id": "1"},
                        {"description": " "}):
            with self.subTest(changes=changes):
                self.assert_cut_rejected(**changes)

    def test_duplicate_id_across_sections_is_rejected(self):
        data = copy.deepcopy(DATA)
        data["sections"].append({"title": "B", "cuts": [dict(CUT, slug="other")]})
        with self.assertRaisesRegex(ValueError, "겹칩니다"):
            target.validate_data(data)

    def test_empty_list_and_unsafe_url_are_rejected(self):
        for changes in ({"sections": []}, {"url": "javascript:alert(1)"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                target.validate_data(dict(DATA, **changes))


class MainTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work_dir = Path(temp.name)
        (self.work_dir / "captures").mkdir()
        (self.work_dir / "cuts.json").write_text(json.dumps(DATA), encoding="utf-8")
        self.image = self.work_dir / "captures/cut-01-errors.jpg"
        self.image.write_bytes(JPEG)
        self.output = self.work_dir / "capture-candidates.html"

    def run_main(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return target.main(["build_candidates.py", str(self.work_dir)])

    def test_page_has_escaped_text_badge_and_time(self):
        (self.work_dir / "captures/._cut-01-errors.jpg").write_bytes(b"apple")
        self.assertEqual(self.run_main(), 0)
        html = self.output.read_text(encoding="utf-8")
        for expected in ("캡처 후보 1컷", "오류 &lt;세 가지&gt;", "A &amp; B", "추천</b>",
                         "영상 1:23에서 보기", "v=abc&amp;t=83s"):
            self.assertIn(expected, html)

    def test_other_site_link_does_not_promise_time(self):
        data = dict(DATA, url="https://example.com/v")
        (self.work_dir / "cuts.json").write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(self.run_main(), 0)
        html = self.output.read_text(encoding="utf-8")
        self.assertIn("영상 열기(직접 1:23으로 이동)", html)
        self.assertNotIn("에서 보기", html)

    def test_non_object_json_is_reported(self):
        (self.work_dir / "cuts.json").write_text("[]", encoding="utf-8")
        self.assertEqual(self.run_main(), 1)

    def test_missing_extra_or_broken_image_stops_without_output(self):
        extra = self.work_dir / "captures/cut-02-extra.jpg"
        for prepare in (self.image.unlink, lambda: extra.write_bytes(JPEG),
                        lambda: self.image.write_bytes(b"")):
            self.image.write_bytes(JPEG)
            extra.unlink() if extra.exists() else None
            prepare()
            self.assertEqual(self.run_main(), 1)
            self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
