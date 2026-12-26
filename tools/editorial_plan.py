"""Validation of caption plans before rendering."""

import math
from copy import deepcopy


EDITORIAL_STYLES = {"spatial", "editorial", "editorial_hybrid", "editorial_cinema"}
KINETIC_STYLES = {"kinetic", "kinetic_stack", "belmar_stack"}
MOTION_STYLES = {"motion", "motion_broll", "broll", "typo_broll"}
COMPOSED_CAPTION_STYLES = EDITORIAL_STYLES | KINETIC_STYLES | MOTION_STYLES
# The animated style that a composed one uses, when nobody wrote a caption plan for the clip.
ANIMATED = {**dict.fromkeys(EDITORIAL_STYLES, "editorial"), "spatial": "spatial",
            **dict.fromkeys(KINETIC_STYLES, "kinetic"), **dict.fromkeys(MOTION_STYLES, "motion")}


def apply_animation_policy(plan, source_words=None):
    """Conservatively cap flicker without mutating the authored plan.

    Source timestamps take precedence over held caption durations. Unknown
    pauses never earn a flicker. Metadata is a hint, not trusted acoustic proof.
    """
    from tools.editorial_style import load_editorial_style
    from tools.editorial_subtitles import is_valid_hero_word
    policy = load_editorial_style()["animation_policy"]
    result = deepcopy(plan)
    entries = []
    for scene in result.get("scenes", []):
        if scene["type"] == "zigzag":
            res = scene.get("resolution", {})
            res_words = res if isinstance(res, list) else res.get("words", [])
            amorce = scene.get("amorce", [])
            if isinstance(amorce, dict):
                amorce = amorce.get("words", [amorce])
            entries.extend(amorce + [scene["hero"]] + res_words)
        else:
            entries.extend(scene.get("words", []))
    acoustic = sorted(source_words if source_words is not None else entries, key=lambda w: float(w["start"]))
    used = 0
    for entry in sorted(entries, key=lambda w: float(w["start"])):
        if entry.get("animation") != "neon_flicker":
            continue
        matches = [i for i, w in enumerate(acoustic) if abs(float(w["start"]) - float(entry["start"])) < 0.001]
        pause = 0.0
        if matches:
            index = matches[0]
            if index + 1 < len(acoustic):
                pause = float(acoustic[index + 1]["start"]) - float(acoustic[index]["end"])
        if used >= policy["flicker_max_per_clip"] or pause < policy["flicker_min_pause_seconds"] or not is_valid_hero_word(entry.get("text", "")):
            entry["animation"] = policy["overflow_animation"]
        else:
            used += 1
    result["animation_policy_applied"] = True
    return result


def validate_caption_plan(plan, template=None):
    style = template or plan.get("style")
    if style in MOTION_STYLES:
        from tools.motion_subtitles import validate_motion_plan

        return validate_motion_plan(plan)
    if style in KINETIC_STYLES:
        from tools.kinetic_subtitles import validate_kinetic_plan

        return validate_kinetic_plan(plan)
    return validate_editorial_plan(plan)


def validate_editorial_plan(plan):
    """Reject ambiguous timing and overloaded zigzags instead of silently rendering them."""
    from tools.editorial_subtitles import is_valid_hero_word

    if not isinstance(plan, dict) or not isinstance(plan.get("scenes"), list) or not plan["scenes"]:
        raise ValueError("Editorial plan must contain non-empty scenes")
    previous_end = -1.0
    for index, scene in enumerate(plan["scenes"]):
        label = f"Scene {index + 1}"
        start, end = float(scene["start"]), float(scene["end"])
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            raise ValueError(f"{label}: invalid interval")
        if start < previous_end - 0.001:
            raise ValueError(f"{label}: overlapping scenes")
        previous_end = end
        if scene["type"] == "zigzag":
            hero = scene.get("hero", {})
            tokens = hero.get("text", "").split()
            if len(tokens) != 1 or not is_valid_hero_word(tokens[0]):
                raise ValueError(f"{label}: hero must be one meaningful word")
            amorce = scene.get("amorce", [])
            if isinstance(amorce, dict):
                amorce = amorce.get("words", [amorce])
                scene["amorce"] = amorce
            resolution = scene.get("resolution", {})
            if isinstance(resolution, list):
                scene["resolution"] = {"words": resolution}
                resolution = scene["resolution"]
            res_words = resolution.get("words", [])
            for name, words in (("amorce", amorce), ("resolution", res_words)):
                if sum(len(w.get("text", "").split()) for w in words) > 2:
                    raise ValueError(f"{label}: {name} exceeds two words; use narrative_flow")
            entries = amorce + [hero] + res_words
        elif scene["type"] == "narrative_flow":
            entries = scene.get("words", [])
            if not entries:
                raise ValueError(f"{label}: missing words")
        else:
            raise ValueError(f"{label}: unsupported type")
        for entry in entries:
            word_start = float(entry["start"])
            word_end = float(entry["end"])
            if not math.isfinite(word_start) or not math.isfinite(word_end) or not start <= word_start < word_end <= end + 0.001:
                raise ValueError(f"{label}: word outside scene interval")
            if entry.get("animation") == "spring_pop":
                raise ValueError(f"{label}: spring_pop is forbidden")
    return plan
