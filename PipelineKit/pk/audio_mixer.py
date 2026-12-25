"""Structured FFmpeg multi-track audio mixer using -filter_complex_script.

Avoids PowerShell 5.1 filtergraph interpolation bugs (e.g. [3$($i+1):a]) and
long command-line escaping issues by writing UTF-8 filter scripts to disk.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from ._media import find_binary, probe_duration, resolve_asset_path, run_cmd


def _atempo_chain(speed: float) -> str:
    """Build an FFmpeg atempo chain valid for any positive speed factor."""
    if abs(speed - 1.0) < 0.001:
        return ""
    parts: list[str] = []
    remaining = float(speed)
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        parts.append("atempo=0.5")
        remaining /= 0.5
    parts.append(f"atempo={remaining:.4f}")
    return ",".join(parts)


def build_mix_plan(
    edit_plan: dict[str, Any],
    base_dir: Path,
    duration_override: float | None = None,
    target_lufs: float = -14.0,
    true_peak_db: float = -1.5,
    lra: float = 11.0,
    sample_rate: int = 48000,
) -> tuple[list[str], str, dict[str, Any]]:
    """Construct ffmpeg input args, filter_complex text, and summary metadata."""
    audio = edit_plan.get("audio") or {}
    total_dur = duration_override
    if total_dur is None:
        total_dur = edit_plan.get("target_duration_seconds")
    if total_dur is None:
        cuts = edit_plan.get("cuts") or []
        xfade = float(edit_plan.get("default_xfade_seconds") or 0.0)
        durs: list[float] = []
        for idx, c in enumerate(cuts):
            if "out_seconds" in c and c["out_seconds"] is not None:
                durs.append(max(0.0, float(c["out_seconds"]) - float(c.get("in_seconds") or 0.0)))
            elif c.get("source"):
                p = resolve_asset_path(str(c["source"]), base_dir)
                d = probe_duration(p) if p.is_file() else None
                durs.append(d or float(c.get("duration_seconds") or 0.0))
        if durs:
            total_dur = sum(durs) - max(0, len(durs) - 1) * xfade

    input_args: list[str] = []
    filters: list[str] = []
    next_idx = 0

    def add_input(path: Path, loop: bool = False) -> int:
        nonlocal next_idx
        if loop:
            input_args.extend(["-stream_loop", "-1"])
        input_args.extend(["-i", str(path)])
        idx = next_idx
        next_idx += 1
        return idx

    # --- 1) Narration bus ---
    narr_items = list(audio.get("narrations") or [])
    if audio.get("narration") and isinstance(audio["narration"], dict):
        one = dict(audio["narration"])
        one.setdefault("start_seconds", 0.0)
        narr_items.append(one)

    narr_labels: list[str] = []
    for i, item in enumerate(narr_items):
        src = item.get("src") or item.get("path")
        if not src:
            continue
        p = resolve_asset_path(str(src), base_dir)
        in_idx = add_input(p)
        vol = float(item.get("volume", 1.0))
        atempo = float(item.get("atempo", 1.0))
        delay_ms = max(0, int(round(float(item.get("start_seconds", 0.0)) * 1000)))
        chain = [
            f"aformat=sample_rates={sample_rate}:channel_layouts=stereo",
        ]
        tempo_str = _atempo_chain(atempo)
        if tempo_str:
            chain.append(tempo_str)
        if abs(vol - 1.0) > 0.001:
            chain.append(f"volume={vol:.4f}")
        if delay_ms > 0:
            chain.append(f"adelay={delay_ms}|{delay_ms}")
        label = f"nr{i}"
        filters.append(f"[{in_idx}:a]{','.join(chain)}[{label}]")
        narr_labels.append(f"[{label}]")

    has_narr = False
    if len(narr_labels) == 1:
        filters.append(f"{narr_labels[0]}anull[narr_bus]")
        has_narr = True
    elif len(narr_labels) > 1:
        filters.append(
            f"{''.join(narr_labels)}amix=inputs={len(narr_labels)}:duration=longest:"
            "dropout_transition=0:normalize=0[narr_bus]"
        )
        has_narr = True

    # --- 2) Music bus ---
    has_music = False
    music = audio.get("music")
    if isinstance(music, dict) and (music.get("src") or music.get("path")):
        m_path = resolve_asset_path(str(music.get("src") or music.get("path")), base_dir)
        loop = bool(music.get("loop", False))
        in_idx = add_input(m_path, loop=loop)
        vol = float(music.get("volume", 0.35))
        offset_s = float(music.get("offset_seconds", 0.0))
        atempo = float(music.get("atempo", 1.0))
        fade_in = float(music.get("fade_in_seconds", 0.0))
        fade_out = float(music.get("fade_out_seconds", 0.0))
        chain = [f"aformat=sample_rates={sample_rate}:channel_layouts=stereo"]
        if offset_s > 0.0:
            chain.append(f"atrim=start={offset_s:.3f},asetpts=PTS-STARTPTS")
        tempo_str = _atempo_chain(atempo)
        if tempo_str:
            chain.append(tempo_str)
        if total_dur and total_dur > 0:
            chain.append(f"atrim=duration={total_dur:.3f},asetpts=PTS-STARTPTS")
        if fade_in > 0.0:
            chain.append(f"afade=t=in:st=0:d={fade_in:.3f}")
        if fade_out > 0.0 and total_dur and total_dur > fade_out:
            chain.append(f"afade=t=out:st={total_dur - fade_out:.3f}:d={fade_out:.3f}")
        chain.append(f"volume={vol:.4f}")
        filters.append(f"[{in_idx}:a]{','.join(chain)}[music_raw]")
        has_music = True

    # --- 3) SFX bus ---
    sfx_labels: list[str] = []
    for i, item in enumerate(audio.get("sfx") or []):
        src = item.get("src") or item.get("path")
        if not src:
            continue
        p = resolve_asset_path(str(src), base_dir)
        in_idx = add_input(p)
        vol = float(item.get("volume", 0.85))
        delay_ms = max(0, int(round(float(item.get("start_seconds", 0.0)) * 1000)))
        fade_in = float(item.get("fade_in_seconds", 0.0))
        fade_out = float(item.get("fade_out_seconds", 0.0))
        trim_dur = item.get("duration_seconds")
        chain = [f"aformat=sample_rates={sample_rate}:channel_layouts=stereo"]
        if trim_dur is not None and float(trim_dur) > 0:
            d = float(trim_dur)
            chain.append(f"atrim=duration={d:.3f},asetpts=PTS-STARTPTS")
            if fade_out > 0.0 and d > fade_out:
                chain.append(f"afade=t=out:st={d - fade_out:.3f}:d={fade_out:.3f}")
        if fade_in > 0.0:
            chain.append(f"afade=t=in:st=0:d={fade_in:.3f}")
        if abs(vol - 1.0) > 0.001:
            chain.append(f"volume={vol:.4f}")
        if delay_ms > 0:
            chain.append(f"adelay={delay_ms}|{delay_ms}")
        label = f"sf{i}"
        filters.append(f"[{in_idx}:a]{','.join(chain)}[{label}]")
        sfx_labels.append(f"[{label}]")

    has_sfx = False
    if len(sfx_labels) == 1:
        filters.append(f"{sfx_labels[0]}anull[sfx_bus]")
        has_sfx = True
    elif len(sfx_labels) > 1:
        filters.append(
            f"{''.join(sfx_labels)}amix=inputs={len(sfx_labels)}:duration=longest:"
            "dropout_transition=0:normalize=0[sfx_bus]"
        )
        has_sfx = True

    if not (has_narr or has_music or has_sfx):
        raise ValueError("No valid audio inputs found in edit_plan['audio'].")

    # --- 4) Ducking music under narration (optional, default true when both exist) ---
    duck_cfg = audio.get("ducking") or {}
    duck_enabled = bool(duck_cfg.get("enabled", True)) and has_music and has_narr
    mix_inputs: list[str] = []

    if has_music:
        if duck_enabled:
            threshold = float(duck_cfg.get("threshold", 0.04))
            ratio = float(duck_cfg.get("ratio", 6.0))
            attack = float(duck_cfg.get("attack_ms", 60.0))
            release = float(duck_cfg.get("release_ms", 350.0))
            filters.append("[narr_bus]asplit=2[narr_mix][narr_sc]")
            filters.append(
                f"[music_raw][narr_sc]sidechaincompress="
                f"threshold={threshold:.4f}:ratio={ratio:.2f}:attack={attack:.1f}:release={release:.1f}"
                "[music_bus]"
            )
            mix_inputs.extend(["[narr_mix]", "[music_bus]"])
        else:
            filters.append("[music_raw]anull[music_bus]")
            mix_inputs.append("[music_bus]")
            if has_narr:
                mix_inputs.append("[narr_bus]")
    elif has_narr:
        mix_inputs.append("[narr_bus]")

    if has_sfx:
        mix_inputs.append("[sfx_bus]")

    if len(mix_inputs) == 1:
        pre_norm = mix_inputs[0]
    else:
        filters.append(
            f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=longest:"
            "dropout_transition=0:normalize=0[pre_norm]"
        )
        pre_norm = "[pre_norm]"

    out_cfg = edit_plan.get("audio_master") or {}
    i_lufs = float(out_cfg.get("target_lufs", target_lufs))
    tp_db = float(out_cfg.get("true_peak_db", true_peak_db))
    lra_val = float(out_cfg.get("lra", lra))
    final_chain = [f"loudnorm=I={i_lufs:.1f}:TP={tp_db:.1f}:LRA={lra_val:.1f}"]
    if total_dur and total_dur > 0:
        final_chain.append(f"apad=whole_dur={total_dur:.3f},atrim=duration={total_dur:.3f}")
    filters.append(f"{pre_norm}{','.join(final_chain)}[aout]")

    meta = {
        "narration_count": len(narr_labels),
        "has_music": has_music,
        "sfx_count": len(sfx_labels),
        "ducking_enabled": duck_enabled,
        "target_lufs": i_lufs,
        "true_peak_db": tp_db,
        "duration_seconds": round(total_dur, 3) if total_dur else None,
        "sample_rate": sample_rate,
    }
    return input_args, ";\n".join(filters), meta


def mix_audio_from_plan(
    edit_plan_path: str | Path,
    output_path: str | Path,
    duration_override: float | None = None,
    save_filter_script: str | Path | None = None,
) -> dict[str, Any]:
    """Render mixed master audio (.wav/.flac/.m4a/.aac) from an edit_plan JSON."""
    ep_path = Path(edit_plan_path).resolve()
    plan = json.loads(ep_path.read_text(encoding="utf-8"))
    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    input_args, filter_text, meta = build_mix_plan(
        plan,
        base_dir=ep_path.parent,
        duration_override=duration_override,
    )

    ffmpeg = find_binary("ffmpeg")
    temp_script = None
    try:
        if save_filter_script:
            script_path = Path(save_filter_script).resolve()
            script_path.parent.mkdir(parents=True, exist_ok=True)
            script_path.write_text(filter_text, encoding="utf-8")
        else:
            fd, tmp_name = tempfile.mkstemp(prefix="pk_mix_", suffix=".txt")
            script_path = Path(tmp_name)
            temp_script = script_path
            with open(fd, "w", encoding="utf-8") as f:
                f.write(filter_text)

        suffix = out_path.suffix.lower()
        codec_args: list[str]
        if suffix == ".wav":
            codec_args = ["-c:a", "pcm_s24le"]
        elif suffix == ".flac":
            codec_args = ["-c:a", "flac"]
        elif suffix in (".m4a", ".aac", ".mp4"):
            codec_args = ["-c:a", "aac", "-b:a", "192k"]
        else:
            codec_args = []

        cmd = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            *input_args,
            "-filter_complex_script",
            str(script_path),
            "-map",
            "[aout]",
            "-ar",
            str(meta["sample_rate"]),
            "-ac",
            "2",
            *codec_args,
            str(out_path),
        ]
        run_cmd(cmd, timeout=600)
    finally:
        if temp_script and temp_script.exists():
            try:
                temp_script.unlink()
            except OSError:
                pass

    meta["output_path"] = str(out_path)
    meta["output_duration_seconds"] = probe_duration(out_path)
    return meta
