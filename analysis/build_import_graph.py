#!/usr/bin/env python3
"""Generate a simple import graph for the meta repo's Python source.

This script scans Python files under src/ (and optionally external/ for MVPs)
and outputs a Graphviz dot file describing module import edges.
"""

import ast
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # analysis/ -> repo root
SRC_ROOTS = [ROOT / "src"]
EXTRA_ROOTS = [ROOT / "external"]


def module_name(path: Path, root: Path) -> str:
    rel = path.relative_to(root)
    parts = rel.with_suffix("").parts
    return ".".join(parts)


def parse_imports(file_path: Path) -> set:
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        try:
            node = ast.parse(f.read(), str(file_path))
        except SyntaxError:
            return set()
    imports = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Import):
            for alias in n.names:
                imports.add(alias.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom):
            if n.module:
                imports.add(n.module.split(".")[0])
    return imports


def collect(root: Path) -> dict:
    graph = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for fname in filenames:
            if not fname.endswith(".py"):
                continue
            p = Path(dirpath) / fname
            mod = module_name(p, root)
            if mod.endswith(".py"):
                mod = mod[:-3]
            graph[mod] = parse_imports(p)
    return graph


def main():
    edges = []
    for root in SRC_ROOTS + EXTRA_ROOTS:
        if not root.exists():
            continue
        g = collect(root)
        for m, deps in g.items():
            for d in deps:
                edges.append((m, d))
    out = Path("analysis/import_graph.dot")
    with open(out, "w", encoding="utf-8") as f:
        f.write("digraph ImportGraph {\n")
        for a, b in edges:
            f.write(f'  "{a}" -> "{b}";\n')
        f.write("}\n")
    print(f"Wrote {out} with {len(edges)} edges")


if __name__ == "__main__":
    main()
