# L'application Shorty

La fiche est dans [docs/chantiers/13-application.md](../docs/chantiers/13-application.md).

- `ui/` : l'interface, en HTML, CSS et JavaScript, sans étape d'assemblage.
- `src-tauri/` : la fenêtre, en Rust. Elle garde ouvert `tools/app_service.py`, qui répond avec le code de Shorty.

Les sorties viennent du dossier `output/`. Les vidéos sources viennent de `input/`, de `experiments/inputs/` et du dossier `input/` de chaque campagne. La fenêtre surveille ces dossiers. Leurs petites images sont gardées dans `temp/app` : on peut supprimer ce dossier, il se refait.

La bibliothèque montre ce que Shorty possède : `tools/caption_styles/`, `assets/fonts/`, `assets/music/`, les sons, les cadres et les ambiances du moteur, et les tables `.cube` de `input/`, `assets/` et `campaigns/`. Ajouter une ressource à sa place suffit. `ui/donnees.js` ne contient que des noms français, facultatifs.

Compiler, depuis `app/src-tauri` : `cargo build --release --features custom-protocol`. Rust 1.95 suffit.

L'application utilise le dépôt où elle a été compilée. Depuis une copie de travail sans vidéos, `SHORTY_HOME` indique le dossier qui contient `output/` et `assets/`.
