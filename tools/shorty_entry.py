"""Lightweight installed CLI dispatcher."""

import sys


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "story":
        from tools.shorty3_story import main as story_main

        return story_main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "project":
        from tools.shorty3 import main as project_main

        return project_main(sys.argv[2:])
    from tools.cli import main as legacy_main

    return legacy_main()
