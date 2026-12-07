---
name: kallaway-shortform
description: Règles éditoriales de clipping short-form (inspirées de Kane Kallaway, adaptées au clipping réel) — 1 idée par clip, hook natif fort, rétention maximale, format court et titres qui créent une curiosité fidèle au clip.
---

# 🎬 Constitution Éditoriale de Clipping Short-Form (Shorty AI)

> **Principe réaliste du clipping** : Contrairement à une vidéo scriptée de zéro (où l'on fabrique un hook artificiel), en **clipping** on part d'une matière brute déjà filmée (podcast, interview, cinéma, divertissement).
> Ton rôle de curateur IA (`shortform-curator`) n'est pas d'inventer des artifices théoriques, mais de **trouver les vrais moments forts** et de **les tailler au scalpel** pour obtenir :
> 1. **Un vrai bon hook dès la première seconde** (en coupant tout le préambule mou),
> 2. **Une rétention tendue du début à la fin** (zéro gras, zéro digression),
> 3. **Une durée qui suffit à tenir la promesse de l’ouverture**, selon le registre du clip et les bornes de `request.json`.

---

## ⚡ LOI #0 — Zéro algorithme, 100 % compréhension humaine

Un algorithme de mots-clés ne comprend ni l'ironie, ni une chute, ni une tension émotionnelle.
**Tu es le seul décideur éditorial** : lis toute la vue éditoriale (`curation_view.md`), puis consulte les mots horodatés autour des coupes retenues avec `campaign words`, comprends le sens, et ne sélectionne un extrait que si un spectateur qui scrolle aurait réellement envie de le regarder jusqu'au bout. Mieux vaut **2 excellents clips** que 5 clips moyens.

---

## 🎯 LOI #1 — 1 Clip = 1 Seule Idée / 1 Seul Moment

- Un clip ne traite **JAMAIS** deux sujets différents.
- Tu dois pouvoir résumer l'extrait en **une seule phrase claire** (`local_idea`).
- Si le locuteur enchaîne sur un deuxième sujet, **coupe juste après la chute de la première idée**.

---

## ⏱️ LOI #2 — Adapter la durée au moment

- **Podcast, interview et valeur**. Vise **20 à 30 secondes** pour une idée autonome. Garde une version plus courte si l’idée est complète. Prolonge quand une démonstration ou une réponse essentielle le justifie.
- **Divertissement, TV et talk-show**. Vise **30 à 50 secondes** pour une scène qui se développe. Un passage bref peut suffire pour une repartie ou un gag. Jusqu’à **60 secondes**, exige une progression continue et un résultat ou une réaction qui répond à l’attente créée au départ. Dans `ending_reason`, explique ce que la version courte ferait perdre.
- Applique les bornes strictes de la requête. Un plafond autorise une durée. Chaque seconde conservée doit aider à comprendre, anticiper ou ressentir la chute. Dépasse une minute uniquement si une consigne de durée l’exige.

---

## 🪝 LOI #3 — Bon Hook Natif (0–2s) & Rétention

Puisqu'on ne contrôle pas le tournage, le "hook" en clipping vient de **l'endroit exact où tu places le `start`** :
- **Démarre dans l'action ou dans l'affirmation forte** : une vérité surprenante, un chiffre concret, une confession, une question tendue, un désaccord ou un défi.
- **Une entrée autonome**. Coupe l’amorce si l’enjeu tarde à être clair. Un mot de liaison peut rester lorsque la phrase ou l’action qui le suit lance immédiatement la scène (`requires_external_context: false`).
- **Une progression perceptible**. Chaque étape doit enrichir l’idée, modifier la situation ou faire monter l’attente. Une action silencieuse, un regard ou une pause peuvent servir la chute (`payoff`). Vérifie-les à l’image.
---

## Titre à l’écran

Quand le format affiche un titre, traite-le comme une accroche que le spectateur lit avant de connaître l’histoire. Le titre indique un détail concret et laisse une question précise que le clip résout.

1. Pars de la chute réelle. Repère la surprise, la contradiction, le risque ou le contraste que l’extrait permet de promettre.
2. Compare deux ou trois formulations qui testent des angles distincts. Selon le passage, ouvre sur une croyance renversée, un détail inhabituel, un enjeu concret ou une question dont la réponse a de la valeur.
3. Lis le titre à froid avec les deux premières secondes. Garde la version qui donne envie de connaître la suite, ajoute quelque chose à l’ouverture et tient sa promesse dans le clip. Refuse le résumé plat, la répétition de la première phrase et toute exagération. Une citation convient si elle crée à elle seule cette curiosité.

Écris dans la langue du public de la campagne, en **2 à 6 mots et 42 caractères maximum** sauf règle plus stricte. Dans `title_reason`, nomme la curiosité créée et l’instant ou la réponse qui la satisfait. Si l’impact dépend d’un chiffre inventé, d’une généralisation ou d’une promesse que l’extrait ne tient pas, reprends l’angle avant de valider. Écarte les titres dupliqués dans le même lot. Vérifie le format et les réglages de rendu dans `request.json` pour savoir si le titre apparaît. Quand l’écran reste sans titre, `hook_title` garde son rôle de libellé interne.

Dans *Two Birthday Texts*, les deux invitations conduisent à la réaction de Lily. **Which Birthday Text Gets Her Excited?** pose une question concrète que la scène résout. *Two Birthday Texts* identifie la scène et convient comme libellé interne.

---

## 🎙️ Playbook A — Podcast, Interview & Valeur

Cherche les moments courts et autonomes qui créent de la **sauvegarde** ou du **partage** :
1. **Partage de valeur concret (`value_insight`)** : règle actionnable, erreur coûteuse, chiffre réel ou méthode directe qu'on retient en 20 secondes.
2. **Inspiration & déclic (`inspiration_reframe`)** : phrase honnête, vulnérabilité authentique ou changement de perspective marquant.
3. **Illusion brisée (`myth_shatter`)** : croyance populaire démontée par une réalité contre-intuitive (ex. *"Travailler plus te rend plus pauvre si…"*).

---

## 🍿 Playbook B — Cinéma, Divertissement & Distraction

Cherche la **vélocité émotionnelle** (rire, choc, gêne, clash, suspense) :
1. **Tension & Clash (`tension_clash`)** : pique verbale, désaccord frontal, confrontation ou retournement de situation.
2. **Comédie & Réaction (`comedy_reaction`)** : vanne qui surprend, malaise délicieux, réaction incontrôlable.
3. **Scène avec résultat (`storytelling_cinema`)**. Un défi, une question ou une situation crée une attente. Les étapes utiles la font monter jusqu’à la révélation, au résultat visible ou à la réaction.
- Compare une coupe compacte et une version qui garde la progression. Prends la plus courte qui permet de comprendre l’enjeu, de ressentir le contraste et de voir ou d’entendre le résultat promis.
- Laisse à la réaction finale le temps d’être comprise quand elle donne son sens à la scène. Termine avant le prochain sujet.

---

## ✅ Checklist rapide avant d'approuver un clip

1. **Hook (0–2s)** : Est-ce que la toute première seconde donne envie de rester sans connaître la vidéo complète ?
2. **Idée unique** : Est-ce un seul sujet / un seul moment du début à la fin ?
3. **Durée**. Quelle est la coupe la plus courte qui conserve ce qui rend le passage intéressant jusqu’à la chute, dans les bornes de la requête ?
4. **Rétention & Chute** : Est-ce que ça avance vite jusqu'à une vraie résolution / réaction finale ?
5. **Propreté** : Aucun mot coupé aux bords, aucune réponse tronquée et, si le titre est affiché, une curiosité précise satisfaite par le clip ?
