"""Summarizer-text step 1 (Q22): the shared shapes are imported from ``record`` only, with no shims.

``RawRecord`` and ``SourceAdapter`` left ``adapters.base``, ``Entry`` and its constants left
``utils``, ``Anonymized`` left ``anonymizer``, and ``RecordStore`` with its schema left
``aggregator``. This walks every sibling repository and fails on any import of a moved name from
its old home, and on any old definition still in place.
"""
from __future__ import annotations

import ast
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
REPOS = ("aggregator", "anonymizer", "example-device", "orchestrator", "sparsifier", "summarizer", "utils")

MOVED = {
    "adapters.base": {"RawRecord", "SourceAdapter"},
    "utils": {"Entry", "KINDS", "RECORD_CLASSES", "REVIEW_STATUSES", "LINK_TYPES", "LINK_STATUSES"},
    "utils.entry": None,          # the whole module moved
    "anonymizer": {"Anonymized"},
    "aggregator": {"RecordStore", "StoredEntry", "IncidentView", "LinkView", "PartRef", "TABLES",
                   "ENTRY_ROLES", "INCIDENT_ROLES", "INCIDENT_LABELS", "SCHEMA_VERSION"},
    "aggregator.store": None,
    "aggregator.schema_doc": None,
}


def _sources():
    for repo in REPOS:
        for py in (WORKSPACE / repo).rglob("*.py"):
            parts = set(py.relative_to(WORKSPACE).parts)
            if parts & {".pixi", "planning", "__pycache__", "out"}:
                continue
            yield py


def test_no_moved_name_is_imported_from_its_old_home():
    hits = []
    for py in _sources():
        for node in ast.walk(ast.parse(py.read_text(), filename=str(py))):
            if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module in MOVED:
                names = MOVED[node.module]
                bad = [a.name for a in node.names] if names is None else [a.name for a in node.names if a.name in names]
                hits += [f"{py.relative_to(WORKSPACE)}:{node.lineno} from {node.module} import {n}" for n in bad]
            elif isinstance(node, ast.Import):
                hits += [f"{py.relative_to(WORKSPACE)}:{node.lineno} import {a.name}" for a in node.names
                         if a.name in MOVED and MOVED[a.name] is None]
    assert not hits, "\n".join(hits)


def test_old_definitions_are_gone():
    assert not (WORKSPACE / "utils/utils/entry.py").exists()
    for f in ("store.py", "schema.sql", "schema_doc.py"):
        assert not (WORKSPACE / "aggregator/aggregator" / f).exists(), f
    base = ast.parse((ROOT / "adapters/base.py").read_text())
    anon = ast.parse((WORKSPACE / "anonymizer/anonymizer/__init__.py").read_text())
    defined = {n.name for tree in (base, anon) for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}
    assert not defined & {"RawRecord", "SourceAdapter", "Anonymized"}


def test_old_homes_do_not_re_export():
    import importlib
    for module, names in MOVED.items():
        if names is None:
            continue
        mod = importlib.import_module(module)
        assert not names & set(vars(mod)), f"{module} still exposes {sorted(names & set(vars(mod)))}"


def test_record_is_on_the_python_path():
    pixi = tomllib.loads((ROOT / "pixi.toml").read_text())
    assert "$PIXI_PROJECT_ROOT/../record" in pixi["activation"]["env"]["PYTHONPATH"].split(":")
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert "../record" in pyproject["tool"]["pytest"]["ini_options"]["pythonpath"]
