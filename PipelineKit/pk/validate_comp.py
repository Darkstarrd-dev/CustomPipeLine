"""Pre-render composition validator for local FFmpeg/HyperFrames edits."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ._media import probe_duration, resolve_asset_path


def validate_edit_plan(
    edit_plan: dict[str, Any],
    base_dir: Path,
    narration_gap_seconds: float = 0.08,
) -> dict[str, Any]:
    """Validate cuts, media existence, narration overlaps/overshoot, and music coverage."""
    errors: list[str] = []
    warnings: list[str] = []
    info: list[str] = []
    narration_adjustments: list[dict[str, Any]] = []

    cuts = edit_plan.get("cuts") or []
    if not cuts:
        return {
            "valid": False,
            "errors": ["No cuts defined in edit_plan."],
            "warnings": [],
            "info": [],
            "narration_adjustments": [],
            "video_duration": 0.0,
        }

    # --- Cut integrity & timeline calculation ---
    default_xfade = float(edit_plan.get("default_xfade_seconds") or 0.0)
    cut_durations: list[float] = []
    timeline_mode = "explicit" if all("timeline_start" in c for c in cuts) else "sequential"

    for idx, cut in enumerate(cuts):
        cid = cut.get("id") or f"cut_{idx + 1:02d}"
        src = cut.get("source")
        if not src:
            errors.append(f"[{cid}] Missing 'source' path.")
            cut_durations.append(0.0)
            continue

        src_path = resolve_asset_path(str(src), base_dir)
        actual_dur = None
        if not src_path.is_file():
            errors.append(f"[{cid}] Missing video asset: {src_path}")
        else:
            actual_dur = probe_duration(src_path)

        in_s = float(cut.get("in_seconds") or 0.0)
        out_s = cut.get("out_seconds")
        if out_s is not None:
            out_val = float(out_s)
            if out_val <= in_s:
                errors.append(f"[{cid}] out_seconds ({out_val}) <= in_seconds ({in_s}).")
                dur = 0.0
            else:
                dur = out_val - in_s
                if actual_dur is not None and out_val > actual_dur + 0.08:
                    warnings.append(
                        f"[{cid}] Requested out_seconds ({out_val:.2f}s) exceeds clip duration ({actual_dur:.2f}s)."
                    )
        elif actual_dur is not None:
            dur = max(0.0, actual_dur - in_s)
        else:
            dur = float(cut.get("duration_seconds") or 0.0)

        cut_durations.append(dur)

    if timeline_mode == "explicit":
        ordered = sorted(
            enumerate(cuts),
            key=lambda pair: float(pair[1].get("timeline_start", 0.0)),
        )
        video_duration = 0.0
        prev_end = None
        prev_id = None
        for idx, cut in ordered:
            cid = cut.get("id") or f"cut_{idx + 1:02d}"
            start = float(cut.get("timeline_start", 0.0))
            end = start + cut_durations[idx]
            if prev_end is not None and start > prev_end + 0.05:
                warnings.append(
                    f"Timeline gap of {start - prev_end:.2f}s between '{prev_id}' and '{cid}'."
                )
            prev_end = end
            prev_id = cid
            video_duration = max(video_duration, end)
    else:
        video_duration = sum(cut_durations)
        for i in range(1, len(cuts)):
            xf = float(cuts[i].get("xfade_seconds", default_xfade) or 0.0)
            video_duration -= xf
        video_duration = max(0.0, video_duration)

    info.append(
        f"Video timeline ({timeline_mode}): {video_duration:.3f}s across {len(cuts)} cuts."
    )

    # --- Audio checks ---
    audio = edit_plan.get("audio") or {}

    # 1) Narrations list (multi-segment, e.g. Qwen3-TTS per-act lines)
    narr_entries = list(audio.get("narrations") or [])
    if audio.get("narration") and isinstance(audio["narration"], dict):
        single = dict(audio["narration"])
        single.setdefault("id", "narration")
        single.setdefault("start_seconds", 0.0)
        narr_entries.append(single)

    probed_narrs: list[dict[str, Any]] = []
    for idx, entry in enumerate(narr_entries):
        nid = entry.get("id") or f"narr_{idx + 1:02d}"
        src = entry.get("src") or entry.get("path")
        if not src:
            errors.append(f"[{nid}] Narration entry missing 'src'.")
            continue
        p = resolve_asset_path(str(src), base_dir)
        if not p.is_file():
            errors.append(f"[{nid}] Missing narration audio: {p}")
            continue
        dur = probe_duration(p)
        if dur is None:
            warnings.append(f"[{nid}] Could not probe duration: {p}")
            continue
        atempo = float(entry.get("atempo") or 1.0)
        if atempo <= 0:
            errors.append(f"[{nid}] Invalid atempo={atempo}.")
            continue
        eff_dur = dur / atempo
        start_s = float(entry.get("start_seconds") or 0.0)
        probed_narrs.append(
            {
                "id": nid,
                "path": str(p),
                "start_seconds": start_s,
                "raw_duration": round(dur, 3),
                "atempo": atempo,
                "effective_duration": round(eff_dur, 3),
                "end_seconds": round(start_s + eff_dur, 3),
            }
        )

    probed_narrs.sort(key=lambda x: x["start_seconds"])
    for i, cur in enumerate(probed_narrs):
        # Check overshoot against end of video
        if video_duration > 0 and cur["end_seconds"] > video_duration + 0.5:
            errors.append(
                f"[{cur['id']}] Narration ends at {cur['end_seconds']:.2f}s, "
                f"exceeding video duration {video_duration:.2f}s by "
                f"{cur['end_seconds'] - video_duration:.2f}s."
            )
            avail = max(0.5, video_duration - cur["start_seconds"])
            rec_atempo = round(cur["raw_duration"] / avail, 3)
            narration_adjustments.append(
                {
                    "id": cur["id"],
                    "reason": "exceeds_video_end",
                    "recommended_atempo": rec_atempo,
                }
            )
        # Check overlap with next narration segment
        if i + 1 < len(probed_narrs):
            nxt = probed_narrs[i + 1]
            overlap = cur["end_seconds"] - (nxt["start_seconds"] - narration_gap_seconds)
            if overlap > 0.05:
                avail = nxt["start_seconds"] - cur["start_seconds"] - narration_gap_seconds
                rec_atempo = round(cur["raw_duration"] / avail, 3) if avail > 0.2 else None
                msg = (
                    f"[{cur['id']}] Overlaps [{nxt['id']}] by {overlap:.2f}s "
                    f"({cur['end_seconds']:.2f}s > {nxt['start_seconds']:.2f}s)"
                )
                if rec_atempo and rec_atempo <= 1.6:
                    msg += f" — suggest atempo={rec_atempo}."
                elif rec_atempo:
                    msg += f" — requires atempo={rec_atempo} (too fast; shift start_seconds or trim script)."
                errors.append(msg)
                narration_adjustments.append(
                    {
                        "id": cur["id"],
                        "overlaps": nxt["id"],
                        "overlap_seconds": round(overlap, 3),
                        "recommended_atempo": rec_atempo,
                    }
                )

    if probed_narrs:
        info.append(f"Narrations checked: {len(probed_narrs)} segment(s).")

    # 2) Music track
    music = audio.get("music")
    if isinstance(music, dict) and (music.get("src") or music.get("path")):
        m_src = music.get("src") or music.get("path")
        m_path = resolve_asset_path(str(m_src), base_dir)
        if not m_path.is_file():
            errors.append(f"Missing music file: {m_path}")
        else:
            m_dur = probe_duration(m_path)
            if m_dur is not None:
                m_offset = float(music.get("offset_seconds") or 0.0)
                m_atempo = float(music.get("atempo") or 1.0)
                usable = max(0.0, (m_dur - m_offset) / max(m_atempo, 0.01))
                info.append(
                    f"Music duration: {m_dur:.2f}s (usable from {m_offset:.2f}s: {usable:.2f}s)."
                )
                if video_duration > 0 and usable + 0.5 < video_duration and not music.get("loop"):
                    warnings.append(
                        f"Music usable length ({usable:.2f}s) is shorter than video ({video_duration:.2f}s); "
                        "enable loop=true or adjust atempo."
                    )

    # 3) SFX entries
    sfx_list = audio.get("sfx") or []
    for idx, entry in enumerate(sfx_list):
        sid = entry.get("id") or f"sfx_{idx + 1:02d}"
        src = entry.get("src") or entry.get("path")
        if not src:
            errors.append(f"[{sid}] SFX entry missing 'src'.")
            continue
        p = resolve_asset_path(str(src), base_dir)
        if not p.is_file():
            errors.append(f"[{sid}] Missing SFX file: {p}")
        else:
            start_s = float(entry.get("start_seconds") or 0.0)
            if video_duration > 0 and start_s >= video_duration:
                warnings.append(
                    f"[{sid}] SFX start_seconds ({start_s:.2f}s) >= video duration ({video_duration:.2f}s)."
                )
    if sfx_list:
        info.append(f"SFX entries checked: {len(sfx_list)}.")

    if not probed_narrs and not music and not sfx_list:
        warnings.append("No audio tracks configured in edit_plan.")

    return {
        "valid": len(errors) == 0,
        "video_duration": round(video_duration, 3),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "narration_adjustments": narration_adjustments,
    }


def validate_edit_plan_file(path: str | Path, base_dir: str | Path | None = None) -> dict[str, Any]:
    p = Path(path).resolve()
    data = json.loads(p.read_text(encoding="utf-8"))
    root = Path(base_dir).resolve() if base_dir else p.parent
    return validate_edit_plan(data, root)
