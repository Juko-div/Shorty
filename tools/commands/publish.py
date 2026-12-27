"""Publier une campagne à partir du plan de shorty-publisher. Pour l'instant : contrôler ce plan, sans rien envoyer."""
import json
import sys

from tools.publication import check_plan


def cmd_publish(args):
    """Une seule réponse JSON. Le code de sortie vaut 1 quand le plan ne peut pas partir."""
    report = check_plan(args.plan)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["ready"]:
        sys.exit(1)


def add_parser(subparsers):
    parser = subparsers.add_parser("publish", help="Contrôle le plan de publication d'une campagne. N'envoie rien.")
    actions = parser.add_subparsers(dest="action", required=True)
    text = "Refuse un plan incomplet, contraire aux règles de la campagne ou déjà publié. N'appelle pas Schedchie."
    check = actions.add_parser("check", help=text, description=text)
    check.add_argument("plan", help="Fichier plan.json écrit par shorty-publisher")
    parser.set_defaults(func=cmd_publish)
