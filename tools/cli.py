"""
Interface en ligne de commande (CLI) de Shorty AI.
Fournit une suite complète d'outils professionnels pour automatiser
la création de Shorts / Reels / TikToks à haute rétention.
"""

import os
import sys
import json
import glob
import argparse
import threading
import concurrent.futures
from contextlib import nullcontext, redirect_stdout
from pathlib import Path
from urllib.parse import urlsplit

# Encodage UTF-8 pour Windows PowerShell
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from config import (
    VERSION,
    SUBTITLE_TEMPLATES,
    DEFAULT_INPUT_DIR,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_TEMP_DIR,
    DEFAULT_EXPERIMENTS_INPUT_DIR,
    DEFAULT_PREVIEWS_DIR,
    DEFAULT_WHISPER_MODEL,
    DEFAULT_WHISPER_BEAM_SIZE,
)
from tools.editorial_policy import GENRE_CHOICES
from tools.ffmpeg import get_ffmpeg_exe, get_optimal_encoder, get_video_metadata, test_encoder_support
from tools.downloader import download_youtube_video
from tools.source_files import iter_local_videos
from tools.cleanup import cleanup_temp_files, check_and_clean_on_video_switch, get_last_processed_video
from tools.transcriber import process_video_to_transcript
from tools.detector import detect_viral_segments
from tools.commands import clip as clip_commands
from tools.cutter import cut_and_reframe
from tools.subtitles import get_available_templates
from tools.captions import (
    generate_social_caption,
    save_or_update_caption_file,
    extract_text_from_transcript,
    clean_topic_name
)
from tools import clip_fx
from tools.campaign import (
    CAMPAIGNS_DIR, FRAMING_FOCUS_CHOICES, apply_campaign_and_layout_defaults,
    format_campaign_caption, load_campaign_profile,
)
from tools.subtitles_detector import detect_burned_in_subtitles
from tools.bleeper import audit_transcript_profanities, BLEEP_SOUND_REGISTRY
from tools.layout_specs import (
    load_formats_spec,
    get_format_spec,
    get_all_formats,
    resolve_format_id,
    validate_and_sanitize_layout_options
)

def resolve_video_path(video_arg: str) -> str:
    """Résout le chemin d'une vidéo locale ou la télécharge si c'est une URL."""
    if video_arg.startswith(("http://", "https://")):
        link = urlsplit(video_arg)
        if link.hostname == "docs.google.com" or (
            link.hostname == "drive.google.com" and "/folders/" in link.path
        ):
            raise ValueError(
                "Ouvre le brief ou le dossier avec le connecteur Google Drive selon RUNBOOK.md. "
                "Utilise ensuite le fichier vidéo ou l’URL source qu’il indique."
            )
        print("\n[Shorty] 🌐 Détection d'un lien web. Téléchargement préalable...")
        return download_youtube_video(video_arg, output_dir=DEFAULT_INPUT_DIR)

    roots = (DEFAULT_INPUT_DIR, DEFAULT_EXPERIMENTS_INPUT_DIR)
    for candidate in (Path(video_arg), *(root / video_arg for root in roots)):
        if candidate.is_file():
            return str(candidate.resolve())

    query = video_arg.casefold()
    candidates = (path for root in roots for path in iter_local_videos(root))
    matches = list(dict.fromkeys(path.resolve() for path in candidates if query in path.name.casefold()))
    exact = [path for path in matches if query in (path.name.casefold(), path.stem.casefold())]
    matches = exact or matches
    if len(matches) == 1:
        return str(matches[0])
    if len(matches) > 1:
        choices = ", ".join(str(path) for path in sorted(matches)[:8])
        raise ValueError(f"Source ambiguë ({len(matches)} vidéos). Utilise un chemin précis parmi : {choices}")

    raise FileNotFoundError(
        f"Vidéo introuvable : '{video_arg}' (ni dans le répertoire courant, ni dans input/, ni dans experiments/inputs/)"
    )

# Sous-commandes déléguées aux modules de tools/commands/
from tools.commands.curate import (
    cmd_auto,
    cmd_analyze,
    cmd_curate_check,
    cmd_curate_fix,
    cmd_curate,
    cmd_prepare_captions,
    _prepare_agent_curation,
)
from tools.commands.system import (
    cmd_info,
    cmd_clean,
    cmd_list,
    cmd_effects, cmd_sounds,
    cmd_formats,
    cmd_templates,
)

def cmd_render(args):
    is_json = getattr(args, "json", False)
    preview_root = DEFAULT_PREVIEWS_DIR.resolve()
    early_output = getattr(args, "out_dir", None) or getattr(args, "output", None)
    if early_output and not Path(early_output).resolve().is_relative_to(preview_root):
        raise ValueError("Rendu manuel réservé à experiments/previews ; production approuvée : batch --clips PLAN.json")
    if not is_json:
        print("⚠️ Rendu manuel technique : aucune curation sous-agent attestée. Production approuvée : batch --clips PLAN.json.")
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    check_and_clean_on_video_switch(stem, verbose=not is_json)
    clean_base = "".join(c for c in stem if c.isalnum()).lower() or "clip"

    if getattr(args, "out_dir", None):
        out_dir = Path(args.out_dir)
        clean_base = getattr(args, "prefix", None) or out_dir.name
    elif getattr(args, "prefix", None):
        clean_base = args.prefix
        out_dir = DEFAULT_PREVIEWS_DIR / clean_base
    else:
        if len(clean_base) > 20:
            topic = clean_topic_name(stem)
            clean_base = "".join(c for c in topic if c.isalnum()).lower() or clean_base[:15]
        out_dir = DEFAULT_PREVIEWS_DIR / clean_base
    sub_dir = out_dir

    # Profil de campagne (Whop Content Rewards, sponsors, etc.)
    campaign_data = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None
    meta = get_video_metadata(video_path)
    aspect_ratio = meta.get("aspect_ratio", meta["width"] / max(1, meta["height"]))
    is_vertical = aspect_ratio <= 0.65
    resolved_opts = apply_campaign_and_layout_defaults(args, campaign_data, is_vertical=is_vertical, is_json=is_json)

    if args.output:
        out_name = args.output
        if not out_name.endswith(".mp4"):
            out_name += ".mp4"
        final_output = Path(out_name)
    else:
        sub_dir.mkdir(parents=True, exist_ok=True)
        final_output = sub_dir / f"{clean_base}_{args.index:03d}.mp4"

    if not final_output.resolve().is_relative_to(preview_root):
        raise ValueError("Rendu manuel réservé à experiments/previews ; production approuvée : batch --clips PLAN.json")

    # Vérification de l'existence du transcript
    transcript_to_use = args.transcript
    if not transcript_to_use or not os.path.exists(transcript_to_use):
        auto_candidate = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        if auto_candidate.exists():
            transcript_to_use = str(auto_candidate)
        else:
            default_cand = DEFAULT_TEMP_DIR / "transcript.json"
            if default_cand.exists():
                transcript_to_use = str(default_cand)
            else:
                transcript_to_use = None

    enable_subs = not getattr(args, "no_subs", False) and args.sub_template != "none"
    caption_policy = None if getattr(args, 'force_subs', False) else resolved_opts['source_caption_policy']
    enable_title = resolved_opts["enable_title"]
    loudnorm = not getattr(args, "no_loudnorm", False)

    cut_and_reframe(
        video_path=video_path,
        start_time=args.start,
        end_time=args.end,
        mode=resolved_opts["mode"],
        is_podcast=args.podcast or (campaign_data or {}).get("genre") == "podcast",
        hook_title=args.title if (enable_title and args.title) else None,
        transcript_path=transcript_to_use,
        output_path=final_output,
        sub_template=args.sub_template,
        encoder=args.encoder,
        snap_boundaries=not args.no_snap,
        enable_subtitles=enable_subs,
        enable_title=enable_title,
        duo_mode=resolved_opts["duo_mode"],
        framing_focus=resolved_opts["framing_focus"],
        preserve_illustrations=(campaign_data or {}).get("preserve_illustrations") is True,
        watermark_path=resolved_opts["watermark_path"],
        watermark_config=resolved_opts["watermark_config"],
        end_cta=resolved_opts["end_cta"],
        title_duration=resolved_opts["title_duration"],
        source_caption_policy=caption_policy,
        guest_name=resolved_opts["guest_name"],
        title_keywords=getattr(args, "title_keywords", None),
        bleep=getattr(args, "bleep", False),
        bleep_sound=getattr(args, "bleep_sound", "duck"),
        money_sfx=getattr(args, "money_sfx", False),
        podcast_sfx=getattr(args, "podcast_sfx", False),
        **clip_fx.options(args),
        exposure=resolved_opts["exposure"],
        sharpen=resolved_opts["sharpen"],
        video_filter=resolved_opts["video_filter"],
        title_font=resolved_opts["title_font"],
        square_bg=resolved_opts["square_bg"],
        loudnorm=loudnorm,
    )

    # 4. Génération automatique et mise à jour de captions_ready_to_post.json
    hook_for_caption = args.title or stem.replace("_", " ").title()
    text_snippet = (
        extract_text_from_transcript(transcript_to_use, args.start, args.end, max_words=35)
        if transcript_to_use else ""
    )
    topic_name = clean_topic_name(stem)
    if campaign_data:
        caption = format_campaign_caption(campaign_data, hook_for_caption)
    else:
        caption = generate_social_caption(
            title=hook_for_caption,
            text=text_snippet,
            topic=topic_name,
            language=getattr(args, "lang", None)
        )

    cap_file = final_output.parent / "captions_ready_to_post.json"
    save_or_update_caption_file(
        captions_file=cap_file,
        video_path=final_output,
        title=hook_for_caption,
        caption=caption,
        index=args.index
    )

    if is_json:
        print(json.dumps({
            "status": "success",
            "output_video": str(final_output.resolve()),
            "captions_file": str(cap_file.resolve()),
            "caption": caption,
            "mode": resolved_opts["mode"],
        }, indent=2, ensure_ascii=False))
        return

    print("\n" + "=" * 60)
    print("📝 LÉGENDE PRÊTE À POSTER (TikTok / Reels / Shorts) :")
    print("-" * 60)
    print(caption)
    print("-" * 60)
    print(f"💾 Sauvegardée dans : {cap_file}")
    print("=" * 60 + "\n")

def write_batch_publication(out_dir, camp_title, stem, mode, sub_template, records):
    manifest_dir = out_dir / ".manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    captions_file = manifest_dir / "captions_ready_to_post.json"
    captions_file.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    # Génération du fichier Markdown unique de publication (captions, mentions, hashtags)
    posts_md_file = out_dir / "POSTS.md"
    md_lines = [
        f"# {camp_title} — Publications prêtes à poster",
        "",
        f"> **Source** : `{stem}`  ",
        f"> **Nombre d'exports** : {len(records)}  ",
        f"> **Format** : `{mode}` | **Style sous-titres** : `{sub_template}`",
        "",
        "---",
        ""
    ]
    for item in records:
        c_idx = item.get("index", 1)
        c_slug = item.get("slug", "")
        c_title = item.get("title", "")
        c_file = Path(item.get("file", "")).name
        c_cap = item.get("caption", "").strip()

        md_lines.append(f"## {c_idx:02d}. {c_title}")
        md_lines.append(f"- **Fichier vidéo** : `{c_file}`")
        if c_slug:
            md_lines.append(f"- **Identifiant** : `{c_slug}`")
        md_lines.append("")
        md_lines.append("### 📋 Légende & Hashtags à copier-coller :")
        md_lines.append("```text")
        md_lines.append(c_cap)
        md_lines.append("```")
        md_lines.append("")
        md_lines.append("---")
        md_lines.append("")

    with open(posts_md_file, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines).strip() + "\n")

    return posts_md_file


def _batch_clip_title(clip):
    return clip.get("hook_title") or clip.get("title") or clip.get("name", "").replace("_", " ").upper()


def _batch_project_destination(args):
    destination = getattr(args, "save_project", None)
    for option in ("project_subtitles", "project_framing"):
        if getattr(args, option, None) and (
            destination is None or not getattr(args, "allow_draft", False)
        ):
            raise ValueError(f"--{option.replace('_', '-')} requiert --save-project et --allow-draft.")
    if destination is None:
        if getattr(args, "allow_draft", False):
            raise ValueError("--allow-draft requiert --save-project.")
        return None
    if getattr(args, "campaign_run", False):
        raise ValueError("--save-project est réservé à une commande batch explicite.")
    for option in ("preview_legacy", "skip_existing", "out_dir", "prefix", "workers", "transcript"):
        value = getattr(args, option, None)
        if value is not None and value is not False:
            raise ValueError(f"--{option.replace('_', '-')} est incompatible avec --save-project.")
    if getattr(args, "encoder", "auto") == "nvenc" and not getattr(args, "allow_draft", False):
        raise ValueError("NVENC requiert --allow-draft avec --save-project.")
    if not getattr(args, "campaign", None):
        raise ValueError("--save-project requiert --campaign.")
    indices = getattr(args, "clip_index", None)
    if not indices or len(indices) != 1 or indices[0] < 1:
        raise ValueError("--save-project requiert exactement un --clip-index positif.")
    for path in (args.video, args.clips, args.campaign, destination):
        if "://" in path or path.startswith(("//", "\\\\")):
            raise ValueError("--save-project requiert des fichiers locaux.")
    destination = Path(destination)
    if destination.suffix.lower() != ".json":
        raise ValueError("--save-project requiert une destination .json.")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Projet déjà présent : {destination}")
    return destination


def cmd_batch(args):
    """Rend des extraits approuvés ou prépare un seul projet de campagne."""
    project_destination = _batch_project_destination(args)
    if project_destination is None:
        return _run_batch(args)

    is_json = getattr(args, "json", False)
    with redirect_stdout(sys.stderr) if is_json else nullcontext():
        response = _run_batch(args, project_destination)
    if is_json:
        print(json.dumps(response, ensure_ascii=False, indent=2))
    else:
        state = "brouillon" if response["state"] == "draft" else "prêt"
        print(f"Projet {state} : {response['project']}")
        for difference in response["campaign_import"]["differences"]:
            print(f"- {difference}")
        if response.get("next_action"):
            print(response["next_action"])
    return response


def _run_batch(args, project_destination=None):
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    if project_destination is None:
        check_and_clean_on_video_switch(stem, verbose=not getattr(args, "json", False))
    clean_base = "".join(c for c in stem if c.isalnum()).lower() or "clip"

    explicit_title_duration = getattr(args, 'title_duration', None) is not None
    # Profil de campagne (Whop Content Rewards, sponsors, etc.)
    is_json = getattr(args, "json", False)
    campaign_data = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None

    is_vertical = False
    meta = None
    try:
        meta = get_video_metadata(video_path)
        aspect_ratio = meta.get("aspect_ratio", meta["width"] / max(1, meta["height"]))
        is_vertical = aspect_ratio <= 0.65
    except Exception:
        if project_destination is not None:
            raise
        is_vertical = False

    project_framing = getattr(args, "project_framing", None)
    if project_framing == "duo":
        profile = campaign_data or {}
        if (getattr(args, "duo_mode", None) or profile.get("duo_mode")) != "split":
            raise ValueError("--project-framing duo requiert un mode duo split explicite dans la commande ou le profil.")
        if (getattr(args, "framing_focus", None) or profile.get("framing_focus")) not in (None, "auto"):
            raise ValueError("Le cadrage de campagne explicite est incompatible avec --project-framing duo.")

    resolved_opts = apply_campaign_and_layout_defaults(
        args, campaign_data, is_vertical=is_vertical, is_json=is_json
    )

    with open(args.clips, "r", encoding="utf-8") as f:
        clips = json.load(f)

    from tools import campaign_render

    preview_legacy = getattr(args, "preview_legacy", False)
    if preview_legacy:
        if not isinstance(clips, list):
            raise ValueError("--preview-legacy réservé aux anciennes listes")
        preview_dir = Path(args.out_dir or "experiments/previews/legacy").resolve()
        if not preview_dir.is_relative_to(DEFAULT_PREVIEWS_DIR.resolve()):
            raise ValueError("Ancien plan autorisé seulement dans experiments/previews")
        args.out_dir = str(preview_dir)
        for clip in clips:
            if "output" in clip:
                clip["output"] = str(preview_dir / Path(clip["output"]).name)
    else:
        from tools.curation import load_curated_plan
        clips, approved_transcript = load_curated_plan(args.clips, video_path,
            minimum=campaign_data.get("min_duration", 0) if campaign_data else 0,
            maximum=campaign_data.get("max_duration", float("inf")) if campaign_data else float("inf"))
        args.transcript = str(approved_transcript)
    tasks = list(enumerate(clips, start=1))
    if getattr(args, "clip_index", None):
        requested = set(args.clip_index)
        if min(requested) < 1 or max(requested) > len(clips):
            raise ValueError("--clip-index ne correspond à aucun passage approuvé")
        tasks = [(i, clip) for i, clip in tasks if i in requested]
    if project_destination is not None and "duo_revision" in tasks[0][1]:
        raise ValueError("Révision duo non convertible par --save-project.")
    if args.skip_existing:
        print("🛡️ [Shorty Manifest] Mode '--skip-existing' actif : vérification cryptographique des exports existants...")

    if project_destination is None:
        if getattr(args, "out_dir", None):
            out_dir = Path(args.out_dir)
            clean_base = getattr(args, "prefix", None) or out_dir.name
        elif (DEFAULT_OUTPUT_DIR / stem).exists():
            out_dir = DEFAULT_OUTPUT_DIR / stem
        elif getattr(args, "prefix", None):
            clean_base = args.prefix
            out_dir = DEFAULT_OUTPUT_DIR / clean_base
        else:
            if len(clean_base) > 20:
                topic = clean_topic_name(stem)
                clean_base = "".join(c for c in topic if c.isalnum()).lower() or clean_base[:15]
            out_dir = DEFAULT_OUTPUT_DIR / clean_base
        out_dir.mkdir(parents=True, exist_ok=True)

    transcript_path = args.transcript
    if project_destination is None and (not transcript_path or not os.path.exists(transcript_path)):
        cand = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        if cand.exists():
            transcript_path = str(cand)
        else:
            default_cand = DEFAULT_TEMP_DIR / "transcript.json"
            if default_cand.exists():
                transcript_path = str(default_cand)

    from tools.manifest import get_cached_file_digest, render_library_digest

    transcript_file = Path(transcript_path) if transcript_path else None
    transcript_data = json.loads(transcript_file.read_text(encoding="utf-8")) if transcript_file and transcript_file.is_file() else {}
    transcript_digest = get_cached_file_digest(transcript_file) if transcript_file and transcript_file.is_file() else None
    library_digest = render_library_digest()
    total = len(tasks)
    if project_destination is None:
        print(f"\n🎬 Rendu par lot de {total} Shorts pour {stem} dans {out_dir}/...")

    podcast = (getattr(args, "podcast", False) or args.genre == "podcast"
               or (campaign_data or {}).get("genre") == "podcast")
    podcast_sfx = getattr(args, "podcast_sfx", False)
    if podcast_sfx and not podcast:
        raise ValueError("Utilise --podcast-sfx avec --podcast, --genre podcast ou une campagne podcast.")
    workers = getattr(args, "workers", None) or (1 if podcast else 2)
    print_lock = threading.Lock()

    batch = campaign_render.CampaignBatch(
        video=video_path, transcript=transcript_path, transcript_sha256=transcript_digest,
        render_library_sha256=library_digest, layout=resolved_opts, flags=vars(args).copy(),
        profile=campaign_data or {}, explicit_title_duration=explicit_title_duration, podcast=podcast,
    )

    if project_destination is not None:
        from tools.campaign_project import save_campaign_project
        from tools.edit_plan import PODCAST_MODES

        idx, clip = tasks[0]
        requested = batch.resolve(clip, _batch_clip_title(clip))
        duo_boundaries = None
        if project_framing == "duo":
            plan, duo_boundaries = campaign_render.prepare_project_duo(requested, transcript_data, meta)
        else:
            if (
                requested.edit_plan is None
                and meta
                and requested.options["mode"] in PODCAST_MODES
                and requested.options["framing_focus"] != "scene"
                and meta["width"] / meta["height"] > 0.65
            ):
                # The adaptive podcast analysis encodes a temporary MP4 proxy.
                raise ValueError("--save-project requiert ici un plan de cadrage déjà approuvé.")
            plan = campaign_render.prepare(requested, transcript_data, meta)
        return save_campaign_project(
            plan, project_destination, selection=args.clips, index=idx,
            transcript_data=transcript_data, allow_draft=getattr(args, "allow_draft", False),
            project_subtitles=getattr(args, "project_subtitles", False),
            duo_boundaries=duo_boundaries,
        )

    def _render_batch_clip(item):
        idx, c = item
        clip_idx = c.get("index", idx)
        if getattr(args, "campaign_run", False):
            slug = f"{clean_base}_{idx:03d}"
            out_filename = out_dir / f"{slug}.mp4"
        elif "output" in c:
            out_filename = Path(c["output"])
            if not out_filename.is_absolute() and not str(out_filename).startswith("output"):
                out_filename = out_dir / out_filename.name
            slug = out_filename.stem
        else:
            slug = c.get("slug", f"{clean_base}_{clip_idx:03d}")
            if not any(char.isdigit() for char in slug):
                slug = f"{clean_base}_{clip_idx:02d}_{slug}"
            out_filename = out_dir / f"{slug}.mp4"

        title = _batch_clip_title(c)
        if campaign_data:
            clip_caption = format_campaign_caption(campaign_data, title, c.get("caption_hook"))
        else:
            clip_caption = c.get("caption")
            if not clip_caption or not clip_caption.strip():
                snippet = c.get("text") or (
                    extract_text_from_transcript(transcript_path, c["start"], c["end"], max_words=35)
                    if transcript_path else ""
                )
                clip_caption = generate_social_caption(
                    title=title,
                    text=snippet,
                    topic=clean_topic_name(stem),
                    language=getattr(args, "lang", None)
                )

        from tools.manifest import get_manifest_path, verify_export_manifest, write_export_manifest

        requested = batch.resolve(
            c, title, directory=Path(args.clips).resolve().parent, destination=out_filename,
        )
        preparation_hash = campaign_render.identity(requested)["identity_hash"]
        if (args.skip_existing and out_filename.is_file()
                and out_filename.name not in getattr(args, "retry_exports", ())):
            try:
                saved = json.loads(get_manifest_path(out_filename).read_text(encoding="utf-8"))
                metadata = saved.get("metadata", {})
                if metadata.get("preparation_hash") == preparation_hash and saved.get("identity_hash"):
                    valid, _ = verify_export_manifest(out_filename, saved)
                    if valid:
                        with print_lock:
                            print(f"⏩ [{idx}] {slug} déjà conforme au manifeste.")
                        return {"index": clip_idx, "slug": slug, "title": title, "file": str(out_filename),
                                "caption": clip_caption}
            except (OSError, ValueError, TypeError, AttributeError):
                pass

        def notify(message):
            if not is_json:
                with print_lock:
                    print(f"[{idx}/{total}] {message}")

        plan = campaign_render.prepare(requested, transcript_data, meta, notify)
        clip_identity = campaign_render.identity(plan)
        clip_start, clip_end = plan.start, plan.end
        with print_lock:
            print(f"\n=======================================================")
            print(f"▶️  Rendu [{idx}/{total}] : {slug}")
            print(f"⏱️  Segment : {clip_start}s -> {clip_end}s")
            print(f"🎯 Titre : \"{title}\"")
            print(f"📁 Destination : {out_filename}")
            print(f"=======================================================")

        campaign_render.execute(plan, out_filename, cut_and_reframe)

        # Enregistrement du manifeste d'intégrité de l'export
        try:
            write_export_manifest(
                export_path=out_filename,
                identity=clip_identity,
                extra_meta={"slug": slug, "index": clip_idx, "title": title,
                            "preparation_hash": preparation_hash, "caption": clip_caption}
            )
        except Exception as e:
            if getattr(args, "campaign_run", False) or plan.duo:
                raise RuntimeError(f"Manifeste non enregistré pour {out_filename.name}: {e}") from e
            with print_lock:
                print(f"⚠️ [Shorty Manifest] Impossible d'enregistrer le manifeste pour {out_filename.name} : {e}")

        return {
            "index": clip_idx,
            "slug": slug,
            "title": title,
            "file": str(out_filename),
            "caption": clip_caption
        }

    render_errors = {}
    camp_title = (campaign_data.get("name") if campaign_data else clean_topic_name(stem)) or stem
    if getattr(args, "campaign_run", False):
        import traceback

        # The campaign only publishes entries after its QA pass.
        write_batch_publication(out_dir, camp_title, stem, args.mode, args.sub_template, [])

        rendered_files = []
        for task in tasks:
            if task[0] in getattr(args, "duration_blocked", {}):
                continue
            try:
                rendered_files.append(_render_batch_clip(task))
            except (RuntimeError, OSError, ValueError) as error:
                index = task[0]
                details = [line.strip() for line in str(error).splitlines() if line.strip()]
                render_errors[index] = {"type": type(error).__name__, "details": details[-4:]}
                print(f"[Shorty Batch] Clip {index:03d} en échec. Le reste du lot continue.")
                traceback.print_exc()
        return {"render_errors": render_errors, "records": rendered_files, "title": camp_title}
    elif workers > 1:
        print(f"\n⚡ Rendu multi-threads actif : {workers} workers simultanés.")
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            rendered_files = list(executor.map(_render_batch_clip, tasks))
        rendered_files = sorted(rendered_files, key=lambda x: x["index"])
    else:
        rendered_files = [_render_batch_clip(t) for t in tasks]

    # Sauvegarde du rapport avec légendes prêtes à publier dans un dossier masqué .manifests
    manifest_dir = out_dir / ".manifests"
    manifest_dir.mkdir(parents=True, exist_ok=True)
    captions_file = manifest_dir / "captions_ready_to_post.json"
    legacy_caps_file = out_dir / "captions_ready_to_post.json"

    existing_caps = []
    if legacy_caps_file.exists():
        try:
            with open(legacy_caps_file, "r", encoding="utf-8") as f:
                existing_caps = json.load(f)
            legacy_caps_file.unlink(missing_ok=True)
        except Exception:
            pass
    elif captions_file.exists():
        try:
            with open(captions_file, "r", encoding="utf-8") as f:
                existing_caps = json.load(f)
        except Exception:
            pass

    combined = {item.get("slug", item.get("file")): item for item in existing_caps
                if item.get("file") and Path(item["file"]).is_file()}
    for item in rendered_files:
        combined[item.get("slug", item.get("file"))] = item
    all_rendered = sorted(combined.values(), key=lambda x: x.get("index", 0))

    # Migration/nettoyage des éventuels manifestes .manifest.json résiduels vers .manifests/
    for legacy_m in out_dir.glob("*.manifest.json"):
        try:
            target_m = manifest_dir / legacy_m.name
            legacy_m.replace(target_m)
        except Exception:
            pass

    posts_md_file = write_batch_publication(out_dir, camp_title, stem, args.mode, args.sub_template, all_rendered)

    if getattr(args, "json", False):
        print(json.dumps({
            "status": "completed",
            "total_rendered": total,
            "output_directory": str(out_dir),
            "posts_markdown": str(posts_md_file),
            "captions_file": str(captions_file),
            "clips": all_rendered
        }, indent=2, ensure_ascii=False))
        return

    print(f"\n🎉 Lot de {total} Shorts traité avec succès dans {out_dir}/ !")
    print(f"📝 Fichier Markdown unique de publication généré : {posts_md_file}")

def cmd_transcribe(args):
    """Transcrit une vidéo locale ou web et exporte le JSON."""
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    check_and_clean_on_video_switch(stem)
    out_json = args.output or (DEFAULT_TEMP_DIR / f"{stem}_transcript.json")

    data = process_video_to_transcript(
        video_path=video_path,
        model_size=args.model,
        language=args.lang,
        output_json=out_json,
        force_recompute=args.force,
        initial_prompt=getattr(args, "prompt", None),
        beam_size=getattr(args, "beam_size", DEFAULT_WHISPER_BEAM_SIZE),
        gemini_refine=False,
        use_youtube_subs=getattr(args, "use_yt_subs", False),
    )

    if getattr(args, "json", False):
        print(json.dumps({
            "status": "success",
            "transcript_path": str(Path(out_json).resolve()),
            "language": data.get("language"),
            "segments_count": len(data.get("segments", [])),
            "duration": data.get("duration"),
        }, indent=2, ensure_ascii=False))
        return

    print(f"\n✅ Transcription terminée !")
    print(f"📊 Segments : {len(data['segments'])} | Langue : {data['language']}")
    print(f"📁 Fichier : {out_json}")

def cmd_download(args):
    """Télécharge une vidéo YouTube."""
    is_json = getattr(args, "json", False)
    transcript_data = None
    with redirect_stdout(sys.stderr) if is_json else nullcontext():
        out_file = download_youtube_video(args.url, output_dir=DEFAULT_INPUT_DIR, max_height=args.quality)
        if not is_json:
            print(f"\n✅ Vidéo prête : {out_file}")
        if args.transcribe:
            print("🚀 Enchaînement de la transcription...")
            transcript_data = process_video_to_transcript(out_file, model_size=args.model)
    if is_json:
        print(json.dumps({
            "status": "success",
            "video_path": str(Path(out_file).resolve()),
            "transcribed": bool(args.transcribe),
            "duration": transcript_data.get("duration") if isinstance(transcript_data, dict) else None,
        }, indent=2, ensure_ascii=False))

def cmd_captions(args):
    """Génère ou met à jour les légendes et hashtags pour les vidéos d'un dossier."""
    target_arg = args.target
    p = Path(target_arg)
    if p.is_dir():
        target_dir = p
        stem = p.name
    else:
        cand_out = DEFAULT_OUTPUT_DIR / p.stem
        if cand_out.is_dir():
            target_dir = cand_out
            stem = p.stem
        else:
            target_dir = DEFAULT_OUTPUT_DIR / target_arg
            stem = target_arg

    if not target_dir.exists():
        print(f"❌ Dossier de Shorts introuvable : {target_dir}")
        return

    mp4_files = sorted(target_dir.glob("*.mp4"))
    if not mp4_files:
        print(f"❌ Aucune vidéo .mp4 trouvée dans {target_dir}")
        return

    topic = clean_topic_name(stem)
    print("\n" + "=" * 60)
    print(f"📝 GÉNÉRATION DES LÉGENDES POUR {len(mp4_files)} VIDÉOS ({topic})")
    print("=" * 60)

    records = []
    cap_file = target_dir / "captions_ready_to_post.json"
    existing_map = {}
    if cap_file.exists():
        try:
            with open(cap_file, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
                for item in existing_data:
                    slug = item.get("slug") or Path(item.get("file", "")).stem
                    existing_map[slug] = item
        except Exception:
            pass

    for idx, mp4 in enumerate(mp4_files, start=1):
        slug = mp4.stem
        existing_item = existing_map.get(slug, {})
        title = existing_item.get("title") or existing_item.get("hook_title") or slug.replace("_", " ").upper()

        if not existing_item.get("caption") or args.force:
            caption = generate_social_caption(
                title=title,
                text="",
                topic=topic,
                language=getattr(args, "lang", None)
            )
        else:
            caption = existing_item["caption"]

        record = {
            "index": idx,
            "slug": slug,
            "title": title,
            "file": str(mp4),
            "caption": caption
        }
        records.append(record)
        print(f"  [{idx:02d}] {mp4.name} -> \"{title}\"")

    with open(cap_file, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    if getattr(args, "json", False):
        print(json.dumps({
            "status": "success",
            "captions_file": str(cap_file.resolve()),
            "count": len(records),
            "records": records,
        }, indent=2, ensure_ascii=False))
        return

    print(f"\n🎉 {len(records)} légendes enregistrées dans {cap_file} !\n")

def cmd_campaign(args):
    """Gère et affiche les profils de campagnes Whop / Sponsors."""
    action = getattr(args, "action", "list") or "list"
    is_json = getattr(args, "json", False)
    if action == "list":
        CAMPAIGNS_DIR.mkdir(parents=True, exist_ok=True)
        scoped = {path.parent.name: path for path in CAMPAIGNS_DIR.glob("*/profile.json")}
        files = sorted([*scoped.values(), *(path for path in CAMPAIGNS_DIR.glob("*.json") if path.stem not in scoped)])
        campaigns_list = []
        for f in files:
            try:
                with open(f, "r", encoding="utf-8") as jf:
                    data = json.load(jf)
                if isinstance(data, dict):
                    campaigns_list.append({
                        "id": f.parent.name if f in scoped.values() else f.stem,
                        "name": data.get("name", "Sans nom"),
                        "sponsor": data.get("sponsor", "N/A"),
                        "type": "profile"
                    })
                else:
                    campaigns_list.append({
                        "id": f.stem,
                        "clips_count": len(data),
                        "type": "plan"
                    })
            except Exception:
                pass
        if is_json:
            print(json.dumps(campaigns_list, indent=2, ensure_ascii=False))
            return
        if not files:
            print("\n📂 Aucun profil de campagne trouvé dans campaigns/.")
            print("   Exemple : placez un fichier 'whop_campagne.json' dans campaigns/.")
            return
        print(f"\n📋 PROFILS DE CAMPAGNES DISPONIBLES ({len(files)}) :")
        for c in campaigns_list:
            if c.get("type") == "profile":
                print(f"  • {c['id']:<24} : {c['name']} (Sponsor: {c['sponsor']})")
            else:
                print(f"  • {c['id']:<24} : [Plan de clips par lot ({c.get('clips_count', 0)} extraits)]")
        print("")
    elif action == "show":
        profile = load_campaign_profile(args.name)
        if not profile:
            if is_json:
                print(json.dumps({"error": f"Campagne '{args.name}' introuvable"}, indent=2, ensure_ascii=False))
                sys.exit(1)
            print(f"❌ Campagne '{args.name}' introuvable.")
            return
        if is_json:
            print(json.dumps(profile, indent=2, ensure_ascii=False))
            return
        print("\n" + "=" * 60)
        print(f"📢 CAMPAGNE : {profile.get('name', args.name)}")
        print(f"🏢 Sponsor : {profile.get('sponsor', 'N/A')}")
        bounds = [f"{profile[key]} s {label}" for key, label in
                  (("min_duration", "minimum"), ("max_duration", "maximum"))
                  if profile.get(key) is not None]
        print("Durée imposée par le profil : " + (", ".join(bounds) or "aucune"))
        hint = (profile.get("editorial_preferences") or {}).get("duration_hint")
        if hint:
            print(f"Repère éditorial : {hint}")
        print(f"🏷️  Hashtags : {' '.join(profile.get('hashtags', []))}")
        print(f"👤 Mentions : {' '.join(profile.get('mentions', []))}")
        wm = profile.get("watermark", {})
        if wm:
            print(f"💧 Watermark : {wm.get('file', 'N/A')} (Position: {wm.get('position', 'bottom_left')})")
        curated = profile.get("curated_moments", [])
        if curated:
            print(f"🎯 Extraits curatés officiels ({len(curated)}) :")
            for m in curated:
                print(f"   - {m.get('time_str', '')} ({m.get('start', 0)}s) : {m.get('hook_title', '')}")
        print("=" * 60 + "\n")

def cmd_detect_subs(args):
    """Analyse visuelle d'une vidéo pour détecter les sous-titres incrustés (Chantier 02)."""
    video_path = resolve_video_path(args.video)
    sub_info = detect_burned_in_subtitles(video_path, num_samples=args.samples)
    if getattr(args, "json", False):
        print(json.dumps({
            "video": video_path,
            "has_subtitles": sub_info.get("has_subtitles", False),
            "is_vertical": sub_info.get("is_vertical", False),
            "confidence": sub_info.get("confidence", 0.0),
            "positive_frames": sub_info.get("positive_frames", 0),
            "total_sampled": sub_info.get("total_sampled", 0),
            "recommendation": "no_subs" if sub_info.get("has_subtitles") else "auto_subs"
        }, indent=2, ensure_ascii=False))
        return

    print("\n" + "=" * 55)
    print("🔍 SHORTY VISION - DÉTECTION DE SOUS-TITRES INCRUSTÉS")
    print("=" * 55)
    print(f"Fichier            : {Path(video_path).name}")
    print(f"Format             : {'9:16 Vertical' if sub_info['is_vertical'] else '16:9 Horizontal'}")
    print(f"Frames positives   : {sub_info['positive_frames']}/{sub_info['total_sampled']} ({sub_info['positive_ratio']*100:.1f}%)")
    print(f"Caractères validés : {sub_info.get('total_chars_found', 0)}")
    print(f"Confiance          : {sub_info['confidence']*100:.0f}%")
    if sub_info['has_subtitles']:
        print("\n👉 RÉSULTAT        : ⚠️ SOUS-TITRES DÉJÀ INCRUSTÉS DANS LA VIDÉO.")
        print("   Recommandation  : Le mode '--no-subs' sera activé automatiquement.")
    else:
        print("\n👉 RÉSULTAT        : ✅ AUCUN SOUS-TITRE INCRUSTÉ.")
        print("   Recommandation  : Prêt pour le sous-titrage automatique Shorty.")
    print("=" * 55 + "\n")

def cmd_bleep(args):
    """Audite et affiche toutes les grossièretés détectées dans une vidéo (Chantier 04)."""
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    transcript_path = args.transcript
    if not transcript_path:
        cand = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        if cand.exists():
            transcript_path = str(cand)
        else:
            default_cand = DEFAULT_TEMP_DIR / "transcript.json"
            if default_cand.exists():
                transcript_path = str(default_cand)

    if not transcript_path or not os.path.exists(str(transcript_path)):
        if not getattr(args, "json", False):
            print(f"🎙️ Transcription requise pour l'audit des jurons : {Path(video_path).name} ...")
        t_out = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        data = process_video_to_transcript(video_path, model_size=args.model, language=args.lang, output_json=t_out)
    else:
        with open(transcript_path, "r", encoding="utf-8") as f:
            data = json.load(f)

    audit = audit_transcript_profanities(data)
    if getattr(args, "json", False):
        print(json.dumps({
            "video": video_path,
            "total_profanities": audit.get("total_profanities", 0),
            "frequency_by_word": audit.get("frequency_by_word", {}),
            "occurrences": audit.get("occurrences", []),
            "recommendation": "bleep" if audit.get("total_profanities", 0) > 0 else "clean"
        }, indent=2, ensure_ascii=False))
        return

    print("\n" + "=" * 60)
    print("🔇 SHORTY BLEEPER - AUDIT DES GROSSIÈRETÉS (Chantier 04)")
    print("=" * 60)
    print(f"Fichier             : {Path(video_path).name}")
    print(f"Total jurons        : {audit['total_profanities']}")
    if audit['total_profanities'] > 0:
        print("\n📊 Répartition par mot :")
        for w, count in sorted(audit["frequency_by_word"].items(), key=lambda x: -x[1]):
            print(f"   - {w:<15} : {count} occurrence(s)")
        print("\n⏱️ Horodatages précis :")
        for occ in audit["occurrences"]:
            m = int(occ['start'] // 60)
            s = occ['start'] % 60
            print(f"   [{m:02d}:{s:04.1f}] '{occ['raw_word']}' -> '{occ['masked_word']}'")
        print("\n👉 Recommandation   : Utilisez le drapeau '--bleep' lors de vos rendus pour les censurer.")
        print("🎵 Bruitages disponibles (--bleep-sound) :")
        for s_id, s_data in BLEEP_SOUND_REGISTRY.items():
            aliases = ", ".join(s_data.get("aliases", []))
            print(f"   {s_data['emoji']}  --bleep-sound {s_id:<6} : {s_data['name']} (alias: {aliases})")
    else:
        print("\n👉 Résultat         : ✅ Aucun juron détecté dans la vidéo. Contenu 100% clean.")
        print("🎵 Bruitages disponibles (--bleep-sound) :")
        for s_id, s_data in BLEEP_SOUND_REGISTRY.items():
            aliases = ", ".join(s_data.get("aliases", []))
            print(f"   {s_data['emoji']}  --bleep-sound {s_id:<6} : {s_data['name']}")
    print("=" * 60 + "\n")

def cmd_inspect(args):
    """Génère une planche contact d'échantillons de frames pour auditer cadrage et captions."""
    from tools.inspection import create_contact_sheet
    video = resolve_video_path(args.video)
    destination = args.output or str(DEFAULT_PREVIEWS_DIR / f"{Path(video).stem}_contact_sheet.jpg")
    saved = create_contact_sheet(video, destination, args.samples)
    if getattr(args, "json", False):
        print(json.dumps({"status": "success", "contact_sheet": str(Path(saved).resolve())}, indent=2, ensure_ascii=False))
    else:
        print(f"📸 Contact sheet générée : {saved}")

def cmd_render_editorial(args):
    """Génère un clip vidéo avec les sous-titres éditoriaux haute fidélité."""
    from tools.editorial_subtitles import render_editorial_clip
    preview_root = DEFAULT_PREVIEWS_DIR.resolve()
    if args.output and not Path(args.output).resolve().is_relative_to(preview_root):
        raise ValueError("Rendu manuel réservé à experiments/previews ; production approuvée : batch --clips PLAN.json")
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    DEFAULT_PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = args.output or str(DEFAULT_PREVIEWS_DIR / f"{stem}_editorial.mp4")
    if not Path(out_path).resolve().is_relative_to(preview_root):
        raise ValueError("Rendu manuel réservé à experiments/previews ; production approuvée : batch --clips PLAN.json")

    plan_data = None
    if args.plan:
        with open(args.plan, "r", encoding="utf-8") as f:
            plan_data = json.load(f)

    start = args.start or 0.0
    render_editorial_clip(
        input_video=video_path,
        output_video=out_path,
        plan=plan_data,
        start=start,
        duration=args.duration,
        save_plan_path=args.save_plan,
        layout_mode=args.mode,
        use_api=False,
    )
    if getattr(args, "json", False):
        print(json.dumps({"status": "success", "output_video": str(Path(out_path).resolve())}, indent=2, ensure_ascii=False))

def cmd_compact(args):
    """Compacte les silences longs d'une vidéo et remappe transcript / plan éditorial."""
    from tools.silence_cutter import compact_silences
    video_path = resolve_video_path(args.video)
    plan_data = None
    if args.plan:
        with open(args.plan, "r", encoding="utf-8") as f:
            plan_data = json.load(f)

    res = compact_silences(
        video_path=video_path,
        transcript_path=args.transcript,
        threshold=args.threshold,
        keep_silence=args.keep,
        clip_start=args.start,
        clip_end=args.end,
        output_video=args.output,
        output_transcript=args.output_transcript,
        editorial_plan=plan_data,
        output_plan=args.output_plan,
    )
    if getattr(args, "json", False):
        print(json.dumps({"status": "success", **res}, indent=2, ensure_ascii=False))
        return
    print(f"🎬 Vidéo compactée : {res.get('output_video')}")
    if res.get("output_transcript"):
        print(f"📝 Transcript remappé : {res.get('output_transcript')}")
    if res.get("output_plan"):
        print(f"📑 Plan éditorial remappé : {res.get('output_plan')}")


def cmd_qa(args):
    """Audite la qualité technique et la conformité campagne des exports générés."""
    from tools.qa import audit_exports_folder

    target = Path(args.target)
    if not target.exists():
        cand = DEFAULT_OUTPUT_DIR / args.target
        if cand.exists():
            target = cand

    report = audit_exports_folder(
        target_path=target,
        campaign_name=getattr(args, "campaign", None),
        check_ffmpeg=not getattr(args, "no_ffmpeg", False),
        generate_sheets=getattr(args, "contact_sheets", False),
        samples=getattr(args, "samples", 6),
    )

    if getattr(args, "json", False):
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if not report["passed"]:
            sys.exit(1)
        return

    print("\n" + "=" * 62)
    print(f"🧪 SHORTY QA — AUDIT POST-RENDU ({report['total_clips']} clip(s))")
    print("=" * 62)
    print(f"Cible        : {report['target']}")
    if report.get("campaign"):
        print(f"Campagne     : {report['campaign']}")
    print(f"Statut       : {'✅ VALIDÉ' if report['passed'] else '❌ NON CONFORME'} ({report['failed_clips']} échec(s), {report['warnings_count']} avertissement(s))")

    for fw in report.get("folder_warnings", []):
        print(f"  ⚠️ [Dossier] {fw}")

    for clip in report.get("clips", []):
        icon = "✅" if clip["passed"] else "❌"
        m = clip.get("metrics", {})
        dur_str = f"{m['duration']}s" if "duration" in m else "?"
        res_str = f"{m['width']}x{m['height']}" if "width" in m else "?"
        vol_str = f" | {m['mean_volume_db']:.1f} dB" if m.get("mean_volume_db") is not None else ""
        print(f"\n  {icon} {clip['name']} ({res_str}, {dur_str}{vol_str})")
        for err in clip.get("errors", []):
            print(f"     ❌ {err}")
        for warn in clip.get("warnings", []):
            print(f"     ⚠️  {warn}")
        if clip.get("contact_sheet"):
            print(f"     📸 Contact sheet : {clip['contact_sheet']}")
    print("\n" + "=" * 62 + "\n")
    if not report["passed"]:
        sys.exit(1)

def _add_catalogues(subparsers):
    """Commandes qui listent ce qu'un clip peut utiliser."""
    p_templates = subparsers.add_parser("templates", help="Affiche les templates de sous-titres disponibles.")
    p_templates.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_templates.set_defaults(func=cmd_templates)

    p_formats = subparsers.add_parser("formats", help="Consulte les formats de cadrage vidéo et leurs invariants techniques.")
    p_formats.add_argument("mode", nargs="?", default=None, help="Format ou alias")
    p_formats.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_formats.set_defaults(func=cmd_formats)

    p_effects = subparsers.add_parser("effects", help="Liste les effets d'un montage, leurs réglages et les valeurs permises.")
    p_effects.add_argument("name", nargs="?", default=None, help="Un seul effet, par exemple audio.bleep")
    p_effects.add_argument("--json", action="store_true", help="Catalogue complet en JSON")
    p_effects.set_defaults(func=cmd_effects)

    p_sounds = subparsers.add_parser("sounds", help="Liste les sons à poser sur un mot avec l'effet audio.sfx.")
    p_sounds.add_argument("search", nargs="?", default=None, help="Mots cherchés dans le nom ou l'usage, par exemple bell ou punchline")
    p_sounds.add_argument("--json", action="store_true", help="Sortie JSON. « before » : secondes du fichier jouées avant le mot")
    p_sounds.set_defaults(func=cmd_sounds)

    clip_commands.add_parser(subparsers)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=f"🎬 Shorty AI v{VERSION} - Automatisation de Shorts/Reels/TikTok viraux.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"Shorty AI v{VERSION}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. Commande auto
    p_auto = subparsers.add_parser("auto", help="Prépare la source, transcrit localement (Whisper) et génère le pack de délégation shortform-curator.")
    p_auto.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_auto.add_argument("--count", "-c", type=int, default=25, help="Nombre de shorts à générer")
    p_auto.add_argument("--min-duration", type=float, help="Durée minimale d'un short imposée par le brief ou la commande")
    p_auto.add_argument("--max-duration", type=float, help="Plafond de durée imposé par le brief ou la commande")
    p_auto.add_argument("--genre", default="auto", choices=GENRE_CHOICES, help="Genre éditorial de la vidéo")
    p_auto.add_argument("--mode", "-m", default=None, choices=["full", "smart", "1:1", "square", "square_blur", "square_black", "split", "stream_split", "blur", "card", "rounded", "crop_card_title", "card_title", "crop_card_1to1"], help="Mode de recadrage visuel")
    p_auto.add_argument("--square-bg", choices=["blur", "black"], default="blur", help="Arrière-plan pour le format carré 1:1")
    p_auto.add_argument("--podcast", action="store_true", help="Active le mode podcast si 2 personnes éloignées")
    p_auto.add_argument("--sub-template", default="karaoke", choices=list(SUBTITLE_TEMPLATES.keys()), help="Style de sous-titres")
    p_auto.add_argument("--encoder", default="auto", choices=["auto", "qsv", "nvenc", "cpu"], help="Encodeur vidéo")
    p_auto.add_argument("--workers", "-w", type=int, default=1, help="Nombre de rendus exécutés en simultané")
    p_auto.add_argument("--skip-existing", action="store_true", help="Ignore les fichiers déjà rendus avec manifeste conforme")
    p_auto.add_argument("--no-subs", action="store_true", help="Désactive l'incrustation des sous-titres")
    p_auto.add_argument("--force-subs", action="store_true", help="Force l'incrustation des sous-titres même si Shorty Vision détecte des sous-titres déjà présents")
    p_auto.add_argument("--source-captions", choices=("preserve", "complement"), help="Conserver les sous-titres source ou compléter les passages manquants")
    p_auto.add_argument("--no-title", action="store_true", help="Désactive le bandeau de titre d'accroche")
    p_auto.add_argument("--prefix", "-p", default=None, help="Préfixe personnalisé pour les fichiers de sortie")
    p_auto.add_argument("--out-dir", "-o", default=None, help="Dossier de sortie personnalisé")
    p_auto.add_argument("--duo-mode", default=None, choices=["split", "speaker", "smart"], help="Gestion des plans larges à 2 personnes")
    p_auto.add_argument("--campaign", default=None, help="Profil de campagne Whop/Sponsor")
    p_auto.add_argument("--watermark", default=None, help="Chemin vers un logo ou watermark")
    p_auto.add_argument("--title-duration", type=float, default=None, help="Durée d'affichage du bandeau d'intro en secondes")
    p_auto.add_argument("--guest-name", default=None, help="Nom des invités")
    p_auto.add_argument("--bleep", action="store_true", help="Censure audio et masquage des sous-titres pour les grossièretés")
    p_auto.add_argument("--bleep-sound", default="duck", help="Effet sonore de censure audio")
    p_auto.add_argument("--money-sfx", action="store_true", help="Active l'accentuation Cha-Ching sur les montants financiers")
    p_auto.add_argument("--model", default=DEFAULT_WHISPER_MODEL, choices=["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3", "large"], help="Modèle Whisper")
    p_auto.add_argument("--beam-size", type=int, default=DEFAULT_WHISPER_BEAM_SIZE, help="Faisceaux Whisper")
    p_auto.add_argument("--no-gemini", action="store_true", help="Désactive la supervision sémantique Gemini Flash")
    p_auto.add_argument("--lang", default=None, help="Langue forcée")
    p_auto.add_argument("--prompt", default=None, help="Prompt initial Whisper")
    p_auto.add_argument("--force-transcribe", action="store_true", help="Force le recalcul de la transcription")
    p_auto.add_argument("--exposure", type=float, default=None, help="Ajustement de l'exposition en stops/EV")
    p_auto.add_argument("--sharpen", action="store_true", help="Amélioration du piqué")
    p_auto.add_argument("--video-filter", default=None, help="Filtre vidéo FFmpeg personnalisé")
    p_auto.add_argument("--no-loudnorm", action="store_true", help="Désactive la normalisation audio broadcast (-14 LUFS)")
    p_auto.add_argument("--use-yt-subs", action="store_true", help="Autorise l'utilisation d'un fichier .json3 YouTube au lieu de Whisper")
    p_auto.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_auto.set_defaults(func=cmd_auto)

    # 2. Commande render
    p_render = subparsers.add_parser("render", help="Découpe et exporte un Short sur mesure.")
    p_render.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_render.add_argument("--start", "-s", type=float, required=True, help="Début en secondes")
    p_render.add_argument("--end", "-e", type=float, required=True, help="Fin en secondes")
    p_render.add_argument("--title", "-t", default="", help="Titre d'accroche viral dans la bande noire supérieure")
    p_render.add_argument("--mode", "-m", default=None, choices=["full", "smart", "1:1", "square", "square_blur", "square_black", "split", "stream_split", "blur", "card", "rounded", "crop_card_title", "card_title", "crop_card_1to1"], help="Mode de cadrage")
    p_render.add_argument("--square-bg", choices=["blur", "black"], default="blur", help="Arrière-plan carré")
    p_render.add_argument("--podcast", action="store_true", help="Bascule en split-screen si 2 personnes éloignées")
    p_render.add_argument("--transcript", default=None, help="Chemin du JSON de transcription")
    p_render.add_argument("--output", "-o", default=None, help="Nom ou chemin personnalisé de sortie")
    p_render.add_argument("--sub-template", choices=list(SUBTITLE_TEMPLATES.keys()), default="karaoke", help="Style de sous-titres")
    p_render.add_argument("--encoder", default="auto", choices=["auto", "qsv", "nvenc", "cpu"], help="Encodeur vidéo")
    p_render.add_argument("--index", "-i", type=int, default=1, help="Numéro d'index du short")
    p_render.add_argument("--no-snap", action="store_true", help="Désactive le snapping acoustique")
    p_render.add_argument("--no-subs", action="store_true", help="Désactive l'incrustation de sous-titres")
    p_render.add_argument("--force-subs", action="store_true", help="Force l'incrustation des sous-titres")
    p_render.add_argument("--source-captions", choices=("preserve", "complement"), help="Conserver les sous-titres source ou compléter les passages manquants")
    p_render.add_argument("--no-title", action="store_true", help="Désactive le bandeau de titre d'accroche")
    p_render.add_argument("--duo-mode", default=None, choices=["split", "speaker", "smart"], help="Gestion des plans larges à 2 personnes")
    p_render.add_argument("--campaign", default=None, help="Profil de campagne Whop/Sponsor")
    p_render.add_argument("--watermark", default=None, help="Chemin watermark")
    p_render.add_argument("--title-duration", type=float, default=None, help="Durée d'affichage titre")
    p_render.add_argument("--guest-name", default=None, help="Nom des invités")
    p_render.add_argument("--title-keywords", default=None, help="Mots-clés titre")
    p_render.add_argument("--bleep", action="store_true", help="Censure audio")
    p_render.add_argument("--bleep-sound", default="duck", help="Effet sonore de censure")
    p_render.add_argument("--money-sfx", action="store_true", help="Cha-Ching sfx")
    clip_fx.add_options(p_render)
    p_render.add_argument("--podcast-sfx", action="store_true", help="Déclencheur photo et clavier discret pour une voix de podcast")
    p_render.add_argument("--prompt", default=None, help="Prompt Whisper")
    p_render.add_argument("--exposure", type=float, default=None, help="Exposition EV")
    p_render.add_argument("--sharpen", action="store_true", help="Filtre unsharp")
    p_render.add_argument("--video-filter", default=None, help="Filtre vidéo FFmpeg")
    p_render.add_argument("--title-font", default=None, help="Police personnalisée pour le titre")
    p_render.add_argument("--end-cta", default=None, help="Image PNG/badge affichée en fin de clip (CTA)")
    p_render.add_argument("--no-loudnorm", action="store_true", help="Désactive la normalisation audio broadcast (-14 LUFS)")
    p_render.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_render.set_defaults(func=cmd_render)

    # 3. Commande batch
    p_batch = subparsers.add_parser("batch", help="Exécute le rendu d'une collection d'extraits depuis un fichier JSON.")
    p_batch.add_argument("video", help="Fichier vidéo dans input/")
    p_batch.add_argument("--clips", "-c", required=True, help="Chemin vers le fichier JSON listant les extraits")
    p_batch.add_argument("--clip-index", type=int, action="append",
                         help="Limiter au numéro de passage dans le plan approuvé (répétable)")
    p_batch.add_argument("--save-project", metavar="NOUVEAU.json",
                         help="Créer un projet Shorty depuis un seul passage approuvé, sans rendu")
    p_batch.add_argument("--allow-draft", action="store_true",
                         help="Autoriser un projet brouillon si la conversion a des limites")
    p_batch.add_argument("--project-subtitles", action="store_true",
                         help="Créer une piste de sous-titres modifiable dans le brouillon")
    p_batch.add_argument("--project-framing", choices=["duo"],
                         help="Créer deux suivis de visage modifiables dans le brouillon")
    p_batch.add_argument("--transcript", default=None, help="Chemin vers le JSON de transcription")
    p_batch.add_argument("--out-dir", "-o", default=None, help="Dossier de sortie personnalisé")
    p_batch.add_argument("--genre", default="auto", choices=GENRE_CHOICES, help="Genre éditorial")
    p_batch.add_argument("--mode", "-m", default=None, choices=["full", "smart", "1:1", "square", "square_blur", "square_black", "split", "stream_split", "blur", "card", "rounded", "crop_card_title", "card_title", "crop_card_1to1"], help="Mode de cadrage")
    p_batch.add_argument("--square-bg", choices=["blur", "black"], default="blur", help="Arrière-plan carré")
    p_batch.add_argument("--podcast", action="store_true", help="Active le mode podcast")
    p_batch.add_argument("--sub-template", choices=list(SUBTITLE_TEMPLATES.keys()), default="karaoke", help="Style de sous-titres")
    p_batch.add_argument("--encoder", default="auto", choices=["auto", "qsv", "nvenc", "cpu"], help="Encodeur vidéo")
    p_batch.add_argument("--skip-existing", action="store_true", help="Ignore les fichiers déjà rendus avec manifeste conforme")
    p_batch.add_argument("--preview-legacy", action="store_true", help="Permet le rendu d'anciens plans heuristiques vers experiments/previews/")
    p_batch.add_argument("--no-subs", action="store_true", help="Désactive l'incrustation de sous-titres")
    p_batch.add_argument("--force-subs", action="store_true", help="Force les sous-titres")
    p_batch.add_argument("--source-captions", choices=("preserve", "complement"), help="Conserver les sous-titres source ou compléter les passages manquants")
    p_batch.add_argument("--no-title", action="store_true", help="Désactive le titre")
    p_batch.add_argument("--duo-mode", default=None, choices=["split", "speaker", "smart"], help="Gestion plan large duo")
    p_batch.add_argument("--campaign", default=None, help="Profil campagne")
    p_batch.add_argument("--watermark", default=None, help="Watermark")
    p_batch.add_argument("--title-duration", type=float, default=None, help="Durée titre")
    p_batch.add_argument("--guest-name", default=None, help="Nom invité")
    p_batch.add_argument("--title-keywords", default=None, help="Mots-clés titre")
    p_batch.add_argument("--bleep", action="store_true", help="Censure")
    p_batch.add_argument("--bleep-sound", default="duck", help="Son de censure")
    p_batch.add_argument("--money-sfx", action="store_true", help="Cha-ching")
    clip_fx.add_options(p_batch)
    p_batch.add_argument("--podcast-sfx", action="store_true", help="Déclencheur photo et clavier discret pour une voix de podcast")
    p_batch.add_argument("--prompt", default=None, help="Prompt Whisper")
    p_batch.add_argument("--workers", "-w", type=int, help="Workers simultanés (podcast : 1 par défaut)")
    p_batch.add_argument("--exposure", type=float, default=None, help="Exposition EV")
    p_batch.add_argument("--sharpen", action="store_true", help="Netteté")
    p_batch.add_argument("--video-filter", default=None, help="Filtre vidéo")
    p_batch.add_argument("--title-font", default=None, help="Police personnalisée pour le titre")
    p_batch.add_argument("--end-cta", default=None, help="Image PNG/badge affichée en fin de clip (CTA)")
    p_batch.add_argument("--micro-snap", action="store_true", help="Active un micro-ajustement acoustique borné (<=0.25s) des débuts/fins sans couper aucun mot")
    p_batch.add_argument("--no-loudnorm", action="store_true", help="Désactive la normalisation audio broadcast (-14 LUFS)")
    p_batch.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_batch.set_defaults(func=cmd_batch)

    # 4. Commande analyze
    p_analyze = subparsers.add_parser("analyze", help="Prépare le transcript complet et une demande de curation sous-agent.")
    p_analyze.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_analyze.add_argument("--genre", default="auto", choices=GENRE_CHOICES, help="Genre éditorial")
    p_analyze.add_argument("--count", "-c", type=int, default=25, help="Nombre de suggestions")
    p_analyze.add_argument("--heuristic-hints", action="store_true", help="Afficher des indices non approuvés")
    p_analyze.add_argument("--min-duration", type=float, help="Durée minimale imposée par le brief ou la commande")
    p_analyze.add_argument("--max-duration", type=float, help="Plafond de durée imposé par le brief ou la commande")
    p_analyze.add_argument("--model", "-m", default=DEFAULT_WHISPER_MODEL, choices=["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3", "large"], help="Modèle Whisper")
    p_analyze.add_argument("--beam-size", type=int, default=DEFAULT_WHISPER_BEAM_SIZE, help="Faisceaux Whisper")
    p_analyze.add_argument("--no-gemini", action="store_true", help="Désactive Gemini")
    p_analyze.add_argument("--use-yt-subs", action="store_true", help="Autorise l'utilisation d'un fichier .json3 YouTube au lieu de Whisper")
    p_analyze.add_argument("--prompt", default=None, help="Prompt Whisper")
    p_analyze.add_argument("--lang", default=None, help="Langue fixe. Par défaut, transcription multilingue.")
    p_analyze.add_argument("--campaign", default=None, help="Campagne")
    p_analyze.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_analyze.set_defaults(func=cmd_analyze)

    # 5. Commande transcribe
    p_transcribe = subparsers.add_parser("transcribe", help="Transcrit une vidéo avec timestamps précis mot-à-mot.")
    p_transcribe.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_transcribe.add_argument("--model", "-m", default=DEFAULT_WHISPER_MODEL, choices=["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3", "large"], help="Taille Whisper")
    p_transcribe.add_argument("--beam-size", type=int, default=DEFAULT_WHISPER_BEAM_SIZE, help="Faisceaux Whisper")
    p_transcribe.add_argument("--no-gemini", action="store_true", help="Désactive Gemini")
    p_transcribe.add_argument("--use-yt-subs", action="store_true", help="Autorise l'utilisation d'un fichier .json3 YouTube au lieu de Whisper")
    p_transcribe.add_argument("--lang", default=None, help="Langue")
    p_transcribe.add_argument("--prompt", default=None, help="Prompt Whisper")
    p_transcribe.add_argument("--output", "-o", default=None, help="Fichier JSON sortie")
    p_transcribe.add_argument("--force", action="store_true", help="Force recalcul")
    p_transcribe.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_transcribe.set_defaults(func=cmd_transcribe)

    # 6. Commande download
    p_download = subparsers.add_parser("download", help="Télécharge une vidéo YouTube en MP4 1080p.")
    p_download.add_argument("url", help="Lien URL YouTube")
    p_download.add_argument("--quality", "-q", type=int, default=1080, help="Résolution maximale")
    p_download.add_argument("--transcribe", "-t", action="store_true", help="Transcrit après téléchargement")
    p_download.add_argument("--model", "-m", default="base", choices=["tiny", "base", "small"], help="Taille Whisper")
    p_download.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_download.set_defaults(func=cmd_download)

    # 7. Commandes templates, formats et effects
    _add_catalogues(subparsers)

    # 8. Commande list
    p_list = subparsers.add_parser("list", help="Inventaire des vidéos dans input/, experiments/inputs/ et output/.")
    p_list.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_list.set_defaults(func=cmd_list)

    # 9. Commande info
    p_info = subparsers.add_parser("info", help="Affiche le diagnostic système et les accélérateurs matériels.")
    p_info.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_info.set_defaults(func=cmd_info)

    # 10. Commande clean
    p_clean = subparsers.add_parser("clean", help="Nettoie les fichiers temporaires du dossier temp/.")
    p_clean.add_argument("--all", action="store_true", help="Supprime l'intégralité du cache")
    p_clean.add_argument("--video", "-v", default=None, help="Cible une vidéo")
    p_clean.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_clean.set_defaults(func=cmd_clean)

    # 11. Commande captions
    p_cap = subparsers.add_parser("captions", help="Génère ou met à jour les légendes et hashtags.")
    p_cap.add_argument("target", help="Dossier ou nom de vidéo")
    p_cap.add_argument("--force", action="store_true", help="Régénère toutes les légendes")
    p_cap.add_argument("--lang", default=None, help="Langue")
    p_cap.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_cap.set_defaults(func=cmd_captions)

    # 12. Commande campaign
    p_camp = subparsers.add_parser("campaign", help="Gère et consulte les profils de campagnes.")
    p_camp.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_camp_sub = p_camp.add_subparsers(dest="action")
    p_camp_list = p_camp_sub.add_parser("list", help="Liste les campagnes disponibles")
    p_camp_list.add_argument("--json", action="store_true", help="Sortie JSON")
    p_camp_list.set_defaults(func=cmd_campaign)
    p_camp_show = p_camp_sub.add_parser("show", help="Détails d'une campagne")
    p_camp_show.add_argument("name", help="Nom campagne")
    p_camp_show.add_argument("--json", action="store_true", help="Sortie JSON")
    p_camp_show.set_defaults(func=cmd_campaign)
    from tools.commands.campaign_run import campaign_status, read_campaign_words, run_campaign

    p_camp_run = p_camp_sub.add_parser("run", help="Lance ou reprend une production de campagne.")
    p_camp_run.add_argument("profile", help="Profil de campagne")
    p_camp_run.add_argument("run_id", help="Identifiant du lot")
    p_camp_run.add_argument("--source", action="append", help="Vidéo ou URL, répétable")
    p_camp_run.add_argument("--count", type=int, help="Nombre minimal d’exports")
    p_camp_run.set_defaults(func=run_campaign, json=True)
    p_status = p_camp_sub.add_parser("status", help="Lit la dernière étape enregistrée pour chaque source.")
    p_status.add_argument("run_id", help="Identifiant du lot")
    p_status.set_defaults(func=campaign_status, json=True)
    p_camp_words = p_camp_sub.add_parser("words", help="Affiche les mots horodatés d’une fenêtre de curation.")
    p_camp_words.add_argument("request", help="Chemin vers request.json")
    p_camp_words.add_argument("--start", type=float, required=True)
    p_camp_words.add_argument("--end", type=float, required=True)
    p_camp_words.set_defaults(func=read_campaign_words, json=True)
    p_camp.set_defaults(func=cmd_campaign)

    # 13. Commande detect-subs
    p_detect = subparsers.add_parser("detect-subs", help="Vérifie si une vidéo contient des sous-titres incrustés.")
    p_detect.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_detect.add_argument("--samples", type=int, default=12, help="Nombre de frames analysées")
    p_detect.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_detect.set_defaults(func=cmd_detect_subs)

    # 14. Commande bleep
    p_bleep = subparsers.add_parser("bleep", help="Audite et liste toutes les grossièretés détectées.")
    p_bleep.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_bleep.add_argument("--transcript", default=None, help="Chemin transcript JSON")
    p_bleep.add_argument("--model", default="base", choices=["tiny", "base", "small", "medium"], help="Modèle Whisper")
    p_bleep.add_argument("--lang", default=None, help="Langue")
    p_bleep.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_bleep.set_defaults(func=cmd_bleep)

    # 15. Commande inspect
    p_inspect = subparsers.add_parser("inspect", help="Planche de frames pour auditer cadrage et captions.")
    p_inspect.add_argument("video")
    p_inspect.add_argument("--output", "-o", default=None)
    p_inspect.add_argument("--samples", type=int, default=8)
    p_inspect.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_inspect.set_defaults(func=cmd_inspect)

    # 16. Commande curate-check
    p_check = subparsers.add_parser("curate-check", help="Valider le contrat d'un plan sélectionné par sous-agent")
    p_check.add_argument("plan")
    p_check.add_argument("--video", required=True)
    p_check.add_argument("--campaign", default=None, help="Profil de campagne pour vérifier aussi les bornes de durée")
    p_check.add_argument("--fix", action="store_true", help="Applique curate-fix avant validation (SHA-256, métadonnées, mots tronqués)")
    p_check.add_argument("--require-editorial", action="store_true")
    p_check.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_check.set_defaults(func=cmd_curate_check)

    # 16b. Commande curate-fix
    p_fix = subparsers.add_parser("curate-fix", help="Répare automatiquement la plomberie d'un plan.json (SHA-256, chemins, mots tronqués)")
    p_fix.add_argument("plan", help="Chemin du plan.json à réparer")
    p_fix.add_argument("--video", required=True, help="Fichier vidéo source")
    p_fix.add_argument("--transcript", default=None, help="Chemin explicite du transcript.json")
    p_fix.add_argument("--reviewer", default=None, help="Nom de l'agent/curateur à inscrire")
    p_fix.add_argument("--dry-run", action="store_true", help="Affiche les corrections sans modifier le fichier")
    p_fix.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_fix.set_defaults(func=cmd_curate_fix)

    # 16c. Commande prepare-captions (Délégation sous-agent shorty-editorial-director)
    p_prep_cap = subparsers.add_parser("prepare-captions", help="Prépare le dossier de délégation captions pour le sous-agent shorty-editorial-director (zéro API).")
    p_prep_cap.add_argument("plan", help="Chemin du plan.json validé")
    p_prep_cap.add_argument("--video", default=None, help="Fichier vidéo source (optionnel si source_path est dans plan.json)")
    p_prep_cap.add_argument("--style", default="editorial", choices=["editorial", "kinetic", "motion"], help="Charte de captions complexes ciblée (défaut: editorial)")
    p_prep_cap.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_prep_cap.set_defaults(func=cmd_prepare_captions)

    # 17. Commande curate (Orchestrateur délégation sous-agent zéro-API)
    p_curate = subparsers.add_parser("curate", help="Prépare le pack de délégation sous-agent shortform-curator (zéro API) ou valide/rend un --plan approuvé.")
    p_curate.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_curate.add_argument("--plan", default=None, help="Chemin d'un plan.json produit par shortform-curator pour valider/reprendre")
    p_curate.add_argument("--fix", action="store_true", help="Applique curate-fix automatiquement sur --plan avant validation")
    p_curate.add_argument("--count", "-c", type=int, default=5, help="Nombre de shorts qualifiés à retenir (défaut: 5)")
    p_curate.add_argument("--min-duration", type=float, help="Durée minimale d'un short imposée par le brief ou la commande")
    p_curate.add_argument("--max-duration", type=float, help="Plafond de durée imposé par le brief ou la commande")
    p_curate.add_argument("--campaign", default=None, help="Profil de campagne ou sponsor (ex: ladbible_snack_wars)")
    p_curate.add_argument("--genre", default="auto", choices=GENRE_CHOICES, help="Genre éditorial de la vidéo")
    p_curate.add_argument("--transcript", default=None, help="Chemin vers le transcript JSON existant")
    p_curate.add_argument("--model", default=DEFAULT_WHISPER_MODEL, choices=["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3", "large"], help="Modèle Whisper si transcription requise")
    p_curate.add_argument("--prompt", default=None, help="Noms propres et termes probables dans la source")
    p_curate.add_argument("--lang", default=None, help="Langue fixe. Par défaut, transcription multilingue.")
    p_curate.add_argument("--use-yt-subs", action="store_true", help="Autorise l'utilisation d'un fichier .json3 YouTube au lieu de Whisper")
    p_curate.add_argument("--render", action="store_true", help="Enchaîne automatiquement le rendu batch si --plan est validé")
    p_curate.add_argument("--mode", "-m", default=None, choices=["full", "smart", "1:1", "square", "square_blur", "square_black", "split", "stream_split", "blur", "card", "rounded", "crop_card_title", "card_title", "crop_card_1to1"], help="Mode de cadrage si --render (None = défaut campagne)")
    p_curate.add_argument("--square-bg", choices=["blur", "black"], default="blur", help="Arrière-plan carré si --render")
    p_curate.add_argument("--podcast", action="store_true", help="Active le mode podcast si --render")
    p_curate.add_argument("--sub-template", choices=list(SUBTITLE_TEMPLATES.keys()), default="karaoke", help="Style de sous-titres si --render")
    p_curate.add_argument("--no-subs", action="store_true", help="Désactive les sous-titres si --render")
    p_curate.add_argument("--force-subs", action="store_true", help="Force les sous-titres si --render")
    p_curate.add_argument("--source-captions", choices=("preserve", "complement"), help="Conserver les sous-titres source ou compléter les passages manquants")
    p_curate.add_argument("--no-title", action="store_true", help="Désactive le bandeau titre si --render")
    p_curate.add_argument("--duo-mode", default=None, choices=["split", "speaker", "smart"], help="Gestion plan large duo si --render")
    p_curate.add_argument("--watermark", default=None, help="Chemin watermark si --render")
    p_curate.add_argument("--end-cta", default=None, help="Image PNG/badge fin de clip si --render")
    p_curate.add_argument("--title-duration", type=float, default=None, help="Durée titre si --render")
    p_curate.add_argument("--guest-name", default=None, help="Nom invité si --render")
    p_curate.add_argument("--title-keywords", default=None, help="Mots-clés titre si --render")
    p_curate.add_argument("--title-font", default=None, help="Police titre si --render")
    p_curate.add_argument("--bleep", action="store_true", help="Censure audio/texte si --render")
    p_curate.add_argument("--bleep-sound", default="duck", help="Son de censure si --render")
    p_curate.add_argument("--money-sfx", action="store_true", help="Cha-Ching sfx si --render")
    clip_fx.add_options(p_curate)
    p_curate.add_argument("--podcast-sfx", action="store_true", help="Déclencheur photo et clavier discret pour une voix de podcast")
    p_curate.add_argument("--out-dir", "-o", default=None, help="Dossier de sortie si --render")
    p_curate.add_argument("--prefix", "-p", default=None, help="Préfixe de sortie si --render")
    p_curate.add_argument("--exposure", type=float, default=None, help="Exposition EV si --render")
    p_curate.add_argument("--sharpen", action="store_true", help="Netteté si --render")
    p_curate.add_argument("--video-filter", default=None, help="Filtre vidéo FFmpeg si --render")
    p_curate.add_argument("--micro-snap", action="store_true", help="Micro-ajustement acoustique borné si --render")
    p_curate.add_argument("--no-loudnorm", action="store_true", help="Désactive la normalisation audio broadcast si --render")
    p_curate.add_argument("--encoder", default="auto", choices=["auto", "qsv", "nvenc", "cpu"], help="Encodeur vidéo")
    p_curate.add_argument("--skip-existing", action="store_true", help="Ignore les fichiers déjà rendus avec manifeste conforme")
    p_curate.add_argument("--workers", "-w", type=int, default=2, help="Nombre de rendus exécutés en simultané")
    p_curate.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_curate.set_defaults(func=cmd_curate)

    # 18. Commande render-editorial
    p_edit = subparsers.add_parser("render-editorial", help="Génère un clip vidéo avec les sous-titres éditoriaux haute fidélité (style Kane Kallaway / Manson).")
    p_edit.add_argument("video", help="Fichier vidéo dans input/, experiments/inputs/, ou URL YouTube")
    p_edit.add_argument("--output", "-o", default=None, help="Chemin du fichier de sortie")
    p_edit.add_argument("--plan", "-p", default=None, help="Chemin vers un plan éditorial JSON pré-calculé")
    p_edit.add_argument("--save-plan", default=None, help="Chemin de sauvegarde du plan éditorial JSON")
    p_edit.add_argument("--start", "-s", type=float, default=None, help="Début source")
    p_edit.add_argument("--duration", "-d", type=float, default=None, help="Durée en secondes")
    p_edit.add_argument("--no-api", action="store_true", help="Désactive l'API Gemini et force le planificateur local déterministe")
    p_edit.add_argument("--mode", default="card", choices=["card", "crop_card_1to1", "full"], help="Cadrage avec suivi du visage (défaut: card)")
    p_edit.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_edit.set_defaults(func=cmd_render_editorial)

    # 19. Commande compact
    p_compact = subparsers.add_parser("compact", help="Réduit les silences >= threshold à ~0.8s et remappe le transcript.")
    p_compact.add_argument("video", help="Fichier vidéo dans input/, experiments/inputs/, ou URL YouTube")
    p_compact.add_argument("--transcript", "-t", default=None, help="Transcript JSON")
    p_compact.add_argument("--threshold", type=float, default=1.0, help="Seuil de silence long en secondes")
    p_compact.add_argument("--keep", type=float, default=0.8, help="Silence conservé pour les pauses longues")
    p_compact.add_argument("--start", type=float, default=None, help="Début source")
    p_compact.add_argument("--end", type=float, default=None, help="Fin source")
    p_compact.add_argument("--plan", default=None, help="Plan éditorial JSON à remapper")
    p_compact.add_argument("--output", "-o", default=None, help="Vidéo de sortie")
    p_compact.add_argument("--output-transcript", default=None, help="Transcript de sortie")
    p_compact.add_argument("--output-plan", default=None, help="Plan remappé de sortie")
    p_compact.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_compact.set_defaults(func=cmd_compact)

    from tools.curation_frames import command as curation_frames

    p_frames = subparsers.add_parser("curation-frames", help="Prépare des planches horodatées pour la curation visuelle.")
    p_frames.add_argument("request", help="Chemin vers request.json")
    p_frames.add_argument("--start", type=float, help="Début source du finaliste")
    p_frames.add_argument("--end", type=float, help="Fin source du finaliste")
    p_frames.set_defaults(func=curation_frames)

    # 20. Commande qa (Audit post-rendu avant publication)
    p_qa = subparsers.add_parser("qa", help="Audite un dossier d'exports (durée, audio, frames noires, conformité légendes/campagne).")
    p_qa.add_argument("target", help="Dossier d'exports (ex: output/mon_projet) ou fichier .mp4")
    p_qa.add_argument("--campaign", default=None, help="Profil de campagne pour vérifier durées, mentions et hashtags")
    p_qa.add_argument("--contact-sheets", action="store_true", help="Génère aussi une planche contact par clip dans .qa_sheets/")
    p_qa.add_argument("--samples", type=int, default=6, help="Nombre d'images par planche contact (défaut: 6)")
    p_qa.add_argument("--no-ffmpeg", action="store_true", help="Ignore la passe FFmpeg (vérifie uniquement fichiers et légendes)")
    p_qa.add_argument("--json", action="store_true", help="Sortie structurée JSON")
    p_qa.set_defaults(func=cmd_qa)

    def serve_podcast(args):
        from tools.podcast_studio import serve

        serve(args)

    p_studio = subparsers.add_parser("podcast-studio", help="Ouvre le banc de revue podcast FastAPI sur localhost.")
    p_studio.add_argument("--port", type=int, default=8765)
    p_studio.set_defaults(func=serve_podcast)

    for command in (p_auto, p_render, p_batch, p_analyze, p_curate):
        command.add_argument("--framing-focus", choices=FRAMING_FOCUS_CHOICES,
                             help="Priorité de cadrage : suivi du locuteur, scène entière ou réglage automatique")

    return parser

def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except Exception as exc:
        if getattr(args, "json", False):
            print(json.dumps({
                "status": "error",
                "error_type": type(exc).__name__,
                "message": str(exc),
                "command": getattr(args, "command", None),
            }, indent=2, ensure_ascii=False))
            sys.exit(1)
        raise

if __name__ == "__main__":
    main()
