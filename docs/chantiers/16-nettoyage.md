# Chantier 16 · Nettoyer le code et accélérer le démarrage

Validée par l'utilisateur le : 28 décembre 2026. À commencer quand le chantier 15 est terminé, pas avant.

Demandé par l'utilisateur le 28 décembre 2026, après un audit du code.

## But

Chaque commande démarre environ trois fois plus vite, l'éditeur n'affiche plus que des signalements utiles, et le contrôle empêche les fichiers de regrossir. Les clips restent identiques.

## État de départ

Mesuré le 28 décembre 2026 sur ce PC, application ouverte, commit `695df01`.

- **Architecture** : le moteur ne dépend que de lui-même et n'a pas grossi depuis le 26 décembre (2 578 lignes). `tools` a pris environ 1 300 lignes en deux jours.
- **Démarrage** : 7 à 11 s par commande, sept essais. `scipy` en est la cause principale. Il ne sert qu'à deux appels dans `tools/diarization.py`, que `numpy` sait faire. Charger `tools.cli` prend 6,6 à 9,6 s avec lui et 2,3 à 2,4 s sans, trois essais chacun. Écart entre les deux calculs sur des signaux tirés au hasard : moins d'un millionième.
- **Ruff 0.17.8**, celui de l'éditeur Zed : 1 415 signalements, surtout de style. 124 relèvent des règles retenues à l'étape 2, dont 40 imports inutilisés et 28 erreurs avalées sans message. Aucune erreur de syntaxe, aucune variable inconnue.
- **Taille** : 8 fichiers Python dépassent 700 lignes, 9 fonctions dépassent 250 lignes. Le contrôle surveille les fonctions, pas les fichiers ni ruff.
- **JavaScript de l'application** : 220 lignes dépassent 160 caractères, la plus longue en fait 784.
- **Code mort** : 5 fonctions citées nulle part, 210 lignes.

## Périmètre

| Étape | Contenu |
|---|---|
| 1 · Démarrage | Remplacer les deux appels à `scipy` par `numpy`, puis retirer `scipy` des dépendances si rien d'autre ne le demande. Charger `yt_dlp` seulement pour télécharger |
| 2 · Ruff et tailles | Choisir les règles dans `pyproject.toml` : `E4`, `E7`, `E9`, `F`, `B`, `S110`. Corriger les 124 signalements, sauf les erreurs avalées, traitées à l'étape 3. Ajouter ruff et les tailles à `scripts/check.py` |
| 3 · Code mort et erreurs avalées | Retirer les 5 fonctions. Pour chacune des 28 erreurs avalées : viser l'erreur attendue, ou écrire un message. La commande continue comme avant |
| 4 · JavaScript | Couper les lignes de plus de 160 caractères dans `app/ui/*.js`, sans changer l'application |
| 5 · Gros fichiers | Découper `tools/reframer.py` (1 593 lignes) et `tools/motion_subtitles.py` (1 868 lignes) en modules de 700 lignes au plus. Ramener les trois longues fonctions de `reframer.py` sous 250 lignes. On déplace le code, on ne le réécrit pas |

Chaque étape a ses commits et peut être la dernière : on peut s'arrêter après n'importe laquelle.

### Nouvelles limites du contrôle

- Un fichier Python ou JavaScript écrit par nous ne dépasse pas 700 lignes. Les fichiers déjà plus longs sont notés dans `scripts/architecture_debt.json` et ne peuvent que diminuer.
- Une ligne de JavaScript ne dépasse pas 160 caractères.
- Ruff ne signale rien avec les règles retenues.

Ruff s'installe dans `.venv`, à une version fixe. C'est un téléchargement depuis PyPI. Valider cette fiche vaut accord. Il ne sert qu'au contrôle, pas à Shorty.

## On ne touche pas

- L'image et le son des clips, les décisions de cadrage et le texte des sous-titres.
- Les commandes, leurs options et leurs réponses JSON.
- L'apparence et les textes de l'application.
- Les règles de style de ruff, environ 1 200 signalements : les corriger modifierait presque tous les fichiers sans rien apporter à l'utilisateur.
- Les autres gros fichiers : `editorial_subtitles.py`, `cli.py`, `kinetic_subtitles.py`, `detector.py`, `config.py`, `curation.py`. Ils ne doivent plus grossir.
- Les trois groupes de fichiers qui s'importent en rond, notés dans [Plus tard](../PLUS_TARD.md).
- Les tests : aucun n'est retiré.

## Risques

- **Clips à refaire.** L'identité d'un clip couvre tout le code de `tools/`. Après ce chantier, reprendre une campagne déjà rendue peut refaire ses clips. C'est déjà vrai à chaque changement du code. Ne pas lancer une étape au milieu d'une campagne.
- **Découpage de `reframer.py`.** C'est l'étape la plus risquée, car il décide du cadrage. Elle vient en dernier, et ses décisions sont comparées avant et après sur de vraies vidéos.
- **Tests qui remplacent une fonction par son chemin.** Déplacer une fonction oblige à corriger ce chemin dans le test. Ce que le test vérifie ne change pas.

## Preuve attendue

- [ ] Étape 1 : `shorty.py --help` prend moins de 3,5 s, médiane de cinq essais, application ouverte. Un test vérifie que charger `tools.cli` ne charge ni `scipy` ni `yt_dlp`.
- [ ] Étapes 1 et 5 : sur trois vraies sources, dont une à deux personnes, les décisions de cadrage sont identiques avant et après.
- [ ] Étape 2 : `ruff check` ne signale rien avec les règles du dépôt. Un test montre que le contrôle refuse un import inutilisé, un fichier neuf de 701 lignes et un fichier long qui grossit.
- [ ] Étape 3 : les 5 fonctions ont disparu et plus aucune erreur n'est avalée sans message ni type précis.
- [ ] Étape 4 : aucune ligne de plus de 160 caractères dans `app/ui/*.js`. L'application compilée s'ouvre, et l'accueil, les clips, la bibliothèque et les réglages s'affichent comme avant, captures à l'appui.
- [ ] Étape 5 : aucun module issu du découpage ne dépasse 700 lignes, et `reframer.py` n'a plus de fonction de plus de 250 lignes.
- [ ] `tests/test_render_references.py` réussit sans changer une seule référence.
- [ ] `scripts/check.py full` réussit, dossier de travail propre.
- [ ] Un agent sans contexte a comparé le code à cette fiche.
- [ ] L'utilisateur a regardé et écouté un clip de campagne rendu avant et après.

## Résultats

Rien n'est commencé.
