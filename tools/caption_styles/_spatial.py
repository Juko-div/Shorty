"""How Spatial cuts what is said: short clauses, that stop at pauses."""
OPENERS = {"and", "but", "et", "mais", "because", "donc"}
LINKS = {"to", "pour", "avec", "dans", "sur", "from", "with"}


def scenes(words):
    words = [{"text": word["word"].strip(), "start": max(0.0, float(word["start"])), "end": float(word["end"])}
             for word in words if word["word"].strip() and word["end"] > 0]
    found, group = [], []
    for index, word in enumerate(words):
        following = words[index + 1] if index + 1 < len(words) else None
        word["end"] = max(word["start"] + 0.01, word["end"])
        group.append(word)
        if following and (following["start"] <= word["start"] + 0.01 or not _ends(group, following, words[index + 2:index + 3])):
            continue
        end = max(group[0]["start"] + 0.62, word["end"] + 0.19)
        if following:
            end = min(end, following["start"])
        for item in group:
            item["end"] = min(item["end"], end)
        found.append({"words": group, "start": group[0]["start"], "end": end})
        group = []
    return found


def _ends(group, following, after):
    word, opener = group[-1], following["text"].lower()
    return (following["start"] - word["end"] > 0.34 or word["text"].endswith((".", "!", "?", "…", ";"))
            or (len(group) >= 2 and opener in LINKS and after and after[0]["start"] - following["end"] < 0.34
                and word["end"] - group[0]["start"] > 0.48)
            or len(group) >= 5 or sum(len(item["text"]) for item in group) + len(following["text"]) > 24
            or (len(group) >= 3 and opener in OPENERS))
