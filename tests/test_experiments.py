"""Every experiment must exit 0 (its claim checks pass), print a TITLE line and
a results table, and be deterministic: identical output on two runs."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
EXP = sorted(p for p in ROOT.glob("*/experiment.py") if not p.parent.name.startswith("_"))


def test_experiments_found():
    assert EXP, "no experiments found"


@pytest.mark.parametrize("path", EXP, ids=lambda p: p.parent.name)
def test_experiment_runs_and_is_deterministic(path):
    a = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, timeout=120)
    assert a.returncode == 0, a.stderr or a.stdout
    assert a.stdout.startswith("TITLE: ")
    assert "|---|" in a.stdout
    b = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, timeout=120)
    assert a.stdout == b.stdout
