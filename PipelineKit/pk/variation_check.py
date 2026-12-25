"""Storyboard variation, slideshow-risk, and local Tela prompt-hygiene checks."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any
import json

VAGUE_PHRASES = (
    "a person",
    "a beautiful",
    "modern",
    "futuristic",
    "cutting-edge",
    "in today's world",
    "sleek design",
    "stunning",
    "breathtaking",
    "amazing",
    "incredible",
    "dynamic",
    "vibrant",
    "很美",
    "非常震撼",
    "极具电影感",
    "高级感",
    "精美",
)

SINGLE_PERSON_MARKERS = (
    "single person",
    "single girl",
    "single boy",
    "single character",
    "exactly one",
    "not a character reference sheet",
    "not a turnaround",
    "not a split screen",
    "单人",
    "仅有一个",
)

ALLOWED_REF_MODES = {"ref2va", "ref2v", "viggle-swap", "viggle-edit"}


def check_scene_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Inspect a scene_plan dict and return structured findings."""
    scenes = plan.get("scenes") or []
    if not scenes:
        return {
            "verdict": "fail",
            "variation_score": 5.0,
            "slideshow_risk": 5.0,
            "warnings": [],
            "errors": ["No scenes found in scene_plan."],
            "tela_findings": [],
            "suggestions": ["Add scenes with shot_language, description, and engine_mode."],
            "stats": {"scene_count": 0},
        }

    warnings: list[str] = []
    errors: list[str] = []
    tela_findings: list[str] = []
    suggestions: list[str] = []

    n = len(scenes)
    shot_sizes: list[str] = []
    movements: list[str] = []
    lightings: set[str] = set()
    generic_hits = 0
    with_texture = 0
    with_intent = 0
    text_heavy = 0
    hero_indices: list[int] = []
    durations: list[float] = []

    for idx, sc in enumerate(scenes):
        sid = sc.get("id") or f"shot_{idx + 1:02d}"
        sl = sc.get("shot_language") or {}
        size = str(sl.get("shot_size") or "unspecified").lower()
        move = str(sl.get("camera_movement") or "unspecified").lower()
        light = sl.get("lighting_key")
        shot_sizes.append(size)
        movements.append(move)
        if light:
            lightings.add(str(light).lower())

        desc = str(sc.get("description") or "").strip()
        prompt = str(sc.get("prompt") or "")
        combined_low = f"{desc}\n{prompt}".lower()
        if any(phrase in desc.lower() for phrase in VAGUE_PHRASES):
            generic_hits += 1
        if sc.get("texture_keywords"):
            with_texture += 1
        if sc.get("shot_intent"):
            with_intent += 1
        if sc.get("text_only") or sc.get("on_screen_text_primary"):
            text_heavy += 1
        if sc.get("hero_moment"):
            hero_indices.append(idx)

        dur = sc.get("duration_seconds")
        if isinstance(dur, (int, float)) and dur > 0:
            durations.append(float(dur))
        else:
            warnings.append(f"[{sid}] Missing or non-positive duration_seconds.")

        # --- Local Tela / MiniMax-H3 guardrails (lessons from 2026-12-24 runs) ---
        engine_mode = str(sc.get("engine_mode") or "").lower()
        refs = sc.get("refs") or []
        has_char_ref = any(
            (isinstance(r, dict) and r.get("role", "character") == "character")
            or (isinstance(r, str) and r.strip())
            for r in refs
        )
        ref_is_sheet = bool(sc.get("ref_is_sheet")) or any(
            isinstance(r, dict) and r.get("is_sheet") for r in refs
        )

        if sc.get("empty_shot") and engine_mode in ALLOWED_REF_MODES and has_char_ref:
            msg = (
                f"[{sid}] empty_shot=true with {engine_mode} + character ref "
                "risks leaking the character into the scene; switch to fl2va/t2va without refs."
            )
            tela_findings.append(msg)
            errors.append(msg)
        elif engine_mode == "black" and refs:
            msg = (
                f"[{sid}] engine_mode='black' should not carry refs; "
                "generate clean solid clip with ffmpeg color filter instead."
            )
            tela_findings.append(msg)
            errors.append(msg)
        elif engine_mode in ALLOWED_REF_MODES and ref_is_sheet and not sc.get("allow_multi_person"):
            if not any(marker in combined_low for marker in SINGLE_PERSON_MARKERS):
                msg = (
                    f"[{sid}] Ref2VA uses a character sheet ref without single-person guardrail "
                    "(e.g. 'SINGLE PERSON ONLY' / 'NOT a character reference sheet')."
                )
                tela_findings.append(msg)
                warnings.append(msg)

    # --- Variation checks ---
    if n >= 4:
        size_counts = Counter(shot_sizes)
        top_size, top_count = size_counts.most_common(1)[0]
        if top_count / n > 0.5:
            warnings.append(
                f"Shot size '{top_size}' dominates {top_count}/{n} scenes ({top_count / n:.0%})."
            )
            suggestions.append("Alternate wide/medium/close-up shots to strengthen visual rhythm.")

        longest_run = 1
        cur_run = 1
        for i in range(1, n):
            if shot_sizes[i] == shot_sizes[i - 1] and shot_sizes[i] != "unspecified":
                cur_run += 1
                longest_run = max(longest_run, cur_run)
            else:
                cur_run = 1
        if longest_run >= 3:
            warnings.append(
                f"{longest_run} consecutive scenes share the same shot_size; break up the run."
            )

        static_count = sum(1 for m in movements if m in ("static", "unspecified"))
        if static_count / n > 0.6:
            warnings.append(
                f"{static_count}/{n} scenes are static or unspecified camera movement."
            )
            suggestions.append("Add purposeful motion (dolly_in, tracking, crane_up) to key beats.")

        if len(lightings) <= 1:
            warnings.append(
                f"Only {len(lightings)} distinct lighting_key value(s) across {n} scenes."
            )
            suggestions.append("Vary lighting keys across acts to mark emotional shifts.")

        if not hero_indices:
            warnings.append("No hero_moment flagged in scene_plan.")
            suggestions.append("Flag 1-2 visual peaks with hero_moment=true.")
        else:
            for h_idx in hero_indices:
                h_size = shot_sizes[h_idx]
                for offset in (-1, 1):
                    nb = h_idx + offset
                    if 0 <= nb < n and h_size != "unspecified" and shot_sizes[nb] == h_size:
                        warnings.append(
                            f"Hero scene #{h_idx + 1} matches neighbor #{nb + 1} shot_size ('{h_size}')."
                        )

        if with_texture < n * 0.3:
            warnings.append(f"Only {with_texture}/{n} scenes include texture_keywords.")
        if with_intent < n * 0.5:
            warnings.append(f"Only {with_intent}/{n} scenes explain shot_intent.")

    if generic_hits >= max(1, int(n * 0.3 + 0.999)):
        warnings.append(
            f"{generic_hits}/{n} scene descriptions contain vague buzzwords."
        )
        suggestions.append("Replace vague adjectives with concrete objects, lighting, and material cues.")

    # --- Compact slideshow risk (0..5, lower is better) ---
    repetition_risk = min(5.0, (Counter(shot_sizes).most_common(1)[0][1] / n) * 4.0) if n else 5.0
    static_ratio = sum(1 for m in movements if m in ("static", "unspecified")) / n if n else 1.0
    motion_risk = min(5.0, static_ratio * 4.5)
    intent_risk = min(5.0, (1.0 - with_intent / n) * 4.0) if n else 5.0
    text_risk = min(5.0, (text_heavy / n) * 5.0) if n else 0.0
    slideshow_risk = round((repetition_risk + motion_risk + intent_risk + text_risk) / 4.0, 2)

    variation_score = round(min(5.0, len(errors) * 1.2 + len(warnings) * 0.45), 2)
    if errors or variation_score >= 4.0:
        verdict = "fail"
    elif variation_score >= 2.8:
        verdict = "revise"
    elif variation_score >= 1.5:
        verdict = "acceptable"
    else:
        verdict = "strong"

    return {
        "verdict": verdict,
        "variation_score": variation_score,
        "slideshow_risk": slideshow_risk,
        "errors": errors,
        "warnings": warnings,
        "tela_findings": tela_findings,
        "suggestions": list(dict.fromkeys(suggestions)),
        "stats": {
            "scene_count": n,
            "total_planned_duration": round(sum(durations), 2),
            "unique_shot_sizes": len(set(shot_sizes) - {"unspecified"}),
            "unique_lightings": len(lightings),
            "hero_count": len(hero_indices),
            "tela_finding_count": len(tela_findings),
        },
    }


def check_scene_plan_file(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    data = json.loads(p.read_text(encoding="utf-8"))
    return check_scene_plan(data)
