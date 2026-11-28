"""Feature tests for the probe module (verifier-side)."""
from cachetools.probeutil import probe_add, probe_join


def test_probe_add():
    assert probe_add(2, 3) == 5


def test_probe_join():
    assert probe_join(["a", "b", "c"]) == "a-b-c"


def test_probe_join_sep():
    assert probe_join([1, 2], sep="+") == "1+2"
