"""
Module de détection automatique des moments viraux pour Shorty AI.
Analyse les transcripts mot-à-mot pour isoler les séquences à haute rétention :
Hook d'accroche percutant (0-5s), développement continu sans temps mort,
substance narrative forte (anecdotes, chiffres, conflits, révélations) et chute propre.
"""

import re
import math
from bisect import bisect_left, bisect_right
from pathlib import Path
from typing import List, Dict, Any, Optional, Set, Tuple

from tools.boundary import load_all_words, snap_short_boundaries, clean_word
from tools.captions import generate_social_caption, clean_topic_name

# Mots déclencheurs émotionnels / curiosité
HOOK_TRIGGER_WORDS = {
    # Anglais
    "why", "how", "what", "who", "when", "never", "always", "secret", "money",
    "million", "billion", "mistake", "crazy", "insane", "truth", "lie", "lied",
    "died", "kill", "first", "nobody", "everybody", "hate", "love", "ruined",
    "danger", "worst", "best", "warning", "stopped", "quit", "shocking",
    # Français
    "pourquoi", "comment", "quoi", "qui", "quand", "jamais", "toujours", "secret",
    "argent", "million", "erreur", "fou", "dingue", "vérité", "mensonge", "menti",
    "mort", "tuer", "premier", "personne", "tout le monde", "déteste", "adore",
    "détruit", "danger", "pire", "meilleur", "arrêté", "choquant", "incroyable",
    "grave", "peur", "histoire", "règle", "découvert"
}

# Débuts mous / conversationnels à bannir pour le hook initial
FILLER_STARTS_EN = {
    "i mean", "well yeah", "yeah well", "yeah so", "so yeah", "right so", "you know",
    "to be", "plus", "like i", "and then", "no what", "just like", "i guess",
    "kind of", "sort of", "yeah exactly", "yeah i", "yeah but", "but yeah",
    "or like", "or something", "and so", "so like", "and like", "i think",
    "so anyway", "like you know", "and i mean", "right yeah", "plus the", "yeah that",
    "yeah thats", "oh is", "theyd be", "im ready", "of bloom", "to do", "not really",
    "it was", "i don't", "we were"
}

FILLER_STARTS_FR = {
    "en fait", "du coup", "bah ouais", "ouais alors", "bon du coup", "c'est à dire",
    "je veux dire", "genre", "en gros", "et donc", "mais bon", "bah en fait",
    "ouais", "bah", "bon", "alors", "donc"
}

# Mots de substance à fort enjeu (anecdotes business, montants, procès, drama)
HIGH_STAKES_SUBSTANCE_WORDS = {
    # Finance, Montants, Échelle
    "million", "millions", "billion", "billions", "thousand", "thousands", "dollar", "dollars",
    "wire", "bank", "account", "cash", "revenue", "profit", "margins", "margin", "equity",
    "valuation", "investor", "investors", "raise", "raising", "cost", "costs", "price",
    "figures", "figure", "atm", "check", "glovebox",
    # Drama, Juridique, Conflit, Erreurs
    "sued", "suing", "lawsuit", "court", "lawyer", "police", "cops", "arrested", "jail", "prison",
    "drug", "dealer", "bribe", "scam", "fraud", "illegal", "stolen", "steal", "cheat",
    "mistake", "regret", "disaster", "nightmare", "worst", "fail", "failure", "failed",
    "broke", "bankrupt", "debt", "risk", "risked", "quit", "quitting", "fired", "firing",
    "ruined", "loss", "lost", "wasted", "fight", "hate", "clash",
    # Business, Retail, Opérations
    "target", "walmart", "costco", "amazon", "shelf", "shelves", "retail", "wholesale",
    "distributor", "manufacturing", "manufacturer", "factory", "inventory",
    "celebrity", "celebrities", "influencer", "influencers", "algorithm", "tiktok", "youtube",
    # Divertissement, Défis, Compétitions & Jeux
    "game", "challenge", "test", "trivia", "quiz", "rule", "rules", "round", "win", "winner",
    "won", "winning", "lose", "loser", "lost", "tie", "tiebreaker", "rigged", "rigging",
    "cheat", "cheating", "referee", "judge", "score", "champion", "crown", "battle", "showdown",
    # Réactions Sensorielles, Food Challenges & Émotions Fortes
    "taste", "tasting", "eat", "eating", "swallow", "bite", "spicy", "hot", "salty", "sweet",
    "sour", "bitter", "gross", "disgusting", "horrible", "terrible", "liquorice", "candy",
    "snack", "burn", "burning", "vomit", "spit", "allergic", "poison",
    # Comédie, Imitations, Bruits & Révélations
    "sound", "noise", "impression", "voice", "accent", "song", "theme", "music", "movie",
    "film", "character", "actor", "actress", "wife", "husband", "ex", "bedroom", "snore",
    "snoring", "sleep", "laugh", "laughing", "scream", "freak", "freaked", "scared", "dare",
    "bet", "secret", "revealed", "truth", "lie", "lied",
    # Français
    "argent", "procès", "justice", "police", "prison", "drogue", "dealer", "virement", "compte",
    "banque", "faillite", "ruiné", "viré", "erreur", "catastrophe", "cauchemar", "escroquerie",
    "arnaque", "volé", "perdu", "milliards", "bénéfice", "chiffre", "vente", "magasin",
    "jeu", "défi", "épreuve", "gagne", "gagné", "perdu", "triche", "triché", "arbitre", "champion",
    "goût", "goûter", "mange", "épicé", "salé", "dégoûtant", "horrible", "bruit", "son",
    "imitation", "accent", "musique", "film", "acteur", "femme", "mari", "ronflement", "secret", "vérité"
}

# Signatures narratives connues pour titres éditoriaux viraux parfaits
KNOWN_STORY_SIGNATURES: List[Tuple[str, str]] = [
    (r"\b(td bank|drug dealer|glove box|glovebox)\b", "THE BANK THOUGHT I WAS A DRUG DEALER"),
    (r"\b(nine figure|9 figure|wire|four wires|4 wires)\b", "WHAT A 9-FIGURE WIRE LOOKS LIKE"),
    (r"\b(40,000|40k|chase)\b.*\b(cash|counter|desk|llc)\b", "DROPPING $40,000 CASH ON CHASE DESK"),
    (r"\b(root beer|10 million|10m)\b.*\b(write off|mistake)\b", "OUR $10,000,000 COSTLY MISTAKE"),
    (r"\b(target)\b.*\b(million|1m|shelf|slotting|placement)\b", "TARGET CHARGES $1,000,000 FOR A SHELF"),
    (r"\b(all targets|2,400|2400|entire bank account)\b", "WE PAID $1,000,000 TO BE IN ALL TARGETS"),
    (r"\b(celebrity|celebrities|a-list|endorsement)\b.*\b(convert|scam|waste|sales)\b", "WHY A-LIST CELEBRITIES ARE A SCAM"),
    (r"\b(half.*marketing|attribution|wasted)\b", "HALF OF YOUR MARKETING BUDGET IS WASTED"),
    (r"\b(sued|lawsuit|50 million|50m)\b", "YOU GET SUED ONCE YOU HIT $50,000,000"),
    (r"\b(santa monica|house|4.5m|4\.5 million|broke)\b", "BUYING A $4.5M HOUSE WHILE BROKE"),
    (r"\b(million cans|1,000,000 cans|cans a day)\b", "SELLING 1,000,000 CANS EVERY DAY"),
    (r"\b(party|event|1 million on a party|one million dollars on a party)\b", "SPENDING $1,000,000 ON A 1-DAY PARTY"),
    (r"\b(easier than ever|make a million dollars)\b", "IS IT EASIER TO MAKE $1M RIGHT NOW?"),
    (r"\b(aspen|house in aspen|20 million cash)\b", "WHAT TO DO WITH $100M CASH"),
    (r"\b(coworking|shared office|100 million)\b", "HOW WE HIT $100M IN A SHARED OFFICE"),
    (r"\b(most stressful 45 days|stressful.*45 days)\b", "THE MOST STRESSFUL 45 DAYS"),
    (r"\b(academic probation|dropped out)\b", "FROM COLLEGE DROPOUT TO $100M"),
]

# Patterns psychologiques de reformulation en Hooks viraux (Contexte + Suspense / Open Loop)
VIRAL_HOOK_PATTERNS: List[Tuple[str, str]] = [
    # 1. Nourriture, défis culinaires, dégoût & réactions sensorielles (Contexte + Suspense)
    (r"\b(salty liquorice|liquorice)\b", "NOT READY FOR SALTY LIQUORICE"),
    (r"\b(spicy|hot sauce|ghost pepper|burn.*tongue|mouth.*fire)\b", "THE HOT SAUCE NEARLY BROKE HIM"),
    (r"\b(begged|begging|pleaded)\b.*\b(eat|taste|try)\b", "SHE BEGGED HIM NOT TO EAT IT"),
    (r"\b(chopstick|chopsticks)\b", "THIS CHOPSTICK CHALLENGE WENT WRONG"),
    (r"\b(regret|regretted)\b.*\b(liquorice|spicy|sauce|food|eat|taste)\b", "REGRETTING THE TASTE TEST INSTANTLY"),
    # 2. Pop-culture, blind tests, imitations & gaffes célèbres
    (r"\b(theme song|entrance music|wwe theme)\b.*\b(dont know|doesnt know|never heard|forgot)\b", "HE TESTED HER ON HIS OWN THEME... 💀"),
    (r"\b(snore|snoring|snores)\b.*\b(wife|husband|night|sleep)\b", "HIS SNORING IMPRESSION SHOCKED EVERYONE"),
    (r"\b(seal|walrus)\b.*\b(sound|impression|noise)\b", "GUESSING THE SEAL OR WALRUS NOISE"),
    (r"\b(braveheart|mel gibson|freedom)\b", "BLANKING ON BRAVEHEART MID QUOTE"),
    (r"\b(mean girls)\b", "NEITHER OF THEM SAW MEAN GIRLS"),
    # 3. Compétitions, triche, règles & verdicts de jeu
    (r"\b(rigged|rigging|cheat|cheating|cheated)\b", "HE CAUGHT THEM CHEATING RED-HANDED"),
    (r"\b(crown|champion|winner)\b.*\b(snack wars|verdict)\b", "THE UNEXPECTED WINNER OF SNACK WARS"),
    # 4. Gaffes télévisées & coulisses direct
    (r"\b(on live tv|live television)\b", "BREAKING THE LIVE TV GOLDEN RULE"),
    (r"\b(cut that out|wasn't supposed to say|not supposed to say)\b", "THE SLIP-UP THEY TRIED TO CUT"),
    (r"\b(publicist|gonna kill me)\b", "HE SAID WHAT HIS PUBLICIST FORBADE"),
    # 5. Patterns génériques (avec replis pour rétrocompatibilité)
    (r"\b(regret|regretted|regretting)\b", "THE EXACT SECOND HE REGRETTED THIS..."),
    (r"\b(disgusting|horrible|vomit|spit it out)\b", "THIS TASTE TEST WENT HORRIBLY WRONG"),
    (r"\b(worst|terrible|horrible|disaster|ruined)\b", "THE WORST MISTAKE OF THE SHOW"),
    (r"\b(you mean|talking to me)\b", "SHE CAUGHT HIM OFF GUARD ON CAMERA"),
]

# Patterns de "Bold Statements" (affirmations tranchées, vérités dérangeantes, contre-intuitives)
# Regroupe les 4 archétypes viraux majeurs issus de l'étude Instagram (Myth-Buster, Mirror, Sentence, Paradox)
BOLD_STATEMENT_PATTERNS: List[str] = [
    r"\b(there are|there is|there's|there will|there never)\b",
    r"\b(the (only|biggest|real|hard|worst|best|number one|#1|main|true|core|fundamental) (thing|way|reason|problem|truth|mistake|secret|rule|difference|issue|fact))\b",
    r"\b(most people|everybody|nobody|no one|almost everyone|so many people)\b",
    r"\b(stop (trying|doing|thinking|worrying|caring|chasing|acting)|never (do|let|allow|stop|say|ever)|don't (ever|let|stop|make|try))\b",
    r"\b(you (have to|need to|must|should never|should stop|are not|cannot|can never|don't actually|don't need))\b",
    r"\b(the truth is|the hard truth is|the reality is|here's the truth|the problem is|the fact is)\b",
    r"\b(if you (want|don't|can't|never|are|try)|when you (realize|stop|start|understand))\b",
    r"\b(why (you|we|people|everybody) (are|fail|never|always|can't|hate|suck))\b",
    r"\b(is bad advice|is terrible advice|is a lie|is bullshit|is a myth|is completely wrong|is toxic|will ruin your life|will destroy you)\b",
    r"\b(learning from your mistakes|learn from your mistakes|failure is|success is|happiness is|confidence is)\b",
    # Archétype A : Briseur de mythe / Attaque d'un dogme
    r"\b(this whole.*(ethos|advice|idea|concept).*is (actually )?(terrible|bad|worst|wrong|a lie|bullshit))\b",
    r"\b(quitting on time is usually too late|people should quit more often|never give up.*terrible)\b",
    # Archétype B : Miroir Inconfortable / Prise de décision
    r"\b(if you're at that point|if you're asking yourself)\b",
    r"\b(when you're (deliberating|unsatisfied|like maybe i should|toss up))\b",
    r"\b(if you're at 50.?50|hang on for.*too long|go ahead and quit)\b",
    # Archétype C : Sentence Provocatrice / Diagnostic Cru
    r"\b(the ego is a (hell of a )?drug|ego will (defend|survive)|save face)\b",
    r"\b(what (makes for|high performers|top teams).*different)\b",
    # Archétype D : TV / Talk-Show — Questions Déstabilisantes & Sellette
    r"\b(let me ask you (this|something)|everyone wants to know|be honest with me|is it true that|the rumor about you|did you actually)\b",
    # Archétype E : TV / Talk-Show — Joutes Verbales, Clashs & Réparties Cinglantes
    r"\b(don't talk to me like that|who do you think you are|are you kidding me|you did not just say that|excuse me|are you serious)\b",
    # Archétype F : TV / Talk-Show — Gaffes, Révélations Interdites & Malaises en Direct
    r"\b(wasn't supposed to say that|am i allowed to say|we're on live tv|don't broadcast that|cut that out|my publicist is gonna kill me)\b",
    # Archétype G : TV / Défis — Réactions Sensorielles Extrêmes & Défis Sous Pression
    r"\b(can't feel my tongue|my mouth is on fire|what did you put in this|call an ambulance|i need milk|tapping out|i give up)\b"
]

# Marqueurs spécifiques aux formats Divertissement, Talk-Show & Jeux TV (Chantier 08)
VERBAL_CLASH_MARKERS: List[str] = [
    r"\b(are you kidding me|are you serious|who do you think you are|don't talk to me|shut up|no you didn't|you did not just say|excuse me|watch your mouth|what did you say)\b",
    r"\b(you're lying|that's a lie|that's not true|you're crazy|you're insane|are you blind|in your dreams|not a chance|never in a million years)\b",
    r"\b(tu te fous de moi|t'es sérieux|t'es malade|la ferme|ferme-la|n'importe quoi|tu mens|c'est faux)\b"
]

GAME_TASTING_MARKERS: List[str] = [
    r"\b(taste|tasting|eat|eating|bite|swallow|chew|spit|vomit|spicy|burn|burning|hot sauce|pepper|gross|disgusting|horrible|terrible|liquorice|candy|snack|sour|sweet|salty)\b",
    r"\b(rule|rules|round|points|point|score|win|winner|winning|lose|loser|cheat|cheating|rigged|tie|tiebreaker|referee|judge|verdict|crown|champion|showdown)\b",
    r"\b(dare|bet|i dare you|blindfold|blindfolded|guess|timer|clock|countdown|ready set go|buzzer)\b",
    r"\b(goûter|mange|manger|avale|crache|vomir|épicé|brûle|piquant|dégoûtant|horrible|bonbon|snack|salé|sucré)\b",
    r"\b(règle|règles|manche|point|points|score|gagne|gagnant|perdu|triche|triché|arbitre|verdict|champion|défi|pari|devine)\b"
]

LIVE_TV_CRINGE_MARKERS: List[str] = [
    r"\b(we're on live tv|live television|wasn't supposed to say|not supposed to say|am i allowed to say|don't broadcast|cut that out|my publicist|publicist is gonna kill me|awkward|oops|did i just say)\b",
    r"\b(en direct|à la télé|pas le droit de dire|fallait pas dire|coupez ça|coupe au montage|mon attaché de presse|malaise|oups|j'ai dit ça)\b"
]

PROVOCATIVE_QUESTION_MARKERS: List[str] = [
    r"\b(let me ask you|be honest with me|is it true that|the rumor about you|did you actually|have you ever|what happened between|who is your least favorite)\b",
    r"\b(sois honnête|est-ce que c'est vrai|la rumeur|est-ce que tu as déjà|qu'est-ce qui s'est passé)\b"
]


def find_punchy_start_point(words: List[Dict[str, Any]], max_search_sec: float = 6.0) -> float:
    """
    Détecte et élimine le bavardage initial ou les politesses (fluff)
    pour démarrer le clip directement sur la phrase d'action, de question ou d'enjeu.
    Élimine les tics de langage au tout début ("so", "yeah", "it's", "well", "like", "just", etc.).
    """
    if not words:
        return 0.0

    fluff_tokens = {
        "well", "yeah", "okay", "ok", "so", "um", "uh", "basically",
        "ouais", "bah", "bon", "alors", "donc", "bref"
    }

    # 1. Éliminer immédiatement les amorces molles consécutives à la tête de la liste
    lead_idx = 0
    while lead_idx < len(words) and lead_idx < 6:
        cw = clean_word(words[lead_idx].get("word", ""))
        if cw in fluff_tokens and (float(words[lead_idx].get("start", 0.0)) - float(words[0].get("start", 0.0))) <= 2.5:
            lead_idx += 1
        else:
            break

    if lead_idx > 0 and lead_idx < len(words):
        return float(words[lead_idx].get("start", 0.0))

    first_t = float(words[0].get("start", 0.0))
    # A subject or conjunction is not filler in isolation ("I lost...", "You need...").
    for phrase in ("i mean", "you know", "to be honest", "en fait", "du coup"):
        tokens = phrase.split()
        if [clean_word(w.get("word", "")) for w in words[:len(tokens)]] == tokens and len(words) > len(tokens):
            return float(words[len(tokens)]["start"])
    first_w = clean_word(words[0].get("word", ""))

    # Si le mot initial est déjà un déclencheur fort de curiosité, démarrer immédiatement
    if first_w in {"why", "how", "what", "who", "when", "never", "always", "the", "if", "pourquoi", "comment"}:
        return first_t

    # 2. Chercher un début de phrase net (après une ponctuation forte) sans mot de remplissage
    for i in range(1, len(words)):
        w = words[i]
        w_t = float(w.get("start", 0.0))
        if w_t - first_t > max_search_sec:
            break

        prev_w = words[i - 1].get("word", "")
        if any(prev_w.endswith(p) for p in [".", "!", "?"]):
            clean_curr = clean_word(w.get("word", ""))
            if clean_curr not in fluff_tokens and len(clean_curr) >= 3:
                return w_t

    return first_t


def score_hook(words: List[Dict[str, Any]], hook_duration: float = 5.0) -> float:
    """Évalue la puissance d'accroche des 5 premières secondes d'un extrait."""
    if not words:
        return 0.0

    start_t = words[0].get("start", 0.0)
    hook_words = [w for w in words if w.get("start", 0.0) - start_t <= hook_duration]
    if not hook_words:
        return 0.0

    text_lower = " ".join(w["word"].lower() for w in hook_words)
    score = 10.0

    # 1. Vérification des débuts mous conversationnels
    first_two = " ".join(clean_word(w["word"]) for w in hook_words[:2])
    first_one = clean_word(hook_words[0]["word"])
    if first_two in FILLER_STARTS_EN or first_two in FILLER_STARTS_FR or first_one in {"and", "so", "like", "plus", "yeah", "well", "um", "uh", "or", "et", "donc", "alors", "bon", "ouais"}:
        score -= 25.0

    # 2. Vérification de début en milieu de phrase
    first_raw = hook_words[0]["word"].strip()
    if first_raw and first_raw[0].islower() and not first_raw.startswith(("i'", "c'", "d'", "l'", "qu'")):
        score -= 15.0
    elif first_raw and first_raw[0].isupper():
        score += 4.0

    # 3. Présence de questions directes
    if "?" in text_lower:
        if any(q in text_lower for q in ["why", "how", "what", "is it", "did you", "can you", "pourquoi", "comment", "est-ce"]):
            score += 10.0
        else:
            score += 4.0

    # 4. Mots déclencheurs émotionnels / curiosité
    trigger_hits = 0
    for w in hook_words:
        if clean_word(w["word"]) in HOOK_TRIGGER_WORDS:
            trigger_hits += 1
    score += min(15.0, trigger_hits * 3.5)

    # 5. Débit de parole dans le hook (dynamisme)
    cadence = len(hook_words) / max(1.0, hook_duration)
    if 2.0 <= cadence <= 4.0:
        score += 5.0
    elif cadence < 1.2:
        score -= 5.0

    # 6. Bonus Bold Statement (affirmation péremptoire, vérité crue, contre-vérité)
    first_few = " ".join(clean_word(w["word"]) for w in hook_words[:12])
    for pattern in BOLD_STATEMENT_PATTERNS:
        if re.search(pattern, first_few, re.IGNORECASE) or re.search(pattern, text_lower, re.IGNORECASE):
            score += 20.0
            break

    return score


def score_substance(words: List[Dict[str, Any]]) -> float:
    """Évalue la densité en substance narrative (chiffres, faits drama, anecdotes fortes)."""
    hits = set()
    for w in words:
        cw = clean_word(w["word"])
        if cw in HIGH_STAKES_SUBSTANCE_WORDS:
            hits.add(cw)
        elif re.search(r"(\$|\b\d+[mkb]\b|\b\d+,\d+\b)", w["word"].lower()):
            hits.add(w["word"].lower())

    if not hits:
        # Aucun fait saillant ni chiffre : papotage mou ou bavardage creux
        return -20.0

    # 3.5 points par fait ou concept distinct à fort enjeu (plafonné à 25)
    return min(25.0, len(hits) * 3.5)


def score_bold_statement_development(
    clip_words: List[Dict[str, Any]],
    hook_duration: float = 6.0
) -> Tuple[float, str]:
    """
    Évalue si l'extrait commence directement par un 'bold statement'
    ET si le reste du clip explique, argumente ou développe ce propos (Règle d'or Podcast).
    Retourne : (score_bonus, label)
    """
    if not clip_words or len(clip_words) < 10:
        return 0.0, "short"

    start_t = clip_words[0].get("start", 0.0)
    hook_words = [w for w in clip_words if w.get("start", 0.0) - start_t <= hook_duration]
    body_words = [w for w in clip_words if w.get("start", 0.0) - start_t > hook_duration]

    if not hook_words:
        return 0.0, "no_hook"

    # 1. Vérifier si l'extrait démarre sur un bold statement
    first_few = " ".join(clean_word(w["word"]) for w in hook_words[:8])
    is_bold_start = False
    for pat in BOLD_STATEMENT_PATTERNS:
        if re.search(pat, first_few, re.IGNORECASE):
            is_bold_start = True
            break

    if not is_bold_start:
        return 0.0, "standard"

    # 2. Filtrer les outros et publicités
    full_text_lower = " ".join(w["word"].lower() for w in clip_words)
    banned = [
        "thank you for listening", "thanks for listening", "brought to you by",
        "sponsor", "sponsors", "promo code", "discount code", "start for free",
        "see you next time", "that is all for today", "waking up", "mark.deals"
    ]
    if any(b in full_text_lower for b in banned):
        return -100.0, "banned_sponsor_outro"

    # Base bonus pour l'affirmation tranchée
    score = 25.0

    if not body_words:
        return score, "bold_only"

    # 3. Le corps explique-t-il ou développe-t-il cette affirmation ?
    body_text = " ".join(w["word"].lower() for w in body_words)

    # 3a. Connecteurs explicatifs et démonstrations
    explanation_markers = [
        r"\b(because|the reason is|the reason why|why is that|here's why|heres why)\b",
        r"\b(what that means|what it means|which means|meaning that)\b",
        r"\b(for example|for instance|like when|think about|imagine if)\b",
        r"\b(it turns out|in fact|actually|no actually|the reality is)\b",
        r"\b(what happens is|how it works|how that works|the way it works)\b",
        r"\b(so what you|so what she|so if you|so that means|so instead of)\b",
        r"\b(parce que|la raison|en fait|par exemple|c'est à dire|ce que ça veut dire)\b"
    ]
    explanation_hits = sum(1 for m in explanation_markers if re.search(m, body_text, re.IGNORECASE))
    score += min(15.0, explanation_hits * 5.0)

    # 3b. Continuité thématique (mots de substance du hook récurrents dans l'explication)
    hook_tokens = {clean_word(w["word"]) for w in hook_words if len(clean_word(w["word"])) >= 4}
    body_tokens = {clean_word(w["word"]) for w in body_words}
    shared = hook_tokens.intersection(body_tokens)
    score += min(10.0, len(shared) * 3.5)

    # 3c. Chute / Résolution concluante en fin de clip
    tail_words = body_words[-8:] if len(body_words) >= 8 else body_words
    tail_text = " ".join(clean_word(w["word"]) for w in tail_words)
    conclusion_markers = [
        r"\b(lesson|fix it|move on|that's why|thats why|result|outcome|point|best way|solution)\b",
        r"\b(solution|conclusion|règle|moralité|résultat)\b"
    ]
    if any(re.search(cm, tail_text, re.IGNORECASE) for cm in conclusion_markers):
        score += 8.0

    # 3d. Pénalisation stricte du jargon académique / théorique (destructeur de rétention sur Reels)
    academic_jargon = [
        "hormesis", "u-curve", "u curve", "inverted u", "inverted curve",
        "moderator", "moderators", "evanson", "statistically speaking",
        "linear regression", "methodology", "corpus"
    ]
    if any(aj in full_text_lower for aj in academic_jargon):
        score -= 30.0

    return score, "bold_statement_developed"


def score_entertainment_dynamics(
    clip_words: List[Dict[str, Any]],
    all_words: Optional[List[Dict[str, Any]]] = None
) -> Tuple[float, Dict[str, Any]]:
    """
    Évalue la dynamique de divertissement (Talk-Show, Jeu, Défi, Dégustation) selon les 5 piliers
    Kallaway pour formats non-podcast (Chantier 08).
    Remplace la recherche d'arguments démonstratifs par l'analyse des interactions :
    1. Joutes verbales & réparties cinglantes
    2. Défis, dégustations & compétitions
    3. Gaffes & malaises en direct
    4. Questions déstabilisantes
    5. Expressivité, densité émotionnelle & préservation de la réaction finale.
    """
    if not clip_words or len(clip_words) < 8:
        return 0.0, {"label": "too_short"}

    full_clip_text = " ".join(w.get("word", "") for w in clip_words).lower()
    details: Dict[str, Any] = {}
    score = 10.0  # Base pour un échange divertissant

    # 1. Joutes verbales & clashs
    clash_hits = sum(1 for p in VERBAL_CLASH_MARKERS if re.search(p, full_clip_text))
    if clash_hits:
        score += min(15.0, clash_hits * 7.5)
        details["clash"] = clash_hits

    # 2. Défis, dégustations & compétitions
    game_hits = sum(1 for p in GAME_TASTING_MARKERS if re.search(p, full_clip_text))
    if game_hits:
        score += min(18.0, game_hits * 6.0)
        details["game_tasting"] = game_hits

    # 3. Gaffes & malaises en direct
    cringe_hits = sum(1 for p in LIVE_TV_CRINGE_MARKERS if re.search(p, full_clip_text))
    if cringe_hits:
        score += min(15.0, cringe_hits * 8.0)
        details["live_tv_cringe"] = cringe_hits

    # 4. Questions déstabilisantes
    question_hits = sum(1 for p in PROVOCATIVE_QUESTION_MARKERS if re.search(p, full_clip_text))
    if question_hits:
        score += min(10.0, question_hits * 5.0)
        details["provocative_question"] = question_hits

    # 5. Densité émotionnelle / ponctuation
    punct_count = sum(1 for w in clip_words if any(w.get("word", "").endswith(p) for p in ["?", "!"]))
    if punct_count >= 3:
        score += min(6.0, punct_count * 1.5)
        details["expressiveness"] = punct_count

    # 6. Préservation de la réaction finale (la chute ne doit pas être coupée sur un mot neutre)
    last_word = clean_word(clip_words[-1].get("word", ""))
    if last_word in {"oh", "no", "yes", "wow", "gross", "burn", "dead", "stop", "lost", "won", "never", "winner", "loser", "what"}:
        score += 4.0
        details["punchy_reaction_end"] = True

    details["label"] = "entertainment_dynamics"
    return min(35.0, score), details


def generate_hook_title(words: List[Dict[str, Any]], genre: str = "auto") -> str:
    """
    Génère un titre d'accroche percutant, combinant impérativement le contexte du sujet
    et une tension / suspense suspendu (Formule Contexte + Suspense).
    Plafonné à 4-6 mots maximum (strictement 2 lignes maximum).
    """
    if not words:
        return "MOMENT FORT"

    full_text = " ".join(w["word"] for w in words).lower()

    # Never turn a loose keyword match into a new amount or factual claim.
    # Legacy signatures are accepted only when the headline itself is quoted.
    for pattern, title in KNOWN_STORY_SIGNATURES:
        if title.lower() in full_text and re.search(pattern, full_text, re.IGNORECASE):
            return title

    # 2. Vérification des patterns psychologiques de Hooks viraux (Contexte + Suspense)
    entertainment = genre in {"entertainment", "talk_show", "tv_show"}
    for pattern, title in VIRAL_HOOK_PATTERNS if entertainment else []:
        if re.search(pattern, full_text, re.IGNORECASE):
            return title

    # 3. Recherche de la première phrase forte complète dans les 12 premières secondes
    start_t = words[0].get("start", 0.0)
    intro_words = [w for w in words if w.get("start", 0.0) - start_t <= 12.0]
    sentences: List[str] = []
    curr: List[str] = []

    for w in intro_words:
        curr.append(w["word"])
        if any(w["word"].endswith(p) for p in [".", "!", "?"]):
            sentences.append(" ".join(curr))
            curr = []
    if curr:
        sentences.append(" ".join(curr))

    for s in sentences:
        s_clean = s.strip()
        # Supprimer le bavardage initial
        s_clean = re.sub(
            r"^(i mean|well yeah|yeah so|so yeah|you know|to be honest|and then|like i said|en fait|du coup)[, ]*",
            "",
            s_clean,
            flags=re.IGNORECASE
        ).strip()
        words_in_s = s_clean.split()
        if 4 <= len(words_in_s) <= 9:
            title = s_clean.upper()
            title = re.sub(r'["\'«»]', "", title)
            # Nettoyer les prépositions et mots de liaison pendants en fin de titre
            dangling_title_regex = r"\b(TO|WITH|FOR|AND|OR|OF|IN|AT|THAT|WHEN|DE|POUR|AVEC|ET|OU|IF|THERE|IS|ARE|WAS|WERE|SO|LIKE|THE|A|AN|MY|YOUR|BECAUSE|BUT)\s*[\.\?!,;:\-]*$"
            for _ in range(3):
                title = re.sub(dangling_title_regex, "", title, flags=re.IGNORECASE).strip()
            # Nettoyer ponctuation résiduelle en queue
            title = re.sub(r"[,;:\-]+$", "", title).strip()
            if len(title) > 42:
                title = title[:39] + "..."
            if len(title.split()) >= 3:
                return title

    # 4. Repli : formulation d'un hook avec boucle ouverte et contexte
    # Détecte si une question est posée
    if entertainment and "?" in full_text[:120]:
        question_subjects = [
            (r"\b(theme song|theme|entrance music)\b", "DID SHE KNOW HIS THEME SONG?"),
            (r"\b(liquorice|salty liquorice)\b", "COULD HE HANDLE SALTY LIQUORICE?"),
            (r"\b(hot sauce|spicy|wings)\b", "CAN HE SURVIVE THE SPICY TEST?"),
            (r"\b(braveheart|quote|movie)\b", "CAN YOU GUESS THIS MOVIE QUOTE?"),
            (r"\b(dating|red flag|ex|marriage)\b", "THE BIGGEST DATING RED FLAG?"),
            (r"\b(money|million|billion|dollar)\b", "HOW TO MAKE YOUR FIRST MILLION?"),
            (r"\b(failure|mistake)\b", "IS FAILURE ACTUALLY USEFUL?"),
            (r"\b(cheat|cheating|rigged)\b", "DID THEY CHEAT ON LIVE TV?"),
        ]
        for pat, q_title in question_subjects:
            if re.search(pat, full_text[:140], re.IGNORECASE):
                return q_title

        if genre in {"entertainment", "talk_show", "tv_show"}:
            return "THE QUESTION NOBODY SAW COMING"
        return "NOBODY EXPECTED THIS QUESTION"

    title_words = []
    for w in words[:8]:
        title_words.append(w["word"])
        if len(" ".join(title_words)) >= 25:
            break

    raw_title = " ".join(title_words).strip().upper()
    raw_title = re.sub(r'["\'«»]', "", raw_title)
    dangling_title_regex = r"\b(TO|WITH|FOR|AND|OR|OF|IN|AT|THAT|WHEN|DE|POUR|AVEC|ET|OU|IF|THERE|IS|ARE|WAS|WERE|SO|LIKE|THE|A|AN|MY|YOUR|BECAUSE|BUT)\s*[\.\?!,;:\-]*$"
    for _ in range(3):
        raw_title = re.sub(dangling_title_regex, "", raw_title, flags=re.IGNORECASE).strip()
    raw_title = re.sub(r"[,;:\-]+$", "", raw_title).strip()
    if len(raw_title) > 42:
        raw_title = raw_title[:39] + "..."

    return raw_title or "THE MOMENT EVERYTHING CHANGED"


def detect_video_genre(transcript_data: Dict[str, Any], video_name: str = "") -> str:
    """
    Analyse un transcript et le nom de la vidéo pour classifier automatiquement le genre :
    - 'entertainment' : Émission télé, talk-show, divertissement, jeux, défis, dégustations.
    - 'podcast' : Interview approfondie, monologue d'expert, récit business/narratif.
    """
    title_norm = (video_name or transcript_data.get("video_name", "")).lower()

    # 1. Signatures fortes dans le titre
    entertainment_title_patterns = [
        r"\b(snack.*wars|hot.*ones|challenge|showdown|head to head|game|quiz|trivia|vs|versus)\b",
        r"\b(taste test|blind test|prank|talk.*show|late night|graham norton|jimmy|snl|lie detector)\b"
    ]
    for pat in entertainment_title_patterns:
        if re.search(pat, title_norm):
            return "entertainment"

    podcast_title_patterns = [
        r"\b(podcast|masterclass|deep dive|lex fridman|huberman|diary of a ceo|iced coffee hour|joe rogan)\b"
    ]
    for pat in podcast_title_patterns:
        if re.search(pat, title_norm):
            return "podcast"

    # 2. Analyse lexicale du transcript complet
    all_words = load_all_words(transcript_data) if "segments" in transcript_data or "words" in transcript_data else []
    if not all_words:
        return "podcast"

    full_text = " ".join(clean_word(w.get("word", "")) for w in all_words[:600]).lower()

    ent_score = 0
    pod_score = 0

    ent_keywords = {
        "snack", "taste", "tasting", "spicy", "sour", "sweet", "gross", "eat", "eating",
        "game", "round", "points", "winner", "lose", "loser", "cheat", "rules", "judge",
        "dare", "bet", "impression", "theme", "song", "movie", "live", "tv", "cut",
        "showdown", "verdict", "champion", "blindfold", "actor", "actress", "wife", "husband"
    }
    pod_keywords = {
        "revenue", "business", "company", "dollar", "dollars", "investor", "equity",
        "valuation", "market", "study", "research", "psychology", "habit", "routine",
        "strategy", "advice", "academic", "system", "failure", "success"
    }

    words_set = set(full_text.split())
    ent_hits = len(words_set.intersection(ent_keywords))
    pod_hits = len(words_set.intersection(pod_keywords))

    ent_score += ent_hits * 2
    pod_score += pod_hits * 2

    # 3. Pression dialogique (densité de points d'interrogation / exclamation)
    q_count = sum(1 for w in all_words[:300] if any(w.get("word", "").endswith(p) for p in ["?", "!"]))
    if q_count >= 15:
        ent_score += 5

    return "entertainment" if ent_score > pod_score else "podcast"


def detect_viral_segments(
    transcript_data: Dict[str, Any],
    min_duration: float = 15.0,
    max_duration: float = 60.0,
    max_clips: int = 25,
    language: Optional[str] = None,
    genre: str = "auto"
) -> List[Dict[str, Any]]:
    """
    Scanne l'intégralité d'un transcript et détecte automatiquement les meilleurs
    extraits viraux prêts à être découpés et publiés.
    Filtre impitoyablement les débuts mous et le bavardage sans substance.
    Priorise les pépites concises de moins de 30s tout en préservant les récits complets.
    Prend en compte le genre vidéo ('podcast' vs 'entertainment' / 'talk_show') pour
    calibrer le scoring de substance et la dynamique interactionnelle (Chantier 08).
    """
    if min_duration <= 0 or max_duration < min_duration:
        raise ValueError("Expected 0 < min_duration <= max_duration")
    all_words = load_all_words(transcript_data)
    if len(all_words) < 20:
        return []
    if max_clips <= 0:
        return []
    word_starts = [float(w["start"]) for w in all_words]

    def words_between(start, end):
        return all_words[bisect_left(word_starts, start):bisect_right(word_starts, end)]

    # Résolution du genre vidéo
    if genre == "auto":
        resolved_genre = detect_video_genre(transcript_data, transcript_data.get("video_name", ""))
    elif genre in {"talk_show", "tv_show", "show", "entertainment"}:
        resolved_genre = "entertainment"
    else:
        resolved_genre = "podcast"

    video_duration = transcript_data.get("duration", all_words[-1]["end"])
    lang = language or transcript_data.get("language", "en")
    segments = transcript_data.get("segments", [])

    candidates = []

    # 1. Sélection des points de départ candidats
    # Privilégier les débuts de segments Whisper propres et bien formés
    start_timestamps = []
    if segments:
        for s in segments:
            txt = s.get("text", "").strip()
            if not txt or len(txt.split()) < 3:
                continue
            if not txt[0].isupper():
                continue
            first_two = " ".join(clean_word(w) for w in txt.split()[:2])
            first_one = clean_word(txt.split()[0])
            if first_two in FILLER_STARTS_EN or first_two in FILLER_STARTS_FR or first_one in {"and", "so", "like", "plus", "yeah", "well", "um", "uh", "or", "et", "donc", "alors", "bon", "ouais"}:
                continue
            start_timestamps.append(float(s["start"]))

    # 1b. Détection fine de débuts de phrases nettes avec "Bold Statements"
    for i in range(len(all_words) - 1):
        prev_w = all_words[i].get("word", "")
        if any(prev_w.endswith(p) for p in [".", "!", "?"]):
            next_w = all_words[i + 1]
            st = float(next_w.get("start", 0.0))
            sentence_lead = [w for w in all_words[i + 1 : i + 15]]
            lead_str = " ".join(clean_word(w["word"]) for w in sentence_lead[:8])
            for pat in BOLD_STATEMENT_PATTERNS:
                if re.search(pat, lead_str, re.IGNORECASE):
                    start_timestamps.append(st)
                    break

    # 1c. Détection fine de débuts d'accroches divertissement (clashs, défis, dégustations, questions pièges)
    if resolved_genre == "entertainment":
        for i in range(len(all_words) - 1):
            prev_w = all_words[i].get("word", "")
            if any(prev_w.endswith(p) for p in [".", "!", "?"]):
                next_w = all_words[i + 1]
                st = float(next_w.get("start", 0.0))
                sentence_lead = [w for w in all_words[i + 1 : i + 15]]
                lead_str = " ".join(clean_word(w["word"]) for w in sentence_lead[:10])
                for m_list in [VERBAL_CLASH_MARKERS, GAME_TASTING_MARKERS, LIVE_TV_CRINGE_MARKERS, PROVOCATIVE_QUESTION_MARKERS]:
                    for pat in m_list:
                        if re.search(pat, lead_str, re.IGNORECASE):
                            start_timestamps.append(st)
                            break

    start_timestamps = sorted(list(set(start_timestamps)))

    # Si pas de segments ou trop peu, fallback sur un échantillonnage régulier
    if len(start_timestamps) < 15:
        curr = 0.0
        while curr + min_duration < video_duration:
            start_timestamps.append(curr)
            curr += 10.0

    for current_start in sorted(set(start_timestamps)):
        if current_start + min_duration >= video_duration:
            continue

        # Raffinement chirurgical : éliminer le fluff initial et démarrer au premier mot d'impact
        candidate_lead_words = words_between(current_start, current_start + 7.0)
        punchy_st = find_punchy_start_point(candidate_lead_words, max_search_sec=6.0)
        eval_start = punchy_st if (punchy_st > current_start and punchy_st + min_duration < video_duration) else current_start

        # Évaluation multi-cibles : extrait court prioritaire (18-28s sweet-spot) + extrait narratif standard
        target_windows = [
            (min(video_duration, eval_start + min(max_duration, max(min_duration, 24.0))), min_duration, min(max_duration, max(30.0, min_duration))),
        ]
        if max_duration > 35.0:
            target_windows.append((min(video_duration, eval_start + min(40.0, max_duration)), 25.0, max_duration))

        for target_end, sub_min, sub_max in target_windows:
            snapped_st, snapped_et = snap_short_boundaries(
                all_words=all_words,
                target_start=eval_start,
                target_end=target_end,
                language=lang,
                min_duration=sub_min,
                max_duration=sub_max
            )

            clip_dur = snapped_et - snapped_st
            if sub_min * 0.85 <= clip_dur <= sub_max * 1.15:
                clip_words = words_between(snapped_st, snapped_et)
                if not min_duration <= clip_dur <= max_duration:
                    continue
                if len(clip_words) >= 12:
                    # Élimination stricte des segments publicitaires et partenariats sponsor
                    clip_text_lower = " ".join(w["word"].lower() for w in clip_words)
                    sponsor_ad_phrases = [
                        "brought to you by", "sponsor", "sponsors", "forward from our sponsor",
                        "word from our sponsor", "mark.deals", "promo code", "discount code",
                        "start for free", "waking up", "thank you for listening", "thanks for listening",
                        "that is all for today", "that's all for today"
                    ]
                    if any(sp in clip_text_lower for sp in sponsor_ad_phrases):
                        continue

                    h_score = score_hook(clip_words)
                    s_score = score_substance(clip_words)

                    # Si score de substance négatif (bavardage creux) : éliminer immédiatement
                    if s_score < 0:
                        continue

                    # Évaluation selon le genre (Podcast vs Divertissement / Talk-Show)
                    if resolved_genre == "entertainment":
                        dev_score, _ = score_entertainment_dynamics(clip_words)
                    else:
                        dev_score, _ = score_bold_statement_development(clip_words)
                        if dev_score < -20.0:
                            continue

                    # Densité de mots (mots par minute)
                    wpm = (len(clip_words) / clip_dur) * 60.0
                    density_score = 10.0 if (120 <= wpm <= 220) else 5.0

                    # Bonus de rétention / concision : priorise la fenêtre 18s-28s (taux de complétion >80%)
                    if 18.0 <= clip_dur <= 28.0:
                        conciseness_bonus = 15.0
                    elif clip_dur <= 35.0:
                        conciseness_bonus = 10.0
                    elif clip_dur <= 42.0:
                        conciseness_bonus = 4.0
                    else:
                        conciseness_bonus = 0.0

                    total_score = h_score + s_score + dev_score + density_score + conciseness_bonus

                    if total_score >= 18.0:
                        title = generate_hook_title(clip_words, genre=resolved_genre)
                        candidates.append({
                            "start": snapped_st,
                            "end": snapped_et,
                            "duration": round(clip_dur, 2),
                            "score": round(total_score, 1),
                            "hook_title": title,
                            "sample_text": " ".join(w["word"] for w in clip_words[:12]) + "...",
                            "genre": resolved_genre,
                            "selection_method": "heuristic_candidate",
                            "requires_editorial_review": True,
                            "score_breakdown": {"hook": h_score, "substance": s_score, "development": dev_score,
                                                "density": density_score, "conciseness": conciseness_bonus}
                        })

    # Déduplication des candidats identiques (même start/end)
    unique_candidates = []
    seen_ranges = set()
    for c in candidates:
        key = (round(c["start"], 1), round(c["end"], 1))
        if key not in seen_ranges:
            seen_ranges.add(key)
            unique_candidates.append(c)
    candidates = unique_candidates

    # Tri par score de viralité décroissant
    candidates.sort(key=lambda x: x["score"], reverse=True)

    # Filtrage anti-chevauchement avec espacement éditorial (30s minimum)
    selected_clips: List[Dict[str, Any]] = []
    for cand in candidates:
        overlap = False
        for chosen in selected_clips:
            # Distance minimale entre deux extraits pour éviter les doublons thématiques
            if abs(cand["start"] - chosen["start"]) < 30.0:
                overlap = True
                break
            overlap_st = max(cand["start"], chosen["start"])
            overlap_et = min(cand["end"], chosen["end"])
            if overlap_et > overlap_st:
                overlap = True
                break
        if not overlap:
            selected_clips.append(cand)
            if len(selected_clips) >= max_clips:
                break

    # Rétablir l'ordre chronologique pour faciliter la publication
    selected_clips.sort(key=lambda x: x["start"])

    # Numérotation et assignation des slugs et légendes sociales
    topic_name = clean_topic_name(transcript_data.get("video_name", ""))
    for idx, clip in enumerate(selected_clips, start=1):
        clip["index"] = idx
        clip["slug"] = f"short_{idx:03d}"
        clip["caption"] = generate_social_caption(
            title=clip["hook_title"],
            text=clip.get("sample_text", ""),
            topic=topic_name,
            language=lang,
            genre=resolved_genre
        )

    return selected_clips
