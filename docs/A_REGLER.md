# À régler, un point à la fois

Liste demandée par l'utilisateur le 31 décembre 2026, en passant le [chantier 23](chantiers/23-finir-le-montage.md) sur `main`. On prend les points un par un, avec son accord, une branche par sujet. L'ordre est une proposition. Cocher ici quand c'est fait et vérifié.

## Avant un usage continu

- [ ] **1. Images de référence.** Six tests de `tests/test_render_references.py` échouent, donc `check.py full` aussi : ils comparent à l'ancien style. L'utilisateur a accepté les clips. Lui montrer l'ancien et le nouveau des six, puis les remplacer.
- [ ] **2. Essai complet, de zéro.** Une vidéo jamais montée, sans corriger les clips à la main. Noter le temps, les tokens et les défauts. Les derniers lots reprenaient tous les mêmes passages. Demande des crédits ElevenLabs : attendre l'accord et la vidéo.
- [ ] **3. Coût du choix des passages.** Environ 167 000 tokens pour cinq clips, mesuré une fois. La vue à lire fait 1 920 lignes, avec l'heure écrite deux fois.
- [ ] **4. Vitesse.** 6 min 50 pour cinq clips, contre 4 min 42 avant. La reconnaissance des visages prend 32 s. Le reste n'est pas expliqué. La batterie n'y est pour rien.
- [ ] **5. Relecture du code** par un agent qui n'a pas suivi le travail, comme le demande AGENTS.md.
- [ ] **6. Agent monteur.** Ses consignes connaissent le POV et les personnes privilégiées, mais il n'a pas encore été lancé avec elles.

## Défauts connus des clips

- [ ] **7. Temps morts** au milieu d'un clip : un clip est un seul bloc continu. Demande de pouvoir retirer, ajouter et déplacer un passage.
- [ ] **8. Textes de la source** en haut de l'image, encore coupés par le cadre.
- [ ] **9. Titre sur le chat d'un live**, quand un titre est demandé.
- [ ] **10. Personne de profil** pas toujours reconnue. Exemple : Clarus, clip 2 du lot Blind Dating, à 31 s.
- [ ] **11. Hauteur du titre** gardée par une retouche, même si le nouveau titre est plus grand.
- [ ] **12. Clip de Lacy** à refaire avec la version actuelle. Il est reconnu, mais son cadrage n'a pas été revérifié.
- [ ] **13. Son** des derniers clips : jamais écouté par l'agent.

## Outil

- [ ] **14. Mêmes bornes partout.** `render` ne pose pas le début et la fin comme une campagne.
- [ ] **15. Panne d'ElevenLabs** : le repli vers un autre service n'est dit que dans le journal.
- [ ] **16. Contrôle qualité** : il ne voit ni visage coupé, ni éclair, ni texte coupé.
- [ ] **17. Reprise d'un ancien lot** : elle peut refaire des clips déjà validés. À reproduire.
- [ ] **18. `clip board`** absent du serveur MCP.
- [ ] **19. Droits de l'assistant de l'application** : le filtre de `publish` est à tester.
- [ ] **20. Mode POV par `campaign run`** : couvert par des tests, pas encore par un vrai lot.

## Décisions de l'utilisateur

- [ ] **21. Six campagnes en « simple »** (BabyYsel, Hunter Vess, Vexssa, Caylus GTA 6, Gentle Monster, Hey Girls) : les passer en `duo` ? La police de « simple », Rubik, n'est pas sur ce PC.
- [ ] **22. Formats avec marge et zoom arrière sur un fond** : maquette faite, capture d'écran attendue de l'utilisateur.
- [ ] **23. Branche `c8-sous-titres`** : un enregistrement jamais réuni (`1456792`, `duo` pour un jeu et une webcam en écran partagé). `duo` est maintenant le réglage par défaut. Vérifier s'il apporte encore quelque chose, puis la supprimer avec son dossier `shorty-c8`. `c13-application` est déjà entièrement dans `main`.

Détails des points 11 et 14 à 19 : [Plus tard](PLUS_TARD.md).
