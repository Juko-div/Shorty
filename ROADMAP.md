# 🗺️ SHORTY AI - FEUILLE DE ROUTE OFFICIELLE (ROADMAP)

Ce document constitue la **source unique de vérité** sur l'état d'avancement des chantiers techniques de Shorty AI.
L'outil est **100% optimisé pour l'IA et les Agents autonomes** (zéro travail manuel, zéro interface graphique superflue).
Chaque composant doit garantir l'absence de divagation ou d'hallucination, des formats d'échange JSON stricts et une empreinte mémoire minimale (< 25 Mo RAM) adaptée au Lenovo ThinkPad (Intel Core i5-8250U, accélération matérielle `h264_qsv`).

---

## 📊 Tableau de Bord des Chantiers Modernes (Architecture Agentic AI)

| N° | Chantier / Amélioration | Description technique | Statut |
|---|---|---|---|
| **01** | **Manifestes Cryptographiques & Skip-Existing** | Module `tools/manifest.py` (`shorty.manifest/v1`) avec empreinte SHA-256 (vidéo source, bornes, plan éditorial, police, options de rendu). Évite tout re-rendu inutile ou falsifié. | ✅ **TERMINÉ & VALIDÉ** |
| **02** | **Rendu Streaming Pillow RGBA vers FFmpeg stdin** | Élimination totale des écritures de frames PNG sur disque. Streaming direct Pillow RGBA vers le pipe `stdin` FFmpeg (`rawvideo`), support Dual Mode et Différence GBRP (1.2 Mo RAM max). | ✅ **TERMINÉ & VALIDÉ** |
| **03** | **Guardrails Sémantiques & Alignement Mot-à-Mot** | Garde-fou strict `tools/curation_guard.py` vérifiant l'alignement mot-à-mot Whisper, la non-troncature des répliques et l'interdiction du replanning/snap non consenti. | ✅ **TERMINÉ & VALIDÉ** |
| **04** | **Diarisation Multimodale Ultra-Légère** | Module `tools/diarization.py` combinant analyse spectrale FFT SciPy ($F_0$ pitch vocal) et dynamiques labiales optiques YuNet (< 15 Mo RAM, sans PyTorch 2Go). | ✅ **TERMINÉ & VALIDÉ** |
| **05** | **Curation Autonome LLM & Boucle de Correction** | Commande `shorty curate` via Gemini Flash (`tools/curate_llm.py`) avec auto-correction guardrail et protocole de handoff vers les sous-agents Antigravity (`shortform-curator`). | ✅ **TERMINÉ & VALIDÉ** |
| **06** | **Architecture 100% Agent IA & CLI JSON Universelle** | Rejet de toute interface web humaine (Studio UI supprimé). Sorties `--json` normalisées sur toutes les commandes (`info`, `clean`, `list`, `curate-check`, `curate`, `bleep`, `detect-subs`), codes retour machines et suggestions de résolution. | ✅ **TERMINÉ & VALIDÉ** |
| **07** | **B-Rolls & Médias Contextuels Autonomes** | Analyse autonome du transcript pour détecter les entités/concepts clés nécessitant un support visuel (icônes, stickers, captures contextuelles, zoom punch) et incrustation dynamique sans surcoût CPU. | 🚀 **EN COURS** |
| **08** | **Curation Spéciale Émissions TV, Talk-Shows & Divertissement** | Détection automatique des clashs, malaises, répliques cinglantes, fous rires et défis (ex: Snack Wars, Hot Ones) avec formatage de hooks psychologiques axés réaction. | 📋 **PLANIFIÉ** |

---

## 📌 Règles d'Exécution Strictes pour les Agents
1. **Zéro Interface Web / Humaine** : L'outil est piloté exclusivement par des Agents IA via CLI et JSON.
2. **Empreinte ThinkPad Légère** : Aucune dépendance lourde non justifiée (pas de gros frameworks ML de plusieurs Go). Standard library + `scipy`, `cv2`, `PIL`.
3. **Validation Continue** : 100% des tests unitaires (`python -m unittest discover -s tests`) doivent être au vert à chaque étape.
4. **Mise à jour de la Roadmap** : Dès qu'un chantier est complété, le tableau est actualisé.
