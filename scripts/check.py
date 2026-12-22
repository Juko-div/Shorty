"""Garde-fous de la réarchitecture. Voir « Travailler sur le moteur » dans AGENTS.md.

    python scripts/check.py quick   règles, feuille de route et tests rapides (avant chaque commit)
    python scripts/check.py full    les mêmes règles et tous les tests (fin de chantier)
"""
import argparse
import ast
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DEBT = "scripts/architecture_debt.json"
# Slowest first. A new test module runs in the quick set until it is listed here.
RENDER_TESTS = (
    "test_media_pipeline", "test_source_caption_render", "test_project_edits",
    "test_campaign_project_duo", "test_campaign_project", "test_campaign_title_import",
    "test_campaign_project_subtitles", "test_shorty3_cache", "test_project_edits_mcp",
    "test_project_framing", "test_shorty3_integration", "test_shorty3_motion",
    "test_project_long_render", "test_preview_seek",
)
SPLIT_TESTS = ("test_media_pipeline",)  # Independent tests, too long for one process.
WORKERS = 2  # The reference PC has 8 GB of RAM. Two renders at most.
FICHE_SECTIONS = ("But", "Périmètre", "On ne touche pas", "Preuve attendue", "Résultats")


def _python_files(root, folder):
    return sorted(p for p in (root / folder).rglob("*.py") if "__pycache__" not in p.parts)


def measure(root):
    """Collect the debts that the plan removes. None of them may grow."""
    encoders, parsers, functions, upward = [], [], {}, []
    for path in _python_files(root, "tools"):
        name = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        package = path.relative_to(root).with_suffix("").parts[:-1]
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and node.value == "-c:v":
                encoders.append(name)
            elif isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "parse_args":
                parsers.append(name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = node.end_lineno - node.lineno + 1
                if length > 250:
                    functions[f"{name}:{node.name}"] = length
            elif isinstance(node, (ast.Import, ast.ImportFrom)) and "engine" in package:
                if isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                elif node.level:
                    base = ".".join(package[:len(package) - node.level + 1])
                    modules = [f"{base}.{node.module}" if node.module else f"{base}.{alias.name}"
                               for alias in node.names]
                else:
                    modules = [f"{node.module}.{alias.name}" for alias in node.names]
                upward += [f"{name} importe {module}" for module in modules
                           if module.split(".")[0] in ("tools", "config", "shorty", "scripts")
                           and not module.startswith("tools.engine")]
    return {"encoders": sorted(set(encoders)), "argument_parsers": sorted(set(parsers)),
            "long_functions": functions}, upward


def check_architecture(root):
    current, upward = measure(root)
    allowed = json.loads((root / DEBT).read_text(encoding="utf-8"))
    errors = [f"Le moteur ne doit dépendre que de lui-même : {item}" for item in upward]
    notes = []
    for key, label in (("encoders", "encode une vidéo"), ("argument_parsers", "analyse des arguments")):
        errors += [f"Nouveau module qui {label} : {name}" for name in current[key] if name not in allowed[key]]
        notes += [f"{name} ne {label} plus" for name in allowed[key] if name not in current[key]]
    for name, length in current["long_functions"].items():
        limit = allowed["long_functions"].get(name)
        if limit is None:
            errors.append(f"Fonction de plus de 250 lignes : {name} ({length})")
        elif length > limit:
            errors.append(f"Fonction longue qui grossit : {name} ({limit} -> {length})")
        elif length < limit:
            notes.append(f"{name} : {limit} -> {length} lignes")
    notes += [f"{name} : passée sous 250 lignes ou supprimée"
              for name in allowed["long_functions"] if name not in current["long_functions"]]
    return errors, notes


def _broken_links(path, root):
    text = re.sub(r"(```|~~~).*?\1", "", path.read_text(encoding="utf-8"), flags=re.S)
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if re.match(r"[a-z]+:|#", target):
            continue
        if not (path.parent / unquote(target.split("#")[0])).exists():
            yield f"Lien cassé dans {path.relative_to(root).as_posix()} : {target}"


def check_roadmap(root):
    """One page, one active chantier, and a complete sheet for it."""
    roadmap = root / "docs" / "ROADMAP.md"
    lines = roadmap.read_text(encoding="utf-8").splitlines()
    errors = []
    if len(lines) > 60:
        errors.append(f"La feuille de route doit tenir sur une page : {len(lines)} lignes pour 60")
    rows = [[cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in lines if re.match(r"\|\s*\d+\s*\|", line)]
    active = [row for row in rows if row[-1] == "En cours"]
    if len(active) != 1:
        errors.append(f"Un seul chantier doit être « En cours » : {len(active)} trouvé(s)")
    for row in rows:
        if row[-1] not in ("À faire", "En cours", "Terminé"):
            errors.append(f"Statut inconnu pour le chantier {row[0]} : {row[-1]}")
        if row[-1] == "À faire":
            continue
        link = re.search(r"\]\((chantiers/[^)]+)\)", row[1])
        sheet = roadmap.parent / link.group(1) if link else None
        if sheet is None or not sheet.is_file():
            errors.append(f"Fiche absente pour le chantier {row[0]}")
            continue
        text = sheet.read_text(encoding="utf-8")
        errors += [f"{sheet.name} : section « {title} » absente" for title in FICHE_SECTIONS
                   if not re.search(rf"^## {re.escape(title)}\s*$", text, re.M)]
        if row[-1] == "Terminé" and re.search(r"^- \[ \]", text, re.M):
            errors.append(f"{sheet.name} : chantier terminé avec des preuves non cochées")
    documents = [root / "AGENTS.md", root / "README.md", *(root / "docs").glob("*.md"),
                 *(root / "docs" / "chantiers").glob("*.md")]
    for document in documents:
        errors += _broken_links(document, root)
    return errors


def shards(name):
    """Return the unittest targets of a module, in two halves when it is slow."""
    if name not in SPLIT_TESTS:
        return [(name, [f"tests.{name}"])]
    tree = ast.parse((ROOT / "tests" / f"{name}.py").read_text(encoding="utf-8-sig"))
    tests = [f"tests.{name}.{group.name}.{test.name}" for group in tree.body if isinstance(group, ast.ClassDef)
             for test in group.body if isinstance(test, ast.FunctionDef) and test.name.startswith("test")]
    return [(f"{name} ({half + 1}/2)", tests[half::2]) for half in range(2)]


def run_shard(shard):
    name, targets = shard
    environment = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    environment.update(SHORTY_LOCAL_STT="1", HF_HUB_OFFLINE="1", PYTHONUTF8="1")
    started = time.perf_counter()
    try:
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", *targets], cwd=ROOT,
                              env=environment, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=900)
        code, output = done.returncode, done.stderr
    except subprocess.TimeoutExpired:
        code, output = 1, "Délai de 900 s dépassé"
    ran = re.search(r"^Ran (\d+) test", output, re.M)
    skipped = re.search(r"skipped=(\d+)", output)
    return dict(name=name, seconds=time.perf_counter() - started, output=output,
                ran=int(ran.group(1)) if ran else 0, skipped=int(skipped.group(1)) if skipped else 0,
                ok=code == 0 and bool(ran) and int(ran.group(1)) > 0)


def run_tests(mode):
    modules = [path.stem for path in sorted((ROOT / "tests").glob("test_*.py"))]
    unknown = [name for name in RENDER_TESTS if name not in modules]
    if unknown:
        return [f"Tests de rendu introuvables : {', '.join(unknown)}"]
    quick = [name for name in modules if name not in RENDER_TESTS]
    started = time.perf_counter()
    with ThreadPoolExecutor(WORKERS) as pool:
        selected = quick if mode == "quick" else [*RENDER_TESTS, *quick]
        results = list(pool.map(run_shard, [shard for name in selected for shard in shards(name)]))
    for result in sorted(results, key=lambda r: -r["seconds"])[:None if mode == "full" else 3]:
        print(f"  {result['seconds']:6.1f} s  {result['ran']:3d} tests  {result['name']}")
    print(f"Tests : {sum(r['ran'] for r in results)} exécutés, {sum(r['skipped'] for r in results)} ignoré(s), "
          f"{time.perf_counter() - started:.0f} s")
    if mode == "quick" and RENDER_TESTS:
        print(f"Non lancés ici : {len(RENDER_TESTS)} modules de rendu (mode full)")
    return [f"Échec de {r['name']}\n{r['output'][-3000:]}" for r in results if not r["ok"]]


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=("quick", "full"))
    mode = parser.parse_args().mode
    # The checks read the working folder, which can differ from what is being committed.
    pending = [line[3:] for line in _git("status", "--porcelain").splitlines() if line[1] != " "]
    print(f"Contrôle {mode} sur {_git('rev-parse', '--short', 'HEAD').strip()}")
    if pending:
        print(f"Attention, {len(pending)} fichier(s) non indexé(s) pris en compte : {', '.join(pending[:5])}")
    errors, notes = check_architecture(ROOT)
    errors += check_roadmap(ROOT)
    for note in notes:
        print(f"Dette réduite, à reporter dans {DEBT} : {note}")
    errors = errors or run_tests(mode)
    for error in errors:
        print(f"REFUS  {error}", file=sys.stderr)
    print("Contrôle refusé" if errors else "Contrôle réussi")
    return bool(errors)


if __name__ == "__main__":
    sys.exit(main())
