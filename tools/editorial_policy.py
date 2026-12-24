"""Editorial guidance shared by the CLI and curator handoffs."""

PODCAST_DURATION = "En podcast, vise environ 20 s."
PODCAST = "En podcast, une idée claire aide souvent. Garde aussi la question, la nuance ou le contre-exemple qui rend la réponse intéressante."
VISUAL = "Pour les autres formats, 15 à 60 s est un repère souple. Coupe au rythme du passage, même en dehors de cette plage si le brief le permet."
TRAILER = "Trailer : cherche une image ou une réplique qui intrigue immédiatement. Plusieurs scènes, personnages et changements de rythme peuvent construire une même montée. Une révélation partielle ou une question volontairement ouverte peut donner envie de voir le film."
COMEDY = "Humour : repère la mise en place, le décalage et le temps de réaction. Une pause, une escalade ou plusieurs gags peuvent porter la rétention. Termine quand le rire ou la réaction a eu le temps de passer."

FORMAT_GUIDANCE = {
    "podcast": PODCAST,
    "trailer": TRAILER,
    "comedy": COMEDY,
    "entertainment": "Repère ce qui entretient la curiosité : un défi qui se complique, une surprise visuelle ou une réaction. Plusieurs moments peuvent former une progression.",
    "tv_show": "Suis la tension entre les personnages, les contrechamps et le retournement.",
    "talk_show": "Garde les relances et réactions qui font avancer l’échange.",
}
HOOK_AND_RETENTION = (
    "- **Accroche** : les trois premières secondes posent l’enjeu sans l’aide du titre. On sait qui veut quoi, ou ce qui risque d’arriver. Une phrase banale comme « Let’s turn on our blinkers » ne pose rien : commence à la réplique ou au geste suivant.",
    "- **Rétention** : toutes les cinq secondes environ, un fait nouveau arrive : information, complication, réaction ou retournement. La même phrase répétée trois fois se coupe, sauf si la répétition fait rire.",
    "- **Fin** : la chute répond à la promesse du début, et le clip s’arrête juste après. À intérêt égal, prends la coupe la plus courte.",
    "- **Un seul bloc** : un passage mou au milieu ne peut pas être retiré. Commence après, finis avant, ou choisis un autre moment.",
    "- Un relecteur qui ne connaît pas la vidéo jugera chaque clip sur ses mots, avant le rendu. Il dira à quelle seconde il part.",
)
GENRE_CHOICES = ("auto", *FORMAT_GUIDANCE)
NARRATIVE_GENRES = tuple(key for key in FORMAT_GUIDANCE if key != "podcast")


PREFERENCE_LABELS = {
    "angle": "Angle à privilégier",
    "hook": "Accroche à privilégier",
    "retention": "Progression à privilégier",
    "ending": "Moment de fin à privilégier",
}


def read_editorial_preferences(campaign):
    """Read optional profile preferences and reject misspelled or invalid fields."""
    campaign = campaign or {}
    field = "editorial_preferences"
    if field not in campaign:
        return {}

    preferences = campaign[field]
    allowed_keys = (*PREFERENCE_LABELS, "duration_hint")
    keys_message = f"Clés permises — {', '.join(allowed_keys)}."
    if not isinstance(preferences, dict):
        raise ValueError(f"{field} doit être un objet JSON. {keys_message}")

    for key, value in preferences.items():
        if key not in allowed_keys:
            raise ValueError(f"Clé inconnue `{field}.{key}`. {keys_message}")
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"`{field}.{key}` doit être un texte non vide. {keys_message}")

    return {key: value.strip() for key, value in preferences.items()}


def editorial_guidance(genre, campaign=None):
    """Render the same campaign guidance in both curator handoffs."""
    preferences = read_editorial_preferences(campaign)

    guidance = FORMAT_GUIDANCE.get(genre)
    if guidance is None:
        format_line = "Choisis selon le passage. " + " ".join((PODCAST, TRAILER, COMEDY))
        duration = PODCAST_DURATION + " " + VISUAL
    else:
        format_line = guidance
        duration = PODCAST_DURATION if genre == "podcast" else VISUAL

    if "duration_hint" in preferences:
        duration = (
            f"**Repère de durée indicatif** — {preferences['duration_hint']} "
            "Adapte la coupe au passage dans les bornes strictes de la demande."
        )

    lines = [format_line, duration]
    if any(key in preferences for key in PREFERENCE_LABELS):
        lines.extend(["", "Privilégie les indications de campagne dans le choix des extraits."])
        lines.extend(
            f"- **{label}** — {preferences[key]}"
            for key, label in PREFERENCE_LABELS.items()
            if key in preferences
        )
    return "\n".join(lines)
