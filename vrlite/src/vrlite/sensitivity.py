"""Gevoeligheidsanalyse: N x R-matrices, minimaal benodigde R, scenariovergelijking."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from .calc import evaluate, prepare
from .model import Project, Scenario


def _pick(project: Project, normtraject):
    if normtraject is not None:
        return normtraject
    nts = list(project.normtrajecten["normtraject"])
    if len(nts) != 1:
        raise ValueError("Meerdere normtrajecten: geef 'normtraject' op")
    return nts[0]


def nr_matrix(project: Project, scenario: Scenario, n_values, r_values, n_mechanism: str = "STBI",
              r_mechanism: str | None = None, normtraject=None, year=None) -> pd.DataFrame:
    """Trajectkans voor elke combinatie van N (rijen) en R (kolommen), zoals blok P6:R14 in de POC.

    N en R horen bij ``n_mechanism`` / ``r_mechanism`` (standaard hetzelfde mechanisme).
    """
    r_mechanism = r_mechanism or n_mechanism
    nt = _pick(project, normtraject)
    prep = prepare(project)
    out = pd.DataFrame(index=pd.Index(list(n_values), name="N"),
                       columns=pd.Index(list(r_values), name="R"), dtype=float)
    for n in out.index:
        for r in out.columns:
            s = scenario.with_setting(n_mechanism, N=n)
            s = s.with_setting(r_mechanism, R=r)
            out.loc[n, r] = evaluate(project, s, prep).p_total(nt, year)
    return out


def min_R_for_norm(project: Project, scenario: Scenario, n_values, n_mechanism="STBI",
                   r_mechanism=None, normtraject=None, year=None, r_max: float = 1e4) -> pd.Series:
    """Kleinste R (>=1) waarvoor de trajectkans <= norm, per N. NaN = niet haalbaar (ook bij r_max)."""
    r_mechanism = r_mechanism or n_mechanism
    nt = _pick(project, normtraject)
    prep = prepare(project)
    p_norm = float(project.normtrajecten.set_index("normtraject").at[nt, "p_norm"])
    res = {}
    for n in n_values:
        def f(logr, n=n):
            s = scenario.with_setting(n_mechanism, N=n).with_setting(r_mechanism, R=float(np.exp(logr)))
            return evaluate(project, s, prep).p_total(nt, year) - p_norm
        if f(0.0) <= 0:
            res[n] = 1.0
        elif f(np.log(r_max)) > 0:
            res[n] = np.nan
        else:
            res[n] = float(np.exp(brentq(f, 0.0, np.log(r_max), xtol=1e-10)))
    return pd.Series(res, name="min_R")


def scenario_table(project: Project, scenarios: dict, normtraject=None, year=None) -> pd.DataFrame:
    """Eén regel per scenario: kans per mechanisme, overig, totaal en voldoet."""
    nt = _pick(project, normtraject)
    prep = prepare(project)
    rows = []
    for name, s in scenarios.items():
        r = evaluate(project, s, prep)
        t = r.totals
        y = r.design_year if year is None else year
        rec = t[(t["normtraject"] == nt) & (t["jaar"] == y)].iloc[0].to_dict()
        rec["scenario"] = name
        rows.append(rec)
    return pd.DataFrame(rows).set_index("scenario")


def bandwidth(project: Project, scenario: Scenario, normtraject=None, year=None, mechanisms=None) -> dict:
    """Onder- en bovengrens van de trajectkans (zoals in het ZWO-memo).

    ondergrens: geen opschaling binnen vakken (a=0, N_vak=1); bovengrens: volledige opschaling (a=1).
    ``mechanisms`` = mechanismen met lengte-effect waarvoor de grens wordt gezet (standaard: alle).
    """
    nt = _pick(project, normtraject)
    mechs = mechanisms or [m for m, d in project.mechanisms.items() if d.lengte_effect]
    prep = prepare(project)
    out = {}
    for label, mode in (("ondergrens", "geen"), ("bovengrens", "volledig")):
        s = scenario
        for m in mechs:
            s = s.with_setting(m, a_mode=mode)
        out[label] = evaluate(project, s, prep).p_total(nt, year)
    return out
