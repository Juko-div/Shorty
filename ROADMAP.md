# 🗺️ SHORTY AI - FEUILLE DE ROUTE OFFICIELLE (ROADMAP)

Ce document constitue la **source unique de vérité** sur l'état d'avancement des chantiers techniques de Shorty AI.
Aucun agent ne doit dévier ou improviser des chantiers hors de cette feuille de route sans validation explicite de l'utilisateur.

---

## 📊 Tableau de Bord des Chantiers

| N° | Chantier / Amélioration | Description technique | Statut |
|---|---|---|---|
| **01** | **Vitesse & Parallélisation Multi-Clips** | Exécution multi-threads via `concurrent.futures.ThreadPoolExecutor(max_workers=2)` exploitant Intel QuickSync en parallèle. | ✅ **TERMINÉ** (gain x2.5 validé : 15 clips en 2m27s) |
| **01b** | **Intro Hook & Badge Invités Whop** | Affichage temporaire ($0 \rightarrow 3\text{s}$) du hook et du badge de nom d'invité (`--title-duration 3.0` + `--guest-name`) pour valider les règles strictes de rémunération sans masquer les visages. | ✅ **TERMINÉ** |
| **01c** | **Système de Campagnes & Profils Sponsor** | Chargement de profils de campagne JSON (`--campaign <id>`), intégration du watermark en coin sécurisé et rotation de légendes. | ✅ **TERMINÉ** |
| **02** | **Détection Automatique des Sous-titres Existants** | Analyse par vision (`tools/subtitles_detector.py`) détectant le texte contrasté avec bordure sombre et alignement horizontal pour activer automatiquement `--no-subs` (avec commande `detect-subs` et drapeau `--force-subs`). | ✅ **TERMINÉ** |
| **03** | **Détection de Hooks Spéciale Fictions / Dialogues** | Algorithme de scoring narratif & substance (`tools/detector.py`) filtrant les débuts mous/filler, valorisant les anecdotes à fort enjeu (chiffres, procès, drama) et générant des titres viraux éditoriaux soignés. | ✅ **TERMINÉ** |
| **03b** | **Moteur de Hooks Psychologiques & Rétention 200 Views** | Trimming chirurgical du fluff initial (`find_punchy_start_point`), formulation de titres viraux à curiosité ouverte (*Open Loop* / *Stakes*), ciblage du sweet-spot de complétion 18-28s et ombre portée douce sous-titres Iman Gadzhi (`shadow: 2.5`). | ✅ **TERMINÉ** |
| **03c** | **Active Speaker Tracking Audio-Visuel (Acoustique F0 + Ancrage Plans Solo)** | Calibration acoustique instantanée F0 (Hz) sur les plans solo YuNet, élimination des faux positifs de mastication/rires silencieux dans les plans larges (Snack Wars), suivi infaillible du locuteur actif et suppression des micro-sauts de cadrage. | ✅ **TERMINÉ** |
| **04** | **Bleeping & Bruitages de Censure Modulaires** | Détection Whisper des jurons (`tools/bleeper.py`), masquage dans les sous-titres ASS (`f***`, `p*****`), bibliothèque extensible de bruitages (`--bleep-sound`) : pouic de canard élastique Rubberband (`duck`), tintement de pièces d'or / cash register (`coin` / `cling`), clochette de comptoir (`bell` / `ding`), et bip 1000Hz broadcast (`sine`). | ✅ **TERMINÉ** |
| **04b** | **Débruitage Vocal IA Léger (RNNoise)** | Débruitage vocal IA optionnel (RNNoise / `arnndn`). Modèles archivés dans `models/`. | ⏸️ **MIS EN PAUSE** (Désactivé à la demande - Conservation du son d'origine natif) |
| **05** | **Interface Web Interactive (Studio Shorty UI)** | Tableau de bord local FastAPI (`http://localhost:8000`) avec player vidéo HTML5, timeline, presets 1-clic et copie instantanée des légendes. | ⏳ **EN ATTENTE** (Documenté dans `interface_parametres_clipping.md`) |
| **06** | **Framework Kane Kallaway & Rétention Absolue** | Elimination du throat-clearing à 0s, respect strict de la règle "1 clip = 1 idée atomique", amortissement acoustique naturel (180-350ms, fiche `[AUD-03]`), persistance visuelle des sous-titres jusqu'à la dernière frame (`subtitles.py`) et adaptation aux contraintes de campagne (arcs riches $\ge 20.5$s vs organique 12-16s). | ✅ **TERMINÉ** |
| **07** | **Architecture Multi-Agents & Curateur Éditorial (`shortform-curator`)** | Découplage de l'intelligence : Whisper local pour la transcription horodatée, subagent IA officiel (`shortform-curator`) pour la curation narrative et l'analyse psychologique des hooks, moteur Python FFmpeg/Boundary Snapper pour le rendu batch ultra-rapide. | ✅ **TERMINÉ** |
| **08** | **Curation IA Émissions Télé, Talk-Shows & Divertissement** | Évolution du moteur et du sous-agent curateur au-delà des podcasts : détection des joutes verbales/clashs, répliques cinglantes, fous rires/malaises, gaffes d'invités, défis/jeux à suspense (ex: Snack Wars, Hot Ones, jeux télé) et formatage de hooks axés sur les réactions et l'insolite. | 📋 **PLANIFIÉ** |

---

## 📌 Règle d'Exécution pour les Agents
1. Traiter les chantiers **dans l'ordre des priorités**.
2. Valider chaque étape par des tests unitaires automatisés (`python -m unittest discover -s tests`).
3. Mettre à jour ce tableau dès qu'un chantier passe à l'état ✅ **TERMINÉ**.
