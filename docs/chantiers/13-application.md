# Chantier 13 · L'application Shorty

Validée par l'utilisateur le : 24 décembre 2026 (« je valide »). Travail sur la branche `c13-application`, fusionnée ensuite.

Demandé par l'utilisateur le 24 décembre 2026. Il a validé la direction visuelle de la maquette le même jour (« ça me va carrément »). La maquette est dans `output/maquette_studio/`, hors de git.

## But

Shorty devient une application de bureau. On y parle à une IA qui monte les clips, on y regarde les sorties, et on y parcourt toutes les ressources avec de vrais aperçus.

La galerie et la bibliothèque passent en premier : c'est ce qui compte le plus pour l'utilisateur.

## État de départ

Vérifié sur ce PC le 24 décembre 2026.

- Rust 1.95, les outils de compilation Microsoft et WebView2 sont installés. `claude` 2.1.355 et `codex` 0.177.3 aussi.
- `shorty.py` met 5 à 7 s à démarrer, à chaque commande. Charger seulement les styles et les cadres prend 0,55 s.
- Les styles animés de `tools/caption_styles/` écrivent un fichier de sous-titres ASS. `clip show`, `clip preview` et `clip edit` existent déjà pour lire, vérifier et corriger un clip.
- `effects`, `sounds`, `templates` et `list` répondent en JSON. Aucune commande ne liste les sorties avec leur titre, ni les polices, les LUT et les musiques.
- Fluidité de la maquette, dans le volet de Claude, PC déjà chargé, trois défilements de 3 s : 40 à 60 images par seconde pour la galerie, 28 à 49 pour Polices.

## Choix technique

| Piste | Pour | Contre |
|---|---|---|
| **Tauri (proposé)** | Reprend la maquette et GSAP. Utilise le WebView2 de Windows, donc une petite application | Un peu de Rust pour la fenêtre et les processus |
| Electron | Tout en JavaScript | Embarque un navigateur entier, lourd avec 8 Go de RAM |
| GPUI, piste de la [vision Studio](../STUDIO.md) | Le plus léger | Pas de GSAP. Toute l'interface serait à réécrire |

**L'IA** : l'application lance la commande `claude` déjà installée, avec le compte de l'utilisateur, et affiche ses étapes. Aucune clé à saisir dans l'application. Codex pourra venir ensuite par le même point d'entrée. Les conditions d'usage du compte sont à vérifier avant de distribuer l'application à d'autres personnes.

**Les ressources** : un petit processus Python reste ouvert et répond à l'application, pour ne pas payer 5 s à chaque clic. Le catalogue vient du code de Shorty. Ajouter un style, un son ou une police dans Shorty l'ajoute dans l'application, sans autre fichier à modifier.

## Périmètre

| Étape | Contenu | L'utilisateur peut |
|---|---|---|
| 0 · Essai | Une fenêtre Tauri avec la galerie de la maquette. Un vrai fichier ASS de Shorty affiché dans la page, avec une phrase tapée | Dire si c'est fluide. Sinon, on revoit le choix technique avant d'aller plus loin |
| 1 · Galerie | Toutes les sorties réelles, par campagne, avec versions corrigées, lecture, légende à copier, dossier à ouvrir. Un nouveau clip apparaît seul | Retrouver et regarder tous ses clips |
| 2 · Bibliothèque | Sous-titres, polices, couleurs, cadres, sons, musiques. Aperçus tirés du moteur, gardés en cache | Choisir ses ressources en les voyant |
| 3 · Chat | Conversation avec l'IA, étapes visibles, bouton arrêter, clips affichés dans la réponse, conversations retrouvées après fermeture | Lancer une campagne sans terminal |
| 4 · Retouche | Demander un changement depuis un clip ouvert. L'IA passe par `clip edit`, l'ancienne version reste | Corriger un clip en parlant |

Chaque étape est montrée à l'utilisateur avant la suivante. L'application vit dans un nouveau dossier `app/`. Côté Python, un seul nouveau module fournit le catalogue et les sorties.

## On ne touche pas

- Le rendu, les styles, les sons et les commandes actuelles.
- Les vidéos : l'application ne supprime et ne remplace jamais un fichier.
- L'édition à la main (pistes, poignées, titre à la souris) : plus tard, à la demande de l'utilisateur.
- La publication sur les réseaux.

## Règles de sécurité

- L'IA ne peut lancer que les commandes de Shorty et ne peut écrire que dans les dossiers de travail. Toute autre action demande l'accord de l'utilisateur dans l'application.
- L'application ne lit que les dossiers de Shorty. Rien n'est envoyé en ligne, sauf la conversation avec l'IA.
- Elle a son propre réglage pour les animations, actives par défaut, car elles sont coupées dans le Windows de l'utilisateur.

## Preuve attendue

- [x] Étape 0 : fenêtre ouverte en moins de 3 s, défilement de la galerie à 50 images par seconde au moins, mémoire totale mesurée et annoncée (processus WebView2 et Python compris). Trois essais, PC au repos.
- [ ] Étape 0 : la même phrase dans le même style, image de l'application et image rendue par Shorty côte à côte, jugées identiques par l'utilisateur.
- [x] Étape 1 : le nombre de clips affichés est égal au nombre de clips trouvés sur le disque par un test.
- [ ] Étape 2 : un style ajouté dans `tools/caption_styles/` apparaît dans l'application sans autre changement.
- [ ] Étape 3 : une vraie campagne lancée depuis le chat donne des clips visibles dans la galerie. Une commande hors de Shorty est bloquée et demande l'accord.
- [ ] Étape 4 : un titre corrigé en parlant, l'ancienne version toujours présente.
- [ ] `scripts/check.py full` réussit, et les tests de rendu donnent les mêmes images qu'avant.
- [ ] L'utilisateur utilise l'application pour une campagne et dit ce qu'il garde.

## Non vérifié à ce jour

- L'étape 1 est faite, l'utilisateur ne l'a pas encore jugée.

- La façon de demander l'accord de l'utilisateur quand `claude` est piloté par l'application.

## Résultats

### Étape 0, le 25 décembre 2026

Une fenêtre Tauri 2.13.1 affiche la galerie de la maquette et de vrais sous-titres de Shorty. L'exécutable pèse 8,5 Mo. Les clips et le chat sont encore ceux de la maquette.

| Mesure | Résultat | Conditions |
|---|---|---|
| Ouverture jusqu'à la galerie | 1,84, 1,74 et 1,78 s | Trois essais de suite, processeur entre 1 et 14 % |
| Ouverture, PC chargé ou premier lancement | jusqu'à 4,4 s | Processeur à 76 % |
| Défilement de la galerie | 60, 60 et 60 images par seconde | Trois passages de 3 s, 24 clips, fenêtre de 1360 × 779 |
| Défilement de Sous-titres et Polices | 60 images par seconde | Deux passages de 3 s chacun |
| Mémoire, galerie ouverte | 513 Mo en RAM, dont 256 Mo propres à l'application | WebView2 et Python compris. La somme compte plusieurs fois les parties partagées |
| Mémoire après trois pages | 595 Mo en RAM, dont 382 Mo propres | Idem |

**Sous-titres** : `tools/app_service.py` écrit le fichier ASS avec le code de Shorty, libass (JASSUB 2.5.39) le dessine dans la page. Comparés à FFmpeg sur une vidéo BT.709, au même instant, les dix styles diffèrent en moyenne de 0,31 sur 255 au plus. Une phrase, un instant par style. L'animation tourne à 60 images par seconde, un style à la fois.

**Limites connues**

- Une lettre absente de la police du style vient d'une police de secours différente de celle de FFmpeg. Cela ne concerne qu'Escalier, avec les accents.
- L'aperçu ne sait pas où est la personne sur l'image de fond : certains styles passent sur le visage, alors que le rendu les déplace. À faire à l'étape 2.
- Les clips, les couleurs, les cadres et les sons viennent encore de la maquette. L'étape 1 puis l'étape 2 les remplacent.

**Remarques de l'utilisateur, le 25 décembre 2026** : trop de mémoire, fond sombre à revoir, menu sans structure, bouton pour un nouveau montage, barre rouge des sons à remplacer, galerie à jour toute seule. Tout est repris à l'étape 1.

**Lecture des fichiers** : `config.py` est refusé (403), aussi par `assets/../config.py`. Fermer la fenêtre arrête le processus Python.

### Étape 1, le 25 décembre 2026

**Galerie** : 92 clips, 102 fichiers avec les versions corrigées, dont 47 clips de campagne et 45 essais. Sur le disque : 199 vidéos, dont 105 fichiers uniques hors bancs d'essai, maquette, sources et dossiers cachés. Les 3 derniers sont des extraits de relecture d'une campagne. `tests/test_app_service.py` compare la liste et le dossier.

- Seules de petites images sont affichées. Elles sont préparées une fois, dans `temp/app` (1,8 Mo pour 102 vidéos). La vidéo se charge quand on ouvre un clip.
- Le dossier est surveillé, sans lecture répétée. Dans un dossier d'essai : nouveau clip affiché avec son image en 3,1 s, version corrigée en 0,4 s, clip retiré en 1,4 s. Un essai de chaque.
- « Ouvrir le dossier » ouvre le dossier du clip dans l’Explorateur. La sélection du fichier est non vérifiée. Un fichier hors de `output/` est refusé.

**Mémoire**, WebView2 et Python compris, un essai par mesure, PC utilisé à côté :

| Moment | RAM | Propre à l'application |
|---|---|---|
| Fenêtre vide, sans aucune page | 443 à 454 Mo | 184 à 189 Mo |
| Galerie | 479 à 492 Mo | 226 à 231 Mo |
| Après 7 clips regardés | 641 Mo | 371 Mo |
| Sous-titres, puis retour à la galerie | 721, puis 674 Mo | 455, puis 341 Mo |
| Fenêtre réduite depuis 80 s | 135 Mo | 161 Mo |

Le moteur web de Windows prend l'essentiel. La page, ses images et ses animations ajoutent environ 40 Mo. L'application rend donc la mémoire dès qu'elle le peut : vidéo retirée à la fermeture, moteur de sous-titres fermé en quittant sa page, Python arrêté après une minute sans demande, niveau bas de WebView2 quand la fenêtre n'est pas devant.

Avec les vrais clips : 60 images par seconde dans la galerie, Sous-titres et Polices (passages de 3 s). Ouverture en 2,6 s, un essai, processeur à 20 %.

**Compte pour l'IA**, lu dans la documentation officielle le 25 décembre 2026 : une application ne peut pas proposer sa propre connexion Claude.ai, ni garder les identifiants. Elle peut lancer le programme Claude Code non modifié, où chaque personne se connecte elle-même. `claude` et `codex` sont déjà connectés sur ce PC, avec les abonnements de l'utilisateur. Distribuer l'application à d'autres demande de relire ces conditions.

**Limites connues** : les couleurs, les cadres et les sons viennent encore de la maquette, et les conversations sont des exemples. C'est le contenu des étapes 2 et 3.
