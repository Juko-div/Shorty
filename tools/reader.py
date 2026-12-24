"""A reader who knows nothing of the video says when they would leave each clip, before any rendering."""
import json
from pathlib import Path

from tools.campaign_rules import campaign_rules

VERDICTS = ("keep", "recut", "drop")
SCHEMA = "shorty.review/v1"


def write_prompt(folder, clips, words, campaign):
    """What the reader receives: the title, the words with their time in the clip, and the rules. Nothing about the choice itself."""
    folder = Path(folder)
    text = [
        "# Relecture à l'œil neuf", "",
        "Tu fais défiler des vidéos sur ton téléphone. Tu ne connais ni la source, ni les personnes, ni la raison du choix. "
        "Suis `docs/agents/shortform-reader.md`. N'ouvre ni le plan, ni la vue de curation.", "",
        "## Règles de la campagne", "", *(f"- {rule}" for rule in campaign_rules(campaign) or ["Aucune règle particulière."]), "", "## Clips", "",
        "Le titre est celui affiché à l'écran. Un clip est un seul bloc : on peut changer son début et sa fin, pas retirer son milieu. "
        f"Pour voir l'image d'un passage : `python shorty.py curation-frames \"{(folder / 'request.json').resolve()}\" --start S --end E`, en secondes de la source.", ""]
    for number, clip in enumerate(clips, 1):
        start, end = clip["start"], clip["end"]
        text += [f"### Clip {number} · {end - start:.1f} s · de {start:.2f} à {end:.2f} dans la source · titre « {clip['hook_title']} »", ""]
        text += [f"- `{at:5.1f} s` {said}" for at, said in _lines(words, start, end)] or ["- Aucune parole. Demande les images du passage."]
        text.append("")
    answer = {"schema_version": SCHEMA, "clips": [{
        "start": clip["start"], "end": clip["end"], "hook_title": clip["hook_title"],
        "understood": "", "leaves_at": None, "why": "", "broken_rules": [], "not_checked": [], "verdict": ""} for clip in clips]}
    text += ["## Réponse", "", f"Complète ce fichier et écris-le dans `{(folder / 'review.json').resolve()}`, sans toucher aux bornes ni aux titres.", "",
             "- `understood` : ce que tu comprends après trois secondes, sans le titre.",
             "- `leaves_at` : la seconde où tu pars, comptée depuis le début du clip. `null` si tu restes jusqu'à la fin.",
             "- `broken_rules` : les règles que le clip enfreint. `not_checked` : celles que les mots seuls ne permettent pas de vérifier.",
             f"- `verdict` : {', '.join(f'`{item}`' for item in VERDICTS)}.", "",
             "```json", json.dumps(answer, ensure_ascii=False, indent=2), "```", ""]
    file = folder / "review_prompt.md"
    file.write_text("\n".join(text), encoding="utf-8")
    return str(file.resolve())


def _lines(words, start, end):
    """The words of the clip in short lines, cut at the pauses and at the ends of sentences."""
    line, last = [], None
    for word in words:
        if word["end"] <= start or word["start"] >= end:
            continue
        if line and (len(line) >= 12 or word["start"] - last["end"] > 0.6 or last["word"].strip()[-1:] in ".!?…"):
            yield line[0]["start"] - start, " ".join(item["word"].strip() for item in line)
            line = []
        line.append(word)
        last = word
    if line:
        yield max(0.0, line[0]["start"] - start), " ".join(item["word"].strip() for item in line)


def _key(clip):
    return round(float(clip["start"]), 2), round(float(clip["end"]), 2), str(clip["hook_title"]).strip()


def problems(folder, clips):
    """Return (missing, refused): clips that nobody read as they are now, and what the reader refuses.

    The curator can answer a refusal in the clip, with `reader_answer`. The clip is then kept.
    """
    try:
        data = json.loads((Path(folder) / "review.json").read_text(encoding="utf-8"))
        read = {_key(item): item for item in data["clips"]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        read = {}
    missing, refused = [], []
    for number, clip in enumerate(clips, 1):
        found = read.get(_key(clip))
        if found is None or found.get("verdict") not in VERDICTS or not str(found.get("why") or "").strip():
            missing.append(number)
        elif (found["verdict"] != "keep" or found.get("broken_rules")) and not str(clip.get("reader_answer") or "").strip():
            when = f" Part à {found['leaves_at']:g} s." if isinstance(found.get("leaves_at"), (int, float)) else ""
            broken = f" Règles : {'; '.join(map(str, found['broken_rules']))}." if found.get("broken_rules") else ""
            refused.append({"clip": number, "code": f"READER_{found['verdict'].upper()}" if found["verdict"] != "keep" else "READER_RULE",
                            "message": f"{found['why']}{when}{broken}"})
    return missing, refused
