# Feuille de route

**Destination** : un moteur de montage vidéo qu'une IA pilote. Elle écrit un montage, le moteur le rend, elle regarde le résultat et corrige. On y ajoute des styles, des sons et des effets sans toucher au reste.

Un seul chantier à la fois, dans l'ordre. L'ordre et le périmètre ne changent que sur décision de l'utilisateur.

| # | Chantier | Preuve que c'est fini | État |
|---|---|---|---|
| 0 | [Cadre de travail](chantiers/00-cadre.md) | Un agent neuf retrouve seul où on en est | Terminé |
| 1 | [Réparer les défauts de l'audit](chantiers/01-reparer.md) | Un test par défaut, qui échouait avant et passe après | Terminé |
| 2 | [Protéger le rendu actuel](chantiers/02-proteger-le-rendu.md), Kinetic compris | Un changement involontaire du rendu fait échouer un test | Terminé |
| 3 | [Découper le rendu autour du montage](chantiers/03-decouper-le-rendu.md) : son, habillage, sous-titres, cadrage | Même rendu qu'avant, ancien code supprimé | Terminé |
| 4 | [Ancres sur les mots et catalogue lisible par l'IA](chantiers/04-ancres-et-catalogue.md) | Déplacer une coupe déplace les effets avec elle | Terminé |
| 5 | [Boucle de l'IA : modifier, voir, corriger](chantiers/05-boucle-de-l-ia.md) | Un titre de campagne corrigé sans relancer l'analyse | Terminé |
| 6 | [SFX sur un mot, puis couleur](chantiers/06-sfx-et-couleur.md) | Chaque effet ajouté sans toucher au reste du moteur | Terminé |
| 7 | [Un seul moteur : retirer Shorty 3, livrer une campagne](chantiers/07-moteur-unique.md) | Une vraie campagne livrée et validée par l'utilisateur | Terminé |
| 8 | [Sous-titres avancés et effets de texte](chantiers/08-sous-titres-avances.md) | Un nouveau style tient dans un fichier, et l'utilisateur choisit ceux qu'il garde | À faire |
| 9 | Étalonnage avancé et LUT | À écrire dans sa fiche | À faire |
| 10 | SFX : trouver, placer et fondre les sons | L'utilisateur valide à l'écoute | À faire |
| 11 | [B-roll](chantiers/11-b-roll.md), puis motion graphics | Un B-roll ajouté en une commande, regardé par l'utilisateur | À valider |
| 12 | [Contenu : accroche, rétention, règles de campagne](chantiers/12-contenu-et-retention.md) | Les clips d'une vraie campagne, relus et validés par l'utilisateur | À faire |
| 13 | [L'application Shorty](chantiers/13-application.md) | Une vraie campagne faite depuis l'application | À faire |
| 15 | [Publier une campagne et récupérer les liens](chantiers/15-publication.md) | Une vraie campagne programmée et ses liens relevés | À faire |
| 16 | [Nettoyer le code et accélérer le démarrage](chantiers/16-nettoyage.md) | Commandes environ trois fois plus rapides à démarrer, clips identiques | À faire |
| 17 | [Musique sous la voix](chantiers/17-musique.md) | L'utilisateur valide deux clips à l'écoute | À faire |
| 18 | [La page Montage](chantiers/18-montage.md) | Un vrai clip réglé dans la page, rendu à l'identique par Shorty | À faire |
| 19 | [Soumettre les liens sur Content Rewards](chantiers/19-soumission-automatique.md) | Trois vrais posts soumis de suite sans intervention | À faire |
| 20 | [Piloter les posts depuis l'application](chantiers/20-piloter-les-posts.md) | Un vrai clip publié par l'utilisateur depuis la page | Terminé |
| 21 | [Shorty cadre seul, et l'agent retouche une zone](chantiers/21-un-seul-cadreur.md) | Les mêmes extraits, mieux cadrés qu'aujourd'hui, et cinq consignes de l'utilisateur faites chacune en une commande | À faire |
| 22 | [Du volume et de la qualité : Shorty voit et monte, l'agent choisit](chantiers/22-montage-sans-bricolage.md) | Dix clips d'une vidéo, validés, sans script à côté | À faire |
| 23 | [Finir le montage : un seul parcours, un code propre](chantiers/23-finir-le-montage.md) | Les cinq clips du test refaits sans les défauts notés | À faire |
| 24 | [Garder seulement les sous-titres actuels](chantiers/24-menage-sous-titres.md) | Les 13 styles identiques, plus aucun ancien nom dans l'outil | Terminé |
| 25 | [Un clip en plusieurs morceaux](chantiers/25-clip-en-morceaux.md) | Un passage retiré, ajouté ou déplacé en une commande, et l'utilisateur valide les clips | Terminé |

Chantiers 0 à 7 : réarchitecture, terminée le 23 décembre 2026. Chantiers 8 à 11 : ordre donné par l'utilisateur le même jour, après la [critique complète](archives/CRITIQUE_DECEMBRE_2026.md). Le 24 décembre 2026, l'utilisateur a mis les sons de côté et demandé l'étape A du chantier 12 tout de suite. Elle est codée, il reste à l'essayer sur une vraie campagne.

Chantier 13 : fiche validée le 24 décembre 2026. Fait en partie sur la branche `c13-application`, réunie au moteur le 26 décembre 2026 à la demande de l'utilisateur. Sa place dans l'ordre reste à décider.

Chantier 14 : [zones de crop](chantiers/14-zones-de-crop.md), demandé le 25 décembre 2026 et codé. L'utilisateur n'a pas encore jugé les clips.

Chantier 15 : demandé le 26 décembre 2026. L'utilisateur met le chantier 8 en pause pour le faire passer devant. Le chantier 8 est commencé, sa fiche reste validée, et il reprend ensuite.

Chantier 16 : demandé le 28 décembre 2026 après un audit du code. Fiche validée le même jour. L'utilisateur le place juste après le chantier 15. Le chantier 8 reprend donc après le 16.

Chantiers 17 et 18 : demandés le 28 décembre 2026, fiches écrites le même jour. Le 18 a besoin du 17. Leur place dans l'ordre reste à décider par l'utilisateur.

Chantier 19 : demandé le 28 décembre 2026, fiche validée le même jour. L'utilisateur le place juste après le 15, donc avant le 16. Son essai de connexion (étape 0) se fait dès maintenant.

Chantier 20 : demandé et validé le 29 décembre 2026. L'utilisateur le fait passer devant le 15, dont il reste des preuves à réunir, et devant la suite du 19. Clos le même jour avec son accord. Le 19, déjà validé, reprend à son étape 2.

Chantier 23 : mis sur `main` le 31 décembre 2026 à la demande de l'utilisateur, avant sa clôture. Ce qui reste est dans [À régler](A_REGLER.md), un point à la fois.

## Où trouver le reste

- **Ce qui reste à faire maintenant** : [À régler, un point à la fois](A_REGLER.md).
- **Pourquoi ce plan** : [audit et architecture visée](archives/PROPOSITION_REARCHITECTURE.md). En cas d'écart sur l'ordre, cette page fait foi.
- **Comment on travaille** : section « Travailler sur le moteur » de [AGENTS.md](../AGENTS.md).
- **Idées mises de côté** : [Plus tard](PLUS_TARD.md).
- **Modèle de fiche** : [chantiers/MODELE.md](chantiers/MODELE.md).
