#!/usr/bin/env python3
"""Tests for lightweight cross-platform review timing telemetry."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "econ-review" / "scripts" / "review_timing.py"
sys.path.insert(0, str(SCRIPT.parent))
import review_timing  # noqa: E402


class ReviewTimingTests(unittest.TestCase):
    def make_review(self, root: str) -> Path:
        review = Path(root) / "review"
        review.mkdir()
        (review / "run.json").write_text(
            json.dumps({
                "telemetry": {
                    "passes": [],
                    "agents_spawned": 0,
                    "wall_clock_seconds": None,
                    "input_tokens": None,
                    "output_tokens": None,
                }
            }) + "\n",
            encoding="utf-8",
        )
        return review

    def command(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *arguments],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_stage_and_wall_clock_are_recorded_and_sidecar_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review = self.make_review(tmp)
            self.assertEqual(
                self.command("start", str(review), "--stage", "intake").returncode,
                0,
            )
            self.assertEqual(
                self.command("finish", str(review), "--stage", "intake").returncode,
                0,
            )
            self.assertEqual(self.command("complete", str(review)).returncode, 0)

            run = json.loads((review / "run.json").read_text(encoding="utf-8"))
            telemetry = run["telemetry"]
            self.assertGreaterEqual(telemetry["wall_clock_seconds"], 0)
            self.assertGreaterEqual(telemetry["stage_seconds"]["intake"], 0)
            self.assertIsNone(telemetry["stage_seconds"]["verification"])
            self.assertFalse((review / ".econ-review-timing.json").exists())

    def test_complete_rejects_an_active_stage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review = self.make_review(tmp)
            self.assertEqual(
                self.command("start", str(review), "--stage", "audit").returncode,
                0,
            )
            result = self.command("complete", str(review))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("stages remain active", result.stderr)

    def test_timing_creates_a_missing_telemetry_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review = self.make_review(tmp)
            (review / "run.json").write_text('{"review_id": "x"}\n', encoding="utf-8")
            self.assertEqual(
                self.command("start", str(review), "--stage", "intake").returncode, 0
            )
            moved = self.command(
                "transition", str(review),
                "--from-stage", "intake", "--to-stage", "reconstruction",
            )
            self.assertEqual(moved.returncode, 0, moved.stderr)
            telemetry = json.loads((review / "run.json").read_text(encoding="utf-8"))["telemetry"]
            self.assertGreaterEqual(telemetry["stage_seconds"]["intake"], 0)
            self.assertEqual(telemetry["passes"], [])

    def test_a_failed_step_saves_nothing_and_can_be_repeated(self) -> None:
        steps = {
            "transition": ("--from-stage", "intake", "--to-stage", "reconstruction"),
            "finish": ("--stage", "intake"),
        }
        for command, arguments in steps.items():
            with self.subTest(command=command), tempfile.TemporaryDirectory() as tmp:
                review = self.make_review(tmp)
                self.assertEqual(
                    self.command("start", str(review), "--stage", "intake").returncode, 0
                )
                run_path = review / "run.json"
                state_path = review / ".econ-review-timing.json"
                good, before = run_path.read_bytes(), state_path.read_bytes()
                run_path.write_text("{ not json", encoding="utf-8")
                self.assertNotEqual(self.command(command, str(review), *arguments).returncode, 0)
                self.assertEqual(state_path.read_bytes(), before)
                run_path.write_bytes(good)
                repeated = self.command(command, str(review), *arguments)
                self.assertEqual(repeated.returncode, 0, repeated.stderr)

    def test_the_advice_before_finalizing_leaves_only_the_delivery_timer(self) -> None:
        for running in ((), ("audit",), ("audit", "delivery")):
            with self.subTest(running=running), tempfile.TemporaryDirectory() as tmp:
                review = self.make_review(tmp)
                for stage in ("intake", *running):
                    review_timing.start(review, stage)
                review_timing.finish(review, "intake")
                with self.assertRaisesRegex(ValueError, "; run review_timing.py ") as caught:
                    review_timing.finish_delivery_for_finalizer(review)
                advice = str(caught.exception).partition("review_timing.py ")[2]
                self.assertEqual(self.command(*shlex.split(advice)).returncode, 0)
                self.assertTrue(review_timing.finish_delivery_for_finalizer(review))
        with tempfile.TemporaryDirectory() as tmp:
            review = self.make_review(tmp)
            for stage in ("audit", "synthesis"):
                review_timing.start(review, stage)
            with self.assertRaisesRegex(ValueError, "finish the other stages first"):
                review_timing.finish_delivery_for_finalizer(review)

    def test_start_refuses_a_missing_run_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            review = Path(tmp) / "review"
            review.mkdir()
            self.assertNotEqual(
                self.command("start", str(review), "--stage", "intake").returncode, 0
            )
            self.assertEqual(list(review.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
