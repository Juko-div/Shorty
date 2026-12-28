# Chantier 17 · Musique sous la voix

Validée par l'utilisateur le : à remplir avant de commencer.

Demandé par l'utilisateur le 28 décembre 2026.

## But

On donne une musique à un clip, et Shorty la fond sous la voix. Sans autre précision, elle part de son début et s'arrête avec la vidéo.

## État de départ

- Shorty pose des bruitages sur un mot avec `audio.sfx`. Aucun effet ne pose une musique.
- La bibliothèque contient 69 musiques, dont dix boucles de 45 s dans `assets/music/Story Loops/`.
- L'utilisateur pense avoir envoyé une vidéo sur ce mixage par Agent Dood. Elle n'est pas dans les 24 posts visibles le 28 décembre 2026. La méthode vient donc d'une recherche.

## La méthode

La voix occupe surtout le milieu du spectre. Quand elle parle, Shorty efface la musique **dans cette zone seulement**. Les basses et les aigus restent, donc la musique continue sans donner l'impression de monter et descendre. Les ingénieurs du son appellent cela un « ducking » par fréquences.

Essai du 28 décembre 2026, hors du code de Shorty, avec FFmpeg 9.0.2. Deux clips, un essai chacun, musique à -23 LUFS. Fichiers dans `temp/essai_musique/`. Baisse de la musique quand le clip est fort :

| Version | Basses, 40 à 250 Hz | Milieu, 250 à 4 500 Hz | Aigus, 4,5 à 12 kHz |
|---|---|---|---|
| 2 · Tout le volume baisse | 11 à 15 dB | 14 dB | presque rien, mesure peu fiable |
| 3 · Seul le milieu s'efface | 1 à 3 dB | 8 à 11 dB | presque rien, mesure peu fiable |

Ces chiffres montrent que la méthode fait ce qu'on lui demande. Ils ne disent pas si c'est agréable : **l'utilisateur choisit à l'oreille**.

## Périmètre

| Étape | Contenu |
|---|---|
| 1 · Effet | Un fichier `tools/engine/capabilities/audio_music.py`, effet `audio.music`. Sa place dans l'ordre est après `audio.loudness`, avant `audio.fades` |
| 2 · Demande | Champ `music` dans le plan d'un clip et dans le profil d'une campagne. Même effet par `clip edit` sur un clip déjà rendu. Une commande liste les musiques avec leurs usages |
| 3 · Application et IA | « Utiliser » une musique envoie le nom attendu. La consigne qui dit à l'IA que c'est impossible est retirée |

### Réglages et valeurs par défaut

| Réglage | Par défaut |
|---|---|
| Début dans la musique | 0 s, le début du fichier |
| Entrée dans le clip | Le début du clip. Un instant ou un mot, sur demande |
| Fin | Coupée avec la vidéo, avec un court fondu |
| Musique plus courte que le clip | Reprise en boucle |
| Volume | Le même niveau perçu pour toutes les musiques, puis plus ou moins fort sur demande |
| Effacement sous la voix | Celui de la version choisie à l'écoute. Réglable de « aucun » à « fort » |

Le son du clip commande l'effacement. Dans une vidéo de jeu, un bruit fort du jeu efface donc aussi la musique. À juger à l'écoute.

## On ne touche pas

- Les clips sans musique : image et son identiques, références de rendu inchangées.
- Les bruitages et leurs réglages.
- Le choix automatique d'une musique : aucune musique n'est ajoutée sans demande.
- La séparation d'une voix et d'une musique déjà mélangées dans la source.

## Risques

- **Droits.** Une partie de la bibliothèque est faite de titres connus. Une plateforme peut couper le son ou bloquer le post. Shorty le rappelle quand la musique vient de cette partie, sans bloquer le rendu.
- **Raccord d'une boucle.** Un MP3 peut avoir un blanc à ses extrémités. L'essai n'a pas eu besoin de boucler : à écouter.

## Preuve attendue

- [ ] L'utilisateur a choisi une version de l'essai à l'écoute.
- [ ] Un clip sans musique donne le même rendu qu'avant : `tests/test_render_references.py` réussit.
- [ ] Tests : début par défaut, coupe à la fin de la vidéo, boucle, début choisi, déplacement de la coupe.
- [ ] Un test mesure que le milieu baisse sous la voix et que les basses restent.
- [ ] La même musique posée par un plan de campagne et par `clip edit`.
- [ ] L'utilisateur valide à l'écoute deux clips rendus par Shorty, une conversation et un jeu, dont un avec une boucle reprise.
- [ ] `check.py full` réussi, puis relecture par un agent sans contexte.

## Résultats

Rien de codé.
