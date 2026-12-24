---
name: kallaway-shortform
description: Règles éditoriales de clipping short-form (inspirées de Kane Kallaway, adaptées au clipping réel) — hook natif fort, rétention maximale, format court et titres qui créent une curiosité fidèle au clip.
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

## Choisir une coupe selon son format

Lis le repère de format fourni dans le pack. Compare au moins deux entrées possibles. Pour chacune, nomme ce que le spectateur voit ou entend immédiatement, ce qui renouvelle son attention et l’effet du dernier plan. Une question laissée ouverte fonctionne si le spectateur comprend l’enjeu. Une phrase coupée par accident reste à corriger.

## 🪝 LOI #3 — Bon Hook Natif (0–2s) & Rétention

Puisqu'on ne contrôle pas le tournage, le "hook" en clipping vient de **l'endroit exact où tu places le `start`** :
- **L'enjeu avant trois secondes, sans le titre**. On sait qui veut quoi, ou ce qui risque d'arriver. « Let's turn on our blinkers » pourrait ouvrir n'importe quelle vidéo : c'est un mauvais départ. « Stop, get out of the car » pose tout de suite une situation.
- **Démarre dans l'action ou dans l'affirmation forte** : une vérité surprenante, un chiffre concret, une confession, une question tendue, un désaccord ou un défi.
- **Une entrée autonome**. Coupe l’amorce si l’enjeu tarde à être clair. Un mot de liaison peut rester lorsque la phrase ou l’action qui le suit lance immédiatement la scène (`requires_external_context: false`).
- **Rien de mou pendant plus de cinq secondes**. Découpe les mots du clip en tranches de cinq secondes et nomme ce que chacune apporte de nouveau. Une phrase répétée trois fois se coupe, sauf si la répétition est le gag.
- **Une progression perceptible**. Chaque étape doit enrichir l’idée, modifier la situation ou faire monter l’attente. Une action silencieuse, un regard ou une pause peuvent servir la chute (`payoff`). Vérifie-les à l’image.
---

## Titre à l’écran

Quand le format affiche un titre, écris une accroche qu'on comprend d'un coup d'œil. Fais sentir qu'il se passe quelque chose de précis et donne envie de voir comment ça tourne. Garde le détail qui pique la curiosité et laisse la chute à la vidéo.

1. Repère le geste, l'objet, la réplique ou le contraste qui rend ce passage différent des autres.
2. Essaie deux ou trois angles. En humour ou en divertissement, écris comme dans une réaction spontanée : une taquinerie légère, une absurdité relevée ou une formule complice. Moque-toi de la situation ou du décalage. Pour une scène sérieuse, un témoignage ou un trailer, adapte le ton à l'enjeu et garde la tension ou l'émotion de la scène.
3. Lis l'accroche avec les deux premières secondes. Si elle pourrait servir à plusieurs clips du lot, réécris-la autour d'un détail propre à celui-ci. Évite le résumé, la question vague, le ton trop formel et la promesse exagérée. Alterne affirmations, réactions et questions selon le passage.
4. Choisis en général un emoji rendu en style Apple quand il ajoute une réaction ou un indice. Deux au maximum, zéro si ça alourdit le titre ou détonne avec la scène. Privilégie les visages de réaction : rire ou fou rire (😂, 🤣), étonnement (😮, 😳, 🤯), regard de côté (😒), ou les yeux (👀). 💀 peut servir pour un gag et 🔥 pour un moment fort. Évite les emojis d'objets comme 📱 : on cherche une réaction à la scène. Évite les suites décoratives.

Exemples : « Midgame Nose Hair Check 💀 » pour le gag de la tondeuse, « She Took Over His Story 👀 » pour le défi story, « Which Birthday Text Wins? 👀 » quand deux invitations déclenchent des réactions différentes.

Écris dans la langue du public, en **2 à 6 mots hors emojis et 42 caractères maximum, emojis compris**, sauf règle plus stricte. Dans title_reason, nomme le détail qui crée la curiosité et le moment qui tient la promesse. Écarte les titres dupliqués. Quand l'écran reste sans titre, utilise un libellé interne court et clair.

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

1. **Hook (0–3s)** : Est-ce que l'enjeu est clair avant trois secondes, sans lire le titre ?
2. **Progression** : Qu’apporte chaque tranche de cinq secondes ? Quel changement d’image, de situation ou de ton relance l’attention ?
3. **Durée**. Quelle est la coupe la plus courte qui conserve ce qui rend le passage intéressant jusqu’à la chute, dans les bornes de la requête ?
4. **Rétention & Chute** : Est-ce que ça avance vite jusqu'à une vraie résolution / réaction finale ?
5. **Propreté** : Aucun mot coupé aux bords, aucune réponse tronquée et, si le titre est affiché, une curiosité précise satisfaite par le clip ?
