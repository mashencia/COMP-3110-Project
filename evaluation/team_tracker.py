"""Bridge the team's current LHDiff pipeline to Linh's evaluator.

The existing pipeline returns TrackResult.mapping = {old_line: [new_lines...]}
and omits old lines with no match. The evaluator requires one old-line decision,
using -1 for no match. Do not replace missing mappings with ground truth.
"""
from __future__ import annotations  # lets the `list[int] | int` hint below work on Python 3.9

from pathlib import Path
import importlib.util
import sys


def load_track_files():
    """Load team's importable lhdiff package or existing lhdiff(1) directory."""
    try:
        from lhdiff import track_files
        return track_files
    except ModuleNotFoundError as exc:
        if exc.name != 'lhdiff':
            raise
    team_dir = Path(__file__).resolve().parent.parent / 'lhdiff(1)'
    initializer = team_dir / '__init__.py'
    if not initializer.is_file():
        raise ImportError('Cannot locate lhdiff or lhdiff(1) in repository; ask Yousif for the integrated implementation')
    spec = importlib.util.spec_from_file_location('lhdiff', initializer,
                                                submodule_search_locations=[str(team_dir)])
    if spec is None or spec.loader is None:
        raise ImportError('Unable to import lhdiff(1)')
    module = importlib.util.module_from_spec(spec)
    sys.modules['lhdiff'] = module
    spec.loader.exec_module(module)
    return module.track_files


def track_lines(old_path: str, new_path: str) -> dict[int, list[int] | int]:
    result = load_track_files()(old_path, new_path)
    n_old = len(result.old_lines)
    return {old: result.mapping.get(old, [-1]) for old in range(1, n_old + 1)}
