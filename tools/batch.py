"""Render the approved clips of a source. Used by the command line and by campaigns, without going through arguments."""
import concurrent.futures
import json
import threading
import traceback
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any, Optional

from config import DEFAULT_OUTPUT_DIR, DEFAULT_PREVIEWS_DIR, DEFAULT_TEMP_DIR
from tools import campaign_render
from tools.campaign import apply_campaign_and_layout_defaults, format_campaign_caption, load_campaign_profile
from tools.captions import clean_topic_name, extract_text_from_transcript, generate_social_caption
from tools.cleanup import check_and_clean_on_video_switch
from tools.cutter import cut_and_reframe
from tools.ffmpeg import get_video_metadata


@dataclass
class BatchRequest:
    """What to render, with the defaults of the command `batch`. The campaign fills what is left empty."""
    video: str
    clips: str
    campaign: Optional[str] = None
    clip_index: Optional[list] = None
    transcript: Optional[str] = None
    out_dir: Optional[str] = None
    prefix: Optional[str] = None
    workers: Optional[int] = None
    skip_existing: bool = False
    preview_legacy: bool = False
    json: bool = False
    # Look of the clips
    genre: str = "auto"
    mode: Optional[str] = None
    framing_focus: Optional[str] = None
    duo_mode: Optional[str] = None
    square_bg: str = "blur"
    podcast: bool = False
    sub_template: Optional[str] = None
    no_subs: bool = False
    force_subs: bool = False
    source_captions: Optional[str] = None
    no_title: bool = False
    title_style: Optional[str] = None
    title_duration: Optional[float] = None
    title_keywords: Optional[str] = None
    title_font: Optional[str] = None
    guest_name: Optional[str] = None
    watermark: Optional[str] = None
    end_cta: Any = None
    exposure: Optional[float] = None
    sharpen: Any = False
    video_filter: Optional[str] = None
    intro: Optional[str] = None
    # Sound
    intro_sound: Optional[bool] = None
    text_sfx: Optional[str] = None
    podcast_sfx: bool = False
    bleep: bool = False
    bleep_sound: str = "duck"
    money_sfx: bool = False
    no_loudnorm: bool = False
    # Preparation
    encoder: str = "auto"
    micro_snap: bool = False
    prompt: Optional[str] = None
    lang: Optional[str] = None
    # Set by a campaign: fixed names, failures that do not stop the others, publication after the checks.
    campaign_run: bool = False
    retry_exports: Any = field(default_factory=set)
    duration_blocked: dict = field(default_factory=dict)

    @classmethod
    def read(cls, args, **changes):
        """From parsed arguments. Those that the command does not have keep their default."""
        known = {item.name for item in fields(cls)}
        return cls(**{**{key: value for key, value in vars(args).items() if key in known}, **changes})


def clip_title(clip):
    return clip.get("hook_title") or clip.get("title") or clip.get("name", "").replace("_", " ").upper()


def render_batch(request):
    """Render the clips and return their records. The request receives the settings of its campaign."""
    return _Batch(request).run()


class _Batch:
    def __init__(self, request):
        self.request = request
        self.stem = Path(request.video).stem
        check_and_clean_on_video_switch(self.stem, verbose=not request.json)
        given_duration = request.title_duration is not None
        self.campaign = load_campaign_profile(request.campaign) if request.campaign else None
        self.meta, vertical = None, False
        try:
            self.meta = get_video_metadata(request.video)
            vertical = self.meta.get("aspect_ratio", self.meta["width"] / max(1, self.meta["height"])) <= 0.65
        except Exception:
            pass
        layout = apply_campaign_and_layout_defaults(request, self.campaign, is_vertical=vertical, is_json=request.json)
        clips = self._approved()
        self.tasks = list(enumerate(clips, start=1))
        if request.clip_index:
            asked = set(request.clip_index)
            if min(asked) < 1 or max(asked) > len(clips):
                raise ValueError("--clip-index ne correspond à aucun passage approuvé")
            self.tasks = [task for task in self.tasks if task[0] in asked]
        if request.skip_existing:
            print("🛡️ [Shorty Manifest] Mode '--skip-existing' actif : vérification cryptographique des exports existants...")
        self.folder, self.base = self._folder()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self._prepare(layout, given_duration)

    def _approved(self):
        request, campaign = self.request, self.campaign or {}
        if not request.preview_legacy:
            from tools.curation import load_curated_plan

            clips, transcript = load_curated_plan(request.clips, request.video, minimum=campaign.get("min_duration", 0),
                                                  maximum=campaign.get("max_duration", float("inf")))
            request.transcript = str(transcript)
            return clips
        clips = json.loads(Path(request.clips).read_text(encoding="utf-8"))
        if not isinstance(clips, list):
            raise ValueError("--preview-legacy réservé aux anciennes listes")
        previews = Path(request.out_dir or "experiments/previews/legacy").resolve()
        if not previews.is_relative_to(DEFAULT_PREVIEWS_DIR.resolve()):
            raise ValueError("Ancien plan autorisé seulement dans experiments/previews")
        request.out_dir = str(previews)
        for clip in clips:
            if "output" in clip:
                clip["output"] = str(previews / Path(clip["output"]).name)
        return clips

    def _folder(self):
        """Where the clips go, and how their names start."""
        request, base = self.request, "".join(c for c in self.stem if c.isalnum()).lower() or "clip"
        if request.out_dir:
            folder = Path(request.out_dir)
            return folder, request.prefix or folder.name
        if (DEFAULT_OUTPUT_DIR / self.stem).exists():
            return DEFAULT_OUTPUT_DIR / self.stem, base
        if request.prefix:
            base = request.prefix
        elif len(base) > 20:
            base = "".join(c for c in clean_topic_name(self.stem) if c.isalnum()).lower() or base[:15]
        return DEFAULT_OUTPUT_DIR / base, base

    def _prepare(self, layout, given_duration):
        from tools.manifest import get_cached_file_digest, render_library_digest

        request, profile = self.request, self.campaign or {}
        transcript = request.transcript
        if not transcript or not Path(transcript).exists():
            kept = (DEFAULT_TEMP_DIR / f"{self.stem}_transcript.json", DEFAULT_TEMP_DIR / "transcript.json")
            transcript = next((str(path) for path in kept if path.exists()), transcript)
        found = bool(transcript) and Path(transcript).is_file()
        self.transcript = transcript
        self.words = json.loads(Path(transcript).read_text(encoding="utf-8")) if found else {}
        library = render_library_digest()
        print(f"\n🎬 Rendu par lot de {len(self.tasks)} Shorts pour {self.stem} dans {self.folder}/...")
        podcast = request.podcast or "podcast" in (request.genre, profile.get("genre"))
        if request.podcast_sfx and not podcast:
            raise ValueError("Utilise --podcast-sfx avec --podcast, --genre podcast ou une campagne podcast.")
        self.workers = request.workers or (1 if podcast else 2)
        self.batch = campaign_render.CampaignBatch(
            video=request.video, transcript=transcript, transcript_sha256=get_cached_file_digest(transcript) if found else None,
            render_library_sha256=library, layout=layout, flags=vars(request).copy(), profile=profile,
            explicit_title_duration=given_duration, podcast=podcast)

    def _say(self, *lines):
        with self.lock:
            print(*lines, sep="\n")

    def run(self):
        title = (self.campaign.get("name") if self.campaign else clean_topic_name(self.stem)) or self.stem
        if self.request.campaign_run:
            return self._run_campaign(title)
        errors = {}

        def attempt(task):
            return self._attempt(task, errors)
        if self.workers > 1:
            print(f"\n⚡ Rendu multi-threads actif : {self.workers} workers simultanés.")
            with concurrent.futures.ThreadPoolExecutor(max_workers=self.workers) as executor:
                records = list(executor.map(attempt, self.tasks))
        else:
            records = [attempt(task) for task in self.tasks]
        records = sorted((record for record in records if record), key=lambda item: item["index"])
        report = self._publish(title, records)
        return {**report, "status": "incomplete", "total_rendered": len(records), "render_errors": errors} if errors else report

    def _attempt(self, task, errors):
        """A clip that fails, whatever the reason, never stops the others."""
        try:
            return self._render(task)
        except Exception as error:
            details = [line.strip() for line in str(error).splitlines() if line.strip()]
            errors[task[0]] = {"type": type(error).__name__, "details": details[-4:]}
            self._say(f"[Shorty Batch] Clip {task[0]:03d} en échec. Le reste du lot continue.", traceback.format_exc())
            return None

    def _run_campaign(self, title):
        """The campaign publishes its clips after its own checks."""
        write_batch_publication(self.folder, title, self.stem, self.request.mode, self.request.sub_template, [])
        errors = {}
        records = [self._attempt(task, errors) for task in self.tasks if task[0] not in self.request.duration_blocked]
        return {"render_errors": errors, "records": [record for record in records if record], "title": title}

    def _destination(self, number, clip):
        """Name and file of a clip."""
        index = clip.get("index", number)
        if self.request.campaign_run:
            slug = f"{self.base}_{number:03d}"
        elif "output" in clip:
            output = Path(clip["output"])
            if not output.is_absolute() and not str(output).startswith("output"):
                output = self.folder / output.name
            return output.stem, output
        else:
            slug = clip.get("slug", f"{self.base}_{index:03d}")
            if not any(char.isdigit() for char in slug):
                slug = f"{self.base}_{index:02d}_{slug}"
        return slug, self.folder / f"{slug}.mp4"

    def _caption(self, clip, title):
        if self.campaign:
            return format_campaign_caption(self.campaign, title, clip.get("caption_hook"))
        caption = clip.get("caption")
        if caption and caption.strip():
            return caption
        text = clip.get("text") or (extract_text_from_transcript(self.transcript, clip["start"], clip["end"], max_words=35)
                                    if self.transcript else "")
        return generate_social_caption(title=title, text=text, topic=clean_topic_name(self.stem), language=self.request.lang)

    def _reusable(self, output, requested, clip):
        """Whether the file already comes from the same decisions, and is intact.

        A newer Shorty is not a reason to make a clip again: the user may have accepted it, or posted it."""
        from tools.manifest import get_manifest_path, verify_export_manifest

        if not self.request.skip_existing or not output.is_file() or output.name in self.request.retry_exports:
            return False
        try:
            saved = json.loads(get_manifest_path(output).read_text(encoding="utf-8"))
            then = replace(requested, render_library_sha256=saved["render_params"]["render_library_sha256"])
            same = saved["metadata"].get("preparation_hash") == campaign_render.identity(then)["identity_hash"] or (
                self.request.campaign_run and campaign_render.same_request(saved, requested, clip, self.campaign))
            return (same and bool(saved.get("identity_hash"))
                    and verify_export_manifest(output, saved)[0])
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            return False

    def _render(self, task):
        from tools.manifest import write_export_manifest

        number, clip = task
        slug, output = self._destination(number, clip)
        title = clip_title(clip)
        record = {"index": clip.get("index", number), "slug": slug, "title": title, "file": str(output),
                  "caption": self._caption(clip, title)}
        requested = self.batch.resolve(clip, title, directory=Path(self.request.clips).resolve().parent, destination=output)
        preparation = campaign_render.identity(requested)["identity_hash"]
        if self._reusable(output, requested, clip):
            self._say(f"⏩ [{number}] {slug} déjà conforme au manifeste.")
            return record

        def notify(message):
            if not self.request.json:
                self._say(f"[{number}/{len(self.tasks)}] {message}")

        plan = campaign_render.prepare(requested, self.words, self.meta, notify)
        identity, line = campaign_render.identity(plan), "=" * 55
        self._say(f"\n{line}", f"▶️  Rendu [{number}/{len(self.tasks)}] : {slug}", f"⏱️  Segment : {plan.start}s -> {plan.end}s",
                  f'🎯 Titre : "{title}"', f"📁 Destination : {output}", line)
        campaign_render.execute(plan, output, cut_and_reframe)
        try:
            write_export_manifest(output, identity, {
                "slug": slug, "index": record["index"], "title": title, "preparation_hash": preparation, "caption": record["caption"],
                "request_hash": campaign_render.request_hash(requested, clip, self.campaign or {})})
        except Exception as error:
            if self.request.campaign_run or plan.duo:
                raise RuntimeError(f"Manifeste non enregistré pour {output.name}: {error}") from error
            self._say(f"⚠️ [Shorty Manifest] Impossible d'enregistrer le manifeste pour {output.name} : {error}")
        return record

    def _publish(self, title, records):
        """Captions ready to post, with those of the clips already in the folder."""
        hidden = self.folder / ".manifests"
        hidden.mkdir(parents=True, exist_ok=True)
        listed, legacy = hidden / "captions_ready_to_post.json", self.folder / "captions_ready_to_post.json"
        known = legacy if legacy.exists() else listed
        try:
            before = json.loads(known.read_text(encoding="utf-8")) if known.exists() else []
        except (OSError, ValueError):
            before = []
        else:
            try:
                legacy.unlink(missing_ok=True)
            except OSError:
                pass  # Open in another program. Its captions are kept all the same.
        kept = {item.get("slug", item.get("file")): item for item in before if item.get("file") and Path(item["file"]).is_file()}
        kept.update((item["slug"], item) for item in records)
        every = sorted(kept.values(), key=lambda item: item.get("index", 0))
        for old in self.folder.glob("*.manifest.json"):
            try:
                old.replace(hidden / old.name)
            except OSError:
                pass
        posts = write_batch_publication(self.folder, title, self.stem, self.request.mode, self.request.sub_template, every)
        return {"status": "completed", "total_rendered": len(self.tasks), "output_directory": str(self.folder),
                "posts_markdown": str(posts), "captions_file": str(listed), "clips": every}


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
