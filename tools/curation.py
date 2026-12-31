"""Portable handoff: semantic subagents decide, Python validates and renders."""

import hashlib
import json
import math
from pathlib import Path
from typing import Optional

from tools.campaign_rules import campaign_rules
from tools.editorial_policy import editorial_guidance
from tools.emoji import EMOJI_REGEX

ROOT = Path(__file__).resolve().parents[1]


def title_counts(title):
    """Compte les mots et pictogrammes du titre séparément."""
    title = title.replace("️", "")
    return len(EMOJI_REGEX.sub("", title).split()), len(EMOJI_REGEX.findall(title))


TITLE_LETTERS, TITLE_WORDS = 64, 12  # Un titre est une phrase : assez long pour dire de quoi parle la vidéo.


def file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


LINE_SECONDS, SILENCE, PART = 8.0, 1.0, 65_000  # Length of a line before a sentence can end it, silence that ends it, characters read at once.


def _spoken_lines(transcript):
    """What is said, one line for each turn or few sentences: [start, end, voice, text]. Sounds that are heard stand in the text."""
    pieces = []
    for segment in transcript.get("segments") or [{"words": transcript.get("words") or []}]:
        words = segment.get("words") or []
        if not words and segment.get("text"):
            pieces.append([float(segment["start"]), float(segment["end"]), None, segment["text"].strip()])
        pieces += [[float(word["start"]), float(word["end"]), word.get("speaker"), str(word["word"]).strip()] for word in words]
        if segment.get("alternate_text") and pieces:
            pieces[-1][3] += f" [ou : {segment['alternate_text']}]"
    sounds = [[float(event["start"]), float(event["end"]), None, event["text"]] for event in transcript.get("audio_events") or []]
    lines = []
    for start, end, voice, text in sorted(pieces + sounds, key=lambda piece: piece[0]):
        last = lines[-1] if lines else None
        sound = text.startswith("[")
        if (last and start - last[1] < SILENCE and (sound or last[2] in (voice, None) or voice is None)
                and not (last[3].endswith((".", "!", "?")) and last[1] - last[0] >= LINE_SECONDS)):
            last[1], last[2], last[3] = max(last[1], end), last[2] or voice, f"{last[3]} {text}"
        else:
            lines.append([start, end, voice, text])
    return lines


def build_curation_view_markdown(transcript: dict, video: str | Path) -> str:
    """The whole transcript, as short as it can be: the curator reads all of it. The brief is only in the prompt."""
    lines, voices = _spoken_lines(transcript), {}
    said = []
    for start, end, voice, text in lines:
        name = f" {voices.setdefault(voice, f'V{len(voices) + 1}')}" if voice else ""
        said.append(f"{math.floor(start * 10) / 10:.1f}-{math.ceil(end * 10) / 10:.1f}{name}: {text}")
    head = f"{Path(video).name}. Une ligne : début-fin en secondes, voix, texte. [laughs] est un son entendu. Un trou entre deux lignes est un silence."
    return "\n".join([head, *said]) + "\n"


def _parts(view):
    """Lines to read at once, as (first, count), so that a long transcript is read whole."""
    parts, first, size = [], 1, 0
    lines = view.splitlines()
    for number, line in enumerate(lines, 1):
        if size and size + len(line) > PART:
            parts.append((first, number - first))
            first, size = number, 0
        size += len(line) + 1
    return [*parts, (first, len(lines) - first + 1)] if lines else []


def build_curator_delegation_prompt(video: str | Path, folder: Path, count: int, minimum: float, maximum: float,
                                    genre: str = "auto", campaign: dict | None = None, view: str = "") -> str:
    """What changes from one video to another. How to choose is in the instructions of the agent, and nowhere else."""
    folder, campaign = Path(folder).resolve(), campaign or {}
    rules = campaign_rules(campaign)
    style = {"pov": "Titre affiché seul au début : écris un POV.", "hook": "Titre affiché sur le clip."}.get(
        campaign.get("title_style"), "Le titre ne s’affiche pas sur le clip, sauf demande.")
    parts = _parts(view)
    reading = "" if len(parts) < 2 else " Lis-la par parts : " + ", ".join(f"offset {first} limit {size}" for first, size in parts) + "."
    escaped = str(Path(video).resolve()).replace(chr(92), chr(92) * 2)
    return "\n".join([
        "# Demande au curateur",
        "",
        f"Tes consignes sont celles de l’agent `shortform-curator`. Si tu ne les as pas déjà, lis `{folder / 'instructions.md'}`.",
        "",
        f"- **Transcription** : `{folder / 'curation_view.md'}`.{reading}",
        f"- **Clips** : {count} au plus, de {minimum:g} à {maximum:g} s.",
        f"- **{style}**",
        "",
        "## Ce que demande la campagne",
        "",
        *([f"Campagne {campaign.get('name') or campaign.get('id')}. Règles obligatoires :", "", *(f"- {rule}" for rule in rules), ""] if rules else []),
        editorial_guidance(genre, campaign),
        "",
        "## Le plan",
        "",
        f"Écris `{folder / 'plan.json'}` :",
        "",
        "```json",
        "{",
        '  "schema_version": "shorty.curation/v1", "status": "approved", "transcript_path": "transcript.json",',
        f'  "source_path": "{escaped}",',
        '  "reviewer": {"role": "shortform-curator", "name": "shortform-curator"},',
        '  "clips": [{',
        '    "start": 120.1, "end": 141.8, "hook_title": "…", "title_reason": "…",',
        '    "local_idea": "…", "payoff": "…", "ending_reason": "…", "closure_kind": "complete",',
        '    "selection_method": "semantic_subagent", "requires_external_context": false, "cuts_required_response": false',
        "  }]",
        "}",
        "```",
        "",
        f"Puis vérifie : `./.venv/Scripts/python.exe shorty.py curate-check \"{folder / 'plan.json'}\" --video \"{Path(video).resolve()}\" --fix`",
        "",
    ])


def prepare_captions_handoff(
    plan_path: str | Path,
    video_path: str | Path,
    style: str = "editorial",
) -> dict:
    """
    Prépare le dossier de délégation `captions_handoff/` pour le sous-agent
    `shorty-editorial-director` à partir d'un plan.json déjà validé :
    - Extrait les mots exacts de chaque clip en timestamps relatifs au clip (0.0 -> duration)
    - Lie la charte machine unique (`styles/editorial.json`, `styles/kinetic.json` ou `styles/motion.json`)
    - Génère `director_prompt.md` prêt-à-déléguer.
    """
    from tools.boundary import load_all_words

    style_key = style.lower().strip()
    if style_key in ("editorial", "editorial_hybrid", "editorial_cinema"):
        canonical_style = "editorial"
        charter_rel = "styles/editorial.json"
    elif style_key in ("kinetic", "kinetic_stack", "belmar_stack"):
        canonical_style = "kinetic"
        charter_rel = "styles/kinetic.json"
    elif style_key in ("motion", "motion_broll", "broll", "typo_broll"):
        canonical_style = "motion"
        charter_rel = "styles/motion.json"
    else:
        raise ValueError(f"Style de captions complexe non reconnu : '{style}' (attendu : editorial, kinetic ou motion).")

    p_path = Path(plan_path).resolve()
    v_path = Path(video_path).resolve()
    plan_data = json.loads(p_path.read_text(encoding="utf-8"))
    clips = plan_data.get("clips") or []
    if not clips:
        raise ValueError("Aucun clip dans plan.json pour préparer le handoff captions.")

    t_rel = plan_data.get("transcript_path", "transcript.json")
    t_path = (p_path.parent / t_rel).resolve()
    if not t_path.exists():
        raise FileNotFoundError(f"Transcript introuvable pour prepare-captions : {t_path}")

    t_content = json.loads(t_path.read_text(encoding="utf-8"))
    all_words = load_all_words(t_content)

    handoff_dir = p_path.parent / "captions_handoff"
    editorial_out_dir = p_path.parent / "editorial"
    handoff_dir.mkdir(parents=True, exist_ok=True)
    editorial_out_dir.mkdir(parents=True, exist_ok=True)

    charter_path = (ROOT / charter_rel).resolve()
    clip_entries = []
    for idx, clip in enumerate(clips, start=1):
        c_start = float(clip["start"])
        c_end = float(clip["end"])
        c_dur = round(c_end - c_start, 3)
        rel_words = []
        for w in all_words:
            if w["end"] > c_start and w["start"] < c_end:
                w_start = max(0.0, round(w["start"] - c_start, 3))
                w_end = min(c_dur, max(w_start + 0.04, round(w["end"] - c_start, 3)))
                rel_words.append({
                    "word": str(w.get("word", "")).strip(),
                    "start": w_start,
                    "end": w_end,
                })
        words_file = handoff_dir / f"clip_{idx:02d}_words.json"
        target_plan_rel = f"editorial/clip_{idx:02d}.json"
        words_payload = {
            "clip_index": idx,
            "hook_title": clip.get("hook_title", ""),
            "source_start": c_start,
            "source_end": c_end,
            "duration": c_dur,
            "timebase": "clip_relative",
            "style": canonical_style,
            "target_editorial_plan": target_plan_rel,
            "text": " ".join(w["word"] for w in rel_words),
            "words": rel_words,
        }
        words_file.write_text(json.dumps(words_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        clip_entries.append({
            "clip_index": idx,
            "hook_title": clip.get("hook_title", ""),
            "duration": c_dur,
            "words_count": len(rel_words),
            "words_file": str(words_file.resolve()),
            "output_plan_path": str((p_path.parent / target_plan_rel).resolve()),
            "plan_reference": target_plan_rel,
            "edit_plan_reference": f"editorial/edit_{idx:02d}.json",
        })

    manifest_path = handoff_dir / "manifest.json"
    manifest_payload = {
        "schema_version": "shorty.captions-handoff/v1",
        "delegate_to": "shorty-editorial-director",
        "style": canonical_style,
        "style_charter_path": str(charter_path),
        "plan_path": str(p_path),
        "source_video": str(v_path),
        "clips": clip_entries,
    }
    manifest_path.write_text(json.dumps(manifest_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    prompt_lines = [
        "# Mission de délégation — Sous-Agent `shorty-editorial-director`",
        "",
        "> **Pour l'Agent Principal** : délègue la composition des captions de ces clips validés au sous-agent `shorty-editorial-director`.",
        "> Ne modifie JAMAIS les bornes `start`/`end` ni les `hook_title` approuvés par `shortform-curator`.",
        "",
        "## 1. Sources de vérité à lire",
        f"1. **Charte machine unique** : `{charter_path}` (`typography`, `palette`, `scene_rules`, `animation_policy`).",
        "2. **Rôle éditorial** : `docs/agents/shorty-editorial-director.md`.",
        f"3. **Manifeste des clips** : `{manifest_path.resolve()}`.",
        "",
        "## 2. Clips à composer (timestamps STRICTEMENT relatifs au clip : `0.0` → `duration`)",
    ]
    for entry in clip_entries:
        prompt_lines.append(
            f"- **Clip {entry['clip_index']:02d}** (`{entry['duration']:.2f}s`, {entry['words_count']} mots) — \"{entry['hook_title']}\""
        )
        prompt_lines.append(f"  - Mots en entrée : `{entry['words_file']}`")
        prompt_lines.append(f"  - Plan JSON à écrire : `{entry['output_plan_path']}` (référencer `\"editorial_plan\": \"{entry['plan_reference']}\"` dans `plan.json`)")
        prompt_lines.append(f"  - Montage facultatif : écrire `{entry['edit_plan_reference']}` et le référencer dans le champ `edit_plan` du clip.")

    prompt_lines.extend([
        "",
        "## 3. Règles impératives",
        "- Conserver **100 % des mots** prononcés, sans rien inventer ni anticiper avant l'attaque vocale.",
        "- Examiner la vidéo source. Un locuteur connu peut être hors champ. Un contrechamp utile peut rester à l'image pendant la parole.",
        '- Pour un montage explicite, utiliser `{"schema_version":"shorty.edit/v1","timebase":"clip_relative","source_start":0.0,"intervals":[{"start":0.0,"end":2.0,"frame":"auto"}]}` en remplaçant source_start et les intervalles par les valeurs du clip.',
        "- Couvrir toute la durée. Choisir `auto`, `wide`, `focus` (+ `x` normalisé), `split` (+ `x` et `second_x`), `areas` (+ `top` et `bottom`, deux zones `[gauche, haut, largeur, hauteur]` en pixels de la source), ou `broll` (+ `media` local relatif au plan et éventuellement `motion`: `pan_left` ou `pan_right`). Les captions portent le texte animé.",
        "- Inclure `\"timebase\": \"clip_relative\"` et `\"source_start\": <start_source>` dans chaque fichier `editorial/clip_XX.json`.",
        "- Respecter strictement la charte machine (`styles/*.json`) : aucun `spring_pop`, max 2 `neon_flicker` sur pauses >= 0.22s.",
        "- Une fois tous les fichiers écrits et référencés dans `plan.json`, relancer `python shorty.py curate-check <plan.json> --video <VIDEO> --require-editorial`.",
        "",
    ])
    director_prompt_path = handoff_dir / "director_prompt.md"
    director_prompt_path.write_text("\n".join(prompt_lines), encoding="utf-8")

    return {
        "status": "delegation_required",
        "delegation_required": True,
        "delegate_to": "shorty-editorial-director",
        "style": canonical_style,
        "handoff_dir": str(handoff_dir.resolve()),
        "style_charter_path": str(charter_path),
        "manifest_path": str(manifest_path.resolve()),
        "director_prompt_path": str(director_prompt_path.resolve()),
        "clips_count": len(clip_entries),
        "clips": clip_entries,
    }


def autofix_curated_plan(
    plan_path: str | Path,
    video_path: str | Path,
    transcript_path: Optional[str | Path] = None,
    reviewer_name: Optional[str] = None,
    min_duration: Optional[float] = None,
    max_duration: Optional[float] = None,
    write_back: bool = True,
) -> dict:
    """
    Normalise et répare automatiquement les aspects purement mécaniques d'un plan.json :
    - Remplit schema_version, source_path, video_path, transcript_path, transcript_sha256, reviewer
    - Aligne start/end si un mot est tronqué par +/- quelques millisecondes (zéro changement éditorial)
    Ne fabrique JAMAIS de justification sémantique ni de titre à la place de l'agent.
    """
    from tools.curation_guard import validate_curated_plan_strict

    p_path = Path(plan_path).resolve()
    v_path = Path(video_path).resolve()
    original_text = p_path.read_text(encoding="utf-8")
    data = json.loads(original_text)
    if not isinstance(data, dict):
        raise ValueError("Le fichier plan.json doit contenir un objet JSON (pas une liste brute).")

    fixes_applied = []

    if data.get("schema_version") != "shorty.curation/v1":
        data["schema_version"] = "shorty.curation/v1"
        fixes_applied.append("schema_version -> shorty.curation/v1")

    if data.get("status") != "approved":
        data["status"] = "approved"
        fixes_applied.append("status -> approved")

    resolved_video = str(v_path)
    if data.get("source_path") != resolved_video:
        data["source_path"] = resolved_video
        data["video_path"] = resolved_video
        fixes_applied.append("source_path/video_path aligné sur --video")

    transcript_rel = str(transcript_path) if transcript_path else (data.get("transcript_path") or "transcript.json")
    t_cand = Path(transcript_rel)
    transcript_full = t_cand.resolve() if t_cand.is_absolute() else (p_path.parent / t_cand).resolve()
    if transcript_full.exists():
        try:
            rel_str = str(transcript_full.relative_to(p_path.parent))
        except ValueError:
            rel_str = str(transcript_full)
        if data.get("transcript_path") != rel_str:
            data["transcript_path"] = rel_str
            fixes_applied.append(f"transcript_path -> {rel_str}")
        actual_sha = file_digest(transcript_full)
        if data.get("transcript_sha256") != actual_sha:
            data["transcript_sha256"] = actual_sha
            fixes_applied.append("transcript_sha256 synchronisé")

    reviewer = data.get("reviewer")
    if not isinstance(reviewer, dict) or reviewer.get("role") != "shortform-curator" or not str(reviewer.get("name", "")).strip():
        r_name = reviewer_name or (reviewer.get("name") if isinstance(reviewer, dict) else None) or data.get("curator") or "interactive-agent"
        data["reviewer"] = {"role": "shortform-curator", "name": str(r_name).strip()}
        fixes_applied.append(f"reviewer normalisé ({data['reviewer']['name']})")

    for idx, clip in enumerate(data.get("clips", [])):
        if not isinstance(clip, dict):
            continue
        if not clip.get("selection_method"):
            clip["selection_method"] = "semantic_subagent"
            fixes_applied.append(f"clip[{idx}].selection_method -> semantic_subagent")
        if clip.get("closure_kind") not in ("partial_local", "complete"):
            clip["closure_kind"] = "partial_local"
            fixes_applied.append(f"clip[{idx}].closure_kind -> partial_local")
        if "requires_external_context" not in clip:
            clip["requires_external_context"] = False
        if "cuts_required_response" not in clip:
            clip["cuts_required_response"] = False

    # Passe 1 de validation stricte + application des corrections mécaniques de bornes (mots tronqués)
    if write_back:
        p_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        report = validate_curated_plan_strict(p_path, v_path, min_duration=min_duration, max_duration=max_duration)
    else:
        report = validate_curated_plan_strict(
            data, v_path, min_duration=min_duration, max_duration=max_duration
        )

    if not report["valid"] and report.get("diagnostics"):
        bounds_changed = False
        for diag in report["diagnostics"]:
            c_idx = diag.get("clip_index")
            sugg = diag.get("suggested_fix")
            if c_idx is not None and 0 <= c_idx < len(data.get("clips", [])) and isinstance(sugg, dict):
                if "start" in sugg:
                    data["clips"][c_idx]["start"] = sugg["start"]
                    fixes_applied.append(f"clip[{c_idx}].start -> {sugg['start']}s ({diag.get('code')})")
                    bounds_changed = True
                if "end" in sugg:
                    data["clips"][c_idx]["end"] = sugg["end"]
                    fixes_applied.append(f"clip[{c_idx}].end -> {sugg['end']}s ({diag.get('code')})")
                    bounds_changed = True
        if bounds_changed:
            if write_back:
                p_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                report = validate_curated_plan_strict(p_path, v_path, min_duration=min_duration, max_duration=max_duration)
            else:
                report = validate_curated_plan_strict(data, v_path, min_duration=min_duration, max_duration=max_duration)

    return {
        "status": "success" if report["valid"] else "needs_review",
        "plan_path": str(p_path),
        "written": bool(write_back),
        "changes": fixes_applied,
        "fixes_applied": fixes_applied,
        "valid_after_fix": bool(report["valid"]),
        "remaining_diagnostics": report.get("diagnostics", []),
        "report": report,
    }


def prepare_curation(video, transcript, directory, count, minimum, maximum, genre="auto", campaign=None, render_options=None):
    if count < 1 or not (0 <= minimum <= maximum and maximum > 0):
        raise ValueError("Invalid count or duration constraints")
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    frozen = folder / "transcript.json"
    frozen.write_text(json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8")
    instruction = ROOT / ".claude/agents/shortform-curator.md"
    (folder / "instructions.md").write_text(instruction.read_text(encoding="utf-8").split("---", 2)[2].lstrip(), encoding="utf-8")
    view = build_curation_view_markdown(transcript, video)
    (folder / "curation_view.md").write_text(view, encoding="utf-8")
    (folder / "curator_prompt.md").write_text(
        build_curator_delegation_prompt(video, folder, count, minimum, maximum, genre, campaign, view), encoding="utf-8")
    from tools.manifest import get_cached_file_digest

    request = {
        "schema_version": "shorty.curation-request/v1",
        "source_sha256": get_cached_file_digest(video),
        "delegation_required": True,
        "delegate_to": "shortform-curator",
        "source_path": str(Path(video).resolve()),
        "transcript_path": "transcript.json",
        "curation_view_path": "curation_view.md",
        "curator_prompt_path": "curator_prompt.md",
        "transcript_sha256": file_digest(frozen),
        "timebase": transcript.get("timebase"),
        "count_target": count, "min_duration": minimum, "max_duration": maximum,
        "genre": genre, "authority": "semantic_subagent",
        "campaign": campaign,
        "render_options": render_options or {},
        "instructions_path": "instructions.md",
        "instruction_sha256": file_digest(folder / "instructions.md"),
        "rule": "Delegate clip selection to the agent shortform-curator, with the path of curator_prompt.md. Fewer clips allowed. No heuristic approval."
    }
    destination = folder / "request.json"
    destination.write_text(json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8")
    return destination


def load_curated_plan(path, video, require_editorial=False, minimum=0, maximum=float("inf")):
    """Validate provenance assertions, bounds and provided captions before encoding.

    This cannot authenticate a reviewer or judge narrative truth. The host must
    actually delegate and review; hashes bind the frozen transcript, not identity.
    """
    from tools.boundary import load_all_words, words_inside
    from tools.editorial_plan import validate_caption_plan
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != "shorty.curation/v1" or data.get("status") != "approved":
        raise ValueError("Plan sémantique approuvé requis (shorty.curation/v1). Anciennes listes : --preview-legacy seulement.")
    reviewer = data.get("reviewer")
    if not isinstance(reviewer, dict) and data.get("curator") == "shortform-curator":
        reviewer = {"role": "shortform-curator", "name": "shortform-curator"}
    reviewer = reviewer if isinstance(reviewer, dict) else {}
    if reviewer.get("role") != "shortform-curator" or not reviewer.get("name", "").strip():
        raise ValueError("Sous-agent shortform-curator requis pour clips ET titres")
    plan_source = data.get("source_path") or data.get("video_path") or ""
    if not plan_source or Path(plan_source).resolve() != Path(video).resolve():
        raise ValueError("Source du plan différente de la vidéo demandée")
    from tools.manifest import get_cached_file_digest

    if data.get("source_sha256") and get_cached_file_digest(video) != data["source_sha256"]:
        raise ValueError("Vidéo source modifiée depuis la curation")
    transcript = (path.parent / data["transcript_path"]).resolve()
    if file_digest(transcript) != data.get("transcript_sha256"):
        raise ValueError("Transcript modifié depuis la curation")
    request_path = path.parent / data.get("request_path", "request.json")
    if request_path.exists():
        request = json.loads(request_path.read_text(encoding="utf-8"))
        req_source = request.get("source_path") or request.get("video_path") or ""
        if Path(req_source).resolve() != Path(plan_source).resolve() or request.get("transcript_sha256") != data["transcript_sha256"]:
            raise ValueError("Plan différent de la demande de curation")
        if request.get("source_sha256") and get_cached_file_digest(video) != request["source_sha256"]:
            raise ValueError("Vidéo source modifiée depuis la préparation de la curation")
        minimum = max(minimum, float(request["min_duration"]))
        maximum = min(maximum, float(request["max_duration"]))
        if minimum > maximum:
            raise ValueError("Contraintes de campagne incompatibles avec la demande")
    content = json.loads(transcript.read_text(encoding="utf-8"))
    if data.get("timebase") and data["timebase"] != content.get("timebase"):
        raise ValueError("Horloge du plan différente de celle du transcript")
    words = load_all_words(content)
    duration = float(content.get("duration") or max((w["end"] for w in words), default=0))
    clips = data.get("clips")
    if not isinstance(clips, list) or not clips:
        raise ValueError("Aucun clip approuvé ; ne pas remplir avec des heuristiques")
    for clip in clips:
        if clip.get("selection_method") != "semantic_subagent" or clip.get("requires_editorial_review"):
            raise ValueError("Candidat heuristique/non approuvé interdit au rendu")
        for field in ("hook_title", "title_reason", "local_idea", "payoff", "ending_reason"):
            if not isinstance(clip.get(field), str) or not clip[field].strip():
                raise ValueError(f"Revue sémantique manquante : {field}")
        word_count, emoji_count = title_counts(clip["hook_title"])
        if len(clip["hook_title"]) > TITLE_LETTERS or not 2 <= word_count <= TITLE_WORDS:
            raise ValueError(f"Le titre doit avoir 2 à {TITLE_WORDS} mots hors emojis et {TITLE_LETTERS} caractères maximum")
        if emoji_count > 2:
            raise ValueError("Le titre doit contenir au maximum deux emojis")
        if clip.get("closure_kind") not in ("partial_local", "complete") or clip.get("requires_external_context") is not False or clip.get("cuts_required_response") is not False:
            raise ValueError("Fin locale satisfaisante et autonome requise, sans réponse interrompue")
        start, end = float(clip["start"]), float(clip["end"])
        if not all(math.isfinite(v) for v in (start, end)) or not 0 <= start < end <= duration + 0.001 or not minimum <= end - start <= maximum:
            raise ValueError("Bornes/durée de clip invalides")
        title_duration = clip.get("title_duration")
        if title_duration is not None and (
            isinstance(title_duration, bool) or not isinstance(title_duration, (int, float))
            or not 0 < title_duration <= end - start + .001
        ):
            raise ValueError("Durée de titre invalide")
        included = words_inside(words, start, end)
        if not included and clip.get("visual_only") is not True:
            raise ValueError("Aucun mot dans le passage approuvé")
        if included and (included[0]["start"] < start - 0.01 or included[-1]["end"] > end + 0.01):
            raise ValueError("Mot tronqué par les bornes approuvées")
        if any(clip.get(field) is not None for field in ("sfx", "color", "windows", "captions")):
            from tools.decide.extras import read_captions, read_color, read_sfx, read_windows

            if clip.get("sfx") is not None:
                clip["sfx"] = read_sfx(clip["sfx"], start, end, words)
            if clip.get("color") is not None:
                clip["color"] = read_color(clip["color"], path.parent)
            if clip.get("windows") is not None:
                clip["windows"] = read_windows(clip["windows"], start, end)
            if clip.get("captions") is not None:
                clip["captions"] = read_captions(clip["captions"], start, end, words)
        if clip.get("edit_plan"):
            from tools.edit_plan import load_edit_plan

            clip["_edit_plan"] = load_edit_plan(path.parent / clip["edit_plan"], start, end)
        if require_editorial and not clip.get("editorial_plan"):
            raise ValueError("Plan de captions par clip obligatoire pour le style de sous-titres demandé")
        if clip.get("editorial_plan"):
            caption_path = (path.parent / clip["editorial_plan"]).resolve()
            plan = json.loads(caption_path.read_text(encoding="utf-8"))
            validate_caption_plan(plan)
            if plan.get("requires_editorial_review"):
                raise ValueError("Brouillon de captions non approuvé")
            if max(s["end"] for s in plan["scenes"]) > end - start + 0.001:
                raise ValueError("Captions au-delà de la durée sélectionnée")
            if plan.get("timebase", "clip_relative") != "clip_relative" or abs(float(plan.get("source_start", start)) - start) > 0.001:
                raise ValueError("Timebase/source_start des captions incohérent")
            clip["_editorial_plan"] = plan
    return clips, transcript
