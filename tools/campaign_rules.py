"""The rules of a campaign as one list, the same for the curator, the reader and the one who edits the clips."""
from pathlib import Path

NAMES = {"content": "Contenu", "platforms": "Plateformes", "placement": "Placement", "language": "Langue", "youtube": "YouTube",
         "tiktok": "TikTok", "instagram": "Instagram", "music": "Musique", "title": "Titre", "duration": "Durée"}


def campaign_rules(campaign):
    """Every rule that a clip must respect, one per line. Nothing is left out: a rule that nobody reads is a refused clip."""
    campaign, found = campaign or {}, []
    rules = campaign.get("rules")
    for name, value in rules.items() if isinstance(rules, dict) else ():
        if name == "watermark_required":
            if value:
                found.append("Logo de la campagne visible dans le clip")
            continue
        text = ", ".join(map(str, value)) if isinstance(value, (list, tuple)) else str(value)
        found.append(f"{NAMES.get(name, name)} : {text}")
    found += [str(rule) for rule in rules] if isinstance(rules, list) else []
    shortest, longest = campaign.get("min_duration"), campaign.get("max_duration")
    if shortest or longest:
        found.append("Durée : " + " et ".join(filter(None, (shortest and f"{shortest:g} s au moins", longest and f"{longest:g} s au plus"))))
    if campaign.get("mentions"):
        found.append(f"Mentions dans la légende : {' '.join(campaign['mentions'])}")
    if campaign.get("hashtags"):
        found.append(f"Hashtags dans la légende : {' '.join(campaign['hashtags'])}")
    return found


def write_checklist(file, campaign, clips):
    """One list to tick for each clip. `clips` are (name, start, end, title). What was ticked for an unchanged clip is kept."""
    file, kept = Path(file), {}
    if file.is_file():
        for section in file.read_text(encoding="utf-8").split("\n## ")[1:]:
            kept[section.split("\n", 1)[0]] = section.rstrip()
    lines = [*campaign_rules(campaign), "Les trois premières secondes se comprennent sans le titre", "Aucun mot coupé, aucun passage mou, la fin tombe juste après la chute",
             "Sous-titres lisibles, sans faute dans les noms, et rien ne se chevauche"]
    parts = ["# À cocher en regardant chaque clip\n\nCocher après avoir vu et écouté le clip. Une case vide se corrige ou se signale à la livraison."]
    for name, start, end, title in clips:
        heading = f"{name} · {start:.2f} → {end:.2f} · {title}"
        section = kept.get(heading)
        if section is None or any(f"] {line}" not in section for line in lines):
            section = heading + "\n\n" + "\n".join(f"- [ ] {line}" for line in lines)
        parts.append("## " + section)
    file.write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    return str(file)
