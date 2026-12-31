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
| GPUI, piste de la [vision Studio](../archives/STUDIO.md) | Le plus léger | Pas de GSAP. Toute l'interface serait à réécrire |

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
- La publication sur les réseaux. L'affichage des posts et de leurs liens est l'étape 6 du [chantier 15](15-publication.md).

## Règles de sécurité

- L'IA ne peut lancer que les commandes de Shorty et ne peut écrire que dans les dossiers de travail. Toute autre action demande l'accord de l'utilisateur dans l'application.
- L'application ne lit que les dossiers de Shorty. Rien n'est envoyé en ligne, sauf la conversation avec l'IA.
- Elle a son propre réglage pour les animations, actives par défaut, car elles sont coupées dans le Windows de l'utilisateur.

## Preuve attendue

- [x] Étape 0 : fenêtre ouverte en moins de 3 s, défilement de la galerie à 50 images par seconde au moins, mémoire totale mesurée et annoncée (processus WebView2 et Python compris). Trois essais, PC au repos.
- [ ] Étape 0 : la même phrase dans le même style, image de l'application et image rendue par Shorty côte à côte, jugées identiques par l'utilisateur.
- [x] Étape 1 : le nombre de clips affichés est égal au nombre de clips trouvés sur le disque par un test.
- [x] Étape 2 : un style ajouté dans `tools/caption_styles/` apparaît dans l'application sans autre changement.
- [x] Étape 3, sécurité : une commande hors de Shorty est bloquée et demande l'accord.
- [ ] Étape 3 : une vraie campagne lancée depuis le chat donne des clips visibles dans la galerie.
- [x] Étape 4 : un titre corrigé en parlant, l'ancienne version toujours présente.
- [ ] `scripts/check.py full` réussit, et les tests de rendu donnent les mêmes images qu'avant.
- [ ] L'utilisateur utilise l'application pour une campagne et dit ce qu'il garde.

## Non vérifié à ce jour

- Les étapes 1 et 2 sont faites, l'utilisateur ne les a pas encore jugées.

- Une campagne complète lancée depuis le chat, et une vidéo source jointe puis vraiment montée par l'IA.
- En parlant, seul un changement de titre a été essayé.
- Glisser un fichier sur la fenêtre, et le bouton « + » qui ouvre le choix de fichier : écrits, non essayés à la main.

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
- L'aperçu ne sait pas où est la personne sur l'image de fond : certains styles passent sur le visage, alors que le rendu les déplace. Réglé à l'étape 2.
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

**Remarques de l'utilisateur, le 25 décembre 2026** : éléments mal affichés hors plein écran, pas de vraie barre de titre, sons mal rangés, boîte qui part du coin à l'ouverture, chat à brancher. L'étape 3 est faite avant l'étape 2, à sa demande.

### Étape 3 et reprise de l'affichage, le 25 décembre 2026

**Affichage** : une barre de titre de 40 px porte les boutons de la fenêtre, toutes les pages commencent dessous. Photos de chaque page à 720 × 500, 900 × 600 et 1360 × 720, sans erreur. Le menu montre ce qui tient dans la hauteur et devient un tiroir sous 900 px de large. La boîte se réduit hors de l'accueil et des conversations. La fenêtre s'ouvre à une taille qui tient dans l'écran.

**Sons** : six types, des cases identiques sur une même grille, un filtre par type.

**Ouverture** : la fenêtre s'affiche sur le mot « Shorty », puis l'application apparaît en place. Mot visible en 1,1 à 1,25 s, application prête en 1,4 à 3,1 s sur six essais. Juste après une compilation : 4,5 s.

**Chat** : l'application lance `claude` ou `codex app-server`, non modifiés, avec les abonnements déjà connectés. Le module Rust `ia.rs` fixe le programme et ses droits, `ia.js` traduit leurs messages, `fil.js` les affiche.

| Essai réel | Claude | ChatGPT |
|---|---|---|
| Lire des clips de la campagne et les afficher dans la réponse | Réussi, 55 s | Réussi, 52 s |
| Faire travailler le moteur vidéo (`clip preview`, 3 s d'extrait) | Non essayé | Réussi, 72 s |
| Réponse d'un mot, conversation neuve | 5,8 s | 13,7 s |
| Commande hors de Shorty | Accord demandé dans l'application, puis exécutée | Idem |
| Fermer l'application, la rouvrir, continuer la conversation | Réussi | Réussi |
| Arrêter une réponse | 0,2 s | 0,2 s |
| Mémoire en plus pendant la conversation | 130 Mo | 255 Mo |

Un essai de chaque. Une IA au repos est fermée après 90 s, et la conversation reprend au message suivant.

**Droits** : Claude lance les commandes `shorty.py` et écrit dans `campaigns/`, `input/`, `output/` et `temp/` sans demander. ChatGPT tourne dans le bac à sable de Codex, limité à ces quatre dossiers : une écriture à la racine de Shorty a été refusée par Windows. Seule une commande simple de Shorty peut en sortir sans accord, `tests/test_app_chat.py` le vérifie. Une relecture de sécurité a trouvé deux failles, corrigées le même jour : une commande piégée passait si elle finissait par une commande de Shorty, et une très longue demande pouvait s'afficher coupée. Une demande d'accord montre maintenant toujours la commande entière. `shorty.py clean` demande toujours. Une troisième faille a été corrigée le 26 décembre 2026 : avec ChatGPT, `clean` passait sans accord s'il était écrit avec deux espaces ou des guillemets. L'application n'accepte plus que les commandes d'une liste, et une nouvelle commande de Shorty se demande tant qu'elle n'y est pas. Les droits de Claude n'avaient pas ce défaut : onze essais d'écriture de `clean` avec Claude Code 2.1.355, dix demandés, et le onzième, `-- clean`, refusé par Shorty. Les connexions et les automatismes personnels de Codex ne sont pas démarrés, et son fichier de réglages n'est pas modifié.

**Limites connues** : ChatGPT passe par `codex app-server`, que l'aide de Codex dit encore expérimental. Les conversations sont gardées dans l'application. On peut les supprimer depuis le 27 décembre 2026.

### Vidéos sources et étape 4, le 26 décembre 2026

Demandé par l'utilisateur le 26 décembre 2026 : regarder les vidéos sources dans l'application, et les ajouter au chat comme les autres ressources, ainsi que les clips déjà rendus.

**Vidéos sources** : une page montre les 56 vidéos de `input/`, de `experiments/inputs/` et des dossiers de campagne, rangées par dossier ou par campagne. 19 d'entre elles sont dans `campaigns/` : `shorty.py list` ne les montre pas. Les 56 s'ouvrent dans l'application. Aller à la dixième minute d'un fichier de 739 Mo fonctionne. Une vidéo copiée dans `input/` apparaît seule, avec son image, en 5,0 s, un essai.

**Ajouter au chat** : un bouton sur chaque clip et chaque source, et dans la lecture. On peut en joindre plusieurs, et choisir la version d'un clip. La boîte dit quelle conversation recevra le message, même depuis la galerie. L'IA reçoit le chemin exact et sait si le montage est gardé.

**Revenir en arrière** : `clip edit` part du montage gardé dans `.manifests/`, sans nouvelle analyse, et rend une nouvelle version. L'image est donc encodée à nouveau, pas remontée. Partir d'une ancienne version revient en arrière. Sur les 94 clips de l'utilisateur, `load_montage` accepte 29 dernières versions, dont les 23 de Caylus GTA 6. 62 n'ont pas de montage, car ils datent d'avant cette fonction ou viennent d'un autre outil, et 3 utilisent un son ou un réglage retiré depuis. L'application l'indique sur chaque clip, et compte les mêmes 29.

| Essai réel, dans une copie isolée, clip de 36 s | Résultat | Durée |
|---|---|---|
| Joindre un clip depuis la galerie, changer son titre, avec ChatGPT | Réussi, version 3 | 211 s, avec une reprise due à un logo absent de la copie |
| Depuis la galerie, joindre la version 2 et repartir d'elle, même conversation | Réussi, version 4, versions 2 et 3 intactes | 107 s |
| Changer le titre avec Claude | Clip réussi, version 6. La phrase finale n'était pas arrivée après 400 s | 79 s pour la commande, le reste en attente de Claude |
| `clip edit` seul, sans IA | Réussi | 58 s |

Un essai de chaque. Claude était lent ce jour-là : 34 s pour répondre un mot, contre 5,8 s la veille. La cause n'est pas établie. Un premier essai avec Claude a été coupé en plein rendu par la limite de temps du script.

**Défaut trouvé et corrigé** : le fichier provisoire d'un rendu en cours apparaissait dans la galerie comme un clip.

### Étape 2, le 27 décembre 2026

Repris à la demande de l'utilisateur. L'interface ne lit plus rien de la maquette : la liste et les aperçus de chaque page viennent de Shorty.

| Page | Contenu | Aperçu |
|---|---|---|
| Sous-titres | 11 styles | Le vrai fichier ASS, sur trois images prises dans les vidéos de l'utilisateur. Le texte évite la personne, avec la même analyse que le rendu |
| Polices | 23 familles, 56 graisses | La phrase tapée |
| Couleurs | 3 ambiances et 9 tables | Avant et après, calculé par le moteur. Une table illisible est montrée sans pouvoir être choisie |
| Cadres | 15 fenêtres | Dessinés par le moteur sur la même image |
| Sons | 33 | Leur forme, et l'instant qui tombe sur le mot |
| Musique | 69 titres, classés par les usages de `Catalogue.csv` | Leur forme |

**Une ressource ajoutée apparaît seule** : Duo, ajouté au moteur par un autre chantier, s'affiche sans qu'aucun fichier de l'interface le cite. `tests/test_app_service.py` le vérifie pour un style, un cadre et une ambiance, et compare les sons à la liste du moteur. Un nom sans traduction s'affiche tel que Shorty l'écrit.

**Vers le chat** : « Utiliser » transmet le nom exact attendu par Shorty, par exemple `{"lut":"input/luts/iwltbap/C-9730-STD.cube","lut_strength":0.6}`. Lu dans le message préparé, pour un style, deux couleurs, un cadre, un son et une musique. Un montage demandé à l'IA avec ces choix est non vérifié.

| Mesure, application compilée, un essai | Résultat |
|---|---|
| Défilement de Polices, Cadres, Sons, Musique, Sous-titres | 59 à 60 images par seconde, passages de 2 s |
| Départ d'un premier son | 0,36 s |
| Mémoire propre : galerie, puis les six pages, puis galerie | 256, 460 au plus, puis 380 Mo |
| Première ouverture, sans aucun aperçu gardé | Couleurs complètes 14 s après l'arrivée sur la page, 12 cadres sur 15 en 26 s. Ensuite ils sont gardés dans `temp/app` |

Photos de chaque page à 1360 × 720 en clair et 720 × 500 en sombre, sans erreur.

**Défauts trouvés et corrigés** : Python prenait 258 Mo à cause d'un tampon de calcul par cœur, 33 Mo maintenant. Les 69 musiques faisaient attendre les cadres et les couleurs : la page ouverte passe maintenant devant.

**Limites connues**

- Shorty ne sait pas poser une musique sur un clip. L'IA a pour consigne de le dire. Une police choisie ne sert qu'au titre.
- « Cadres » montre les 15 fenêtres, pas les formats complets comme l'écran partagé.
- La table « orange_teal » de la maquette n'est plus montrée : elle est dans un dossier d'essai de `output/`, pas dans les ressources.

### Galerie et conversations, le 27 décembre 2026

Demandé par l'utilisateur après avoir regardé l'application.

**Galerie sans texte** : la galerie principale ne montre que les vidéos, sans titre, campagne, durée ni en-tête. Tout se lit en ouvrant un clip, et la campagne affichée reste marquée dans le menu. Le titre est gardé pour les lecteurs d'écran. Les vidéos sources et les clips cités dans une réponse gardent leur nom.

**Supprimer une conversation** : une corbeille apparaît au survol dans le menu. La conversation part tout de suite, avec un bouton « Annuler » pendant 7 s. Une IA au travail n'est arrêtée qu'après ce délai, donc annuler ne perd rien. Les clips rendus restent dans `output/`.

Essayé dans l'application compilée : supprimer puis annuler, deux suppressions de suite, relancer la page, et supprimer une conversation pendant que Claude écrit. Dans ce dernier cas, Claude travaillait encore après l'annulation, et son programme était arrêté 8,5 s après la seconde suppression. Même essai avec ChatGPT : non vérifié.

**Limite connue** : Claude Code et Codex gardent leur propre copie des conversations dans leurs dossiers. L'application n'y touche pas.

**Espacements** : les lignes du menu passent de 32 à 36 px, et les vidéos de l’accueil commencent plus bas sous la boîte. À 1360 × 720, l’écart passe de 92 à 148 px. Mesuré dans l’application compilée à quatre tailles de fenêtre, de 720 × 500 à 1920 × 1040.

### Accueil seul, anglais et réglages, le 27 décembre 2026

Demandé par l'utilisateur après les espacements.

**Accueil** : il ne garde que le titre et la boîte, au centre. Les clips ont leur propre page, ouverte par le menu, et rien ne s'en charge avant. Les vidéos ne commencent donc plus sous la boîte. Le titre est en Belgiano Serif.

**Langue** : l'application est en anglais, le français se choisit dans les réglages. Les noms des styles, cadres et couleurs suivent. L'IA répond dans la langue du message. Un test refuse un texte sans son français.

**Réglages** : une page avec la langue et les animations. Le mode clair ou sombre reste dans le menu. Au départ : anglais, sombre, sans animation. Les réglages d'avant sont remis à ces valeurs une seule fois. L'application se relit pour changer la langue ou les animations, et le refuse pendant qu'une IA travaille.

Essayé dans l'application compilée : les dix pages en anglais sans texte français de l'interface, le passage en français, les animations, le mode clair, et l'accueil de 720 × 500 à 1920 × 1040.

### Icône, le 28 décembre 2026

Choisie par l'utilisateur parmi plusieurs dessins : un disque blanc coupé en biais, moitiés décalées, sur une tuile noire. Le dessin est dans `app/src-tauri/icons/icon.svg`, et `icon.ico` en contient neuf tailles, de 16 à 256 px. La coupe est élargie jusqu'à 32 px pour rester lisible.

Vérifié dans l'application compilée : l'icône du programme, celle de la fenêtre et celle de la barre des tâches de Windows, en thème sombre.

### Ajouter ses vidéos, sons et musiques, le 28 décembre 2026

Demandé par l'utilisateur. Les pages « Source videos », « Sounds » et « Music » ont un bouton d'ajout, et acceptent un fichier glissé dessus. Glissé sur la boîte, ou ailleurs dans l'application, un fichier est joint au message comme avant.

- **Copie** : l'original reste à sa place. Une vidéo va dans `input/`, un son dans `assets/audio/local/`, une musique dans `assets/music/`. Un fichier déjà présent n'est pas copié deux fois, un autre fichier du même nom reçoit un numéro.
- **Sons** : Shorty mesure le son et l'inscrit dans `sounds.local.json`, donc un montage peut le placer. Son type vient de son nom de fichier : sans mot connu, il va dans « Other ». Au-delà de 30 s, il est refusé et la page conseille Musique.
- **Refus** : un fichier illisible, un disque presque plein ou une copie ratée se disent en une phrase, et les autres fichiers entrent quand même.

La mesure des sons est passée de `scripts/sounds.py` à `tools/sound_catalogue.py`, sans changer ses résultats.

Essayé dans l'application compilée : une vidéo et une musique par la fenêtre de choix de Windows, un son, une vidéo cassée, un doublon et un son trop long par un dépôt simulé, l'écoute du son ajouté, et la fermeture pendant une copie. Le geste de glisser fait à la souris : non vérifié.

**Limites** : on ne retire pas encore un fichier depuis l'application. Une musique s'ajoute et s'écoute, mais Shorty ne sait toujours pas la poser sur un clip.
