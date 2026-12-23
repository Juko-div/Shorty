"""Sound of a clip: censored words, amounts of money, level, fades and accents."""
from tools import clip_fx
from tools.bleeper import is_profanity, mask_profane_word, resolve_bleep_sound
from tools.decide.words import nearest, said, spoken
from tools.engine.capabilities import node
from tools.engine.render_plan import audio_fades
from tools.money_sfx import DEFAULT_CHA_CHING_PATH, find_money_occurrences
from tools.podcast_sfx import has_conversation, podcast_cues, podcast_sfx_cues

MONEY_GAP = 1.2


def voice(words, language, start, end, duration, *, bleep, bleep_sound, money_sfx, loudnorm):
    """Effects applied to the voice. `words` also holds what is said around the cut, which can move."""
    nodes = []
    if bleep and words:
        rude = [word for word in words if is_profanity(word["text"], lang=language)]
        sound = resolve_bleep_sound(bleep_sound)
        if rude:
            nodes.append(node("audio.bleep", words=[word["id"] for word in rude], sound=sound["id"]))
        heard = [mask_profane_word(word["text"]) for word in said(rude, start, end)]
        print(f"[Shorty Cutter] 🔇 Censure : {len(heard)} {sound['name']} ({', '.join(heard) or 'aucun juron'}).")
    if money_sfx and words:
        inside, every = _amounts(words, start, end)
        if every and DEFAULT_CHA_CHING_PATH.exists():
            nodes.append(node("audio.money", times=[{"word": name} for name in every]))
        print(f"[Shorty Cutter] 🎰 Son d'argent : {', '.join(inside) or 'aucun montant'}.")
    if loudnorm:
        nodes.append(node("audio.loudness"))
    entry, exit_ = audio_fades(duration)
    if entry:
        nodes.append(node("audio.fades", entry=entry, exit=exit_))
    return nodes


def _amounts(words, start, end):
    """Amounts said in the cut, then the words to underline, which never follow each other too closely."""
    listed = spoken(words)
    inside = find_money_occurrences(listed, clip_start=start, clip_end=end)
    kept = [item["start"] for item in inside]
    for outside in ((0.0, start), (end, None)):  # The cut decides first, whatever is said around it.
        for item in find_money_occurrences(listed, clip_start=outside[0], clip_end=outside[1]):
            if all(abs(item["start"] - time) >= MONEY_GAP for time in kept):
                kept.append(item["start"])
    names = {round(word["start"], 3): word["id"] for word in reversed(words)}
    return [item["clean"] for item in inside], [names[time] for time in sorted(kept)]


def accents(caption_starts, words, start, duration, *, intro, intro_sound, text_sfx, title, podcast, edit_plan):
    """Sounds keyed to the opening and to the captions. `podcast` selects the shutter and keyboard preset."""
    if podcast:
        if has_conversation(edit_plan):
            print("[Shorty] Effets audio ignorés sur ce passage à plusieurs voix.")
            return []
        cues = podcast_cues(*podcast_sfx_cues(caption_starts, duration))
    else:
        cues = clip_fx.cues(intro, intro_sound, text_sfx, [*caption_starts, *([0.0] if title else [])], duration)
    for cue in cues:
        print(f"[Shorty] Son {cue['file']} à {', '.join(f'{time:.2f} s' for time in cue['times'])}.")
        # A sound that underlines a caption follows its word.
        cue["times"] = [nearest(words, start, start + duration, time) if time in caption_starts else time for time in cue["times"]]
    return [node("audio.accents", cues=cues)] if cues else []
