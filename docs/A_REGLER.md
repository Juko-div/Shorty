# À régler, un point à la fois

Liste demandée par l'utilisateur le 31 décembre 2026, en passant le [chantier 23](chantiers/23-finir-le-montage.md) sur `main`. On prend les points un par un, avec son accord. Une branche seulement pour un gros sujet, les petites corrections vont directement sur `main` (demande de l'utilisateur, 1er janvier 2027). L'ordre est une proposition. Cocher ici quand c'est fait et vérifié.

## Fait

- [x] **1. Images de référence.** Les six clips témoins montrent les styles actuels, avec l'accord de l'utilisateur ([chantier 24](chantiers/24-menage-sous-titres.md)).
- [ ] **2. Essai complet, de zéro.** Une vidéo jamais montée, sans corriger les clips à la main. Noter le temps, les tokens et les défauts. Les derniers lots reprenaient tous les mêmes passages. Demande des crédits ElevenLabs : attendre l'accord et la vidéo.
- [x] **3. Consignes des agents et coût du choix des passages.** 62 000 tokens pour cinq clips, contre 167 000, mesuré une fois chacun. Curateur, monteur, runbook, titres : une consigne à un seul endroit.
- [ ] **4. Vitesse.** 6 min 50 pour cinq clips, contre 4 min 42 avant. La reconnaissance des visages prend 32 s. Le reste n'est pas expliqué. La batterie n'y est pour rien.
- [ ] **5. Relecture du code** par un agent qui n'a pas suivi le travail, comme le demande AGENTS.md.
- [x] **6. Agent monteur.** Lancé sur le lot 7 de Blind Dating avec le POV et les personnes privilégiées : 47 000 tokens.

## Défauts connus des clips, à faire maintenant

- [x] **7. Temps morts** au milieu d'un clip : un clip est un seul bloc continu. Demande de pouvoir retirer, ajouter et déplacer un passage. Fiche du [chantier 25](chantiers/25-clip-en-morceaux.md), terminé.
- [ ] **8. Textes de la source** en haut de l'image, encore coupés par le cadre.
- [ ] **9. Titre sur le chat d'un live**, quand un titre est demandé.
- [ ] **10. Personne de profil** pas toujours reconnue. Exemple : Clarus, clip 2 du lot Blind Dating, à 31 s.
- [ ] **11. Hauteur du titre** gardée par une retouche, même si le nouveau titre est plus grand.
- [ ] **12. Clip de Lacy** à refaire avec la version actuelle. Il est reconnu, mais son cadrage n'a pas été revérifié.
- [ ] **13. Son** des derniers clips : jamais écouté par l'agent.

## Outil

- [ ] **14. Mêmes bornes partout.** `render` ne pose pas le début et la fin comme une campagne.
- [x] **15. Panne d'ElevenLabs** : l'attente était de 2 minutes, trop court pour une longue vidéo. Elle suit maintenant la durée du son, 5 minutes au moins. `campaign run` signale une panne dans `transcription`. Testé avec une fausse panne, pas encore avec une vraie longue vidéo.
- [ ] **16. Contrôle qualité** : il ne voit ni visage coupé, ni éclair, ni texte coupé.
- [x] **17. Reprise d'un ancien lot** : un clip prêt est gardé tant que son passage, son titre et le profil du lot n'ont pas changé. `--refresh` les refait tous. Vérifié sans rendu sur cinq lots Blind Dating : 20 clips sur 25 gardés, 0 avant. Les 5 autres datent d'avant le choix des personnes.
- [ ] **24. Lots avec un ancien style** : les reprendre est refusé depuis le chantier 24, car leur profil enregistré demande un style retiré. Leurs clips restent intacts.
- [ ] **18. `clip board`** absent du serveur MCP.
- [ ] **19. Droits de l'assistant de l'application** : le filtre de `publish` est à tester.
- [ ] **20. Mode POV par `campaign run`** : couvert par des tests, pas encore par un vrai lot.

## Décisions de l'utilisateur

- [x] **21. Six campagnes en « simple »** : passées en `duo` au [chantier 24](chantiers/24-menage-sous-titres.md), avec les neuf autres profils qui demandaient un ancien style.
- [ ] **22. Formats avec marge et zoom arrière sur un fond** : maquette faite, capture d'écran attendue de l'utilisateur.
- [ ] **23. Branche `c8-sous-titres`** : un enregistrement jamais réuni (`1456792`, `duo` pour un jeu et une webcam en écran partagé). `duo` est maintenant le réglage par défaut. Vérifier s'il apporte encore quelque chose, puis la supprimer avec son dossier `shorty-c8`. `c13-application` est déjà entièrement dans `main`.

Écartés par l'utilisateur le 31 décembre 2026 : l'essai complet de zéro, la relecture par un agent extérieur, l'essai du monteur pour lui-même.

Détails des points 4 et 7 à 12 : [Plus tard](PLUS_TARD.md).
