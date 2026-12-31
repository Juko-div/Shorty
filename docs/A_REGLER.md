# À régler, un point à la fois

Liste demandée par l'utilisateur le 31 décembre 2026, en passant le [chantier 23](chantiers/23-finir-le-montage.md) sur `main`. On prend les points un par un, avec son accord, une branche par sujet. L'ordre vient de lui. Cocher ici quand c'est fait et vérifié.

## Fait

- [x] **Consignes des agents et coût du choix des passages.** Curateur, monteur, runbook, titres : une consigne à un seul endroit, à jour. Voir le [chantier 23](chantiers/23-finir-le-montage.md).

## Défauts connus des clips, à faire maintenant

- [ ] **1. Temps morts** au milieu d'un clip : un clip est un seul bloc continu. Pouvoir retirer, ajouter et déplacer un passage.
- [ ] **2. Textes de la source** en haut de l'image, encore coupés par le cadre.
- [ ] **3. Personne de profil** pas toujours reconnue. Exemple : Clarus, clip 2 du lot Blind Dating, à 31 s.
- [ ] **4. Hauteur du titre** gardée par une retouche, même si le nouveau titre est plus grand.
- [ ] **5. Titre sur le chat d'un live**, quand un titre est demandé.

## Outil

- [ ] **6. Vitesse.** 6 min 50 pour cinq clips, contre 4 min 42 avant. La reconnaissance des visages prend 32 s, le reste n'est pas expliqué.
- [ ] **7. Mêmes bornes partout.** `render` ne pose pas le début et la fin comme une campagne.
- [ ] **8. Panne d'ElevenLabs** : le repli vers un autre service n'est dit que dans le journal.
- [ ] **9. Contrôle qualité** : il ne voit ni visage coupé, ni éclair, ni texte coupé.
- [ ] **10. Reprise d'un ancien lot** : elle peut refaire des clips déjà validés. À reproduire.
- [ ] **11. `clip board`** absent du serveur MCP.
- [ ] **12. Droits de l'assistant de l'application** : le filtre de `publish` est à tester.
- [ ] **13. Tests d'image.** `check.py full` garde six images témoins de l'ancien style, pour prévenir si le rendu change sans qu'on le veuille. À refaire avec le style accepté.

## Décisions de l'utilisateur

- [ ] **14. Six campagnes en « simple »** (BabyYsel, Hunter Vess, Vexssa, Caylus GTA 6, Gentle Monster, Hey Girls) : les passer en `duo` ? La police de « simple », Rubik, n'est pas sur ce PC.
- [ ] **15. Formats avec marge et zoom arrière sur un fond** : maquette faite, capture d'écran attendue.
- [ ] **16. Branche `c8-sous-titres`** : un enregistrement jamais réuni (`1456792`). Vérifier s'il sert encore, puis la supprimer avec son dossier.

Écartés par l'utilisateur le 31 décembre 2026 : l'essai complet de zéro, la relecture par un agent extérieur, l'essai du monteur pour lui-même.

Détails des points 4 et 7 à 12 : [Plus tard](PLUS_TARD.md).
