# Chantier 5 · Boucle de l'IA : modifier, voir, corriger

Validée par l'utilisateur le : 23 décembre 2026, dans la conversation (« OUI je vailide A »).

## But

Corriger un clip déjà rendu en changeant seulement ce qui ne va pas : un titre, un mot des sous-titres, un son, la coupe. Aujourd'hui, il faut relancer tout le clip, analyse des visages comprise, car ses décisions ne sont pas gardées après le rendu.

## Périmètre

| Étape | Contenu |
|---|---|
| 1 · Garder | Chaque clip rendu garde son montage dans `.manifests/`, à côté de son manifeste. Le titre y est écrit en texte : aujourd'hui, seule une image temporaire existe |
| 2 · Lire | Une commande montre à l'IA le montage d'un clip : mots, effets, réglages |
| 3 · Modifier | Une commande applique des corrections : changer le titre, corriger le texte d'un mot, régler, ajouter ou retirer un effet, déplacer la coupe. Tout est vérifié avant le rendu |
| 4 · Voir | Un aperçu rapide avant le rendu complet : quelques images aux moments touchés, ou un court extrait |
| 5 · Rendre | La correction crée une nouvelle version. L'ancien clip n'est jamais écrasé, et relancer la campagne n'efface pas la correction |
| 6 · MCP | Les mêmes actions en outils MCP, avec les mêmes réponses et les mêmes codes d'erreur |

- **Clips rendus avant ce chantier** : ils n'ont pas de montage. La commande le dit et indique comment les rendre à nouveau.
- **Fichier source déplacé ou modifié** : refus clair. Un clip n'est jamais corrigé avec une autre vidéo.
- Fichiers : `tools/cutter.py`, `tools/clip_files.py`, `tools/render.py`, `tools/manifest.py`, `tools/engine/`, `tools/cli.py`, une commande dans `tools/commands/`, `tools/shorty3_mcp.py`, `RUNBOOK.md`.

## Choix de l'utilisateur

Choix A, validé avec la fiche.

Que faire quand une correction rallonge un clip vers un passage jamais analysé ? Ce point n'était pas prévu, il a été découvert au chantier 4.

| Choix | Effet |
|---|---|
| **A · Analyser seulement le morceau ajouté** (conseillé) | Le cadrage déjà choisi ne change pas. Quelques secondes d'analyse, seulement quand on rallonge |
| B · Analyser plus large dès le premier rendu | Rallonger est immédiat, mais chaque clip est plus long à préparer, et le cadrage actuel pourrait changer |
| C · Garder le refus | Rien à construire. Il faut refaire le clip pour le rallonger |

## On ne touche pas

- L'image et le son des clips rendus sans correction.
- Les commandes, les options et les fichiers JSON existants.
- Aucun nouvel effet : chantier 6. Le son sur un mot choisi y sera présenté avec ses commandes.
- `campaign_project.py`, `duo_revision.py` et les projets Shorty 3 : chantier 7.

## Preuve attendue

- [ ] Le titre d'un vrai clip de campagne est corrigé sans relancer aucun détecteur. Temps mesuré avant et après.
- [ ] Hors de la zone du titre, l'image corrigée est la même que l'ancienne, et le son aussi.
- [ ] Mot corrigé, effet retiré, coupe déplacée : un test pour chacun.
- [ ] L'ancien clip existe toujours, et relancer la campagne garde la correction.
- [ ] Source modifiée, clip sans montage, correction impossible : un test pour chacun, avec son code d'erreur.
- [ ] Le choix retenu pour rallonger un clip a son test sur une vraie vidéo avec visages.
- [ ] Un agent sans contexte corrige un clip avec les seules commandes et leur aide.
- [ ] Les 186 combinaisons et les huit clips de référence passent, sans remplacer un clip.
- [ ] L'utilisateur regarde un clip avant et après correction.
- [ ] `check.py full` réussi.

## Résultats

En cours.
