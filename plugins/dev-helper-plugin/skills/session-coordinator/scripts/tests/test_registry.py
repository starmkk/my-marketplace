"""registry 모듈 시험(R1~R5) — 세션 대장 JSON 검증."""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path
from typing import Any

from session_coordinator.registry import load_registry, parse_registry

EXAMPLE = Path(__file__).resolve().parents[2] / "assets" / "session-registry.example.json"


def minimal() -> dict[str, Any]:
    return {
        "coordinator": "main-web",
        "approved": "2026-11-28 사용자 상시 승인",
        "sessions": [{"name": "ui-dev", "pane": "%2", "worktree": "/w/repo-ui"}],
    }


class RegistryTest(unittest.TestCase):
    def test_r1_example_asset_loads(self) -> None:
        reg = load_registry(EXAMPLE)
        self.assertGreaterEqual(len(reg.sessions), 2)
        self.assertEqual(reg.find(reg.sessions[0].name), reg.sessions[0])
        self.assertTrue(json.loads(EXAMPLE.read_text(encoding="utf-8"))["sessions"])

    def test_r2_missing_required_key(self) -> None:
        data = minimal()
        del data["sessions"][0]["worktree"]
        with self.assertRaisesRegex(ValueError, "worktree"):
            parse_registry(data)
        data = minimal()
        del data["coordinator"]
        with self.assertRaisesRegex(ValueError, "coordinator"):
            parse_registry(data)

    def test_r3_duplicate_pane_or_bad_pane_id(self) -> None:
        data = minimal()
        dup = copy.deepcopy(data["sessions"][0])
        dup["name"] = "other"
        data["sessions"].append(dup)
        with self.assertRaisesRegex(ValueError, "%2"):
            parse_registry(data)
        data = minimal()
        data["sessions"][0]["pane"] = "SoundAI-Lite-ui-dev:0.0"
        with self.assertRaisesRegex(ValueError, "pane"):
            parse_registry(data)

    def test_r4_threshold_defaults_and_order(self) -> None:
        reg = parse_registry(minimal())
        t = reg.thresholds
        self.assertEqual((t.notify_pct, t.remind_pct, t.defer_max_pct), (70, 85, 50))
        self.assertIsNone(reg.sessions[0].step2)
        bad = minimal()
        bad["thresholds"] = {"notify_pct": 90, "remind_pct": 85}
        with self.assertRaisesRegex(ValueError, "notify_pct"):
            parse_registry(bad)
        with self.assertRaisesRegex(ValueError, "없는 세션"):
            reg.find("nope")

    def test_r5_idle_compact_min_tokens_default_and_floor(self) -> None:
        self.assertEqual(parse_registry(minimal()).thresholds.idle_compact_min_tokens, 200000)
        data = minimal()
        data["thresholds"] = {"idle_compact_min_tokens": 150000}
        self.assertEqual(parse_registry(data).thresholds.idle_compact_min_tokens, 150000)
        data["thresholds"] = {"idle_compact_min_tokens": 99999}
        with self.assertRaisesRegex(ValueError, "idle_compact_min_tokens"):
            parse_registry(data)


if __name__ == "__main__":
    unittest.main()
