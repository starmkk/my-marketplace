"""coordinator CLI 시험(C1) — check --wait 인자 검증(정수 초, 0 이상)."""

from __future__ import annotations

import contextlib
import io
import unittest

import coordinator

CHECK = ["check", "--registry", "r.json", "--session", "s", "--expect-head", "25de367"]


class CheckWaitArgTest(unittest.TestCase):
    def test_c1_negative_or_non_integer_wait_is_usage_error(self) -> None:
        for bad in ("-1", "1.5", "nan"):
            err = io.StringIO()
            with self.subTest(wait=bad), contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as caught:
                    coordinator.main([*CHECK, "--wait", bad])
                self.assertEqual(caught.exception.code, 2)
                self.assertIn("--wait", err.getvalue())
                self.assertNotIn("unrecognized arguments", err.getvalue())


if __name__ == "__main__":
    unittest.main()
