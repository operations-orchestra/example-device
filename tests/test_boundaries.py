"""Layer 5: the folders stay separable into their own repositories."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _folder(package: str) -> Path:
    """The package's source: in this repo, or in its own sibling repo (on the test path)."""
    import importlib.util

    spec = importlib.util.find_spec(package)
    if spec is None or not spec.submodule_search_locations:
        return ROOT / package
    return Path(next(iter(spec.submodule_search_locations)))


# record holds the shared shapes and the store and sits below everything (summarizer-text step 1,
# Q22): every package may import it, it imports none of ours, and the feed no longer reaches into
# example-device's adapters for RawRecord.
ALLOWED = {
    "record": set(),
    "utils": set(),
    "adapters": {"record", "utils"},
    "anonymizer": {"record", "utils"},
    "summarizer": {"record", "utils", "anonymizer"},
    "sparsifier": {"record", "utils"},
    "aggregator": {"record", "utils"},
    "example_device": {"record", "utils", "aggregator"},
    "orchestrator": {"record", "utils", "aggregator", "adapters", "orchestrator"},
    "viewer": {"record", "utils", "aggregator", "orchestrator", "adapters"},
}
OURS = set(ALLOWED)


def _imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.add(node.module.split(".")[0])
    return found & OURS


@pytest.mark.parametrize("package", sorted(ALLOWED))
def test_package_only_imports_what_it_may(package):
    folder = _folder(package)
    if not folder.exists():
        pytest.skip(f"{package}/ not built yet")
    for path in folder.rglob("*.py"):
        extra = _imports(path) - ALLOWED[package] - {package}
        assert not extra, f"{path} imports {sorted(extra)}"


def test_sql_lives_only_in_record():
    for package in OURS - {"record"}:
        for path in _folder(package).rglob("*.py") if _folder(package).exists() else []:
            assert "sqlite3" not in _all_imports(path), f"{path} imports sqlite3"


def _all_imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found
