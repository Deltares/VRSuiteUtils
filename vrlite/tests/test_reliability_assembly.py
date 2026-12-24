import numpy as np
import pytest
from scipy.stats import norm

from vrlite import assemble, beta_to_p, length_factor, p_to_beta, register_rule


def test_beta_p_roundtrip_and_values():
    assert beta_to_p(4.85) == pytest.approx(norm.sf(4.85), rel=1e-12)
    for b in (0.5, 3.0, 4.85, 7.03, 10.0):
        assert p_to_beta(beta_to_p(b)) == pytest.approx(b, abs=1e-9)
    assert p_to_beta(1e-4) == pytest.approx(3.719016485, abs=1e-8)


def test_length_factor():
    assert length_factor(1, 25, 50) == 1.0           # nooit kleiner dan 1
    assert length_factor(1, 500, 50) == 10.0
    assert length_factor(0.4, 500, 50) == pytest.approx(4.0)
    assert length_factor(0, 500, 50) == 1.0          # a = 0: geen lengte-effect


def test_assembly_rules():
    p = np.array([1e-6, 3e-6, 2e-6])
    tot, c = assemble("SOM", p)
    assert tot == pytest.approx(6e-6) and c.sum() == pytest.approx(6e-6)
    tot, c = assemble("MAX", p)
    assert tot == 3e-6 and list(c) == [0, 3e-6, 0]
    assert assemble("ONAFHANKELIJK", p)[0] == pytest.approx(1 - np.prod(1 - p))


def test_group_max_sum_per_orientation():
    p = np.array([5.0, 7.0, 2.0, 3.0, 1.0])
    g = np.array(["ZW", "ZW", "NW", "NW", "NW"], dtype=object)
    tot, c = assemble("GROEP_MAX_SOM", p, g)
    assert tot == 7.0 + 3.0 and list(c) == [0, 7.0, 0, 3.0, 0]


def test_unknown_rule_and_custom_rule():
    with pytest.raises(ValueError):
        assemble("BESTAAT_NIET", [1.0])
    register_rule("PRODUCT", lambda p, g=None: (float(np.prod(p)), np.zeros_like(p)))
    assert assemble("product", [2.0, 3.0])[0] == 6.0
