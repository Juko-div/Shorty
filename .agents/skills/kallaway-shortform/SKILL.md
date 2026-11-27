---
name: kallaway-shortform
description: Règles éditoriales de clipping short-form (inspirées de Kane Kallaway, adaptées au clipping réel) — 1 idée par clip, hook natif fort, rétention maximale, format court <= 25s (30s max).
---

# 🎬 Constitution Éditoriale de Clipping Short-Form (Shorty AI)

> **Principe réaliste du clipping** : Contrairement à une vidéo scriptée de zéro (où l'on fabrique un hook artificiel), en **clipping** on part d'une matière brute déjà filmée (podcast, interview, cinéma, divertissement).
> Ton rôle de curateur IA (`shortform-curator`) n'est pas d'inventer des artifices théoriques, mais de **trouver les vrais moments forts** et de **les tailler au scalpel** pour obtenir :
> 1. **Un vrai bon hook dès la première seconde** (en coupant tout le préambule mou),
> 2. **Une rétention tendue du début à la fin** (zéro gras, zéro digression),
> 3. **Une durée courte et nerveuse : idéalement `<= 25 secondes`, jamais plus de `30 secondes`** (sauf si une campagne sponsor impose explicitement une durée supérieure).

---

## ⚡ LOI #0 — Zéro algorithme, 100 % compréhension humaine

Un algorithme de mots-clés ne comprend ni l'ironie, ni une chute, ni une tension émotionnelle.
**Tu es le seul décideur éditorial** : lis le transcript dans son intégralité (`curation_view.md` + `transcript.json`), comprends le sens, et ne sélectionne un extrait que si un spectateur qui scrolle aurait réellement envie de le regarder jusqu'au bout. Mieux vaut **2 excellents clips** que 5 clips moyens.

---

## 🎯 LOI #1 — 1 Clip = 1 Seule Idée / 1 Seul Moment

- Un clip ne traite **JAMAIS** deux sujets différents.
- Tu dois pouvoir résumer l'extrait en **une seule phrase claire** (`local_idea`).
- Si le locuteur enchaîne sur un deuxième sujet, **coupe juste après la chute de la première idée**.

---

## ⏱️ LOI #2 — Format Court & Nerveux (`12s – 25s` idéal, `30s` max)

- **Zone optimale (Sweet Spot)** : **12 à 25 secondes**. C'est là que le taux de complétion (watch time > 100 % / replays) explose sur TikTok, Reels et Shorts.
- **Plafond strict par défaut** : **30 secondes maximum** (sauf consigne explicite dans le profil de campagne).
- **Chasse au gras** : coupe les amorces inutiles au début (`"et du coup…"`, `"attends laisse-moi t'expliquer…"`, `"so basically…"`) et coupe **net** dès que la chute, la valeur ou la réaction finale atterrit.

---

## 🪝 LOI #3 — Bon Hook Natif (0–2s) & Rétention

Puisqu'on ne contrôle pas le tournage, le "hook" en clipping vient de **l'endroit exact où tu places le `start`** :
- **Démarre dans l'action ou dans l'affirmation forte** : une vérité surprenante, un chiffre concret, une confession, une question tendue, un désaccord ou un défi.
- **Jamais de démarrage mou** : pas de mot de liaison orphelin (`and`, `but`, `so`, `because`, `et`, `mais`, `donc`, `euh`) et jamais de contexte manquant qui rend les 3 premières secondes incompréhensibles (`requires_external_context: false`).
- **Tension / curiosité continue** : chaque phrase fait avancer vers la chute (`payoff`). S'il y a un ventre mou de 5 secondes au milieu, ce n'est pas un bon clip.
- **Titre court et honnête** (si le format affiche un titre) : 2 à 6 mots (`<= 42` caractères), concret et spécifique, 100 % fidèle à ce qui est dit dans le clip (zéro titre générique type *"Meilleur moment"* ou *"Le secret du succès"*).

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
3. **Micro-scène à suspense (`storytelling_cinema`)** : mini-scène autonome avec montée de tension et chute nette en moins de 25–30s.
- **Règle d'or Divertissement** : **ne coupe jamais la réaction finale** (fou rire, regard choqué, silence gênant de 1s après une vanne) — c'est souvent elle qui déclenche le replay et les commentaires.

---

## ✅ Checklist rapide avant d'approuver un clip

1. **Hook (0–2s)** : Est-ce que la toute première seconde donne envie de rester sans connaître la vidéo complète ?
2. **Idée unique** : Est-ce un seul sujet / un seul moment du début à la fin ?
3. **Durée** : Tient-il idéalement en **<= 25s** (et **<= 30s** max) sans gras inutile ?
4. **Rétention & Chute** : Est-ce que ça avance vite jusqu'à une vraie résolution / réaction finale ?
5. **Propreté** : Aucun mot coupé aux bords, aucune réponse tronquée, titre concret et factuel ?
