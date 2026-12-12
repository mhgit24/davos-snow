#!/usr/bin/env python3
"""List page text that has no German translation in snowcast/de.py.

    python tools/check_i18n.py           # missing translations (exit 1 if any)
    python tools/check_i18n.py --unused  # also German entries no longer used

Text is found in two ways: string literals passed to _() in the code, and the
tables of names and explanations that the code translates when it uses them.
"""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from snowcast import avalanche, config, layout, maps, patterns, report, safer, snowpack, snowreport  # noqa: E402
from snowcast.de import DE  # noqa: E402


def literal_keys():
    keys = set()

    def strings(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value
        elif isinstance(node, ast.IfExp):
            yield from strings(node.body)
            yield from strings(node.orelse)

    for path in sorted((ROOT / "snowcast").glob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_" and node.args:
                keys.update(strings(node.args[0]))
    return keys


def table_keys():
    keys = set()
    for p in patterns.PATTERNS.values():
        keys.update((p["label"], p["meaning"]))
    keys.update(name for name, _c in snowpack.TYPES.values())
    keys.update(name for name, _lat, _lon in maps.PLACES)
    keys.update(avalanche.LEVEL_NAMES.values())
    keys.update(avalanche.PROBLEMS.values())
    keys.update(config.SLF_REGIONS.values())
    keys.update(p["name"] for p in config.POINTS)
    keys.update(t for _c, t in report.MAP_KEY)
    keys.update(t for _k, t in report.GUIDE)
    keys.update(layout.SUBTITLES.values())
    keys.update(label for _k, label, _p in layout.PAGES)
    keys.update(safer.WORD.values())
    keys.update(("low", "elevated", "high"))          # indicator levels
    for a, b, _k, c in snowreport.RULES:
        keys.update((a, b, c))
    keys.update(x for *_k, x in snowreport.GLOSSARY)
    return keys


def main():
    keys = literal_keys() | table_keys()
    missing = sorted(k for k in keys if k not in DE)
    for k in missing:
        print("MISSING:", repr(k))
    if "--unused" in sys.argv:
        for k in sorted(set(DE) - keys):
            print("UNUSED:", repr(k))
    print(f"{len(keys)} texts, {len(missing)} without German", file=sys.stderr)
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
