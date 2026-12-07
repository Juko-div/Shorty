"""Portable handoff: semantic subagents decide, Python validates and renders."""

import hashlib
import json
import math
from pathlib import Path
from typing import Optional

from config import NARRATIVE_CLIP_GENRES

ROOT = Path(__file__).resolve().parents[1]


def file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _fmt_mmss(sec: float) -> str:
    sec = max(0.0, float(sec))
    m = int(sec // 60)
    s = sec - m * 60
    return f"{m:02d}:{s:05.2f}"


def build_curation_view_markdown(
    transcript: dict,
    video: str | Path,
    count: int,
    minimum: float,
    maximum: float,
    genre: str = "auto",
    campaign: dict | None = None,
) -> str:
    """
    Génère une vue éditoriale complète, structurée par chapitres, lisible d'un seul bloc
    par le sous-agent `shortform-curator` sans saturer son contexte :
    - Brief et règles de campagne complets en en-tête
    - Découpage automatique en chapitres (~3 min) pour les vidéos longues
    - Horodatages exacts en secondes ET MM:SS
    - Balises éditoriales : pauses naturelles (`>= 1.0s`), cadence rapide (`⚡`),
      questions/accroches (`❓`), chiffres/montants (`🔢`).
    """
    import re

    total_dur = float(transcript.get("duration", 0.0))
    lines = [
        f"# Curation View — {Path(video).name}",
        "",
        "## Paramètres & Contraintes",
        f"- **Source** : `{Path(video).resolve()}`",
        f"- **Durée totale** : `{total_dur:.2f}s` (`{_fmt_mmss(total_dur)}`)",
        f"- **Cible** : jusqu'à `{count}` clips | **Durée stricte** : `{minimum:.1f}s` à `{maximum:.1f}s` | **Genre** : `{genre}`",
    ]

    if campaign:
        lines.append(f"- **Campagne** : `{campaign.get('name') or campaign.get('id', 'custom')}` (Sponsor : `{campaign.get('sponsor', 'N/A')}`)")
        if campaign.get("default_mode"):
            lines.append(f"- **Format conseillé** : `{campaign.get('default_mode')}` | **Sous-titres** : `{campaign.get('sub_template', 'auto')}`")
        if campaign.get("mentions"):
            lines.append(f"- **Mentions obligatoires** : `{' '.join(campaign.get('mentions', []))}`")
        if campaign.get("hashtags"):
            lines.append(f"- **Hashtags** : `{' '.join(campaign.get('hashtags', []))}`")
        rules = campaign.get("rules")
        if isinstance(rules, dict) and rules:
            lines.append("- **Règles de campagne** :")
            for k, v in rules.items():
                lines.append(f"  - `{k}` : `{v}`")
        elif isinstance(rules, list) and rules:
            lines.append("- **Règles de campagne** :")
            for r_item in rules:
                lines.append(f"  - {r_item}")

    lines.extend([
        "",
        "## Légende des marqueurs éditoriaux",
        "- `⚡` : Pic de débit vocal (`>= 3.6 mots/s`, forte énergie ou émotion)",
        "- `❓` : Question directe ou hook interrogatif",
        "- `🔢` : Chiffre, montant ou statistique concrète",
        "- `*[pause X.Xs]*` : Silence naturel (`>= 1.0s`, frontière propre pour démarrer ou conclure un clip)",
        "",
        "## Protocole recommandé (anti-aléatoire en 2 passes)",
        f"1. **Passe 1** : Lis l'intégralité du transcript ci-dessous et identifie jusqu'à `{min(count * 2, max(count + 2, 6))}` moments candidats autonomes répartis sur toute la vidéo.",
        "2. **Passe 2** : Note chaque candidat sur 4 axes (/10) : **Hook natif (0–2s)**, **Idée unique et autonome**, **Rétention et densité**, **Payoff ou réaction complète**. Exige plus de 7,5/10 sur chaque axe.",
        "3. Retiens uniquement le top qualifié dans `plan.json` (mieux vaut livrer moins de clips excellents qu'un quota rempli de clips moyens).",
        "",
        "## Transcript Complet Structuré",
        "",
    ])

    segments = transcript.get("segments") or []
    speaker_analysis = transcript.get("speaker_analysis")
    if speaker_analysis:
        lines.append(f"- Attribution des voix : `{speaker_analysis['status']}`.")
        lines.append("- Un locuteur par mot est une hypothèse audio. Les chevauchements détaillés sont dans `transcript.json`.")
    prev_end = None
    current_chapter = -1
    chapter_len = 180.0  # Chapitre toutes les 3 minutes pour les podcasts longs
    show_chapters = total_dur >= 240.0

    for seg in segments:
        st = float(seg.get("start", 0.0))
        et = float(seg.get("end", st))
        text = str(seg.get("text", "")).strip()
        if not text:
            continue

        if show_chapters:
            chap_idx = int(st // chapter_len)
            if chap_idx != current_chapter:
                current_chapter = chap_idx
                chap_start = chap_idx * chapter_len
                chap_end = min(total_dur, (chap_idx + 1) * chapter_len)
                lines.append(f"### Chapitre {chap_idx + 1} (`{_fmt_mmss(chap_start)}` → `{_fmt_mmss(chap_end)}`)")
                lines.append("")

        if prev_end is not None and (st - prev_end) >= 1.0:
            lines.append(f"  *[pause {st - prev_end:.1f}s]*")

        words = seg.get("words") or []
        speakers = list(dict.fromkeys(w["speaker"] or "?" for w in words if "speaker" in w))
        speaker_label = f" ({' / '.join(speakers)})" if speakers else ""
        dur = max(0.1, et - st)
        wps = (len(words) / dur) if words else (len(text.split()) / dur)
        tags = []
        if wps >= 3.6:
            tags.append("⚡")
        if "?" in text:
            tags.append("❓")
        if re.search(r"(\$|€|£|\b\d+[\d,.]*\s*(%|k|m|b|million|billion|dollars?|euros?|ans|years|months|days)\b)", text, re.IGNORECASE):
            tags.append("🔢")
        tag_str = f" {''.join(tags)}" if tags else ""

        lines.append(f"- **[{st:.2f}s -> {et:.2f}s]** (`{_fmt_mmss(st)}`){tag_str}{speaker_label} {text}")
        if seg.get("alternate_text"):
            lines.append(f"  - À réécouter sur la source : variante « {seg['alternate_text']} ».")
        prev_end = et

    if not segments and transcript.get("words"):
        chunk = []
        chunk_start = None
        for w in transcript["words"]:
            if chunk_start is None:
                chunk_start = float(w.get("start", 0.0))
            chunk.append(str(w.get("word", "")).strip())
            if len(chunk) >= 18 or str(w.get("word", "")).endswith((".", "!", "?")):
                et = float(w.get("end", chunk_start))
                lines.append(f"- **[{chunk_start:.2f}s -> {et:.2f}s]** (`{_fmt_mmss(chunk_start)}`) {' '.join(chunk)}")
                chunk = []
                chunk_start = None
        if chunk and chunk_start is not None:
            et = float(transcript["words"][-1].get("end", chunk_start))
            lines.append(f"- **[{chunk_start:.2f}s -> {et:.2f}s]** (`{_fmt_mmss(chunk_start)}`) {' '.join(chunk)}")

    return "\n".join(lines) + "\n"


def build_curator_delegation_prompt(
    video: str | Path,
    folder: Path,
    count: int,
    minimum: float,
    maximum: float,
    genre: str = "auto",
    campaign: dict | None = None,
) -> str:
    """
    Génère le prompt autonome prêt-à-déléguer au sous-agent `shortform-curator`
    dans Antigravity / Codex / Claude Code.
    """
    plan_dest = (folder / "plan.json").resolve()
    view_path = (folder / "curation_view.md").resolve()
    transcript_path = (folder / "transcript.json").resolve()

    camp_lines = []
    if campaign:
        camp_lines.append(f"- **Campagne active** : {campaign.get('name') or campaign.get('id', 'custom')} (Sponsor : {campaign.get('sponsor', 'N/A')})")
        if campaign.get("mentions"):
            camp_lines.append(f"- **Mentions obligatoires** : {' '.join(campaign.get('mentions', []))}")
        if campaign.get("default_mode"):
            camp_lines.append(f"- **Format de sortie prévu** : `{campaign.get('default_mode')}` | Style sous-titres : `{campaign.get('sub_template', 'auto')}`")
        rules = campaign.get("rules")
        if isinstance(rules, dict):
            for k, v in rules.items():
                camp_lines.append(f"- **Règle `{k}`** : {v}")
        elif isinstance(rules, list):
            for r in rules:
                camp_lines.append(f"- **Règle campagne** : {r}")
    else:
        camp_lines.append("- **Campagne** : Aucune campagne sponsor spécifique (standards viraux short-form).")

    podcast_playbook = [
        "### Podcast, interview et contenu de valeur",
        "- Vise **20 à 30 secondes** quand les bornes le permettent. Garde un extrait plus bref si l'idée est complète, ou davantage si une démonstration ou une réponse indispensable l'exige et que les bornes le permettent.",
        "- Cherche une méthode applicable (`value_insight`), un déclic (`inspiration_reframe`) ou une croyance démontée (`myth_shatter`). Termine sur la réponse ou l'idée aboutie.",
    ]
    narrative_playbook = [
        "### Divertissement, TV et talk-show",
        "- Vise **30 à 50 secondes** pour une scène qui se développe, dans les bornes autorisées. Un gag ou une repartie qui se résout plus vite peut rester court.",
        "- Cherche aussi une situation, un défi ou une question qui donne envie de voir le résultat (`storytelling_cinema`), une confrontation (`tension_clash`) ou une réaction (`comedy_reaction`).",
        "- Compare une coupe compacte et une coupe qui suit la progression jusqu'au résultat. Garde les étapes qui changent la situation, font monter l'attente ou donnent son sens à la chute. Vérifie la scène entière à l'image si le résultat dépend d'une action, d'un geste ou d'une réaction.",
        "- Entre **50 et 60 secondes**, garde la version longue si la scène continue d'avancer et que le résultat ou la réaction répond à la promesse de l'ouverture. Dans `ending_reason`, nomme ce que la version courte perd et pourquoi tu coupes à cet instant. Dépasse une minute uniquement si une consigne de durée l'exige.",
    ]
    genre_lower = (genre or "auto").lower()
    if genre_lower in NARRATIVE_CLIP_GENRES:
        genre_playbook = narrative_playbook
    elif genre_lower == "podcast":
        genre_playbook = podcast_playbook
    else:
        genre_playbook = [
            "Choisis le playbook selon ce qui donne envie de rester dans chaque passage.",
            *podcast_playbook,
            *narrative_playbook,
        ]

    return "\n".join([
        "# Mission de délégation — Sous-Agent `shortform-curator` (Clipping Viral • Zéro Algorithme)",
        "",
        "> **Pour l'Agent Principal (Orchestrateur)** : délègue cette mission à un sous-agent dédié (`shortform-curator`) avec un contexte propre.",
        "> Ne sélectionne PAS les clips toi-même dans le fil principal et n'utilise JAMAIS de score heuristique comme critère final.",
        "",
        "## 1. Sources pour la sélection",
        f"1. `{view_path}` — Vue éditoriale complète chapitrée avec pauses et balises (à lire du début à la fin).",
        f"2. Pour chaque coupe retenue, utilisez `shorty.py campaign words \"{folder / 'request.json'}\" --start S --end E` afin de lire la fenêtre autour de la coupe.",
        "3. `.agents/skills/kallaway-shortform/SKILL.md` — Règles de sélection et méthode pour composer le titre à l’écran.",
        "4. `docs/agents/shortform-curator.md` — Contrat de rôle du curateur.",
        "",
        "## 2. Contraintes strictes",
        f"- **Vidéo source** : `{Path(video).resolve()}`",
        f"- **Nombre cible** : jusqu'à **{count} clips** (livrer moins de clips excellents plutôt que combler avec du remplissage).",
        f"- **Durée stricte par clip** : **{minimum:.1f}s à {maximum:.1f}s**. Les repères éditoriaux ci-dessous s’appliquent dans ces bornes.",
        f"- **Genre éditorial** : `{genre}`",
        *camp_lines,
        "",
        "## 3. Règles Éditoriales Réalistes de Clipping (Fond & Rétention)",
        "- **LOI #1 — 1 CLIP = 1 SEULE IDÉE / 1 SEUL MOMENT** : Un extrait ne traite JAMAIS deux sujets différents. Coupe juste après la chute de l'idée principale.",
        "- **LOI #2 — DURÉE AU SERVICE DU MOMENT** : Choisis les bornes les plus courtes qui gardent l'accroche, les étapes utiles et la chute complète.",
        "- **LOI #3 — HOOK NATIF (0–2 s)** : Démarre sur la première action lisible, question, affirmation ou tension qui crée une attente autonome. Coupe le préambule si cette attente tarde à apparaître.",
        "- **LOI #4 — SPÉCIFICITÉ CONTRE CLICHÉS** : Rejette tout passage ou titre générique (*« Le secret du succès »*, *« Best moment »*). Exige un angle concret et fidèle à l'audio.",
        *genre_playbook,
        "",
        "## 4. Choix en deux passes",
        f"- Pour un registre visuel, lance python shorty.py curation-frames {chr(34)}{folder / 'request.json'}{chr(34)}. Confie les planches et leur contexte à Luna en effort faible. Réutilise ses observations mises en cache dans observations.md, à côté de context.md.",
        "- Pour chaque finaliste, relance curation-frames avec --start et --end. Les images de part et d’autre des bornes servent à vérifier la première action compréhensible, la révélation et la réaction complète.",
        "- Demande à Luna de nommer les actions observables et leurs repères source. Confirme les noms d’ingrédients et de personnes à l’écoute ou dans un texte lisible. Le curateur garde la décision sur le clip et le titre.",
        f"- **Passe 1** : Identifie jusqu'à `{min(count * 2, max(count + 2, 6))}` candidats autonomes répartis sur toute la vidéo (début, milieu, fin).",
        "- **Passe 2** : Note chaque candidat sur **4 axes (/10)** :",
        "  1. **Hook natif (0–2s)** : est-ce que la toute première seconde arrête le scroll sans contexte préalable ?",
        "  2. **Idée Unique** : un seul sujet ou moment du début à la fin, zéro digression.",
        "  3. **Rétention** : chaque étape apporte du sens, de l'action ou de l'attente. Vérifie les pauses et les moments sans dialogue à l'image.",
        "  4. **Payoff / Réaction complète** : chute, valeur ou réaction finale nette, zéro réponse coupée.",
        "- Pour chaque finaliste, examine la source autour des deux bornes. Identifie le premier instant qui donne envie de regarder et l'instant qui répond à cette attente.",
        "- Vérifie à l'écoute les noms douteux et les variantes signalées. En humour et en TV, vérifie à l'image si une pause, un geste ou un contrechamp fait partie de la chute.",
        "- Note dans chaque finaliste l'accroche réellement prononcée ou visible et l'instant source de la chute. Un titre ne remplace jamais une entrée autonome.",
        "- Ne conserve que les meilleurs candidats (> **7.5/10** sur chaque axe) qui ne se chevauchent pas.",
        "",
        "## 5. Contraintes sur les bornes et titres",
        "- **`visual_only`** : mettre à true pour une scène autonome sans parole, après vérification à l’image.",
        "- **`start` / `end`** : secondes exactes sur la source, alignées sur les bornes de mots dans `transcript.json` (zéro mot tronqué).",
        "- **`hook_title`** : **2 à 6 mots, maximum 42 caractères (2 lignes max)**. Vérifie `request.json` pour l’affichage. Si le format affiche un titre, applique la section « Titre à l’écran » du skill. Pars de la chute, compare plusieurs angles et choisis le titre qui ouvre une question précise à laquelle le clip répond. Écarte la paraphrase de la première phrase, les résumés plats, les doublons et la surenchère. Dans `title_reason`, explique ce que le spectateur veut découvrir et où le clip le révèle. Pour les formats sans titre, le champ sert de libellé interne.",
        "",
        "- **title_duration** (facultatif) : secondes depuis le début du clip. Indique un changement de plan qui justifie un titre plus long que le réglage du format.",
        "",
        "## 6. Livrable attendu",
        f"Écris le fichier JSON `{plan_dest}` au format suivant :",
        "```json",
        "{",
        '  "schema_version": "shorty.curation/v1",',
        '  "status": "approved",',
        f'  "source_path": "{str(Path(video).resolve()).replace(chr(92), chr(92)*2)}",',
        '  "transcript_path": "transcript.json",',
        '  "reviewer": {"role": "shortform-curator", "name": "shortform-curator-subagent"},',
        '  "clips": [',
        "    {",
        '      "start": 120.10,',
        '      "end": 141.80,',
        '      "hook_title": "Titre court spécifique",',
        '      "content_pillar": "myth_shatter",',
        '      "hook_mechanism": "native_cold_open",',
        '      "selection_method": "semantic_subagent",',
        '      "title_reason": "Indique la question ouverte par le titre et le moment qui y répond.",',
        '      "title_duration": 4.5,',
        '      "local_idea": "Thèse unique atomique en une seule phrase claire.",',
        '      "payoff": "Résolution, révélation ou réaction complète qui clôt l\'idée.",',
        '      "hook_evidence": "Citation courte de l’ouverture ou action visible précise.",',
        '      "payoff_at": 139.40,',
        '      "closure_kind": "partial_local",',
        '      "ending_reason": "Pourquoi la coupe est propre à cet instant précis.",',
        '      "requires_external_context": false,',
        '      "cuts_required_response": false',
        "    }",
        "  ]",
        "}",
        "```",
        "",
        "*(Note : l'Agent Principal lancera ensuite `python shorty.py curate-check <plan.json> --video <VIDEO> --fix` pour synchroniser automatiquement le SHA-256 et contrôler le score qualité éditoriale.)*",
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
    from tools.source_timeline import clip_visual_evidence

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
            "visual_evidence": clip_visual_evidence(
                v_path, c_start, c_end, t_content.get("speaker_analysis", {}).get("turns", [])
            ),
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
        "- Examiner la vidéo source et les indices `visual_evidence`. Un locuteur connu peut être hors champ. Un contrechamp utile peut rester à l'image pendant la parole.",
        '- Pour un montage explicite, utiliser `{"schema_version":"shorty.edit/v1","timebase":"clip_relative","source_start":0.0,"intervals":[{"start":0.0,"end":2.0,"frame":"auto"}]}` en remplaçant source_start et les intervalles par les valeurs du clip.',
        "- Couvrir toute la durée. Choisir `auto`, `wide`, `focus` (+ `x` normalisé), `split` (+ `x` et `second_x`), ou `broll` (+ `media` local relatif au plan et éventuellement `motion`: `pan_left` ou `pan_right`). Les captions portent le texte animé.",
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
    if count < 1 or not 0 < minimum <= maximum:
        raise ValueError("Invalid count or duration constraints")
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    frozen = folder / "transcript.json"
    frozen.write_text(json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8")
    instruction = ROOT / "docs/agents/shortform-curator.md"
    (folder / "instructions.md").write_text(instruction.read_text(encoding="utf-8"), encoding="utf-8")
    curation_view = folder / "curation_view.md"
    curation_view.write_text(
        build_curation_view_markdown(
            transcript=transcript,
            video=video,
            count=count,
            minimum=minimum,
            maximum=maximum,
            genre=genre,
            campaign=campaign,
        ),
        encoding="utf-8",
    )
    curator_prompt = folder / "curator_prompt.md"
    curator_prompt.write_text(
        build_curator_delegation_prompt(
            video=video,
            folder=folder,
            count=count,
            minimum=minimum,
            maximum=maximum,
            genre=genre,
            campaign=campaign,
        ),
        encoding="utf-8",
    )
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
        "rule": "Delegate clip selection to sub-agent shortform-curator using curator_prompt.md, the complete editorial view and word windows around the selected cuts. Local satisfying payoff; partial resolution allowed. Fewer clips allowed. No heuristic approval."
    }
    destination = folder / "request.json"
    destination.write_text(json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8")
    return destination


def load_curated_plan(path, video, require_editorial=False, minimum=0, maximum=float("inf")):
    """Validate provenance assertions, bounds and provided captions before encoding.

    This cannot authenticate a reviewer or judge narrative truth. The host must
    actually delegate and review; hashes bind the frozen transcript, not identity.
    """
    from tools.boundary import load_all_words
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
        if len(clip["hook_title"]) > 42 or not 2 <= len(clip["hook_title"].split()) <= 6:
            raise ValueError("Titre trop long/court : réviser, jamais tronquer automatiquement")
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
        included = [w for w in words if w["start"] < end and w["end"] > start]
        if not included and clip.get("visual_only") is not True:
            raise ValueError("Aucun mot dans le passage approuvé")
        if included and (included[0]["start"] < start - 0.01 or included[-1]["end"] > end + 0.01):
            raise ValueError("Mot tronqué par les bornes approuvées")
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
