"""The gate's pixi tasks run the tests of every sibling repository they name (summarizer-text step 0).

The gate of the summarizer-text plan is ``pixi run test && pixi run test-anon && pixi run
test-summarizer``. A task that pointed at a missing or wrong folder would run nothing and still
look green, so the paths each task names are checked here.
"""
from __future__ import annotations

import shlex
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = tomllib.loads((ROOT / "pixi.toml").read_text())["tasks"]


def _paths(task: str) -> list[str]:
    return [a for a in shlex.split(TASKS[task])[1:] if not a.startswith("-")]


def test_test_summarizer_runs_the_utils_tests():
    assert shlex.split(TASKS["test-summarizer"])[0] == "pytest"
    assert "../utils/tests" in _paths("test-summarizer")


def test_every_path_a_test_task_names_exists():
    for task in ("test-anon", "test-summarizer"):
        for p in _paths(task):
            assert (ROOT / p).is_dir(), f"pixi task {task!r} names {p}, which is not a folder"
