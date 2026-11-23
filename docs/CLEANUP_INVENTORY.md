# Inventaire de nettoyage — documentation uniquement

État observé le 6 novembre 2026. **Aucun script, export, source ou asset n'a été
déplacé ou supprimé.** Plusieurs éléments sont non suivis ou déjà modifiés : ils
sont traités comme du travail existant, pas comme des déchets.

## Consolidation des consignes

| Fichier | Rôle après consolidation |
|---|---|
| `AGENTS.md` | Contrat portable concis de fonctionnement |
| `GEMINI.md`, `agent.md` | Renvois relatifs vers le contrat, sans règles concurrentes |
| `docs/ARCHITECTURE.md` | Artefacts, CLI, contrat JSON, portabilité et limites |
| `docs/agents/*.md` | Responsabilités et livrables des deux sous-agents |
| `README.md` | Utilisation et workflow à jour, autres styles conservés |
| `ROADMAP.md` | État et priorités sans promesse d'infaillibilité |
| `styles/editorial.json`, `styles/kinetic.json`, `styles/motion.json` | Chartes machine des templates de sous-titres complexes |
| `QUALITY_AUDIT.md`, `TROUBLESHOOTING.md` | Historique de diagnostics conservé ; ne remplace pas la charte actuelle |

Retirés des consignes actives : anciennes commandes `auto` annonçant un rendu
autonome, approbation finale heuristique, `--skip-existing` recommandé sans
manifeste, chemins `file:///C:/...`, valeurs typographiques concurrentes et
strobe systématique. Ces changements portent sur les documents, pas les exports.

## Prototypes présents, à conserver en l'état

| Emplacement / exemples | Nature | Traitement proposé, après accord seulement |
|---|---|---|
| `scratch/build_1to1_card_video.py`, `build_1to1_tight_video.py`, `build_dubellay_playfair_video.py`, `build_melodrame_diff_video.py` | Rendus comparatifs ad hoc | Archives expérimentales ; ne pas les utiliser comme entrée de production |
| `scratch/extract_1to1_frames.py`, `extract_diff_frames.py`, `extract_dubellay_frames.py`, `extract_official_frames.py`, `replace_audio.py` | Extraction et manipulation pour essais | Examiner dépendances et sorties avant tout classement |
| `scratch/test_*.py`, `check_transcribe_keys.py` | Mesures, polices et géométrie | Ne pas confondre avec la suite officielle `tests/` |
| `experiments/build_master_clone.py`, `render_reel2_clone.py`, `create_ass.py`, `test_hook_layouts.py` | Clonage de référence et layouts ASS | Garder les sources de recherche ; CLI officielle pour les nouveaux rendus |
| `experiments/calc_exact_size.py`, `check_font_names.py`, `check_font_render.py`, `list_heavy_fonts.py`, `measure_fonts.py` | Mesures typographiques | Évaluer une éventuelle consolidation générique, sans déplacement actuel |
| `experiments/extract_words.py`, `get_clean_frame.py`, `lhm_words.json`, `*.ass` | Données et artefacts de prototypes | Conserver les associations script / source / aperçu |
| `experiments/kallaway_clean.txt`, `kallaway_sub.en.vtt` | Références de recherche | Conserver, pas de suppression au titre des doublons de consignes |
| `scripts/` | Dossier vide observé | Pas de suppression nécessaire ; aucun pipeline officiel à inventer ici |

`scratch/` et `experiments/` ne sont pas des autorités éditoriales. Leur présence
n'autorise ni leur exécution ni leur suppression. L'inventaire est indicatif,
pas une liste de fichiers jetables.

## Données, exports et assets hors périmètre

- `input/`, `experiments/inputs/` : sources, à préserver.
- `output/`, `experiments/previews/` : exports de production et essais existants,
  à préserver ; la destination d'un nouveau test reste `experiments/previews/`.
- `campaigns/` : briefs et plans existants. Une ancienne liste n'est pas une
  approbation `shorty.curation/v1` ; migrer via aperçu ou refaire la curation.
- `temp/` : caches et plans de reprise possibles ; vérifier leur usage avant
  nettoyage, ne pas supposer qu'il ne contient que Whisper.
- `assets/plans/`, `assets/fonts/`, `assets/audio/`, `assets/audio_backup_old/` :
  travail local à préserver. Plusieurs polices (dont SF Pro, STIX, Relationship
  et Du Bellay) et sons sont non suivis. Un clone seul n'est pas reproductible ;
  disponibilité et licences doivent être vérifiées avant distribution.
- `models/`, configurations, code et tests : aucun changement dans cette passe.
- Configurations propres aux hôtes : aucune création/modification de `.opencode`
  ou autre installation automatique de sous-agents.

## Avant un futur nettoyage physique

Obtenir l'accord sur une liste exacte, relever le statut Git et les références
aux chemins, préserver les associations et sauvegarder les éléments non suivis.
Préférer une migration vérifiable à une suppression. Ne jamais appliquer une
purge large ou un reset pour rendre l'arborescence « propre ».
