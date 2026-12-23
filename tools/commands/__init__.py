"""
Package de sous-commandes modulaires de Shorty AI.
Chaque module implémente une commande indépendante avec support du format JSON structuré pour les Agents IA.
"""

from tools.commands.curate import cmd_auto, cmd_analyze, cmd_curate_check, _prepare_agent_curation
from tools.commands.system import cmd_info, cmd_clean, cmd_list, cmd_effects, cmd_formats, cmd_templates

__all__ = [
    "cmd_auto",
    "cmd_analyze",
    "cmd_curate_check",
    "_prepare_agent_curation",
    "cmd_info",
    "cmd_clean",
    "cmd_list",
    "cmd_effects",
    "cmd_formats",
    "cmd_templates",
]
