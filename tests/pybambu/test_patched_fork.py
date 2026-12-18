"""Patched-fork helpers: chamber throttle, backoff, core entity set."""

import sys
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).parents[2] / "custom_components" / "bambu_lab")
)

from pybambu.bambu_client import chamber_dispatch_interval


def test_chamber_interval_idle():
    assert chamber_dispatch_interval(20, "IDLE") == 20


def test_chamber_interval_printing_capped():
    assert chamber_dispatch_interval(20, "RUNNING") == 5
    assert chamber_dispatch_interval(3, "RUNNING") == 3


def test_chamber_interval_zero_disables():
    assert chamber_dispatch_interval(0, "RUNNING") == 0
