# 🛠️ SHORTY AI - PROBLÈMES RENCONTRÉS & SOLUTIONS VALIDÉES (TROUBLESHOOTING)

Ce document est le **registre officiel et la base de connaissances** de tous les problèmes, bugs, comportements anormaux rencontrés lors du développement et de l'exploitation de Shorty AI, accompagnés de leurs **solutions validées**.

---

## ⚡ RÈGLE D'OR D'UTILISATION POUR L'AGENT IA

> [!IMPORTANT]
> **CONSULTATION SYSTÉMATIQUE & ENRICHISSEMENT OBLIGATOIRE**
> 1. **Avant d'investiguer ou de corriger un problème** : L'IA DOIT obligatoirement parcourir ce document pour vérifier si le cas s'est déjà produit et appliquer immédiatement la solution validée.
> 2. **Dès qu'un nouveau problème est résolu** : L'IA DOIT obligatoirement consigner le cas dans ce fichier selon le gabarit officiel ci-dessous. Ne jamais laisser une solution validée non documentée.

### 📋 Gabarit pour l'ajout d'une nouvelle solution
```markdown
### 🔴 [ID-XX] Titre clair du problème
- **Symptôme / Erreur** : Message d'erreur exact ou comportement anormal observé.
- **Contexte / Déclencheur** : Commande exécutée, environnement, format source.
- **Cause racine** : Explication technique de l'origine du dysfonctionnement.
- **Solution validée** : Procédure ou modification de code validée résolvant le problème.
- **Fichiers concernés** : `tools/...`, `config.py`, etc.
- **Vérification** : Commande ou test unitaire validant le correctif.
```

---

## 📑 SOMMAIRE DES PROBLÈMES RÉSOLUS

- [Audit qualité novembre 2026](#audit-qualité-novembre-2026) : rendu éditorial, cadrage card et titres hors contexte.

- [1. FFmpeg & Filtres Graphiques (Windows, Chemins, Formats)](#1-ffmpeg--filtres-graphiques-windows-chemins-formats)
  - [FF-01 : Erreur d'analyse de chemin Windows avec le filtre `ass=`](#ff-01--erreur-danalyse-de-chemin-windows-avec-le-filtre-ass)
  - [FF-02 : Échec ou plantage de l'encodeur matériel Intel QuickSync (`h264_qsv`)](#ff-02--échec-ou-plantage-de-lencodeur-matériel-intel-quicksync-h264_qsv)
  - [FF-03 : Sous-titres en mode Difference corrompus ou invisibles sans format GBRP](#ff-03--sous-titres-en-mode-difference-corrompus-ou-invisibles-sans-format-gbrp)
  - [FF-04 : Conflits de répertoires de polices (`fontsdir`) sur Windows](#ff-04--conflits-de-répertoires-de-polices-fontsdir-sur-windows)
- [2. Concurrence & Gestion des Fichiers Temporaires](#2-concurrence--gestion-des-fichiers-temporaires)
  - [CONC-01 : Écrasement des fichiers de sous-titres ASS lors du rendu multi-clips](#conc-01--écrasement-des-fichiers-de-sous-titres-ass-lors-du-rendu-multi-clips)
  - [CONC-02 : Accumulation de résidus temporaires entre sessions de vidéos différentes](#conc-02--accumulation-de-résidus-temporaires-entre-sessions-de-vidéos-différentes)
- [3. Détection Visuelle & Formats Vidéos](#3-détection-visuelle--formats-vidéos)
  - [VIS-01 : Double sous-titrage superposé sur vidéos déjà sous-titrées (Reels, TikTok)](#vis-01--double-sous-titrage-superposé-sur-vidéos-déjà-sous-titrées-reels-tiktok)
  - [VIS-02 : Rognage destructeur appliqué par erreur sur une vidéo nativement verticale](#vis-02--rognage-destructeur-appliqué-par-erreur-sur-une-vidéo-nativement-verticale)
  - [VIS-03 : Conflit d'options entre mode de cadrage (ex: card 1:1 rounded) et split-screen](#vis-03--conflit-doptions-entre-mode-de-cadrage-ex-card-11-rounded-et-split-screen)
  - [VIS-04 : Active Speaker Tracking : Faux positifs de mastication & Cadrage du mauvais locuteur (Snack Wars / Podcasts)](#vis-04--active-speaker-tracking--faux-positifs-de-mastication--cadrage-du-mauvais-locuteur-snack-wars--podcasts)
  - [VIS-05 : Décalage spatial des sous-titres en format Tri-Zone (smart) : texte flottant sur la vidéo au lieu du bandeau inférieur](#vis-05--décalage-spatial-des-sous-titres-en-format-tri-zone-smart--texte-flottant-sur-la-vidéo-au-lieu-du-bandeau-inférieur)
  - [VIS-06 : Faux split-screen sur B-rolls, graphiques ou plans solo >10s](#vis-06--faux-split-screen-sur-b-rolls-graphiques-ou-plans-solo-10s)
  - [VIS-07 : UnboundLocalError 'crop_size' en mode Card lors de détection d'un plan unique](#vis-07--unboundlocalerror-crop_size-en-mode-card-lors-de-détection-dun-plan-unique)
- [4. Audio, Synchronisation & Censure (Bleeping)](#4-audio-synchronisation--censure-bleeping)
  - [AUD-01 : Mots tronqués ou coupés en début / fin d'extrait](#aud-01--mots-tronqués-ou-coupés-en-début--fin-dextrait)
  - [AUD-02 : Désynchronisation audio lors de l'application du bleep sonore](#aud-02--désynchronisation-audio-lors-de-lapplication-du-bleep-sonore)
  - [AUD-03 : Coupure brutale en fin de vidéo : voix écourtée et disparition instantanée du sous-titre](#aud-03--coupure-brutale-en-fin-de-vidéo--voix-écourtée-et-disparition-instantanée-du-sous-titre)
  - [AUD-04 : Censure comique élastique (pouic de canard) : hachage artificiel par boucle vs étirement spectral continu](#aud-04--censure-comique-élastique-pouic-de-canard--hachage-artificiel-par-boucle-vs-étirement-spectral-continu)
  - [AUD-05 : Effet "défilement" continu et désynchronisation des sous-titres karaoké sur les silences](#aud-05--effet-défilement-continu-et-désynchronisation-des-sous-titres-karaoké-sur-les-silences)
  - [AUD-06 : Désynchronisation temporelle (sous-titres en avance) sur conteneurs MPEG-TS / Live Streams](#aud-06--désynchronisation-temporelle-sous-titres-en-avance-sur-conteneurs-mpeg-ts--live-streams)
- [5. Règles Whop, Sponsors & Titres d'Accroche](#5-règles-whop-sponsors--titres-daccroche)
  - [WHOP-01 : Rejet pour visage masqué par le bandeau de titre](#whop-01--rejet-pour-visage-masqué-par-le-bandeau-de-titre)
  - [WHOP-02 : Rejet de rémunération Whop pour absence du nom des invités](#whop-02--rejet-de-rémunération-whop-pour-absence-du-nom-des-invités)
- [6. Algorithme, Rétention & Structure Éditoriale (Format Court)](#6-algorithme-rétention--structure-éditoriale-format-court)
  - [RET-01 : Chute de rétention causée par hésitations initiales (Throat-Clearing) et durées excessives](#ret-01--chute-de-rétention-causée-par-hésitations-initiales-throat-clearing-et-durées-excessives)
- [7. Typographie & Rendu Graphique (Polices, Glyphes, Symboles)](#7-typographie--rendu-graphique-polices-glyphes-symboles)
  - [FONT-01 : Police Advercase : Caractères spéciaux (%, ', \", accents) manquants, invisibles ou remplacés par un logo watermark circulaire](#font-01--police-advercase--caractères-spéciaux---accents-manquants-invisibles-ou-remplacés-par-un-logo-watermark-circulaire)
  - [FONT-02 : Troncature brutale des titres longs (mots de fin disparus après 2 lignes)](#font-02--troncature-brutale-des-titres-longs-mots-de-fin-disparus-après-2-lignes)
- [8. Environnement Windows & CLI (PowerShell / CMD)](#8-environnement-windows--cli-powershell--cmd)
  - [WIN-01 : Le caractère pourcentage `%` disparaît des arguments CLI sous PowerShell / CMD](#win-01--le-caractère-pourcentage--disparaît-des-arguments-cli-sous-powershell--cmd)

---

## 1. FFmpeg & Filtres Graphiques (Windows, Chemins, Formats)

### 🔴 [FF-01] Erreur d'analyse de chemin Windows avec le filtre `ass=`
- **Symptôme / Erreur** : `[Parsed_ass_0 @ ...] Unable to parse option value 'C:\path\to\file.ass'` ou `No such file or directory`.
- **Contexte / Déclencheur** : Exécution de FFmpeg sous Windows avec le filtre de sous-titrage ASS.
- **Cause racine** : FFmpeg utilise les caractères `:` et `\` comme séparateurs d'options et de sous-filtres. Les chemins Windows de type `C:\dossier\fichier.ass` brisent la syntaxe FFmpeg.
- **Solution validée** :
  Convertir les backslashes en forward slashes, puis échapper les deux-points du lecteur Windows :
  ```python
  ass_escaped = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")
  ```
- **Fichiers concernés** : `tools/cutter.py` (lignes 172-176).
- **Vérification** : `python -m unittest tests/test_cutter.py` ou rendu avec `--sub-template karaoke`.

---

### 🔴 [FF-02] Échec ou plantage de l'encodeur matériel Intel QuickSync (`h264_qsv`)
- **Symptôme / Erreur** : `Error initializing output stream: Error while opening encoder for output stream #0:0 - maybe incorrect parameters such as bit_rate, rate, width or height`.
- **Contexte / Déclencheur** : Machine sans GPU Intel compatible ou pilote QuickSync indisponible.
- **Cause racine** : Passer directement `-c:v h264_qsv` sans tester au préalable la capacité de la machine entraîne un crash complet du rendu.
- **Solution validée** :
  Tester dynamiquement le support de l'encodeur via une commande FFmpeg probe sur un flux synthétique lavfi avant de l'adopter. Si le code retour != 0, basculer automatiquement sur `libx264` :
  ```python
  def test_encoder_support(encoder_name: str) -> bool:
      cmd = [exe, "-f", "lavfi", "-i", "nullsrc=s=64x64:d=0.1", "-c:v", encoder_name, "-f", "null", "-"]
      return subprocess.run(cmd, capture_output=True).returncode == 0
  ```
- **Fichiers concernés** : `tools/ffmpeg.py` (`test_encoder_support`, `get_optimal_encoder`).
- **Vérification** : `python shorty.py info`.

---

### 🔴 [FF-03] Sous-titres en mode Difference corrompus ou invisibles sans format GBRP
- **Symptôme / Erreur** : Artefacts de couleur magenta/verts ou sous-titres noirs transparents avec le filtre `blend=all_mode=difference`.
- **Contexte / Déclencheur** : Utilisation du template de sous-titres `difference` ou `difference_inter`.
- **Cause racine** : L'inversion par différence nécessite un espace colorimétrique RGB pur (`gbrp`). En espace YUV (format vidéo natif), le blending soustrait des canaux de chrominance au lieu de l'intensité lumineuse.
- **Solution validée** :
  Forcer la conversion explicite en `format=gbrp` sur la vidéo et sur le calque de sous-titres avant le `blend`, puis reconvertir en `format=yuv420p` pour l'encodage final :
  ```text
  color=c=black:s=1080x1920:r=30:d=...,ass='...',format=gbrp[subs];
  [vid_in]format=gbrp[vid];
  [vid][subs]blend=all_mode=difference,format=yuv420p[v]
  ```
- **Fichiers concernés** : `tools/cutter.py` (lignes 181-188).
- **Vérification** : Rendu d'essai dans `experiments/previews/` avec `--sub-template difference`.

---

### 🔴 [FF-04] Conflits de répertoires de polices (`fontsdir`) sur Windows
- **Symptôme / Erreur** : Police système non chargée dans libass ou avertissement `Fontconfig error: Cannot load default config file`.
- **Contexte / Déclencheur** : Rendu de sous-titres utilisant des typographies modernes (ex: *The Bold Font*, *Inter*, *Montserrat*).
- **Cause racine** : Sur Windows moderne, les polices utilisateur sont installées dans `%LOCALAPPDATA%\Microsoft\Windows\Fonts` et non dans `C:\Windows\Fonts`.
- **Solution validée** :
  Définir un dossier prioritaire `assets/fonts` dans le projet, avec fallback sur le dossier de polices utilisateur de Windows, et échapper les `:` dans `fontsdir` :
  ```python
  user_fonts = os.path.expanduser('~/AppData/Local/Microsoft/Windows/Fonts').replace('\\', '/')
  assets_fonts = str(Path("assets/fonts").resolve()).replace('\\', '/')
  font_dir = assets_fonts if os.path.exists(assets_fonts) else user_fonts
  fonts_arg = f":fontsdir='{font_dir.replace(':', chr(92) + ':')}'" if os.path.exists(font_dir) else ""
  ```
- **Fichiers concernés** : `tools/cutter.py`.
- **Vérification** : Rendu vérifiant l'affichage de la police *The Bold Font*.

---

## 2. Concurrence & Gestion des Fichiers Temporaires

### 🔴 [CONC-01] Écrasement des fichiers de sous-titres ASS lors du rendu multi-clips
- **Symptôme / Erreur** : En mode batch ou auto multi-threads, plusieurs clips finissent avec le texte de sous-titres d'un autre clip.
- **Contexte / Déclencheur** : Rendu accéléré multi-clips (`ThreadPoolExecutor(max_workers=2)`).
- **Cause racine** : Un nom de fichier temporaire statique (`temp/sub_clip.ass`) était partagé entre les threads concurrents.
- **Solution validée** :
  Assigner un identifiant unique UUID à chaque fichier de sous-titres temporaire :
  ```python
  import uuid
  slug = final_output.stem
  ass_path = DEFAULT_TEMP_DIR / f"sub_{slug}_{uuid.uuid4().hex[:6]}.ass"
  ```
- **Fichiers concernés** : `tools/cutter.py` (lignes 160-163).
- **Vérification** : `tests/test_cli_flags.py`, test d'export simultané.

---

### 🔴 [CONC-02] Accumulation de résidus temporaires entre sessions de vidéos différentes
- **Symptôme / Erreur** : Le dossier `temp/` s'engorge de centaines de mégaoctets de fichiers `.ass`, `.png`, `.wav` des sessions précédentes.
- **Contexte / Déclencheur** : Traitement de plusieurs vidéos consécutives.
- **Cause racine** : Absence de détection de changement de contexte de travail.
- **Solution validée** :
  Mise en place d'un système de session dans `tools/cleanup.py` : l'empreinte de la vidéo en cours est stockée dans `temp/.last_session_hash`. Dès qu'une nouvelle vidéo est chargée, une purge automatique des temporaires orphelins est déclenchée (en préservant le cache Whisper).
- **Fichiers concernés** : `tools/cleanup.py`, `shorty.py`.
- **Vérification** : `python -m unittest tests/test_cleanup.py`.

---

## 3. Détection Visuelle & Formats Vidéos

### 🔴 [VIS-01] Double sous-titrage superposé sur vidéos déjà sous-titrées (Reels, TikTok)
- **Symptôme / Erreur** : Deux couches de sous-titres illisibles superposées l'une sur l'autre dans le Short final.
- **Contexte / Déclencheur** : Vidéo d'entrée téléchargée depuis Instagram Reels, TikTok ou issue d'un compte de clipping.
- **Cause racine** : Application systématique du filtre ASS Whisper sur des vidéos disposant déjà de sous-titres incrustés "hardcoded" dans les pixels.
- **Solution validée** :
  Module Shorty Vision (`tools/subtitles_detector.py`) qui analyse 10 frames clés dans le tiers inférieur (zone typique des sous-titres). Si un fort contraste avec contours sombres et alignement horizontal est détecté, le système active automatiquement `--no-subs` (outrepassable par `--force-subs`).
- **Fichiers concernés** : `tools/subtitles_detector.py`, `tools/cli.py`.
- **Vérification** : `python shorty.py detect-subs "input/video.mp4"`.

---

### 🔴 [VIS-02] Rognage destructeur appliqué par erreur sur une vidéo nativement verticale
- **Symptôme / Erreur** : Visages coupés au menton ou vidéo zoomée de manière disproportionnée.
- **Contexte / Déclencheur** : Vidéo source déjà au format 9:16 (ex: 1080x1920) traitée en mode automatique.
- **Cause racine** : Application du pipeline de recadrage horizontal (crop 1:1 + flou tri-zone) conçu initialement pour les sources 16:9.
- **Solution validée** :
  Détection automatique de l'aspect ratio source dans `tools/reframer.py` : si `height >= width`, Shorty applique directement un passthrough vertical avec redimensionnement propre `scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2`.
- **Fichiers concernés** : `tools/reframer.py`.
- **Vérification** : `python -m unittest tests/test_reframer.py`.

---

### 🔴 [VIS-03] Conflit d'options entre mode de cadrage (ex: card 1:1 rounded) et split-screen
- **Symptôme / Erreur** : Demande d'un split-screen duo (`--duo-mode split`) sur un format non compatible (`--mode card` ou `--mode smart`), risquant de briser le masque de coins arrondis ou de casser la géométrie Tri-Zone.
- **Contexte / Déclencheur** : Exécution de commandes combinant un format carré ou carte (`card`, `smart`, `blur`) avec `--duo-mode split`.
- **Cause racine** : Le Split-Screen empile deux flux 1080x960 en hauteur 9:16 (incompatible avec une carte carrée 1000x1000 avec masque PNG ou avec le carré 1080x1080 Tri-Zone).
- **Solution validée** :
  Formalisation des invariants dans `formats_spec.json` et validation automatique dans `tools/layout_specs.py` :
  La fonction `validate_and_sanitize_layout_options()` détecte l'incompatibilité, émet un avertissement explicite (`⚠️ [Shorty Formats]`) et bascule proprement le mode duo sur `speaker` (cadrage intelligent dans le carré).
- **Fichiers concernés** : `formats_spec.json`, `tools/layout_specs.py`, `tools/cli.py`.
- **Vérification** : `python shorty.py formats card` et `python -m unittest tests/test_layout_specs.py`.

---

### 🔴 [VIS-04] Active Speaker Tracking : Faux positifs de mastication & Cadrage du mauvais locuteur (Snack Wars / Podcasts)
- **Symptôme / Erreur** : Sur les plans larges à deux personnes (table/podcast/émissions culinaires type Snack Wars), la caméra reste bloquée sur la mauvaise personne ou recadre le vide central (cx=960) au lieu de suivre la personne qui parle.
- **Contexte / Déclencheur** : Vidéos avec des interlocuteurs qui mangent, mâchent, sourient, hochent la tête ou rient en silence pendant que l'autre parle.
- **Cause racine** :
  1. *Faux positif visuel de bouche* : L'analyse purement visuelle (`cv2.absdiff(mouth, prev_mouth)`) mesurait une activité labiale très élevée sur la personne qui mâche (diff=12.15 vs 7.07 pour la personne qui parle réellement).
  2. *Condition de bascule mathématiquement impossible* : Dans `track_active_speaker_two_shot`, la condition `l_ratio > (r_ratio * 1.3)` ne pouvait jamais être satisfaite dès que `r_ratio >= 0.77` ($0.77 \times 1.3 > 1.0$), verrouillant la caméra définitivement.
  3. *Micro-découpages et fallback au centre vide* : Dans `analyze_hybrid_segments`, l'introduction d'un pas régulier de 1.0s créait des micro-intervalles de 20ms à 140ms aux abords des coupures caméra réelles, et retombait sur `width / 2.0 = 960px` (le vide au milieu de la table). De plus, une règle classait à tort les gros plans solo désaxés comme étant du "Duo".
- **Solution validée** :
  1. **Calibration Acoustique F0 & Ancrage Plans Solo** (`calibrate_speakers_audio`) : Shorty identifie les plans solo infaillibles pour mesurer l'empreinte fondamentale vocale (pitch F0) de chaque personne (ex: ~235 Hz pour la voix féminine vs ~110-210 Hz pour la voix masculine) en 0.05 seconde sans aucun modèle lourd.
  2. **Suivi Audio-Visuel Robuste** (`track_active_speaker_two_shot`) : Dans les plans larges, Shorty compare le pitch F0 et l'énergie vocale active pour savoir qui parle. La mastication ou les mimiques de l'auditeur ne peuvent plus voler le cadre.
  3. **Alignement Strict sur les Coupures FFmpeg** (`analyze_hybrid_segments`) : Suppression de la grille artificielle de 1.0s et élimination des micro-cuts de 20ms. Détection DUO multi-échantillonnée exigeant strictement 2 visages simultanés distants de $>380$px.
- **Fichiers concernés** : `tools/reframer.py`, `tests/test_active_speaker.py`, `tools/cli.py`.
- **Vérification** : `python -m unittest tests/test_active_speaker.py` et validation de rendu sur `test_speaker_acoustic_duo_split.mp4` et `test_speaker_acoustic_solo.mp4`.

---

### 🔴 [VIS-05] Décalage spatial des sous-titres en format Tri-Zone (smart) : texte flottant sur la vidéo au lieu du bandeau inférieur
- **Symptôme / Erreur** : En format `--mode smart` (Tri-Zone), les sous-titres flottent au milieu de l'écran ($y \approx 1170\text{px}$) par-dessus les visages ou le torse des personnes, tandis que le bandeau noir inférieur ($y \ge 1500\text{px}$) reste totalement vide. Impression visuelle de décalage et de masquage gênant.
- **Contexte / Déclencheur** : Rendu avec `--mode smart` en utilisant un template de type `gadzhi_*`, `inter_*` ou `clean_bold`.
- **Cause racine** :
  1. *Confusion de repère vertical ASS* : En format 1080x1920 avec `alignment: 2` (bas), `margin_v` représente la distance depuis le bas ($Y = 1920$). Des templates possédaient une valeur `margin_v_tri: 750`, ce qui plaçait la ligne à $1920 - 750 = 1170\text{px}$ (en plein carré vidéo central $1080\times 1080$ qui va de $y = 420$ à $y = 1500$).
  2. *Hachage stroboscopique des mots* : Le paramètre `max_chunk_chars: 11` forçait presque chaque mot à apparaître de manière isolée pendant 150ms-250ms, amplifiant le sentiment de désynchronisation chaotique.
- **Solution validée** :
  1. Dans `tools/subtitles.py`, renforcement de l'invariant `formats_spec.json` pour le mode Tri-Zone : force `alignment = 2` et borne strictement `margin_v = 180` (si $> 350\text{px}$ ou $< 60\text{px}$) pour garantir que les sous-titres restent au centre de la zone noire inférieure ($y \in [1500, 1920]$).
  2. Dans `config.py`, recalibrage de `margin_v_tri: 180` et assouplissement de la cadence (`max_chunk_chars: 16`, `pause_threshold: 0.18`, `max_chunk_duration: 1.1s`) pour un affichage stable par syntagmes lisibles.
- **Fichiers concernés** : `tools/subtitles.py`, `config.py`, `formats_spec.json`.
- **Vérification** : `python -m unittest tests/test_subtitles.py` et validation sur `experiments/previews/test_core_fixed.mp4`.

---

### 🔴 [VIS-06] Faux split-screen sur B-rolls, graphiques ou plans solo >10s & Perturbation par les interventions minimes
- **Symptôme / Erreur** : Apparition intempestive du mode Split-Screen (haut/bas) sur du texte explicatif ou des vignettes B-roll incrustées en coin, ou inversement, allers-retours saccadés (effet balle de tennis) lors d'une intervention minime ou relance rapide d'un tiers.
- **Contexte / Déclencheur** : Vidéos podcasts, interviews ou talk-shows en format `--mode full --duo-mode split` comportant des monologues, des incrustations graphiques, des B-rolls ou des relances courtes.
- **Cause racine** :
  1. *Faux positifs YuNet sur B-roll / texte* : Des blocs de texte ou des visages d'archive incrustés dans un coin haut passaient les filtres basiques de bounding box sans vérifier la géométrie faciale interne ni l'alignement de hauteur sur le plateau.
  2. *Gestion binaire des interventions courtes* : Lors d'une relance minime ($\le 3.5\text{s}$), tenter un cut solo 9:16 créait une rupture visuelle violente avant de revenir aussitôt sur l'orateur principal.
- **Solution validée** :
  1. **Validation géométrique des 5 repères faciaux (Anti-Texte)** dans `filter_valid_human_faces` : vérification anthropométrique stricte (écartement et horizontalité des yeux, nez sous les yeux, bouche sous le nez et largeur proportionnée). Élimine 100% des faux visages détectés sur du texte ou des bullet points.
  2. **Alignement vertical de plateau & Ratios stricts (Anti-B-Roll)** dans `evaluate_duo_in_frame` : impose que les deux intervenants soient assis au même niveau studio ($\Delta cy \le 22\%$ de la hauteur d'image), avec un ratio de surface $\ge 30\%$ et un ratio de hauteur de tête $\ge 52\%$. Élimine formellement les vignettes en coin, médaillons et photos d'archive.
  3. **Bascule douce en Split-Screen sur interventions minimes** dans `analyze_hybrid_segments` : dans les plans larges à 2, les prises de parole soutenues ($> 3.5\text{s}$) sont cadrées en Solo Full 9:16 sur l'orateur, tandis que les interventions courtes / relances ($\le 3.5\text{s}$) basculent automatiquement en Split-Screen Duo haut/bas pour afficher à la fois l'intervenant et la réaction de l'orateur sans à-coup.
- **Fichiers concernés** : `tools/reframer.py`, `tests/test_reframer.py`.
- **Vérification** : `python -m unittest tests/test_reframer.py` (`test_broll_and_text_duo_rejection`, `test_text_with_degenerate_landmarks_rejected`, `test_broll_corner_vertical_offset_rejected`, `test_minimal_intervention_classified_as_duo_split`, `test_true_duo_plateau_accepted`).

---

### 🔴 [VIS-07] UnboundLocalError 'crop_size' en mode Card lors de détection d'un plan unique
- **Symptôme / Erreur** : `UnboundLocalError: cannot access local variable 'crop_size' where it is not associated with a value` dans `tools/reframer.py:1526`.
- **Contexte / Déclencheur** : Rendu en format `card` ou `crop_card_1to1` lorsqu'une séquence ne contient qu'une seule transition de plan (`len(shot_crops) == 1`).
- **Cause racine** : La variable `crop_size` était utilisée pour calculer le centrage horizontal `center_x = crop_x + (crop_size / 2.0)` sans avoir été initialisée préalablement dans le bloc conditionnel.
- **Solution validée** :
  Initialiser explicitement `crop_size = min(width, height)` dès l'entrée dans le bloc de cadrage `card` / `crop_card_1to1`.
- **Fichiers concernés** : `tools/reframer.py` (ligne 1518).
- **Vérification** : `python -m unittest tests/test_reframer.py` et validation de rendu batch sur clips solo.

---

## 4. Audio, Synchronisation & Censure (Bleeping)

### 🔴 [AUD-01] Mots tronqués ou coupés en début / fin d'extrait
- **Symptôme / Erreur** : Un mot commence à demi prononcé en début de clip ("...jour à tous !") ou est coupé brutalement à la fin.
- **Contexte / Déclencheur** : Découpage brut basé sur les timestamps théoriques des hooks.
- **Cause racine** : Whisper fournit des timestamps par phrase ou par segment, souvent décalés de quelques millisecondes par rapport aux respirations naturelles de l'orateur.
- **Solution validée** :
  `Boundary Snapper` (`tools/boundary.py`) : analyse les mots individuels au format `transcription.words.json` et recale le début sur le silence précédant le premier mot et la fin sur la ponctuation finale la plus proche (point, virgule, point d'exclamation).
- **Fichiers concernés** : `tools/boundary.py`, `tools/cutter.py`.
- **Vérification** : `python -m unittest tests/test_boundary.py`.

---

### 🔴 [AUD-02] Désynchronisation audio lors de l'application du bleep sonore
- **Symptôme / Erreur** : Décalage audio/vidéo progressif après un bleep ou bip superposé sur la mauvaise syllabe.
- **Contexte / Déclencheur** : Utilisation de l'option `--bleep` sur une vidéo avec jurons.
- **Cause racine** : Concaténation de segments audio coupés modifiant la longueur totale de la piste audio.
- **Solution validée** :
  Garder la piste audio intacte en flux continu et appliquer un filtre `volume=enable='between(...)':volume=0` pour muter la voix précisément pendant l'intervalle du juron, tout en mixant en parallèle un générateur de fréquence `sine=f=1000` via `amix=inputs=2:duration=first:dropout_transition=0`.
- **Fichiers concernés** : `tools/bleeper.py`, `tools/cutter.py`.
- **Vérification** : `python shorty.py bleep "input/video.mp4"` puis test de rendu.

---

### 🔴 [AUD-03] Coupure brutale en fin de vidéo : voix écourtée et disparition instantanée du sous-titre
- **Symptôme / Erreur** : La fin du clip est coupée au rasoir dès l'apparition du dernier mot à l'écran, tronquant la fin de la réverbération vocale ou la dernière syllabe du mot final, et faisant disparaître le texte avant que le spectateur n'ait le temps de le lire.
- **Contexte / Déclencheur** : Vidéos générées avec découpage court optimisé pour la rétention, où le hard cut était réglé avec un buffer de silence trop agressif (30-70ms) après le token Whisper.
- **Cause racine** :
  1. *Acoustique* : Les timestamps de fin de mot fournis par Whisper (`w['end']`) marquent la chute de probabilité du token mais sous-estiment l'amortissement phonétique réel (fricatives /s/, occlusives /t/, réverbération de la pièce). Un buffer de 70ms équivaut à seulement 2 frames vidéo, ce qui coupe la voix en pleine vibration.
  2. *Affichage sous-titres* : Le dernier chunk de sous-titres ASS s'arrêtait à `chunk[-1]['end']`, disparaissant ainsi 200 à 300ms après son apparition sans persistance visuelle.
  3. *Mots suspendus avec ponctuation* : Des mots grammaticaux de fin de phrase (ex: `"again."`, `"now."`, `"done."`) étaient rejetés à tort par le filtre dangling words même lorsqu'ils portaient une ponctuation forte terminale.
- **Solution validée** :
  1. Dans `tools/boundary.py`, mise en place d'une marge acoustique naturelle (vocal decay) proportionnée au silence suivant (`buffer_in_silence = min(0.35, max(0.18, gap * 0.45))`) tout en préservant au moins 100ms de sécurité avant la phrase suivante.
  2. Les mots munis d'une ponctuation forte terminale (`.`, `!`, `?`) ne sont plus rejetés par le filtre de mots orphelins (`clean in dangling and not has_punct`).
  3. Dans `tools/subtitles.py`, extension automatique de la durée du dernier événement de sous-titre jusqu'à la fin exacte de la vidéo (`clip_end - clip_start`), offrant une persistance visuelle confortable.
- **Fichiers concernés** : `tools/boundary.py`, `tools/subtitles.py`, `config.py`.
- **Vérification** : `python -m unittest tests/test_boundary.py` et validation des timestamps ASS avec un tail decay de 180ms à 350ms.

---

### 🔴 [AUD-04] Censure comique élastique (pouic de canard) : hachage artificiel par boucle vs étirement spectral continu
- **Symptôme / Erreur** : Lors de la censure de mots longs ($>0.38s$, ex: *"motherfucker"*, *"putain"*), l'allongement de la première partie du bruitage de canard produit un effet de saccade, de bégaiement ou de "disque rayé" audible et artificiel.
- **Contexte / Déclencheur** : Utilisation du mode bleeping par défaut (`--bleep` avec `--bleep-sound duck`) sur des jurons dont la durée excède le sample de base de 0.38s.
- **Cause racine** :
  L'implémentation initiale procédait par découpage et concaténation en boucle (crossfade loop répétitif) d'une tranche de 110ms du corps du signal. L'oreille humaine détecte instantanément la périodicité de ces micro-segments répétés en boucle, brisant le réalisme acoustique du jouet de bain en caoutchouc pressé longuement.
- **Solution validée** :
  Remplacement de la boucle de découpage par un **time-stretching spectral continu** via l'algorithme `librubberband` (Phase Vocoder de qualité studio) dans FFmpeg :
  1. Découplage morphologique : isolation de la phase de montée en pression ($0.0s \to 0.19s$, *"pou..."*) et du déclic sec terminal ($0.19s \to 0.37s$, *"...ic !"*).
  2. La première partie subit un étirement temporel continu calculé dynamiquement (`tempo = (0.19 / p1_needed) * 0.74`) sans aucune répétition de tranche.
  3. Le déclic final intact est raccordé au bout pour claquer pile à la dernière milliseconde de la censure, exactement au moment où la voix reprend.
- **Fichiers concernés** : `tools/bleeper.py` (`get_or_create_elastic_duck`), `assets/audio/rubber_duck.wav`.
- **Vérification** : `python -m unittest tests/test_bleeper.py` et validation d'écoute continue sur `experiments/previews/test_ladbible_true_timestretch.mp4`.

---

### 🔴 [AUD-05] Effet "défilement" continu et désynchronisation des sous-titres karaoké sur les silences
- **Symptôme / Erreur** : Les sous-titres semblent désynchronisés avec la parole et donnent l'impression de simplement "défiler" en continu comme un tapis roulant sans marquer les pauses, baignant à l'écran pendant les silences.
- **Contexte / Déclencheur** : Utilisation du template `--sub-template karaoke` (ou template par défaut) sur des vidéos à débit de parole irrégulier, joutes verbales à plusieurs interlocuteurs (streams, talk-shows) ou dialogues avec pauses marquées.
- **Cause racine** :
  1. *Absence d'Adaptive Chunking* : Le template `karaoke` dans `config.py` avait `"adaptive_chunking": False`, regroupant aveuglément les mots par blocs fixes de 3 mots (`words_per_line: 3`).
  2. *Persistance sur les silences* : Lors d'une pause entre deux phrases ou lors d'un changement d'orateur (ex: pause de 1.4s), le bloc restait affiché à l'écran, le dernier mot demeurait surligné en jaune pendant tout le silence, et le premier mot de l'orateur suivant était déjà pré-affiché à l'avance.
  3. *Césure syntaxique aveugle* : Les propositions étaient coupées de manière anti-naturelle au milieu d'une idée (ex: *"BE I DON'T"*, *"GOING ON. SHE"*), donnant l'illusion d'un texte continu défilant sans rapport avec le rythme d'élocution réel.
- **Solution validée** :
  1. Activation de l'Adaptive Chunking sur le template `karaoke` dans `config.py` :
     - `"adaptive_chunking": True`
     - `"pause_threshold": 0.18` (toute pause supérieure à 180ms ou ponctuation scinde le bloc).
     - `"max_words": 3`
     - `"max_chunk_duration": 1.2` (blocs courts et percutants).
  2. Les sous-titres disparaissent instantanément dès qu'une pause intervient et ne réapparaissent qu'au début du mot suivant, supprimant totalement l'effet de tapis roulant et restaurant une synchronisation visuelle/acoustique parfaite.
- **Fichiers concernés** : `config.py`, `tools/subtitles.py`, `tests/test_subtitles.py`.
- **Vérification** : `python -m unittest tests/test_subtitles.py` (`test_karaoke_adaptive_chunking_silence`).

---

### 🔴 [AUD-06] Désynchronisation temporelle (sous-titres en avance de 1 à 2 secondes) sur conteneurs MPEG-TS / Live Streams
- **Symptôme / Erreur** : Les sous-titres apparaissent nettement en avance par rapport à la voix (ex: 1.5s plus tôt). À la première seconde de la vidéo découpée, les sous-titres affichent déjà les phrases prononcées 1 à 2 secondes plus tard.
- **Contexte / Déclencheur** : Vidéos sources issues de flux directs, enregistrements de streams Twitch/Kick/YouTube ou conteneurs MPEG-TS (`.mp4` ou `.ts` avec offset de timecode initial non nul, ex: `start: 62.016333`).
- **Cause racine** :
  Lors d'un seek FFmpeg (`-ss <start> -to <end> -i ...`), les paquets vidéo d'un conteneur de stream possèdent des timestamps de présentation (PTS) non normalisés à zéro. Le premier paquet décodé peut débuter avec un PTS résiduel non nul (ex: `pts_time: 1.556667s`).
  Le filtre FFmpeg `ass=` applique les événements de sous-titres en se basant sur le PTS des frames vidéo reçues. Si la frame 0 a un PTS de `1.556s`, `ass=` affiche immédiatement le sous-titre prévu pour $t = 1.556s$ dès la première frame rendue, créant une avance artificielle de 1.55s sur la vidéo et l'audio.
- **Solution validée** :
  Insérer explicitement la réinitialisation des timestamps de présentation (`PTS-STARTPTS`) au tout début du graphe de filtrage FFmpeg dans `tools/cutter.py` :
  - Sur la vidéo : `[0:v]setpts=PTS-STARTPTS[v_pts];` avant tout recadrage ou incrustation.
  - Sur l'audio : `[0:a]asetpts=PTS-STARTPTS[a_clean]` avant le mixage bleep ou l'export.
  Ainsi, la première image et le premier échantillon audio ont rigoureusement `pts = 0.000s`, alignant fidèlement le temps zéro de la timeline vidéo sur le temps zéro du fichier `.ass`.
- **Fichiers concernés** : `tools/cutter.py`.
- **Vérification** : Inspection des PTS par `tools/cutter.py` et synchronisation mot-à-mot confirmée dès la frame 0 sur les extraits de stream Shibuya.

---

### 🔴 [WHOP-01] Rejet pour visage masqué par le bandeau de titre
- **Symptôme / Erreur** : Vidéo rejetée lors des audits de campagnes créateurs ou fiction car le titre permanent en haut masque les expressions de l'acteur.
- **Contexte / Déclencheur** : Vidéos dramatiques, fictions ou interviews serrées avec titre hook statique.
- **Cause racine** : Titre affiché pendant toute la durée du clip au-dessus de la tête des personnes cadrées.
- **Solution validée** :
  Introduction du paramètre `--title-duration 3.0` : le hook apparaît sous forme de badge percutant pendant les 3 premières secondes seulement (pour accrocher l'attention), puis disparaît automatiquement pour libérer l'écran.
- **Fichiers concernés** : `tools/cutter.py`, `tools/title.py`.
- **Vérification** : Test de rendu avec `--title-duration 3.0`.

---

### 🔴 [WHOP-02] Rejet de rémunération Whop pour absence du nom des invités
- **Symptôme / Erreur** : Vidéo refusée par le validateur de campagne pour non-respect des critères éditoriaux stricts (ex: brief LADbible Snack Wars).
- **Contexte / Déclencheur** : Campagnes de sponsoring exigeant l'affichage explicite des participants dès le début.
- **Cause racine** : Oubli ou omission du nom des intervenants dans le titre.
- **Solution validée** :
  Système de profils de campagnes JSON (`campaigns/<id>.json`) avec le drapeau `--campaign <id>` qui force automatiquement :
  1. Le badge d'invité temporaire (`--guest-name`).
  2. Le watermark officiel en coin sécurisé (safe zone TikTok/Reels).
  3. La rotation anti-duplicate des légendes et hashtags obligatoires.
- **Fichiers concernés** : `campaigns/*.json`, `tools/cutter.py`, `tools/cli.py`.
- **Vérification** : `python shorty.py campaign show ladbible_snack_wars`.

---

## 6. Algorithme, Rétention & Structure Éditoriale (Format Court)

### 🔴 [RET-01] Chute de rétention causée par hésitations initiales (Throat-Clearing) et durées excessives
- **Symptôme / Erreur** : Chute brutale de rétention (>60% de swipe-away dans les 1.5 premières secondes) ou vidéo de podcast trop longue (>35s) sans tension narrative, entraînant un taux de complétion trop faible sur Instagram Reels / TikTok.
- **Contexte / Déclencheur** : Découpage d'extraits de podcasts où le Boundary Snapper capturait les amorces molles de phrase (*"So yeah, it's just that..."*) ou conservait des digressions académiques lentes (*"hormesis"*, *"inverted u-curve"*).
- **Cause racine** :
  1. `snap_short_boundaries` recalait le début dans le silence précédant le mot cible sans vérifier si ce mot était un tic de langage parasite (*"so"*, *"yeah"*, *"well"*, *"it's"*, *"just"*, *"that"*).
  2. Tolérance de silence en fin de clip laissant jusqu'à 0.20s de blanc après la punchline au lieu d'un Hard Cut net.
  3. Absence de pénalisation du jargon académique et durée trop longue (>35s) inadaptée au face-caméra podcast.
- **Solution validée** :
  1. Dictionnaire multilingue `THROAT_CLEARING_WORDS_BY_LANG` dans `config.py` filtrant les tics d'ébrouement au démarrage.
  2. `strip_leading_fillers=True` dans `tools/boundary.py` qui avance automatiquement au premier mot d'enjeu pour une attaque explosive à t=0.00s.
  3. "Hard Cut" chirurgical en fin de clip (coupure 30ms à 70ms max après la consonne finale, éliminant tout temps mort).
  4. Durée reine ciblée à 20s-28s dans `tools/detector.py` et pénalité stricte (-30.0) sur le jargon académique théorique.
- **Fichiers concernés** : `config.py`, `tools/boundary.py`, `tools/detector.py`.
- **Vérification** : `python -m unittest discover -s tests` et vérification de snapping sans hésitation.

---

## 7. Typographie & Rendu Graphique (Polices, Glyphes, Symboles)

### 🔴 [FONT-01] Police Advercase : Caractères spéciaux (%, ', ", accents) manquants, invisibles ou remplacés par un logo watermark circulaire
- **Symptôme / Erreur** : Dans les titres d'accroche (Pillow) et les sous-titres (ASS/FFmpeg) stylisés en police Advercase, les caractères de ponctuation (`%`, `'`, `"`, `’`, etc.) ainsi que les lettres accentuées s'affichaient sous la forme d'un logo circulaire ("III") ou restaient invisibles / tronqués.
- **Contexte / Déclencheur** : Titres et phrases comportant des pourcentages (*"The 50% Divorce Rate"*), des apostrophes en anglais ou français (*"Don't"*, *"It's"*, *"C'est"*, *"L'amour"*), des guillemets ou des accents.
- **Cause racine** :
  1. La police `Advercase-Bold.otf` / `Advercase-Regular.otf` dans `assets/fonts/` provient d'une distribution de démonstration limitée à 74 glyphes basiques. Le créateur de la police avait dessiné un logo watermark publicitaire (3 200 instructions vectorielles avec "III") à l'intérieur du glyphe `.notdef`.
  2. Une première tentative d'injection depuis une police tierce avec copie directe de CharStrings échouait car les CharStrings CFF appelaient des sous-routines locales/globales (`callsubr`, `callgsubr`) inexistantes dans Advercase, cassant le tracé de la barre de fraction du `%`. De plus, les glyphes composites (accents, guillemets doubles) nécessitaient de passer `donor_gset` au `T2CharStringPen` pour résoudre leurs sous-composants, et `top_dict.charset` devait être synchronisé pour que FontTools compile la table CFF.
- **Solution validée** :
  1. **Patch vectoriel CFF autonome via `T2CharStringPen`** :
     - Neutralisation définitive du glyphe `.notdef` en glyphe vide de largeur 0.
     - Extraction et conversion vectorielle de 585 glyphes complets depuis `PlayfairDisplay.ttf` (police Serif haute définition 1000 UPM parfaitement proportionnée) avec `T2CharStringPen(advance_width, donor_gset)` pour aplatir tous les composants composites en tracés 100% autonomes (zéro dépendance aux subroutines).
     - Synchronisation de `f_src.setGlyphOrder()`, `top_dict.charset`, `hmtx` et `cmap`.
     - Résultat : 660 glyphes complets dans `Advercase-Bold.otf` et `Advercase-Regular.otf`.
  2. **Normalisation automatique dans le moteur de titres** :
     - Normalisation systématique des apostrophes et guillemets typographiques (`’`, `‘`, `“`, `”`) dans `tools/title.py` (`format_title_casing`).
- **Fichiers concernés** : `assets/fonts/Advercase-Bold.otf`, `assets/fonts/Advercase-Regular.otf`, `tools/title.py`, `tests/test_title.py`.
- **Vérification** : `python -m unittest tests/test_title.py` et validation visuelle du rendu du `%` complet dans `experiments/previews/preview_manson_exposure_sharp.mp4`.

---

### 🔴 [FONT-02] Troncature brutale des titres longs (mots de fin disparus après 2 lignes)
- **Symptôme / Erreur** : Sur les titres de plus de 5-6 mots ou plus de 45 caractères, la fin de la phrase disparaît de l'écran ou déborde hors cadre (ex: *"Whenever a Failure Feels Catastrophic Open a Spreadsheet"* devenait *"Whenever a Failure Feels Catastrophic Open a"* sans le mot *"Spreadsheet"*).
- **Contexte / Déclencheur** : Génération de titres d'accroche avec `create_title_overlay` pour les vidéos disposant d'un hook plus développé ou descriptif.
- **Cause racine** :
  1. `max_text_width` gaspillait 120px de marges (60px de chaque côté), limitant artificiellement la largeur disponible à 960px.
  2. L'ancien algorithme forçait un découpage sur 3 index médians rigides au lieu de tester toutes les césures possibles en largeur de pixels réels.
- **Solution validée (Règle d'or : 2 lignes MAXIMUM)** :
  1. **Élargissement sécurisé de la marge horizontale** : `max_text_width = canvas_w - 70 = 1010px` (35px de marge de sécurité de chaque côté, conforme aux Safe Zones TikTok/Reels). Gain net : +50px par ligne (+100px sur 2 lignes).
  2. **Règle absolue des 2 lignes maximum & Plafond de police** :
     - **Taille maximale plafonnée** : La taille initiale (`52px`) est le plafond maximum strict (`candidate_sizes = [52, 48, 44, 40, 36]`). Aucun titre ne peut excéder 52px (évite l'effet cartoon démesuré qui étouffe le bandeau noir supérieur).
     - Si le titre fait $\le 4$ mots : rendu sur 1 ligne élégante (plafonné à 52px).
     - Dès 5 mots (ou si 1 ligne dépasse) : recherche de la police candidate optimale (`[52, 48, 44, 40, 36]` px) et du split binaire parfait minimisant `abs(width(line1) - width(line2))`.
     - Plancher de sécurité : 36px minimum (jamais de texte minuscule). 100% des mots sont intégralement conservés et lisibles.
  3. **Discipline éditoriale imposée aux sous-agents** : Les sous-agents (`shortform-curator`, `kallaway-shortform`) ont pour consigne stricte de formater des titres percutants de **4 à 6 mots maximum** (max 35-42 caractères).
- **Fichiers concernés** : `tools/title.py`, `.agents/skills/kallaway-shortform/SKILL.md`, `GEMINI.md`, `tests/test_title.py`.
- **Vérification** : `python -m unittest tests/test_title.py` (`test_strict_two_lines_max` et `test_long_title_no_word_truncation`).

---

## 8. Environnement Windows & CLI (PowerShell / CMD)

### 🔴 [WIN-01] Le caractère pourcentage `%` disparaît des arguments CLI sous PowerShell / CMD
- **Symptôme / Erreur** : Lorsqu'une commande CLI est exécutée avec un titre contenant un signe pourcentage (ex: `--title "THE 50% DIVORCE RATE IS A LIE"`), le `%` est silencieusement supprimé avant d'atteindre Python : `sys.argv` reçoit `"THE 50 DIVORCE RATE IS A LIE"`.
- **Contexte / Déclencheur** : Exécution sur terminal Windows (PowerShell ou wrapper batch/CMD).
- **Cause racine** :
  Sous Windows, CMD et certains analyseurs de commandes interprètent `%` comme le délimiteur des variables d'environnement (`%VAR%`). Un `%` isolé suivi d'un mot ou d'un espace est éliminé lors de l'expansion de la ligne de commande Win32 avant la création du processus Python.
- **Solution validée** :
  1. Lors d'appels CLI sous Windows contenant `%`, doubler le caractère pourcentage (`%%`) pour échapper l'analyseur :
     `--title "THE 50%% DIVORCE RATE IS A LIE"`.
  2. En mode batch (`python shorty.py batch ... --clips plan.json`), les titres chargés depuis les fichiers JSON conservent nativement le caractère `%` sans aucune altération de l'interpréteur de commandes.
- **Fichiers concernés** : Lignes de commande CLI, profils JSON de campagnes.
- **Vérification** : `python -c "import sys; print(sys.argv)" --title "THE 50%% DIVORCE"` retourne bien `['THE 50% DIVORCE']`.

---

## Audit qualité novembre 2026

### 🔴 [FONT-03] Animations et géométrie éditoriales non conformes
- **Symptôme / Erreur** : effets répétés, Du Bellay ignoré, zoom de résolution, texte qui se déplace à chaque mot.
- **Contexte / Déclencheur** : `editorial_hybrid` en `crop_card_1to1`, campagne Let Him Mansplain.
- **Cause racine** : compteur local par phrase, alias incomplet, ancrage calculé sur le texte partiel et offsets de taille sans métriques de glyphes.
- **Solution validée** : compteur persistant, alias Du Bellay, échelle 1.0, animations explicites, ancrage sur ligne complète, espacement via glyphes et masque des bordures.
- **Fichiers concernés** : `tools/editorial_subtitles.py`, `tools/editorial_plan.py`, `tests/test_quality_regressions.py`.
- **Vérification** : suite de 139 tests réussie et rendu `experiments/previews/lhm_optionality_quality_review_v2.mp4`. Validation esthétique et écoute restent nécessaires.

### 🔴 [VIS-08] Cadrage card figé en podcast et calibration inventée
- **Symptôme / Erreur** : visage décentré après un changement de plan ; attribution acoustique à gauche/droite sans voix observée.
- **Contexte / Déclencheur** : format card avec option podcast, voix inconnues ou proches.
- **Cause racine** : analyse multi-plans désactivée et F0 par défaut 230/110 Hz.
- **Solution validée** : suivi multi-plans card, mode speaker_square, abstention sur voix non calibrées/proches, votes initiaux au lieu du défaut gauche.
- **Fichiers concernés** : `tools/reframer.py`, `tests/test_quality_regressions.py`.
- **Vérification** : tests appelant le tracker réel avec décodeur mocké ; planche v2. Cela ne prouve pas une identification parfaite et ne corrige pas les plans source sur l'auditeur.

### 🔴 [AUD-07] Confusion entre seek source et timestamps du plan
- **Symptôme / Erreur** : captions absentes ou décalées sur extrait pris loin du début de la source.
- **Contexte / Déclencheur** : rendu éditorial avec `--start` non nul.
- **Cause racine** : mélange des horloges absolue source et relative clip.
- **Solution validée** : plan relatif, seek indépendant, PTS remis à zéro et framerate source.
- **Fichiers concernés** : `tools/editorial_subtitles.py`.
- **Vérification** : rendu v2 depuis 3195.95s, captions visibles, 1080×1920 à 23.98 FPS avec audio. Synchronisation perçue à confirmer à l'écoute.

### 🔴 [RET-02] Titres hors contexte et montants inventés
- **Symptôme / Erreur** : famine titrée « TASTE TEST », stoïcisme titré « CHEATING RED-HANDED », simple mention d'une maison déclenchant « $4.5M ».
- **Contexte / Déclencheur** : analyse du podcast Noah Sofio en genre podcast, sans Gemini.
- **Cause racine** : regex divertissement appliquées à tous les genres ; signatures business basées sur des alternatives génériques.
- **Solution validée** : patterns divertissement réservés au genre explicite ; signatures business acceptées seulement si le titre est cité. Le repli extractif ne remplace pas une validation éditoriale.
- **Fichiers concernés** : `tools/detector.py`, `tests/test_detector.py`, `tests/test_quality_regressions.py`.
- **Vérification** : 141 tests réussis ; appel sur les passages 1511.7–1537.5s et 4011.9–4036.2s sans les faux titres. Relecture des cinq candidats dans `QUALITY_AUDIT.md`.

## Passage curation sémantique et SF Pro — novembre 2026

### 🔴 [RET-03] L'automatisation heuristique rendait les clips et titres
- **Symptôme / Erreur** : `auto` rendait des candidats `heuristic_candidate`; `batch` acceptait une liste sans attestation ; titres de secours possibles.
- **Contexte / Déclencheur** : n'importe quel hôte lançant la CLI sans délégation.
- **Cause racine** : la composition du pipeline ne séparait pas préparation Python, décision sémantique et rendu déterministe.
- **Solution validée** : `auto` et `analyze` préparent uniquement `campaigns/curation/<stem>/`; `batch` exige `shorty.curation/v1`, hash du transcript, reviewer `shortform-curator`, bornes complètes et justifications ; plans de captions sont validés avant l'encodage et rendus sans snap/replanning. Les anciennes listes restent uniquement en `--preview-legacy` sous `experiments/previews/`. Les commandes manuelles ne revendiquent pas une curation.
- **Fichiers concernés** : `tools/curation.py`, `tools/cli.py`, `tools/cutter.py`, `docs/ARCHITECTURE.md`, `AGENTS.md`.
- **Vérification** : `python -m unittest discover -s tests` (158 tests OK à la création de ce cas). Tests `test_curation.py` couvrent refus des heuristiques/legacy, curation partielle, hash, handoff et passage des plans fournis. La délégation réelle reste dépendante de l'hôte ; `status=approved` n'est qu'une attestation.

### 🔴 [FONT-04] Vert peu lisible et clignotement trop fréquent en éditorial
- **Symptôme / Erreur** : accent `#009969` jugé illisible ; phrases/articles duraient souvent assez longtemps pour créer des néons fréquents.
- **Contexte / Déclencheur** : `editorial_hybrid`, grands accents et mots-clés.
- **Cause racine** : couleur insuffisante sur certaines images et alternance d'effets qui forçait `neon_flicker`.
- **Solution validée** : accent `#FFE45E` sans ombre ; grands héros/accents en SF Pro étiré 1.15 ; tracking exact `-0.05 * size_effective`, recalculé après réduction ; `neon_flicker` est une option manuelle, normalisée à maximum 2 par clip sur pause ≥0.22 s ; autres animations restent `side_slide`, `bottom_rise` ou `none`.
- **Fichiers concernés** : `styles/editorial.json`, `tools/editorial_style.py`, `tools/editorial_plan.py`, `tools/editorial_subtitles.py`.
- **Vérification** : rendus `experiments/previews/lhm_optionality_sfpro_lemon_test.mp4` et `..._slide_test.mp4`, planches contact. La frame `leverage,` confirme le contraste sur ce fond ; validation esthétique et écoute restent à faire sur d'autres sources.

## 🔄 PROTOCOLE POUR AJOUTER UN NOUVEAU CAS

Lorsque vous résolvez un bogue ou problème non répertorié :
1. Créez un ID unique selon la catégorie (`FF-xx`, `CONC-xx`, `VIS-xx`, `AUD-xx`, `WHOP-xx` ou nouvelle catégorie).
2. Remplissez les 6 champs obligatoires : Symptôme, Contexte, Cause racine, Solution validée, Fichiers concernés, Vérification.
3. Ajoutez l'ancre dans le sommaire.
4. Assurez-vous qu'un test unitaire ou une commande CLI reproductible confirme la solution.
