"""End-to-end tests for PipelineKit using synthetic FFmpeg media in a temp dir."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pk._media import PIPELINE_ROOT, _FALLBACK_FFMPEG_DIRS, find_binary, probe_media
from pk.audio_energy import analyze_audio_energy
from pk.audio_mixer import mix_audio_from_plan
from pk.validate_comp import validate_edit_plan
from pk.variation_check import check_scene_plan, check_scene_plan_file
from pk.visual_qa import extract_review_frames, inspect_video


def _run_ffmpeg(*args: str) -> None:
    ffmpeg = find_binary("ffmpeg")
    proc = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {proc.stderr}")


class PipelineKitTests(unittest.TestCase):
    def test_pipeline_root_is_relative(self) -> None:
        self.assertEqual(PIPELINE_ROOT, ROOT.parent.parent)
        self.assertEqual(
            _FALLBACK_FFMPEG_DIRS[0],
            PIPELINE_ROOT / "Hyperframes" / "toolchain" / "ffmpeg" / "bin",
        )

    def test_template_scene_plan_passes_cleanly(self) -> None:
        tpl = ROOT / "templates" / "short_film_template" / "scene_plan.json"
        res = check_scene_plan_file(tpl)
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["tela_findings"], [])
        self.assertIn(res["verdict"], ("strong", "acceptable"))

    def test_tela_guardrails_catch_common_pitfalls(self) -> None:
        plan = {
            "scenes": [
                {
                    "id": "empty_leak",
                    "duration_seconds": 6,
                    "engine_mode": "ref2va",
                    "empty_shot": True,
                    "refs": [{"path": "char_sheet.png", "role": "character", "is_sheet": True}],
                    "description": "Empty night sky with a shooting star",
                },
                {
                    "id": "black_with_ref",
                    "duration_seconds": 4,
                    "engine_mode": "black",
                    "refs": ["char_sheet.png"],
                    "description": "End title card",
                },
                {
                    "id": "sheet_no_guard",
                    "duration_seconds": 6,
                    "engine_mode": "ref2va",
                    "ref_is_sheet": True,
                    "refs": [{"path": "char_sheet.png", "role": "character", "is_sheet": True}],
                    "description": "Girl walks down snowy street",
                },
            ]
        }
        res = check_scene_plan(plan)
        self.assertEqual(res["verdict"], "fail")
        self.assertEqual(len(res["errors"]), 2)
        self.assertEqual(len(res["tela_findings"]), 3)

    def test_end_to_end_media_tools(self) -> None:
        with tempfile.TemporaryDirectory(prefix="pk_test_") as tmp:
            td = Path(tmp)
            clip1 = td / "shot1.mp4"
            clip2 = td / "shot2.mp4"
            bgm = td / "bgm.wav"
            narr1 = td / "narr1.wav"
            narr2 = td / "narr2.wav"
            sfx1 = td / "sfx1.wav"

            # Synthesize tiny valid clips & audio tracks
            _run_ffmpeg(
                "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=3",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip1),
            )
            _run_ffmpeg(
                "-f", "lavfi", "-i", "smptebars=size=320x180:rate=24:duration=3",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip2),
            )
            # BGM: 2s near-silence + 6s 220Hz tone (so energy detector skips intro)
            _run_ffmpeg(
                "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=2",
                "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=6",
                "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1,volume=0.35[a]",
                "-map", "[a]", str(bgm),
            )
            # Deliberately overlapping narrations (narr1=3.0s at 0.0, narr2=1.5s at 2.2)
            _run_ffmpeg(
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=24000:duration=3.0",
                "-af", "volume=0.5", str(narr1),
            )
            _run_ffmpeg(
                "-f", "lavfi", "-i", "sine=frequency=523:sample_rate=24000:duration=1.5",
                "-af", "volume=0.5", str(narr2),
            )
            _run_ffmpeg(
                "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=0.6",
                "-af", "volume=0.4", str(sfx1),
            )

            # 1. audio-energy
            energy = analyze_audio_energy(bgm, video_duration_seconds=4.0, threshold_lufs=-40.0)
            self.assertFalse(energy["needs_loop"])
            self.assertGreaterEqual(energy["first_active_second"], 1)
            self.assertGreaterEqual(energy["recommended_offset_seconds"], 1.0)

            # 2. validate-edit catches overlap and recommends atempo
            bad_plan = {
                "default_xfade_seconds": 0.4,
                "cuts": [
                    {"id": "c1", "source": "shot1.mp4", "in_seconds": 0, "out_seconds": 3},
                    {"id": "c2", "source": "shot2.mp4", "in_seconds": 0, "out_seconds": 3},
                ],
                "audio": {
                    "narrations": [
                        {"id": "narr_01", "src": "narr1.wav", "start_seconds": 0.0, "atempo": 1.0},
                        {"id": "narr_02", "src": "narr2.wav", "start_seconds": 2.2, "atempo": 1.0},
                    ],
                    "music": {"src": "bgm.wav", "offset_seconds": 2.0, "volume": 0.35},
                    "sfx": [{"id": "s1", "src": "sfx1.wav", "start_seconds": 1.0, "volume": 0.6}],
                },
            }
            bad_res = validate_edit_plan(bad_plan, td)
            self.assertFalse(bad_res["valid"])
            self.assertTrue(len(bad_res["narration_adjustments"]) >= 1)
            rec = bad_res["narration_adjustments"][0]["recommended_atempo"]
            self.assertIsNotNone(rec)
            self.assertGreater(rec, 1.3)

            # Apply recommended atempo and re-validate
            good_plan = json.loads(json.dumps(bad_plan))
            good_plan["audio"]["narrations"][0]["atempo"] = rec
            good_res = validate_edit_plan(good_plan, td)
            self.assertTrue(good_res["valid"], msg=good_res["errors"])

            # 3. mix-audio produces stereo 48kHz WAV with ducking + loudnorm
            plan_path = td / "edit_plan.json"
            plan_path.write_text(json.dumps(good_plan), encoding="utf-8")
            master = td / "master.wav"
            filter_txt = td / "filter.txt"
            mix_meta = mix_audio_from_plan(plan_path, master, save_filter_script=filter_txt)
            self.assertTrue(master.is_file())
            self.assertTrue(filter_txt.is_file())
            self.assertTrue(mix_meta["ducking_enabled"])
            self.assertAlmostEqual(mix_meta["output_duration_seconds"], 5.6, delta=0.15)

            # 4. mux video + master audio and run qa + contact sheet
            final_mp4 = td / "final.mp4"
            _run_ffmpeg(
                "-i", str(clip1), "-i", str(clip2), "-i", str(master),
                "-filter_complex", "[0:v][1:v]xfade=transition=fade:duration=0.4:offset=2.6,format=yuv420p[v]",
                "-map", "[v]", "-map", "2:a",
                "-c:v", "libx264", "-c:a", "aac", "-shortest", str(final_mp4),
            )
            qa_res = inspect_video(
                final_mp4,
                expected={
                    "width": 320,
                    "height": 180,
                    "fps": 24,
                    "has_audio": True,
                    "min_duration": 5.0,
                    "max_duration": 6.2,
                    "target_lufs": -14.0,
                    "lufs_tolerance": 2.5,
                },
            )
            self.assertTrue(qa_res["passed"], msg=qa_res["issues"])
            frames = extract_review_frames(final_mp4, td / "qc", count=4, cols=2)
            self.assertEqual(frames["frame_count"], 4)
            self.assertIsNotNone(frames["contact_sheet"])
            self.assertTrue(Path(frames["contact_sheet"]).is_file())

            # 5. CLI smoke check (validate-edit & probe)
            proc = subprocess.run(
                [sys.executable, "-m", "pk", "validate-edit", str(plan_path)],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr + proc.stdout)
            cli_out = json.loads(proc.stdout)
            self.assertTrue(cli_out["valid"])


if __name__ == "__main__":
    unittest.main()
