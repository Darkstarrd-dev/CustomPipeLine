"""Audio loudness & energy analysis using ffmpeg ebur128 (zero extra deps)."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from ._media import find_binary, probe_duration, run_cmd

_MOMENTARY_RE = re.compile(r"t:\s*([\d.]+)\s+.*?M:\s*(-?[\d.]+)")
_SUMMARY_I_RE = re.compile(r"^\s*I:\s*(-?[\d.]+)\s+LUFS", re.MULTILINE)
_SUMMARY_LRA_RE = re.compile(r"^\s*LRA:\s*(-?[\d.]+)\s+LU", re.MULTILINE)
_SUMMARY_TP_RE = re.compile(r"^\s*Peak:\s*(-?[\d.]+)\s+dBFS", re.MULTILINE)


def measure_loudness(input_path: str | Path, timeout: int = 180) -> dict[str, Any]:
    """Measure integrated LUFS, LRA, true peak, and 100ms momentary curve."""
    p = Path(input_path)
    if not p.is_file():
        raise FileNotFoundError(f"Audio/video file not found: {p}")

    ffmpeg = find_binary("ffmpeg")
    proc = run_cmd(
        [
            ffmpeg,
            "-nostats",
            "-hide_banner",
            "-i",
            str(p),
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        timeout=timeout,
        check=True,
    )
    stderr = proc.stderr or ""
    points: list[tuple[float, float]] = []
    for line in stderr.splitlines():
        m = _MOMENTARY_RE.search(line)
        if m:
            points.append((float(m.group(1)), float(m.group(2))))

    i_matches = _SUMMARY_I_RE.findall(stderr)
    lra_matches = _SUMMARY_LRA_RE.findall(stderr)
    tp_matches = _SUMMARY_TP_RE.findall(stderr)

    return {
        "integrated_lufs": float(i_matches[-1]) if i_matches else None,
        "lra_lu": float(lra_matches[-1]) if lra_matches else None,
        "true_peak_dbfs": float(tp_matches[-1]) if tp_matches else None,
        "points": points,
    }


def analyze_audio_energy(
    input_path: str | Path,
    video_duration_seconds: float | None = None,
    threshold_lufs: float = -40.0,
) -> dict[str, Any]:
    """Analyze BGM energy profile, suggest optimal cut offset and loop flag."""
    p = Path(input_path)
    duration = probe_duration(p)
    if duration is None:
        raise RuntimeError(f"Could not determine duration of: {p}")

    if video_duration_seconds is not None and (
        not math.isfinite(video_duration_seconds) or video_duration_seconds <= 0
    ):
        raise ValueError("video_duration_seconds must be finite and > 0")

    loud = measure_loudness(p)
    points = loud["points"]
    if not points:
        raise RuntimeError("No ebur128 momentary loudness samples parsed.")

    max_sec = int(points[-1][0]) + 1
    per_sec: list[dict[str, Any]] = []
    for sec in range(max_sec):
        vals = [m for t, m in points if sec <= t < sec + 1 and m > -120.0]
        avg_lufs = round(sum(vals) / len(vals), 2) if vals else -120.0
        per_sec.append(
            {
                "second": sec,
                "lufs": avg_lufs,
                "active": avg_lufs >= threshold_lufs,
            }
        )

    first_active = next((x["second"] for x in per_sec if x["active"]), 0)
    peak_entry = max(per_sec, key=lambda x: x["lufs"])

    needs_loop = False
    best_offset = float(first_active)
    best_window_lufs = None

    if video_duration_seconds is not None:
        if duration + 0.25 < video_duration_seconds:
            needs_loop = True
            best_offset = 0.0
        else:
            win = max(1, int(math.floor(video_duration_seconds)))
            best_score = -999.0
            max_start = max(0, len(per_sec) - win)
            for start in range(max_start + 1):
                window_vals = [x["lufs"] for x in per_sec[start : start + win] if x["lufs"] > -120.0]
                if not window_vals:
                    continue
                avg = sum(window_vals) / len(window_vals)
                # Slight bonus for starting on an active section (skip quiet intro)
                if per_sec[start]["active"]:
                    avg += 0.2
                if avg > best_score:
                    best_score = avg
                    best_offset = float(start)
                    best_window_lufs = round(sum(window_vals) / len(window_vals), 2)

    return {
        "path": str(p),
        "duration_seconds": round(duration, 3),
        "integrated_lufs": loud["integrated_lufs"],
        "lra_lu": loud["lra_lu"],
        "true_peak_dbfs": loud["true_peak_dbfs"],
        "threshold_lufs": threshold_lufs,
        "first_active_second": first_active,
        "peak_second": peak_entry["second"],
        "peak_lufs": peak_entry["lufs"],
        "video_duration_seconds": video_duration_seconds,
        "needs_loop": needs_loop,
        "recommended_offset_seconds": best_offset,
        "recommended_window_avg_lufs": best_window_lufs,
        "per_second_profile": per_sec,
    }
