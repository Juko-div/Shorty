"""How Motion cuts what is said into scenes: small lead and giant word, and one coloured card in a clip of six seconds or more."""
KEYS = ("peace", "adventure", "single", "life", "future", "money", "free", "details", "picture", "power", "truth", "wake", "stop", "dream")
ANSWERS = ("yep", "yes", "no", "exactly", "sure", "start", "stop", "right")
STOPS = (".", "!", "?", ";", ":")


def scenes(words):
    clauses = _clauses(words)
    if not clauses:
        return []
    card, found, turn, at = _card_place(clauses), [], 0, 0
    while at < len(clauses):
        clause = clauses[at]
        if card and at == card[0]:
            asked = any(word["text"].endswith("?") or word["text"].lower() in ("what", "why", "how", "who") for word in clause)
            rich = any("money" in word["text"].lower() or "free" in word["text"].lower() for word in clause)
            found.append(_card(clause, "broll_emerald" if rich and not card[1] else "broll_crimson", asked))
            if card[1]:  # The second half of the phrase inverts the card.
                at += 1
                found.append(_card(clauses[at], "broll_light", asked))
            at += 1
            continue
        count, first = len(clause), clause[0]["text"].strip(".,!?:;\"'").lower()
        if len(clauses) == 1:
            scene = _flicker(clause)
        elif at == 0:
            scene = _lockup(clause, "slide_up")
        elif count >= 3 and any(word["text"].endswith(("?", "!")) for word in clause):
            scene = _flicker(clause)
        elif count <= 2 and first in ANSWERS:
            scene = _focus(clause)
        else:
            step, turn = turn % 5, turn + 1
            if step == 0:
                scene = _lockup(clause, "slide_up")
            elif step == 1 and count >= 3:
                scene = _bar(clause)
            elif step == 2:
                scene = _flicker(clause)
            elif step == 3 and count >= 3:
                scene = {"type": "head_ghost", "words": [_word(clause, index, "medium", "opacity_reveal") for index in range(count)]}
            else:
                scene = _lockup(clause, "slide_down")
        if at in (3, 9):  # Now and then, the text inverts the picture.
            scene["blend_mode"] = "difference"
        found.append(scene)
        at += 1
    return _apart(found)


def _clauses(words):
    """Natural clauses of three to six words, cut at the punctuation and the breaths."""
    raw = []
    for word in words:
        if word["word"].strip():
            start = float(word["start"])
            raw.append({"text": word["word"].strip(), "start": start, "end": max(start + 0.05, float(word["end"]))})
    raw.sort(key=lambda word: (word["start"], word["end"]))
    clean, last = [], -0.05
    for word in raw:
        start = max(0.0, round(word["start"], 3))
        if start < last + 0.03:
            start = round(last + 0.03, 3)
        if clean and start < clean[-1]["end"]:
            clean[-1]["end"] = max(clean[-1]["start"] + 0.04, round(start, 3))
        last = start
        clean.append({"text": word["text"], "start": start, "end": max(start + 0.05, round(word["end"], 3))})
    found, current = [], []
    for index, word in enumerate(clean):
        current.append(word)
        following = clean[index + 1] if index + 1 < len(clean) else None
        gap, count = following["start"] - word["end"] if following else 9.9, len(current)
        closing = following and following["text"].endswith(STOPS) and gap < 0.25
        if (word["text"].endswith(STOPS) or (word["text"].endswith(",") and count >= 3) or (gap >= 0.30 and count >= 2)
                or (count >= 5 and not closing) or count >= 6):
            found.append(current)
            current = []
    if current:
        if found and len(current) == 1 and current[0]["start"] - found[-1][-1]["end"] < 0.25:
            found[-1].extend(current)
        else:
            found.append(current)
    for index, clause in enumerate(found):
        for word, following in zip(clause, clause[1:]):
            if word["end"] > following["start"]:
                word["end"] = round(max(word["start"] + 0.04, following["start"]), 3)
        if index + 1 < len(found) and clause[-1]["end"] > found[index + 1][0]["start"]:
            clause[-1]["end"] = round(max(clause[-1]["start"] + 0.04, found[index + 1][0]["start"] - 0.005), 3)
    return found


def _card_place(clauses):
    """Which clause goes on a coloured card, and whether the next one shares it. Never on the opening."""
    begin, finish, count = clauses[0][0]["start"], clauses[-1][-1]["end"], len(clauses)
    if finish - begin < 6.0 or count < 3:
        return None
    found = []
    for index in range(1, count):
        start, end = clauses[index][0]["start"], clauses[index][-1]["end"]
        if start - begin < 2.8 or end > finish - 1.0:
            continue
        text = " ".join(word["text"] for word in clauses[index])
        if 3.0 <= end - start <= 8.0:
            found.append((15.0 - abs(end - start - 4.5) * 1.5 + _worth(text), index, False))
        if index + 1 < count:
            after = " ".join(word["text"] for word in clauses[index + 1])
            length = clauses[index + 1][-1]["end"] - start
            if not after.startswith((">>", "Well,")) and clauses[index + 1][0]["start"] - end <= 0.50 and 3.0 <= length <= 8.0:
                found.append((13.0 - abs(length - 4.5) * 1.5 + _worth(text + " " + after), index, True))
    if found:
        return max(found, key=lambda item: item[0])[1:]
    return next((index for index in range(1, count) if clauses[index][0]["start"] - begin >= 2.8), max(1, count // 2)), False


def _worth(text):
    score = 0.0
    for key in KEYS:
        if key in text.lower():
            score += 3.5
    return score + (3.0 if text.endswith(("?", "!")) else 0.0)


def _word(clause, index, tier, move, color="white"):
    """One word of a scene. Only the last one keeps its punctuation."""
    word = clause[index]
    text = word["text"].strip().lstrip("> ").rstrip("< ")
    if index < len(clause) - 1:
        text = text.strip(".,!?;:\"'()[]{}")
    return {"text": text.lower(), "start": word["start"], "end": word["end"], "tier": tier, "color": color, "anim": move}


def _breathes(clause, index):
    """A pause follows this word: a blink has the time to be seen."""
    word = clause[index]
    gap = (clause[index + 1]["start"] if index + 1 < len(clause) else word["end"]) - word["end"]
    return (word["text"].endswith(STOPS) or (word["text"].endswith(",") and gap >= 0.08) or gap >= 0.14
            or word["end"] - word["start"] >= 0.35)


def _giants(clause, letters):
    return 2 if len(clause) >= 4 and len(clause[-2]["text"]) + len(clause[-1]["text"]) <= letters else 1


def _led(clause, first, move):
    """Small words that come from the side, then giant ones from `first` on."""
    return [_word(clause, index, "giant", move(index)) if index >= first else _word(clause, index, "small", "slide_side")
            for index in range(len(clause))]


def _lockup(clause, move):
    return {"type": "head_lockup", "words": _led(clause, len(clause) - _giants(clause, 11), lambda index: move)}


def _bar(clause):
    return {"type": "head_bar_punch", "words": _led(clause, max(1, len(clause) - _giants(clause, 10)), lambda index: "slide_down")}


def _flicker(clause):
    move = _blink(clause)
    return {"type": "head_flicker_punch", "words": _led(clause, max(1, len(clause) - 1), move)}


def _blink(clause):
    return lambda index: "flicker" if _breathes(clause, index) else "slide_up"


def _focus(clause):
    """A short answer, in brackets when it is one word."""
    if len(clause) > 1:
        return {"type": "head_bw_focus", "words": _led(clause, len(clause) - 1, lambda index: "slide_up")}
    text, word = clause[0]["text"], _word(clause, 0, "medium", "slide_up")
    bare = text.strip().lstrip("> ").rstrip("< ").strip(".,!?;:\"'()[]{}").lower()
    return {"type": "head_bw_focus", "words": [{**word, "text": f"[{bare}]{text[-1] if text.endswith((',', '.')) else ''}"}]}


def _card(clause, ground, asked):
    count, color, blink = len(clause), "crimson" if ground == "broll_light" else "white", _blink(clause)
    if count <= 2:
        words = [_word(clause, index, "giant", "flicker" if index == count - 1 and _breathes(clause, index) else "slide_up" if index else "slide_side", color)
                 for index in range(count)]
    else:
        first = count - min(3, max(1, count // 2))
        words = [{**word, "color": color} for word in _led(clause, first, blink)]
    return {"type": ground, "giant_punct": "?" if asked else "!", "punct_style": "left_tilted" if asked else "right_vertical", "words": words}


def _apart(found):
    """Scenes that follow each other without covering each other."""
    last = 0.0
    for index, scene in enumerate(found):
        words, start = scene["words"], float(scene["words"][0]["start"])
        if start < last:
            for word in words:
                word["start"] = round(word["start"] + last - start + 0.005, 3)
                word["end"] = round(word["end"] + last - start + 0.005, 3)
        scene["start"] = round(words[0]["start"], 3)
        scene["end"] = round(max(scene["start"] + 0.12, words[-1]["end"]), 3)
        if index + 1 < len(found) and scene["end"] > found[index + 1]["words"][0]["start"]:
            scene["end"] = round(max(scene["start"] + 0.06, found[index + 1]["words"][0]["start"] - 0.005), 3)
            words[-1]["end"] = min(words[-1]["end"], scene["end"])
        last = scene["end"]
    return found
