"""
Découpage / compactage des silences longs pour Shorty AI.

Principe : les silences sont dérivés des timestamps mot-à-mot Whisper.
- Silences < threshold (1.0s) : conservés tels quels.
- Silences >= threshold : réduits à `keep_silence` (0.75s de silence conservé,
  soit ~0.8s au total avec l'attaque naturelle du mot suivant).

Sortie : vidéo compactée + transcript remappé (timestamps cohérents avec la
nouvelle timeline), pour que tout le pipeline (sous-titres, plan éditorial)
fonctionne sans modification.
"""

import json
import os
import subprocess
from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional

THRESHOLD_DEFAULT = 1.0
KEEP_SILENCE_DEFAULT = 0.8  # silence conservé pour les pauses longues (résultat ~0.8s)
ATTACK_LEAD = 0.05
TRAIL_TAIL = 0.15
MIN_SEGMENT = 0.3


def _load_words(transcript_data_or_path) -> List[Dict[str, Any]]:
    from tools.boundary import load_all_words
    return load_all_words(transcript_data_or_path)


def compute_intervals(
    words: List[Dict[str, Any]],
    clip_start: float,
    clip_end: float,
    threshold: float = THRESHOLD_DEFAULT,
    keep_silence: float = KEEP_SILENCE_DEFAULT,
) -> List[Tuple[float, float]]:
    """Retourne la liste des intervalles (orig_start, orig_end) à conserver."""
    if not words:
        return [(clip_start, clip_end)]

    # Filtrer les mots dans la plage du clip
    in_range = [w for w in words if w["end"] > clip_start and w["start"] < clip_end]
    if not in_range:
        return [(clip_start, clip_end)]

    segments: List[Tuple[float, float]] = []
    seg_start = max(clip_start, in_range[0]["start"] - ATTACK_LEAD)

    for i, w in enumerate(in_range):
        if i == len(in_range) - 1:
            seg_end = min(clip_end, w["end"] + TRAIL_TAIL)
            if seg_end > seg_start:
                segments.append((seg_start, seg_end))
            break

        nxt = in_range[i + 1]
        gap = nxt["start"] - w["end"]

        if gap < threshold:
            # silence court : on continue, pas de coupure
            continue
        else:
            # silence long : on réduit à keep_silence
            seg_end = min(clip_end, w["end"] + keep_silence)
            if seg_end > seg_start and (seg_end - seg_start) >= MIN_SEGMENT:
                segments.append((seg_start, seg_end))
            elif seg_end > seg_start:
                # micro-segment : fusionner avec le précédent si possible
                if segments:
                    prev_s, prev_e = segments[-1]
                    segments[-1] = (prev_s, max(prev_e, seg_end))
                else:
                    segments.append((seg_start, seg_end))
            seg_start = max(clip_start, nxt["start"])  # pas d'attaque négative au redémarrage? garder 0 lead

    # Fusion des micro-segments trop courts avec le précédent
    merged: List[Tuple[float, float]] = []
    for s, e in segments:
        if merged and (e - s) < MIN_SEGMENT:
            ps, pe = merged[-1]
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    # Nettoyage : supprimer les segments vides / inversés
    cleaned = [(s, e) for (s, e) in merged if e - s > 1e-3]
    if not cleaned:
        cleaned = [(clip_start, clip_end)]
    return cleaned


def build_mapping(intervals: List[Tuple[float, float]]) -> Tuple[List[Tuple[float, float, float, float]], float]:
    """Retourne (mapping, total_duration). mapping: (o_start, o_end, n_start, n_end)."""
    mapping = []
    cursor = 0.0
    for a, b in intervals:
        dur = max(1e-6, b - a)
        mapping.append((a, b, cursor, cursor + dur))
        cursor += dur
    return mapping, cursor


def remap_time(t: float, mapping: List[Tuple[float, float, float, float]]) -> float:
    for o_s, o_e, n_s, n_e in mapping:
        if o_s <= t <= o_e:
            frac = (t - o_s) / max(1e-9, o_e - o_s)
            return n_s + frac * (n_e - n_s)
    if not mapping:
        return t
    if t < mapping[0][0]:
        return mapping[0][2]
    return mapping[-1][3]


def remap_word(w: Dict[str, Any], mapping) -> Dict[str, Any]:
    nw = dict(w)
    nw["start"] = round(remap_time(float(w["start"]), mapping), 3)
    nw["end"] = round(remap_time(float(w["end"]), mapping), 3)
    if nw["end"] <= nw["start"]:
        nw["end"] = nw["start"] + 0.05
    return nw


def remap_transcript(transcript: Dict[str, Any], mapping, clip_start: float, clip_end: float) -> Dict[str, Any]:
    """Remappe un transcript complet (segments + words) pour la plage du clip compacté."""
    import copy
    new_data = copy.deepcopy(transcript)
    # On ne garde que les mots de la plage, remappés
    all_words = _load_words(transcript)
    in_range = [w for w in all_words if w["end"] > clip_start and w["start"] < clip_end]
    new_words = [remap_word(w, mapping) for w in in_range]

    # Reconstruire segments minimaux : un seul segment contenant tous les mots remappés
    if new_words:
        new_data["segments"] = [{
            "start": new_words[0]["start"],
            "end": new_words[-1]["end"],
            "text": " ".join(w.get("word", "") for w in new_words),
            "words": new_words,
        }]
    else:
        new_data["segments"] = []
    # duration sera fixée par l'appelant
    return new_data


def remap_plan(plan: Dict[str, Any], mapping) -> Dict[str, Any]:
    """Remappe récursivement tous les champs start/end d'un plan éditorial."""
    import copy
    def _walk(obj):
        if isinstance(obj, dict):
            out = {}
            for k, v in obj.items():
                if k in ("start", "end") and isinstance(v, (int, float)):
                    out[k] = round(remap_time(float(v), mapping), 3)
                else:
                    out[k] = _walk(v)
            return out
        if isinstance(obj, list):
            return [_walk(x) for x in obj]
        return obj
    return _walk(copy.deepcopy(plan))


def _build_ffmpeg_cmd(intervals, input_video, output_video) -> List[str]:
    n = len(intervals)
    # Construction des filtres trim par segment
    v_parts = []
    a_parts = []
    v_labels = []
    a_labels = []
    for idx, (a, b) in enumerate(intervals):
        vl = f"v{idx}"
        al = f"a{idx}"
        v_labels.append(f"[{vl}]")
        a_labels.append(f"[{al}]")
        v_parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[{vl}]")
        a_parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[{al}]")
    v_concat = "".join(v_labels) + f"concat=n={n}:v=1:a=0[vout]"
    a_concat = "".join(a_labels) + f"concat=n={n}:v=0:a=1[aout]"
    filter_complex = ";".join(v_parts + a_parts + [v_concat, a_concat])
    from tools.ffmpeg import get_optimal_encoder
    enc_info = get_optimal_encoder()
    return [
        "-y",
        "-i", str(input_video),
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", enc_info["vcodec"],
        *enc_info["extra_args"],
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(output_video),
    ]


def compact_silences(
    video_path: str,
    transcript_path: Optional[str] = None,
    threshold: float = THRESHOLD_DEFAULT,
    keep_silence: float = KEEP_SILENCE_DEFAULT,
    clip_start: Optional[float] = None,
    clip_end: Optional[float] = None,
    output_video: Optional[str] = None,
    output_transcript: Optional[str] = None,
    editorial_plan: Optional[dict] = None,
    output_plan: Optional[str] = None,
) -> Dict[str, Any]:
    """Compacte les silences longs d'une vidéo.

    Retourne un dict avec les chemins produits et le mapping.
    """
    from tools.ffmpeg import get_ffmpeg_exe, run_ffmpeg, get_video_metadata

    v_path = Path(video_path)
    if not v_path.exists():
        cand = Path("input") / video_path
        if cand.exists():
            v_path = cand
        else:
            raise FileNotFoundError(f"Vidéo introuvable : {video_path}")

    # Transcript
    transcript = None
    if transcript_path and Path(transcript_path).exists():
        with open(transcript_path, "r", encoding="utf-8") as f:
            transcript = json.load(f)

    if clip_start is None:
        clip_start = 0.0
    if clip_end is None:
        clip_end = get_video_metadata(v_path)["duration"]

    words = _load_words(transcript) if transcript else []

    intervals = compute_intervals(words, clip_start, clip_end, threshold, keep_silence)
    mapping, new_duration = build_mapping(intervals)

    # Sortie vidéo
    if output_video is None:
        out_dir = Path("temp")
        out_dir.mkdir(parents=True, exist_ok=True)
        output_video = str(out_dir / f"{v_path.stem}_compact.mp4")
    out_v = Path(output_video)
    out_v.parent.mkdir(parents=True, exist_ok=True)

    cmd = _build_ffmpeg_cmd(intervals, v_path, out_v)
    ffmpeg_exe = get_ffmpeg_exe()
    full_cmd = [ffmpeg_exe] + cmd
    # run_ffmpeg attend des args sans exe
    run_ffmpeg(cmd)

    # Transcript remappé
    resolved_video = str(out_v.resolve())
    result = {
        "video": resolved_video,
        "output_video": resolved_video,
        "duration": round(new_duration, 3),
        "intervals": intervals,
        "mapping": mapping,
    }

    if transcript is not None:
        new_transcript = remap_transcript(transcript, mapping, clip_start, clip_end)
        new_transcript["duration"] = round(new_duration, 3)
        if output_transcript is None:
            output_transcript = str(Path("temp") / f"{Path(transcript_path).stem}_compact.json")
        Path(output_transcript).parent.mkdir(parents=True, exist_ok=True)
        with open(output_transcript, "w", encoding="utf-8") as f:
            json.dump(new_transcript, f, ensure_ascii=False, indent=2)
        resolved_tr = str(Path(output_transcript).resolve())
        result["transcript"] = resolved_tr
        result["output_transcript"] = resolved_tr

    if editorial_plan is not None:
        new_plan = remap_plan(editorial_plan, mapping)
        if output_plan:
            Path(output_plan).parent.mkdir(parents=True, exist_ok=True)
            with open(output_plan, "w", encoding="utf-8") as f:
                json.dump(new_plan, f, ensure_ascii=False, indent=2)
            resolved_pl = str(Path(output_plan).resolve())
            result["plan"] = resolved_pl
            result["output_plan"] = resolved_pl
        else:
            result["plan_obj"] = new_plan

    return result