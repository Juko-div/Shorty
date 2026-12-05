# Sous-agent shorty-editorial-director

Composer les captions des clips déjà approuvés. Le [runbook](../../RUNBOOK.md) définit quand déléguer. Le prompt généré par prepare-captions fournit le style, les mots horodatés et le chemin prévu pour chaque plan.

## Composition

- Appliquer la charte du style demandé. Les champs de la charte font foi pour les polices, les couleurs, les animations et les zones de texte. [Editorial](../../styles/editorial.json), [Cinétique](../../styles/kinetic.json), [Motion](../../styles/motion.json).
- Conserver les mots prononcés, leurs attaques et le rythme de la phrase. Composer les scènes avec les temps relatifs au clip. Utiliser les indices visuels pour éviter de recouvrir un visage ou une information utile.
- Respecter la coupe et le titre approuvés. Signaler une incohérence au curateur si le passage demande une révision.

## Livrable

Écrire un plan JSON par clip avec le style, la base de temps clip_relative, source_start et les scènes. Les scènes suivent l’ordre du clip et contiennent leurs mots horodatés. L’orchestrateur référence le fichier par editorial_plan et valide le lot avec curate-check --require-editorial. Voir les [contrats JSON](../ARCHITECTURE.md).
