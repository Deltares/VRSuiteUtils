"""Betrouwbaarheidsindex <-> faalkans en lengte-effect."""
from __future__ import annotations

import numpy as np
from scipy.special import ndtr, ndtri


def beta_to_p(beta):
    """Faalkans bij betrouwbaarheidsindex beta: P = Phi(-beta)."""
    return ndtr(-np.asarray(beta, dtype=float))


def p_to_beta(p):
    """Betrouwbaarheidsindex bij faalkans p: beta = -Phi^-1(P)."""
    p = np.asarray(p, dtype=float)
    return -ndtri(np.clip(p, 1e-300, 1.0 - 1e-16))


def length_factor(a, length_m, delta_l):
    """Opschaling doorsnede -> vak: N_vak = max(1; a * L / dL)."""
    a = np.asarray(a, dtype=float)
    length_m = np.asarray(length_m, dtype=float)
    return np.maximum(1.0, a * length_m / float(delta_l))
