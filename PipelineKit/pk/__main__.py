"""CLI entrypoint: python -m pk <command> ..."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .audio_energy import analyze_audio_energy
from .audio_mixer import mix_audio_from_plan
from .validate_comp import validate_edit_plan_file
from .variation_check import check_scene_plan_file
from .visual_qa import extract_review_frames, inspect_video


def _print_json(data: Any, out_file: str | None = None) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if out_file:
        p = Path(out_file)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text + "\n", encoding="utf-8")
    print(text)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        prog="python -m pk",
        description="PipelineKit — zero-dependency local video pipeline QA & mixing tools.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    # 1. check-scenes
    p_sc = sub.add_parser("check-scenes", help="Check scene_plan diversity and Tela guardrails.")
    p_sc.add_argument("scene_plan", help="Path to scene_plan.json")
    p_sc.add_argument("-o", "--output", help="Optional JSON report path")

    # 2. validate-edit
    p_ve = sub.add_parser("validate-edit", help="Pre-render validation of edit_plan.json.")
    p_ve.add_argument("edit_plan", help="Path to edit_plan.json")
    p_ve.add_argument("--base-dir", help="Base directory for relative asset paths")
    p_ve.add_argument("-o", "--output", help="Optional JSON report path")

    # 3. audio-energy
    p_ae = sub.add_parser("audio-energy", help="Measure LUFS and find optimal BGM cut offset.")
    p_ae.add_argument("audio_file", help="Path to music/audio file")
    p_ae.add_argument("--video-duration", type=float, help="Target video duration in seconds")
    p_ae.add_argument("--threshold", type=float, default=-40.0, help="Active threshold in LUFS")
    p_ae.add_argument("--compact", action="store_true", help="Omit per-second profile array")
    p_ae.add_argument("-o", "--output", help="Optional JSON report path")

    # 4. mix-audio
    p_mx = sub.add_parser("mix-audio", help="Mix narration, music (ducked), and SFX to master audio.")
    p_mx.add_argument("edit_plan", help="Path to edit_plan.json")
    p_mx.add_argument("-o", "--output", required=True, help="Output audio path (.wav/.flac/.m4a)")
    p_mx.add_argument("--duration", type=float, help="Override total output duration in seconds")
    p_mx.add_argument("--save-filter", help="Save generated FFmpeg filter_complex script to path")

    # 5. qa
    p_qa = sub.add_parser("qa", help="Probe video specs, measure loudness, and extract QC frames.")
    p_qa.add_argument("video_file", help="Path to video file")
    p_qa.add_argument("--expect-width", type=int)
    p_qa.add_argument("--expect-height", type=int)
    p_qa.add_argument("--expect-fps", type=float)
    p_qa.add_argument("--expect-audio", action="store_true", help="Require an audio stream")
    p_qa.add_argument("--min-duration", type=float)
    p_qa.add_argument("--max-duration", type=float)
    p_qa.add_argument("--target-lufs", type=float, default=None)
    p_qa.add_argument("--no-loudness", action="store_true")
    p_qa.add_argument("--frames-dir", help="Extract review frames (+ contact_sheet.png) here")
    p_qa.add_argument("--frame-count", type=int, default=8)
    p_qa.add_argument("--cols", type=int, default=4)
    p_qa.add_argument("-o", "--output", help="Optional JSON report path")

    args = parser.parse_args(argv)

    if args.cmd == "check-scenes":
        res = check_scene_plan_file(args.scene_plan)
        _print_json(res, args.output)
        return 1 if res["verdict"] == "fail" else 0

    if args.cmd == "validate-edit":
        res = validate_edit_plan_file(args.edit_plan, base_dir=args.base_dir)
        _print_json(res, args.output)
        return 0 if res["valid"] else 1

    if args.cmd == "audio-energy":
        res = analyze_audio_energy(
            args.audio_file,
            video_duration_seconds=args.video_duration,
            threshold_lufs=args.threshold,
        )
        if args.compact:
            res.pop("per_second_profile", None)
        _print_json(res, args.output)
        return 0

    if args.cmd == "mix-audio":
        res = mix_audio_from_plan(
            args.edit_plan,
            args.output,
            duration_override=args.duration,
            save_filter_script=args.save_filter,
        )
        _print_json(res)
        return 0

    if args.cmd == "qa":
        expected: dict[str, Any] = {}
        if args.expect_width is not None:
            expected["width"] = args.expect_width
        if args.expect_height is not None:
            expected["height"] = args.expect_height
        if args.expect_fps is not None:
            expected["fps"] = args.expect_fps
        if args.expect_audio:
            expected["has_audio"] = True
        if args.min_duration is not None:
            expected["min_duration"] = args.min_duration
        if args.max_duration is not None:
            expected["max_duration"] = args.max_duration
        if args.target_lufs is not None:
            expected["target_lufs"] = args.target_lufs

        report = inspect_video(
            args.video_file,
            expected=expected,
            check_loudness=not args.no_loudness,
        )
        if args.frames_dir:
            report["review_frames"] = extract_review_frames(
                args.video_file,
                args.frames_dir,
                count=args.frame_count,
                cols=args.cols,
            )
        _print_json(report, args.output)
        return 0 if report["passed"] else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
