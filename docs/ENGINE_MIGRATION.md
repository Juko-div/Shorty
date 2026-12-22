# Journal de migration du moteur

> Journal clos le 22 décembre 2026. La suite est dans les [fiches de chantier](ROADMAP.md).

## 0 · Référence

Tag local `shorty-pre-engine`, branche `refactor/shorty-engine`. Pour consulter une copie indépendante, utiliser `git worktree add --detach ../shorty-reference shorty-pre-engine`. Les médias privés, les poids MODNet, la musique de travail et l’environnement restent locaux. Les effets Essentials fournis sans licence sont réservés au dépôt local. Ne pas redistribuer la sauvegarde telle quelle.

Depuis la racine, exécuter `./.venv/Scripts/python.exe -B scripts/engine_bench.py output/shorty3_validation/pilote/projet.json`. Le pilote local est requis. Chaque essai écrit dans un répertoire unique ignoré sous output/engine-bench. Fenêtre 31 à 36 secondes, titre témoin ajouté sur 2 secondes, CPU, 1080 × 1920 à 24 i/s. Chronométrage mural hors vérification. Les empreintes incluent les PTS et les données décodées via PyAV. Comparer sur le même environnement. Les durées sont descriptives, la charge du PC varie.

Suite historique 52 tests en 99,42 s dont un ignoré. Deux tests de caractérisation supplémentaires passent. Deux séries de trois rendus identiques. Médianes 5,069 puis 4,454 s, première revue audio 1,527 puis 1,975 s. Revue vidéo initiale 2,274 puis 6,019 s. La première série a pu partager les ressources avec les tests. 120 images et 240 640 échantillons décodés par canal, remplissage AAC compris.

- Vidéo `f98a04746f0c026229351e4cdde6c7c273c6ae5f8fda7641a5a8dca0eb668527`
- Audio `d696f64b2d4bc72852373b94d1e82c18fe3a34cf409f8c7044085623d05ae5ef`

## 1 · Projection temporelle

Extraction de window et words dans tools.engine.timeline, avec façade historique. Filtrer les éléments avant copie JSON évite la copie des mots hors fenêtre. Temps rationnel Span pour les nouvelles opérations, secondes v1 préservées. 12 tests ciblés réussis. Pilote identique aux deux empreintes de référence, médiane rendu 4,601 s, 1 000 projections en 0,196 s contre 0,253 et 0,416 s précédemment. Variabilité trop élevée pour conclure sur le rendu.

## 2 · Révision locale et pilotage

SDK tools.shorty_sdk.LocalProject, commandes project inspect et project set-text, mêmes noms MCP sans préfixe project. L’inspection pagine par 12 éléments sur 30 s maximum. Un élément v1 sans id utilise un repère @piste.index valable à la révision inspectée. La modification passe par la validation et le verrou historiques. La simulation --dry-run annonce la plage et le coût d’un export complet. Un conflit demande de relire la révision. Pas de réécriture du projet pour un texte inchangé.

Reproduction sur une copie du banc précédent avec `./.venv/Scripts/python.exe -B scripts/engine_proof.py CHEMIN_DU_BANC`. Inspection, simulation, modification MCP, rejet d’une révision périmée, aperçu et cache, export, restauration CLI et nouvel export. Le son décodé est identique. Erreur absolue moyenne en luminance de 5,858 dans la zone du titre pendant les deux premières secondes, 0,00037 sous le titre et 0,1375 ensuite dans sa zone. Les écarts résiduels sont compatibles avec le réencodage. Après restauration les deux empreintes sont identiques. 9 tests ciblés réussis. Rendu témoin 4,873 / 9,141 / 7,291 s. Variabilité importante, aucun gain de vitesse revendiqué.

## 3 · Revue audio

Le moteur construit uniquement les entrées sonores et le mix lors d’une revue audio. Le conteneur audio AAC temporaire conserve la conversion WAV historique. La clé contient les éléments audibles et la durée finale, même si un titre prolonge la fin. Un titre à durée inchangée réutilise le son. 8 tests ciblés réussis. Revue audio froide 0,653 s contre 1,361 s à la phase précédente. Comparaison PCM stricte sur les 240 000 échantillons stéréo du pilote réussie. Médiane des exports 4,479 s et empreintes de référence inchangées. Une mesure sur ce pilote ne prédit pas le gain sur tous les projets.

## 4 · Contrôle de campagne incrémental

La campagne seule active le cache des mesures brutes sous .manifests/probes. La commande QA isolée reste une vérification indépendante. La clé inclut le contenu complet du MP4, le binaire FFmpeg et la version de la sonde. Incrémenter av-probe/v1 si la commande ou le parseur change. Les règles, légendes et seuils sont réévalués. Un résultat en erreur ne crée aucune entrée.

Quatre tests ciblés réussis. Avec trois MP4 locaux existants, contrôle sans cache 5,391 s, alimentation à froid 5,620 s, reprises 0,158 puis 0,132 s, contrôle indépendant 5,091 s. Rapports complets identiques et zéro appel à la sonde lourde aux deux reprises. Aucune écriture dans le lot de référence.

## 5 · Première passerelle de clipping

`shorty.py project import-selection PLAN INDEX DESTINATION.json` importe une coupe simple approuvée, en base 1. Le lecteur historique vérifie le plan, la provenance et les bornes. Le SDK écrit un nouveau projet sur un système acceptant les liens physiques, sans remplacer de fichier. Les chemins de source sont absolus dans cette première version. Le profil vertical CPU à 30 i/s conserve l’image entière. Ce brouillon ne reproduit ni le style de campagne, ni les titres, ni les effets. Les modes et plans de composition explicites sont refusés. Aucune inscription dans la livraison. Continuer à utiliser campaign run en production.

Essai sur une sélection de 7,82 s avec 20 mots. 0,766 s de préparation. 8,829 s de rendu contre 8,517 s pour une construction v1 manuelle équivalente. 235 images et 375 808 échantillons décodés par canal, empreintes audio et vidéo identiques. Contrôle technique réussi. Cinq tests ciblés passent. Aucun gain de rendu revendiqué.

## 6 · Choix explicite de l’encodeur

Le dernier encodage Editorial, Spatial, Kinetic et Motion reçoit la préférence du cutter. Le comportement par défaut des appels directs reste automatique. Le test Motion existant vérifie maintenant la présence audio et la signature libx264 de la piste vidéo en CPU, en plus des pixels. Test isolé avant 14,277 s, après 8,844 s. Un essai unique ne suffit pas pour conclure sur le débit. Suite de 60 tests en 83,793 s dont un ignoré.

## 7 · Mémoire des calques

Cache LRU limité à 32 Mio de données RGBA par rendu Editorial et Kinetic. L’ancienne limite portait sur 40 ou 48 images. Le budget ne couvre ni les autres objets du processus ni les bibliothèques natives. Lancer `./.venv/Scripts/python.exe -B scripts/engine_memory.py CHEMIN_DU_BANC/render0.mp4` pour le scénario Kinetic de cinq secondes. Le texte du test est une fixture graphique, pas une transcription.

| Cache Kinetic | Temps en secondes | Pic tracemalloc en Mio |
|---|---|---|
| Avant, commit 2e58a48 | 10,160 / 13,772 / 13,298 | 411,55 |
| Après | 11,169 / 11,415 / 10,372 | 55,55 |

Première paire puis quatre essais alternés nouveau, ancien, ancien, nouveau. Les six sorties partagent les mêmes empreintes des images, échantillons et PTS. Réduction du pic Python observé de 86,5 % sur cette séquence. Le temps varie, aucune accélération générale démontrée. La suite complète a exécuté 61 tests en 132,681 s dont un ignoré faute du média de transcription. Pas de mesure RSS cumulée ou de conclusion chiffrée pour Editorial.

Test d’intégration supplémentaire exécuté séparément en 5,480 s. Le parcours CLI refuse une composition explicite, crée une coupe simple validée et protège un projet déjà existant.

## Utilisation locale

Depuis la racine active avec un chemin de projet de travail. Les quatre premières commandes sont en lecture seule ou en simulation. Relire la révision et la cible avant de retirer --dry-run.

~~~powershell
$py = './.venv/Scripts/python.exe'
& $py shorty.py project capabilities
& $py shorty.py project validate $film
& $py shorty.py project inspect $film --start 0 --duration 5
& $py shorty.py project set-text $film --revision 0 --target t1 --text 'Le dernier pour cent' --dry-run
~~~

En Python, `LocalProject` ouvre le chemin fourni. L’appel `set_text` sans dry_run écrit une révision. Un repère positionnel n'est valable que pour la révision inspectée.

~~~python
from tools.shorty_sdk import LocalProject

project = LocalProject(filename)
view = project.inspect(0, 5)
title = next(i for i in view["items"] if i["kind"] == "text")
change = project.set_text(title["target"], "Le dernier pour cent",
                          view["revision"], dry_run=True)
~~~

Le profil historique du rendu de campagne agrège le code de tous les modules Python. Une modification du moteur peut donc invalider la reprise d’un ancien lot, même si sa coupe reste identique. Le cache QA réutilise les mesures sur les octets effectivement retrouvés. Il ne change pas ce calcul d’identité du rendu.

## Limites du premier palier

Le document v1 et ses secondes flottantes restent la référence pour le rendu. Les nouveaux types ne couvrent encore que la sélection, les coordonnées temporelles et la révision de texte. Aucun basculement automatique des productions. Pas encore de DAG général, d’IR v2 persistée, de fusion des passes composées ni de catalogue d’observations multimodales. Les contrôles décrits ici sont automatiques, sans évaluation subjective de l’intelligibilité ou du choix des extraits.

Pour examiner les changements sans toucher au travail courant, utiliser `git diff shorty-pre-engine..HEAD`. Les phases sont cumulatives. Pour isoler une régression, tester les commits successifs dans un worktree séparé. Les projets v1 et médias locaux n’ont pas besoin d’une conversion destructive.

## Étape 3 du plan validé · Décisions de rendu de campagne

Le plan résolu de tools.engine.render_plan consigne la coupe demandée et la coupe effective. tools.campaign_render résout les réglages du clip, produit la clé de préparation avant l’analyse coûteuse puis alimente le manifeste et le moteur existant avec les mêmes options. La CLI conserve la lecture des arguments, les profils, la publication et le pilotage des erreurs.

Témoins CPU, première sélection de deux lots locaux, via `./.venv/Scripts/python.exe -B scripts/bench_campaign.py output/LOT/source_01` puis la même commande avec `--reference DOSSIER_TEMOIN`. Le test neutralise le nettoyage automatique de temp. Il compare les paramètres du cutter, les décisions du manifeste hors empreintes du code, les images, les échantillons, leurs PTS et le contrôle technique. Aucun nouvel appel au cutter à la reprise.

| Cas | Avant | Après | Contrôle |
|---|---:|---:|---|
| Clip habillé, titre de 3 s et sous-titres simples | 105,099 s | 81,241 s | 453 images identiques, fin ajustée de 10,04 à 9,79 s |
| Podcast en mode split, choix automatique wide | 112,762 s | 114,741 s | 929 images identiques, même mixage et même plan |

Les deux rapports QA sont identiques sans erreur ni avertissement. Un essai par cas ne démontre aucun gain de débit. Le compteur mémoire de départ n’a pas renvoyé de mesure. Après correction du compteur Windows, pics du processus Python seul de 777 et 779 Mio. Ne pas en déduire une baisse de mémoire. Le banc ne reproduit pas les étapes d’acquisition et de curation.

### Étape 3 · Deux cadrages imposés et sous-titres corrigés

Le podcast automatique a choisi un plan large. Pour vérifier aussi le montage manuel, le plan de campagne accepte ce champ facultatif sur un clip, avec des chemins relatifs au plan.

```json
{"duo_revision":{"parent":"../parent/clip.mp4","captions":"corrected.ass","top":[0,32,608,484],"bottom":[672,32,608,484],"gap":200,"background":"201721"}}
```

Les rectangles donnent x, y, largeur et hauteur en pixels pairs de la source. L’espace central est un multiple de quatre inférieur à 1920. Utiliser split, sous-titres simples activés, sans titre, effets supplémentaires, plan éditorial ni micro-snap. Encodage CPU, y compris en auto. L’import SDK de sélection refuse cette variante pour éviter de perdre ces paramètres.

Garder le MP4 parent et son manifeste séparés de la destination. Le moteur vérifie leur intégrité, la source, la politique de normalisation et la plage audio. Il décale le mixage de la différence entre les débuts effectifs. Le reçu render_params.preparation.duo_revision identifie la variante. Modifier le contenu ASS invalide la réutilisation. Pour revenir au rendu habituel, relancer le plan original sans ce champ dans un dossier distinct. En campagne, un manifeste impossible à écrire empêche désormais de déclarer le clip livrable.

**Comparaison isolée** — Sur 01_guest_list, la prévisualisation historique a reproduit les 913 images, les échantillons audio et les horodatages du montage manuel, sans alerte QA. Un essai de 55,26 s et une reprise de 0,416 s avant ajout du dernier contrôle du parent en fin de rendu. Aucun gain revendiqué. La coupe manuelle commence à 284,72 s au lieu de 284,18 s et finit à 315,19 s. Elle démarre dans un mot qui finit à 284,84 s. Écouter les deux débuts avant toute promotion. La livraison originale reste intacte.

**Vérification** — 67 tests réussis, un ignoré sur la transcription locale nécessitant Pizza Kiss et le modèle small. Le test synthétique du duo contrôle les deux panneaux, le décalage audio, la modification du fichier ASS et le rejet du parent altéré. L’essai de reprise fait l’objet de la section suivante.

## Étape 4 du plan validé · Reprise sous batch

Commande du [banc local](../scripts/bench_resume.py) depuis la racine du dépôt : `./.venv/Scripts/python.exe -B scripts/bench_resume.py VIDEO_LOCALE TRANSCRIPT_JSON3`. Deux vidéos locales, trois clips de trois secondes par vidéo, neuf contrôles réussis pour chacune.

| Phase | Clips encodés | Témoin 1 | Témoin 2 |
|---|---|---:|---:|
| Interruption avant le troisième clip | 1 et 2 | 10,40 s | 11,44 s |
| Reprise | 3 | 4,00 s | 4,30 s |
| Relance identique | Aucun | 0,46 s | 0,58 s |
| Titre modifié | 2 | 4,29 s | 4,21 s |
| Légende modifiée | Aucun | 0,49 s | 0,53 s |
| Export tronqué | 3 | 4,16 s | 4,08 s |

Pics du processus Python seul de 198,1 et 206,9 Mio. Les durées décrivent les phases du banc. La mesure d’un gain exige une comparaison de référence. Le banc utilise `batch --preview-legacy` avec un mode de cadrage de campagne, un transcript fourni, sans incrustation des sous-titres et sans normalisation audio. L’interruption est simulée avant le troisième clip. Le QA automatique réussit sur les six exports, avec un avertissement d’images quasi fixes sur le premier témoin uniquement.

La légende corrigée remonte dans `records`. Le manifeste du clip 2 conserve le texte initial. Une vérification séparée de `write_batch_publication` sur les deux témoins, après modification de la légende et après réparation de l’export tronqué, retrouve le texte corrigé dans `POSTS.md` et `captions_ready_to_post.json`. Les rendus ont précédé la correction du choix de langue dans le parseur du banc. Les transcriptions anglaise et arabe ont ensuite été relues par le parseur sans relancer le rendu. Vérifier la légende jusqu’à la livraison via `campaign run` sur un plan approuvé et tester la reprise après un échec d’écriture du manifeste.

## Modèle objet et IR · Coupe et titre statique

**Décision** — Réutiliser le document versionné de Shorty 3. La coupe locale et l’import de sélection utilisent désormais la même création de projet. Les décisions de sélection restent attachées au brouillon. Voir le [contrat et les exemples](SHORTY3_ENGINE.md#coupe-et-titre-depuis-la-cli-et-python). Une version de schéma supplémentaire se justifiera si une opération requiert une sémantique incompatible avec v1.

**Périmètre** — Le modèle compose la vidéo, son audio disponible et une piste texte sans appeler le moteur de rendu. Le SDK gère les fichiers et les révisions. La CLI délègue au SDK. L’export reste un rendu Shorty 3. La production de campagne conserve son exécuteur. Les anciennes opérations de modification de texte, dont le mode de simulation, restent disponibles.

**État des preuves** — Relecture statique uniquement sur demande. Aucun test de reprise supplémentaire, aucune exécution du parcours, aucune mesure de temps ou mémoire et aucune écoute ou revue visuelle. La préservation des champs v1, la restauration, le rendu et la parité des interfaces restent à confirmer en exécution. Les chiffres du banc batch précédent ne mesurent pas cette livraison. Pour revenir au parcours antérieur, garder les sources et instantanés, utiliser les opérations v1 existantes et le chemin de campagne habituel.

## Conversion d’une coupe de campagne en projet

La commande [batch --save-project](SHORTY3_ENGINE.md#reprendre-une-coupe-de-campagne-dans-un-projet) réutilise la préparation du lot pour un seul passage local approuvé. Le convertisseur retient les bornes approuvées, préparées puis arrondies selon le moteur historique, les empreintes du plan et de la transcription, les mots, le son et les décisions du titre. Les règles du titre et des fondus audio sont partagées avec le rendu historique. Les limitations figurent dans le projet et dans la réponse. La branche automatique de campagne ne demande jamais cette conversion.

**Limites et retour** — Aucun essai de reprise, test, rendu, contrôle éditorial ou mesure de performance dans cette livraison. Relecture du code uniquement. Conserver les fichiers initiaux et lancer le parcours habituel sans les options d’import. L’empreinte de rendu existante couvre tous les modules Python de tools. Une modification de ces fichiers peut donc déclencher de nouveaux rendus même sans modification visuelle. L’import ne calcule pas cette empreinte et ne crée pas de reçu de livraison.

À vérifier ultérieurement sur des copies, une coupe native sans effets, un brouillon avec titre temporaire, le refus sans création du fichier en cas d’écart, la durée après réouverture, l’absence de doublon audio ou de mots et la conservation des fichiers de campagne. Comparer aussi les anciennes décisions de titre et de fondu sur les modes historiques.

## Piste de sous-titres indépendante

**Décision** — Une piste dédiée dans le projet v1 garde le texte audité, les instants locaux et le style. Les mots source restent distincts. Le SDK réutilise le contrôle de révision et les instantanés du projet. La restauration ciblée reprend uniquement cette piste. Les campagnes et le calcul du cadrage restent inchangés. Voir le [guide CLI et Python](SHORTY3_ENGINE.md#sous-titres-modifiables).

**Rendu** — Un seul fichier ASS temporaire après composition, avec les dimensions du projet comme référence. Les fenêtres conservent la phase des animations. La revue visuelle inclut le module de sous-titres dans sa clé. L’écoute isolée exclut la piste. Par prudence, la présence de la piste désactive le cache de scènes pour l’export. Cela peut coûter du temps lors des révisions. Aucune mesure disponible.

**État** — Relecture statique uniquement. Aucun test, rendu, contrôle visuel ou gain mesuré. À vérifier ultérieurement sur copie, la concordance de l’aperçu et de l’export, les accents et caractères spéciaux, les animations en milieu de phrase, le masquage, la correction sans retranscription, la restauration après changement de titre et l’identité du son. Pour revenir à un document sans cette extension, restaurer uniquement les sous-titres depuis une révision sans piste. Masquer la piste la conserve dans le fichier.

## Cadrage indépendant du montage et du texte

**Décision** — Observation locale par YuNet via le détecteur et les règles existantes. Échantillonnage espacé d’au moins 240 ms sur images réduites. Deux zones séparées à partir de la première paire distincte. Lissage indépendant et maintien de la dernière position en cas de perte. Les corrections par intervalle restent séparées des points détectés. Le SDK et la CLI utilisent le même modèle. [Contrat du projet](SHORTY3_ENGINE.md#cadrage-modifiable).

**Exécution** — Un flux vidéo découpé en branches, vues superposées verticalement sans espace, piste de texte en fin de composition. Pas de duplication du mix audio. Les branches des dispositions utilisées peuvent être calculées pendant toute la coupe. Les grands graphes sont transmis par fichier pour éviter la limite de ligne de commande Windows. Aucun gain revendiqué.

**État** — Relecture statique seule. Aucun test, rendu ou benchmark. Lors de la reprise des contrôles, comparer le duo jointif au témoin historique, contrôler les pertes de visage, la stabilité quand un seul sujet bouge, les changements de vue et les aperçus coupés en milieu de mouvement, les corrections annulées sur une sous-plage, le son et la restauration après modification du texte. Vérifier les coûts sur la machine avant de généraliser. Aucun basculement des campagnes.

## Décembre 2026 · Reprise des vérifications et premières convergences

Les mentions « relecture statique » des entrées précédentes décrivent leur livraison initiale. Le nouveau témoin local part de `3cad0d4`. La suite de départ a exécuté 68 tests en 209,035 s, dont un ignoré faute du média et du modèle de parole locaux attendus. Les fichiers privés et vidéos de contrôle restent hors de Git.

- **Lecture.** [Validation documentaire](../tools/engine/validation.py) sans accès disque. [Shorty 3](../tools/shorty3.py) vérifie encore fichiers, empreintes, pistes et plages. Même diagnostic et même durée de 52 s sur le pilote avant et après extraction. Les erreurs du document précèdent désormais celles des fichiers. Les éléments historiques sans identifiant restent acceptés.
- **Corrections.** Les [tests de projet](../tests/test_project_edits.py) couvrent le titre, les révisions, le masquage et la restauration de la piste de sous-titres. La vidéo synthétique de deux secondes a 48 images. Le fondu ne repart pas au début dans la fenêtre. Le son décodé reste identique quand on masque le texte. Le style pop est éprouvé à l’enregistrement seulement. Les [contrôles MCP](../tests/test_project_edits_mcp.py) vérifient les réponses de l’exemple sous 4 Kio, les conflits de révision et les arguments mal formés.
- **Duo.** [Témoin synthétique](../tests/test_project_framing.py) de 30 images. Mouvements opposés, vue solo temporaire, jonction sans bande, correction locale, restauration après retouche du texte et comparaison audio échantillon par échantillon. Le détecteur est remplacé par des trajectoires connues dans ce test. Sur l’extrait podcast approuvé de 31,01 s, le détecteur local a fourni 117 observations, avec zéro absence à gauche et deux à droite. Contrôle visuel sur quatre images du début, dont une bascule solo imposée de 3,5 à 4,5 s. Les positions ne garantissent pas une identité stable aux coupes caméra.
- **Incident réel.** FFmpeg 9.0.2 sous Windows refusait l’ancienne option de chargement des montages longs. Le [correctif](../tests/test_project_long_render.py) charge le graphe par fichier et ne revient à l’ancienne syntaxe qu’en cas d’option explicitement inconnue. Trajectoire de 240 points réellement rendue. Le repli ancien est simulé.
- **Observations.** `collect_observations` retourne des échantillons immuables en secondes relatives à la coupe. `plan_from_observations` peut en dériver un plan solo ou duo en mémoire. Le podcast partage le calcul des centres et conserve sa cadence et ses règles. Aucune réutilisation automatique entre processus ou sources distinctes.
- **Campagne simple.** [Import](../tools/campaign_project.py) de la première coupe du témoin mode full, option scène entière, brouillon avec piste de sous-titres. L’empreinte source, celle de la transcription, le titre et les bornes effectives correspondent au manifeste de référence. Début à 2,22 s, fin ajustée de 10,04 à 9,79 s. Export initial de 7,57 s en 28,639 s, 454 images à 60 i/s contre 453 dans le MP4 historique à cadence non entière. Le titre initial se trouve contre le bord et la segmentation des sous-titres diffère. Les marges noires sont aussi présentes dans le cadrage historique choisi. Ce brouillon ne remplace aucune livraison.
- **Coût initial.** Sur la vidéo de 2 037 567 874 octets, une lecture SHA-256 isolée a pris 18,31 s et la validation locale 20,80 s, contre 0,0007 s pour la structure seule. Premiers aperçus de cinq secondes à 284,18 s en 69,52 et 91,82 s, chacun sans réutilisation car le code avait changé. Charge variable, aucune conclusion de vitesse sur ces mesures isolées.

**Retour possible.** Les essais de conversion créent des projets neufs. Garder la commande de campagne sans `--save-project` pour la production. Les projets v1 restent indépendants des essais et chaque modification peut être restaurée depuis son historique. Voir les [conditions d’import](SHORTY3_ENGINE.md#reprendre-une-coupe-de-campagne-dans-un-projet).
