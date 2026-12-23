"""Sound of a clip: censored words, amounts of money, level, fades and accents."""
from tools import clip_fx
from tools.bleeper import bleep_files, build_bleep_intervals, find_profanities_in_words, resolve_bleep_sound
from tools.engine.capabilities import node
from tools.engine.render_plan import audio_fades
from tools.money_sfx import DEFAULT_CHA_CHING_PATH, find_money_occurrences
from tools.podcast_sfx import has_conversation, podcast_cues, podcast_sfx_cues


def voice(words, language, start, end, duration, *, bleep, bleep_sound, money_sfx, loudnorm):
    """Effects applied to the voice. `words` is empty when there is no transcript."""
    nodes = []
    if bleep and words:
        found = find_profanities_in_words(words, clip_start=start, clip_end=end, lang=language)
        intervals = build_bleep_intervals(found, clip_duration=duration) if found else []
        if intervals:
            nodes.append(node("audio.bleep", intervals=intervals, duration=duration,
                              files=[str(path) for path in bleep_files(intervals, bleep_sound)]))
        name = resolve_bleep_sound(bleep_sound)["name"]
        print(f"[Shorty Cutter] 🔇 Censure : {len(intervals)} {name} "
              f"({', '.join(item['masked_word'] for item in found) or 'aucun juron'}).")
    if money_sfx and words:
        found = find_money_occurrences(words, clip_start=start, clip_end=end)
        if found and DEFAULT_CHA_CHING_PATH.exists():
            nodes.append(node("audio.money", file=str(DEFAULT_CHA_CHING_PATH.resolve()),
                              times=[item["rel_start"] for item in found]))
        print(f"[Shorty Cutter] 🎰 Son d'argent : {', '.join(item['clean'] for item in found) or 'aucun montant'}.")
    if loudnorm:
        nodes.append(node("audio.loudness"))
    entry, exit_ = audio_fades(duration)
    if entry:
        nodes.append(node("audio.fades", entry=entry, exit=exit_, duration=duration))
    return nodes


def accents(caption_starts, duration, *, intro, intro_sound, text_sfx, title, podcast, edit_plan):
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
    return [node("audio.accents", cues=cues)] if cues else []
