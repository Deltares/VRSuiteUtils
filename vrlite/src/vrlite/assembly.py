"""Assemblageregels: vakkansen -> (deel)trajectkans per mechanisme.

Elke regel krijgt een array vakkansen (en optioneel groepslabels, bv. GEKB-oriëntatie)
en geeft (totaal, bijdrage_per_vak) terug. De bijdrage is de 'effectieve' bijdrage aan
het totaal: bij SOM gelijk aan de vakkans, bij MAX alleen niet-nul voor het maatgevende vak.
Nieuwe regels kunnen worden toegevoegd met :func:`register_rule`.
"""
from __future__ import annotations

from typing import Callable

import numpy as np

RuleFn = Callable[[np.ndarray, "np.ndarray | None"], "tuple[float, np.ndarray]"]
RULES: dict[str, RuleFn] = {}


def register_rule(name: str, fn: RuleFn) -> None:
    RULES[name.upper()] = fn


def _som(p, groups=None):
    return float(np.sum(p)), np.asarray(p, dtype=float).copy()


def _max(p, groups=None):
    p = np.asarray(p, dtype=float)
    contrib = np.zeros_like(p)
    if p.size == 0:
        return 0.0, contrib
    i = int(np.argmax(p))
    contrib[i] = p[i]
    return float(p[i]), contrib


def _independent(p, groups=None):
    p = np.asarray(p, dtype=float)
    total = float(1.0 - np.prod(1.0 - p)) if p.size else 0.0
    return total, p.copy()


def _group_max_sum(p, groups=None):
    """MAX binnen elke groep (bv. windrichting/oriëntatie), SOM over de groepen."""
    p = np.asarray(p, dtype=float)
    contrib = np.zeros_like(p)
    if p.size == 0:
        return 0.0, contrib
    if groups is None:
        return _max(p)
    groups = np.asarray(groups, dtype=object)
    total = 0.0
    for g in dict.fromkeys(groups.tolist()):
        idx = np.where(groups == g)[0]
        j = idx[int(np.argmax(p[idx]))]
        contrib[j] = p[j]
        total += p[j]
    return float(total), contrib


for _n, _f in (("SOM", _som), ("MAX", _max), ("ONAFHANKELIJK", _independent),
               ("GROEP_MAX_SOM", _group_max_sum)):
    register_rule(_n, _f)


def assemble(rule: str, p, groups=None):
    try:
        fn = RULES[rule.upper()]
    except KeyError:
        raise ValueError(f"Onbekende assemblageregel '{rule}'. Beschikbaar: {sorted(RULES)}")
    return fn(np.asarray(p, dtype=float), groups)
