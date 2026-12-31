"""How Editorial cuts what is said into scenes: a key word between two small lines, then one word at a time."""
LINKS = set("so and the a an to of in it is was that this these those for with as at by from on or but not what all were we you "
            "your my our their they he she his her him".split())
FLICKERS, SILENCE = 2, 0.22  # Most neons in a clip, and the pause that one needs, in seconds.
MOVES = ("glitch", "side_slide", "neon_flicker", "bottom_rise")


def scenes(words):
    words, found, at, ends, inner = _ordered(words), [], 0, 0, False
    while at < len(words):
        left = len(words) - at
        if at == 0 and left >= 3:  # The clip opens on a key word.
            key = next((index for index in range(3) if strong(words[index]["word"])), None)
            if key is None:
                found.append({"type": "narrative_flow", "words": [_word(words[0], font="roboto", animation="none")]})
                at = 1
            else:
                found.append(_around(words[:key + 3], key, font="helvetica_bold"))
                at = min(key + 3, len(words))
            continue
        if at < 10 and left > 2 and words[at]["start"] <= 4.5 and strong(words[at]["word"]) and _pause(words, at) >= 0.35:
            found.append(_around(words[at:at + 3], 0, animation="neon_flicker"))
            at += 3
            continue
        if not inner and left > 6 and any(_pause(words, index) >= 0.5 for index in range(at, at + 3)):  # Once, on a long silence.
            inner, keys = True, [index for index in (1, 2) if strong(words[at + index]["word"])]
            if keys:
                found.append(_around(words[at:at + 4], max(keys, key=lambda index: len(words[at + index]["word"]))))
                at += 4
                continue
        flow = []
        while at < len(words):
            ended = _ends(words, at)
            flow.append(_ending(words[at], ends) if ended else _word(words[at], font="roboto", animation="none"))
            at += 1
            if ended:
                ends += 1
                break
        found.append({"type": "narrative_flow", "words": flow})
    return _calmed(found, words)


def strong(text):
    """A word that can stand alone in giant letters."""
    bare = text.strip().strip("><.,!?:;\"'—-").lower()
    return bare not in LINKS and len(bare) >= 3


def _ordered(words):
    """Words without quotation signs, that never overlap."""
    found = []
    for word in words:
        start, end = round(float(word["start"]), 3), round(float(word["end"]), 3)
        text = word["word"].strip().lstrip(">").lstrip("<").strip()
        found.append({"word": text, "start": start, "end": end if end > start else round(start + 0.1, 3)})
    for word, following in zip(found, found[1:]):
        if word["end"] > following["start"]:
            word["end"] = max(word["start"] + 0.05, following["start"])
    return found


def _pause(words, at):
    return words[at + 1]["start"] - words[at]["end"] if at + 1 < len(words) else 0.0


def _ends(words, at):
    text, pause = words[at]["word"], _pause(words, at)
    return (text.endswith((".", "!", "?")) or (text.endswith((",", ";", ":", "-", "—")) and pause >= 0.16)
            or pause >= 0.22 or at == len(words) - 1)


def _word(word, **look):
    return {"text": word["word"], "start": word["start"], "end": word["end"], **look}


def _giant(text):
    return text.strip("><.,!?\"'—-").upper()


def _around(words, key, font="roboto_stretch", animation="none"):
    """A key word between what comes before and what comes after."""
    end = words[-1]["end"]
    hero = {"text": _giant(words[key]["word"]), "start": words[key]["start"], "end": end, "font": font, "animation": animation}
    return {"type": "zigzag", "start": words[0]["start"], "end": end, "amorce": [_word(word) for word in words[:key]], "hero": hero,
            "resolution": {"words": [_word(word) for word in words[key + 1:]]}}


def _ending(word, rank):
    """The end of a phrase: two times out of three in drawn letters, else in red capitals."""
    if rank % 3 == 1:
        return {**_word(word, font="roboto_stretch", color="red", animation=MOVES[rank // 3 % len(MOVES)]), "text": _giant(word["word"])}
    return _word(word, font="relationship", blend_mode="difference", animation="side_slide" if rank % 3 else "bottom_rise")


def _calmed(found, words):
    """Few neons, only before a silence. The others rise."""
    words = sorted(words, key=lambda word: word["start"])
    used, place = 0, {word["start"]: index for index, word in reversed(list(enumerate(words)))}
    for scene in found:
        for item in (scene["hero"],) if scene["type"] == "zigzag" else scene["words"]:
            if item["animation"] != "neon_flicker":
                continue
            if used < FLICKERS and _pause(words, place[item["start"]]) >= SILENCE and strong(item["text"]):
                used += 1
            else:
                item["animation"] = "side_slide"
    return found
