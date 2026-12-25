"""Video/audio QC: probe specs, measure loudness, extract frames & contact sheet."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from ._media import find_binary, probe_media, run_cmd
from .audio_energy import measure_loudness


def inspect_video(
    input_path: str | Path,
    expected: dict[str, Any] | None = None,
    check_loudness: bool = True,
) -> dict[str, Any]:
    """Probe media metadata, validate against expectations, and check LUFS."""
    info = probe_media(input_path)
    issues: list[str] = []
    exp = expected or {}

    v = info.get("video") or {}
    a = info.get("audio") or {}
    dur = info.get("duration") or 0.0

    if "width" in exp and v.get("width") != exp["width"]:
        issues.append(f"width: expected {exp['width']}, got {v.get('width')}")
    if "height" in exp and v.get("height") != exp["height"]:
        issues.append(f"height: expected {exp['height']}, got {v.get('height')}")
    if "pix_fmt" in exp and v.get("pix_fmt") != exp["pix_fmt"]:
        issues.append(f"pix_fmt: expected {exp['pix_fmt']}, got {v.get('pix_fmt')}")
    if "has_audio" in exp and info.get("has_audio") != bool(exp["has_audio"]):
        issues.append(f"has_audio: expected {bool(exp['has_audio'])}, got {info.get('has_audio')}")
    if "min_duration" in exp and dur < float(exp["min_duration"]):
        issues.append(f"duration: {dur:.2f}s < min {exp['min_duration']}s")
    if "max_duration" in exp and dur > float(exp["max_duration"]):
        issues.append(f"duration: {dur:.2f}s > max {exp['max_duration']}s")
    if "fps" in exp and v.get("fps") is not None:
        if abs(float(v["fps"]) - float(exp["fps"])) > 0.25:
            issues.append(f"fps: expected {exp['fps']}, got {v.get('fps')}")
    if "sample_rate" in exp and a.get("sample_rate") != int(exp["sample_rate"]):
        issues.append(f"sample_rate: expected {exp['sample_rate']}, got {a.get('sample_rate')}")

    loudness = None
    if check_loudness and info.get("has_audio"):
        try:
            raw_loud = measure_loudness(input_path)
            loudness = {
                "integrated_lufs": raw_loud["integrated_lufs"],
                "lra_lu": raw_loud["lra_lu"],
                "true_peak_dbfs": raw_loud["true_peak_dbfs"],
            }
            if loudness["true_peak_dbfs"] is not None and loudness["true_peak_dbfs"] > -0.2:
                issues.append(f"true_peak clipping risk: {loudness['true_peak_dbfs']:.1f} dBFS")
            target_lufs = exp.get("target_lufs")
            if target_lufs is not None and loudness["integrated_lufs"] is not None:
                diff = abs(loudness["integrated_lufs"] - float(target_lufs))
                if diff > float(exp.get("lufs_tolerance", 2.0)):
                    issues.append(
                        f"integrated_lufs: {loudness['integrated_lufs']:.1f} LUFS "
                        f"differs from target {target_lufs} LUFS by {diff:.1f} LU"
                    )
        except Exception as exc:
            issues.append(f"loudness check failed: {exc}")

    return {
        "passed": len(issues) == 0,
        "media": info,
        "loudness": loudness,
        "issues": issues,
    }


def extract_review_frames(
    input_path: str | Path,
    output_dir: str | Path,
    timestamps: list[float] | None = None,
    count: int = 8,
    build_contact_sheet: bool = True,
    cols: int = 4,
) -> dict[str, Any]:
    """Extract evenly spaced (or explicit) frames and optionally build a contact sheet."""
    p = Path(input_path)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    info = probe_media(p)
    dur = float(info.get("duration") or 0.0)
    if dur <= 0:
        raise RuntimeError(f"Video duration is 0 or unknown: {p}")

    if not timestamps:
        n = max(1, count)
        if n == 1:
            timestamps = [dur * 0.5]
        else:
            start = min(0.2, dur * 0.05)
            end = max(start, dur - min(0.2, dur * 0.05))
            step = (end - start) / (n - 1)
            timestamps = [round(start + i * step, 2) for i in range(n)]

    ffmpeg = find_binary("ffmpeg")
    frames: list[dict[str, Any]] = []
    for ts in timestamps:
        ts_val = max(0.0, min(float(ts), max(0.0, dur - 0.04)))
        label = f"{ts_val:06.2f}".replace(".", "_")
        frame_path = out / f"frame_{label}s.jpg"
        run_cmd(
            [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                f"{ts_val:.3f}",
                "-i",
                str(p),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(frame_path),
            ],
            timeout=60,
        )
        if frame_path.is_file():
            frames.append({"timestamp": round(ts_val, 2), "path": str(frame_path)})

    sheet_path = None
    if build_contact_sheet and frames:
        sheet_path = _make_contact_sheet(frames, out / "contact_sheet.png", cols=max(1, cols))

    return {
        "input": str(p),
        "duration": round(dur, 3),
        "frame_count": len(frames),
        "frames": frames,
        "contact_sheet": sheet_path,
    }


def _make_contact_sheet(
    frames: list[dict[str, Any]],
    sheet_path: Path,
    cols: int = 4,
    tile_w: int = 416,
) -> str | None:
    """Stitch extracted frames into a labeled PNG contact sheet if Pillow is installed."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None

    imgs = []
    for fr in frames:
        im = Image.open(fr["path"]).convert("RGB")
        ratio = im.height / max(1, im.width)
        tile_h = max(1, int(round(tile_w * ratio)))
        imgs.append((fr["timestamp"], im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)))

    tile_h = max(im.height for _, im in imgs)
    rows = math.ceil(len(imgs) / cols)
    pad = 8
    header_h = 22
    canvas_w = cols * tile_w + (cols + 1) * pad
    canvas_h = rows * (tile_h + header_h) + (rows + 1) * pad

    sheet = Image.new("RGB", (canvas_w, canvas_h), (18, 22, 28))
    draw = ImageDraw.Draw(sheet)

    for idx, (ts, im) in enumerate(imgs):
        r = idx // cols
        c = idx % cols
        x = pad + c * (tile_w + pad)
        y = pad + r * (tile_h + header_h + pad)
        draw.text((x + 4, y + 4), f"#{idx + 1:02d}  {ts:.2f}s", fill=(235, 240, 245))
        sheet.paste(im, (x, y + header_h))

    sheet.save(sheet_path)
    return str(sheet_path)
