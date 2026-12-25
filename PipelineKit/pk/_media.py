"""FFmpeg/FFprobe discovery, UTF-8 subprocess helpers, and media probing."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

# Derive the 00Pipeline root relative to this file:
# <PIPELINE_ROOT>/CustomPipeLine/PipelineKit/pk/_media.py -> parents[3]
PIPELINE_ROOT = Path(
    os.environ.get("PIPELINE_ROOT") or Path(__file__).resolve().parents[3]
).resolve()

_FALLBACK_FFMPEG_DIRS = [
    PIPELINE_ROOT / "Hyperframes" / "toolchain" / "ffmpeg" / "bin",
]


def find_binary(name: str) -> str:
    """Locate ffmpeg/ffprobe on PATH or in local portable toolchain."""
    found = shutil.which(name)
    if found:
        return found
    exe_name = f"{name}.exe" if os.name == "nt" and not name.lower().endswith(".exe") else name
    for d in _FALLBACK_FFMPEG_DIRS:
        candidate = d / exe_name
        if candidate.is_file():
            return str(candidate)
    raise FileNotFoundError(
        f"Required binary '{name}' not found on PATH or in fallback toolchain dirs."
    )


def run_cmd(
    args: list[str],
    timeout: int = 300,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run a subprocess with UTF-8 decoding safe for Windows PowerShell/cmd."""
    proc = subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if check and proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip()[-1200:]
        raise RuntimeError(
            f"Command failed (exit {proc.returncode}): {' '.join(args[:4])}...\n{tail}"
        )
    return proc


def probe_media(path: str | Path, timeout: int = 20) -> dict[str, Any]:
    """Return structured media metadata via ffprobe."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"Media file not found: {p}")

    ffprobe = find_binary("ffprobe")
    proc = run_cmd(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration,size,bit_rate,format_name:"
            "stream=index,codec_type,codec_name,width,height,pix_fmt,"
            "r_frame_rate,avg_frame_rate,sample_rate,channels,duration",
            "-of",
            "json",
            str(p),
        ],
        timeout=timeout,
    )
    raw = json.loads(proc.stdout or "{}")
    fmt = raw.get("format") or {}
    streams = raw.get("streams") or []

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration = _to_float(fmt.get("duration"))
    if duration is None and v_stream:
        duration = _to_float(v_stream.get("duration"))
    if duration is None and a_stream:
        duration = _to_float(a_stream.get("duration"))

    size_bytes = int(fmt.get("size") or p.stat().st_size)

    fps = None
    if v_stream:
        fps = _parse_rate(v_stream.get("r_frame_rate") or v_stream.get("avg_frame_rate"))

    return {
        "path": str(p),
        "format": fmt.get("format_name"),
        "duration": round(duration, 4) if duration is not None else None,
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024 * 1024), 3),
        "has_video": v_stream is not None,
        "has_audio": a_stream is not None,
        "video": {
            "codec": v_stream.get("codec_name"),
            "width": v_stream.get("width"),
            "height": v_stream.get("height"),
            "pix_fmt": v_stream.get("pix_fmt"),
            "fps": round(fps, 3) if fps is not None else None,
            "r_frame_rate": v_stream.get("r_frame_rate"),
        }
        if v_stream
        else None,
        "audio": {
            "codec": a_stream.get("codec_name"),
            "sample_rate": int(a_stream["sample_rate"]) if a_stream.get("sample_rate") else None,
            "channels": a_stream.get("channels"),
        }
        if a_stream
        else None,
    }


def probe_duration(path: str | Path) -> float | None:
    """Return media duration in seconds, or None if unavailable."""
    try:
        return probe_media(path).get("duration")
    except Exception:
        return None


def _to_float(val: Any) -> float | None:
    try:
        if val is None or val == "N/A":
            return None
        return float(val)
    except (TypeError, ValueError):
        return None


def _parse_rate(rate_str: str | None) -> float | None:
    if not rate_str or rate_str == "0/0":
        return None
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return float(num) / d if d != 0 else None
        except ValueError:
            return None
    return _to_float(rate_str)


def resolve_asset_path(ref: str, base_dir: Path) -> Path:
    """Resolve an absolute or base-relative asset path."""
    p = Path(ref)
    if p.is_absolute():
        return p
    return (base_dir / p).resolve()
