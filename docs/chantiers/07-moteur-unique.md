# Chantier 7 · Un seul moteur : retirer Shorty 3, livrer une campagne

Validée par l'utilisateur le : 23 décembre 2026, dans la conversation (« Je valide la fiche 7 »).

## But

Shorty ne garde que le moteur qui rend les clips de campagne. Le second moteur, Shorty 3, qui sert aux vidéos racontées avec des images et aux projets à plusieurs pistes, est retiré. Une vraie campagne est ensuite livrée avec le moteur restant.

Décision de l'utilisateur, 23 décembre 2026 : « retire tt ce qui concerne Shorty 3 les rendus racontées image ». La première version de cette fiche proposait de fusionner les deux moteurs.

## Ce qui disparaît

| Élément | Détail |
|---|---|
| Vidéos racontées | Commande `shorty story` et voix de synthèse associée |
| Projets à plusieurs pistes | Commande `shorty project`, leur SDK, leurs aperçus, leur cache et leurs tâches de fond |
| Campagne vers projet | Option `batch --save-project` et celles qui en dépendent |
| Outils MCP des projets | Tous, sauf ceux des clips : `effects`, `sounds`, `clip-show`, `clip-preview`, `clip-edit` |
| Code | Environ 4 000 lignes dans `tools/`, plus les scripts de mesure de Shorty 3 |
| Tests | Environ 80 tests qui ne vérifient que ce code. `check.py` refuse d'habitude qu'un test disparaisse : la validation de cette fiche vaut accord pour ceux-là seulement, et leur liste figurera dans les résultats |
| Documents | Guides Shorty 3. Les anciens audits restent, comme historique |

Tout reste récupérable dans l'historique Git.

## Périmètre

| Étape | Contenu |
|---|---|
| 1 · Séparer | Les outils MCP des clips passent dans leur propre fichier. Les tests utiles aux campagnes sont détachés de Shorty 3 |
| 2 · Retirer | Le code, les tests et les documents listés plus haut |
| 3 · Un seul lancement | `tools/duo_revision.py` et `tools/silence_cutter.py` passent par `tools/ffmpeg.py` |
| 4 · Révision de duo | Elle devient un montage, corrigible avec `clip edit` |
| 5 · Campagne | `campaign run` appelle des fonctions au lieu de fabriquer des arguments de ligne de commande |
| 6 · Vraie campagne | Une campagne choisie par l'utilisateur, du brief à la livraison |

## On ne touche pas

- L'image et le son des clips de campagne.
- Les commandes, options et fichiers JSON des campagnes et des clips.
- Les vidéos et projets déjà produits par l'utilisateur, dans `output/` et `experiments/`. Les vidéos restent lisibles, mais les projets Shorty 3 ne pourront plus être ouverts avec cette version.
- Le réglage des sons, reporté : voir [Plus tard](../PLUS_TARD.md).

## Preuve attendue

- [x] Plus aucun code, commande, test ou guide actif ne parle de Shorty 3. Recherche dans le dépôt à l'appui.
- [x] Liste des tests retirés, chacun ne vérifiant que Shorty 3. Quatre protégeaient aussi autre chose : réécrits, voir les résultats.
- [x] Un seul fichier encode les vidéos livrées, vérifié par `check.py`. Les fichiers temporaires d'analyse sont à part.
- [x] Le serveur MCP répond avec les cinq outils des clips.
- [x] Une révision de duo donne la même image et le même son qu'avant, et se corrige avec `clip edit`. Avec les petits écarts notés dans les résultats.
- [x] Lignes de code avant et après.
- [x] Les 186 combinaisons et les huit clips de référence passent, sans remplacer un clip.
- [x] Une vraie campagne est livrée et validée par l'utilisateur. Accord du 23 décembre 2026 : « Ils me conviennent ».
- [x] `check.py full` réussi.

## Résultats

| Preuve | Résultat |
|---|---|
| Lignes de code | `tools/` : 27 853 avant, 23 860 après. `tests/` : 5 731, puis 2 880. `scripts/` : 2 389, puis 1 707 |
| Clip de campagne Lacy refait | Identique à l'octet près |
| Campagne synthétique coupée puis reprise | Les 12 contrôles de `scripts/bench_campaign_run.py` réussis |
| Révision de duo | Son identique, images identiques au pixel avant compression sur un essai de 3 s. Écarts : une image de décalage (17 ms), parfois une image de moins à la fin, et la compression des autres clips (crf 20 au lieu de 19) |
| Vraie campagne | Caylus x Good Kernel : 3 clips de 21, 36 et 25 s, contrôle de campagne réussi, validés par l'utilisateur |
| `check.py full` sur `b4fc2eb` | Réussi : 168 tests, 1 ignoré, 397 s. Aucun clip de référence remplacé. Seuls des documents ont changé depuis |

- **Relecture par un agent sans contexte** : défauts corrigés dans `b4fc2eb`, non relus une seconde fois. Elle a montré que quatre tests retirés protégeaient aussi le serveur MCP et le refus d'envoyer une transcription en ligne. Ces protections sont revenues dans `tests/test_mcp_server.py`.
- **Garde-fou** : `check.py` accepte un retrait de tests seulement s'il figure dans une fiche validée, dans la limite du nombre annoncé.
- **Ce que la campagne a montré** : le cadrage « jeu en haut, webcam en bas » a demandé une correction après le rendu. Noté dans [Plus tard](../PLUS_TARD.md), avec la hauteur des sous-titres et les mots coupés par Whisper.
- **Commande `compact`** : elle plantait à l'encodage, réparée et testée.

### Tests retirés

Retrait maximum convenu : 85 tests

85 tests, chacun ne vérifiant que Shorty 3, le dernier retiré avec la révision de duo. Des tests sont ajoutés dans les mêmes commits, `architecture_debt.json` n'enregistre donc que la différence. Deux tests sur la relecture de la source portaient sur un projet : ils sont gardés, réécrits pour la source d'un clip.

- `test_campaign_project` : `strict_import_reopens_prepared_cut_with_audio_and_words`, `draft_reports_omissions_and_preserves_an_editable_title`, `plan_and_transcript_fingerprints_block_changed_inputs`, `incompatible_plans_are_refused_even_as_drafts`, `destination_must_be_new_json_and_a_failed_write_leaves_originals`
- `test_campaign_project_duo` : `split_profile_imports_adjusted_bounds_as_two_editable_views`, `refuses_strict_import_conflicting_choices_and_ambiguous_faces`, `conflicting_approved_clip_mode_is_refused`, `anchors_preserve_draft_safety_without_blocking_a_video_only_draft`, `unchanged_anchor_allows_subtitle_track`
- `test_campaign_project_subtitles` : `import_generates_an_independent_editable_draft_track`, `option_requires_an_explicit_draft_and_enabled_campaign_subtitles`, `existing_editorial_plan_is_refused`, `no_usable_words_prevents_creation`, `unchanged_boundary_anchor_is_allowed_but_a_correction_is_refused`
- `test_campaign_title_import` : `full_layout_is_default_for_compatible_drafts_only`, `guests_keywords_other_formats_and_advercase_keep_generic_title`, `custom_font_keeps_existing_external_reference_refusal`, `disabled_title_does_not_add_a_title_item_or_provenance_layout`, `missing_local_emoji_keeps_generic_title`, `project_title_layout_is_optional_and_validated`
- `test_campaign_title_layout` : `only_full_unstyled_text_is_supported`, `full_requires_nonblank_text_within_project_limit`, `overlay_matches_campaign_pixels_at_both_sizes`, `offline_emoji_asset_changes_fingerprint`, `cache_tracks_font_file`, `full_title_bypasses_scene_cache`, `preview_cut_and_title_restoration`
- `test_engine_audio` : `title_is_not_an_audio_dependency`
- `test_engine_characterization` : `window_composes_at_fractional_cut`, `empty_window_and_invalid_input`
- `test_engine_clipping` : `two_cuts_share_source_and_map_words`
- `test_engine_project` : `times_and_pages`, `patch_and_history`
- `test_engine_validation` : `legacy_document_can_be_checked_without_touching_media`, `reports_document_diagnostics_without_media`, `validates_cues_and_framing_as_document_rules`, `local_adapter_checks_file_and_digest`, `local_adapter_checks_streams_and_source_bounds_with_one_probe`
- `test_preview_seek` : `refuses_incompatible_or_uncertain_metadata`, `fractional_preview_matches_decoded_video_and_audio`
- `test_project_bleep` : `window_uses_absolute_project_seconds_and_half_open_boundaries`, `no_words_differs_from_no_detection_and_ignores_corrected_subtitles`, `exact_audio_mirror_can_share_the_video_transcript`, `exact_end_remains_exclusive_after_mapping_large_source_offsets`, `cli_sdk_and_mcp_share_language_filter_and_pagination`, `limited_inputs_and_tool_discovery`
- `test_project_edits` : `cli_creates_and_updates_title_readable_by_sdk`, `subtitle_revision_preserves_independent_title`, `invalid_subtitle_edits_are_atomic`, `render_and_mid_cue_preview_preserve_overlay_phase_and_audio`
- `test_project_edits_mcp` : `targeted_edits_across_mcp_sdk_cli`, `malformed_and_stale_requests_are_side_effect_free`
- `test_project_framing` : `interval_edits_preserve_other_decisions`, `duo_render_window_and_targeted_restore`
- `test_project_group_edits` : `one_media_validation_and_restore`, `dry_run_noop_and_invalid_batches_leave_files_untouched`, `dry_run_attention_range_covers_old_and_new_intervals`, `dry_run_validates_candidate_structure_without_probing_media`, `revision_rechecked_inside_writer_and_media_failure_is_atomic`, `json_cli_sdk_mcp_agree_and_tools_discover_schema`
- `test_project_long_render` : `legacy_syntax_only_for_unrecognized_modern_flag`, `other_failure_is_revealed_and_cleans_files`, `real_long_duo_graph_with_subtitles`
- `test_shorty3_cache` : `interrupt_resume_invalidate_and_synchronize`, `boundaries_and_media_hash`
- `test_shorty3_integration` : `cut_sync_and_history`, `mcp_to_cli`
- `test_shorty3_motion` : `window_preserves_motion_and_fades`, `mcp_survives_invalid_arguments`, `bad_colour_and_structure_rejected`
- `test_shorty3_story` : `story_revisions_and_local_review`, `failed_story_does_not_overwrite_project`
- `test_shorty3_unit` : `window_and_word_mapping`, `revision_conflict_and_restore_snapshot`, `invalid_project_and_missing_file`, `cloud_refinement_denied_with_keys`, `mcp_unicode`
- `test_reliability (verrous de projet)` : `project_lock_is_respected_then_recovered`, `job_lock_is_respected_then_recovered`, `queued_job_follows_its_process`
- `test_face_observations (suivi de projet)` : `same_observations_reproduce_old_solo_and_duo_trajectories`, `empty_and_ambiguous_observations`, `collect_once_then_resolve_both_layouts`
- `test_media_pipeline` : `import_selection_validates_plan_and_preserves_source`
