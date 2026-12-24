"""Rekenkern: scenario doorrekenen tot vak-, mechanisme- en trajectkansen.

Per vak en mechanisme:

1. Beoordeelde beta op jaar y (ontbreekt het jaar: dichtstbijzijnde jaar, met vlag).
2. Actie 'strengthen': streef-doorsnedekans ``P_t = p_norm * budget [* lengteaandeel] / N / R``
   (of ``Phi(-target_beta)/R``). De *hele lijn* door de tijd wordt omhoog geschoven met
   ``dbeta = max(0, beta_t - beta(ontwerpjaar))``. Dus beta 4 (2035) en 3 (2085), ontwerp
   op beta 4 in 2085 -> dbeta = 1 -> 5 en 4.
3. Doorsnede -> vak: ``P_vak = P_dsn * max(1, a * L / dL)`` (a_toets voor niet-versterkte,
   a_versterkt voor versterkte vakken).
4. Assemblage per mechanisme met de regel uit :mod:`vrlite.assembly`, daarna
   ``P_traject = sum(mechanismen) + overig``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .assembly import assemble
from .model import MechanismSettings, Project, Scenario
from .reliability import beta_to_p, length_factor, p_to_beta


# --------------------------------------------------------------------------- voorbereiding
@dataclass
class Prepared:
    rows: pd.DataFrame                      # 1 rij per (vak, mechanisme)
    series: dict                            # (vak, mech) -> (jaren[], betas[])
    cache: dict = field(default_factory=dict)

    def beta_at(self, mech: str, year: int):
        """Beta per rij van dit mechanisme op 'year' (+ gebruikt jaar; NaN = geen data)."""
        key = (mech, int(year))
        if key in self.cache:
            return self.cache[key]
        sub = self.rows[self.rows["mechanisme"] == mech]
        beta = np.full(len(sub), np.nan)
        used = np.full(len(sub), np.nan)
        for i, (v, m) in enumerate(zip(sub["vak"], sub["mechanisme"])):
            s = self.series.get((v, m))
            if s is None:
                continue
            yrs, bts = s
            if year in yrs:
                j = int(np.where(yrs == year)[0][0])
            else:
                j = int(np.argmin(np.abs(yrs - year) + 1e-9 * (yrs > year)))  # gelijk: eerder jaar
            beta[i], used[i] = bts[j], yrs[j]
        self.cache[key] = (beta, used)
        return beta, used


def prepare(project: Project) -> Prepared:
    betas = project.betas.dropna(subset=["beta", "jaar"])
    # dubbele waarden (zelfde vak/mechanisme/jaar): zwakste = laagste beta
    agg = betas.groupby(["vak", "mechanisme", "jaar"], sort=False)["beta"].min().reset_index()
    series = {}
    for (v, m), g in agg.groupby(["vak", "mechanisme"], sort=False):
        g = g.sort_values("jaar")
        series[(v, m)] = (g["jaar"].to_numpy(dtype=float), g["beta"].to_numpy(dtype=float))

    vm = project.vakmech.drop_duplicates(["vak", "mechanisme"]).set_index(["vak", "mechanisme"])
    keys = set(vm.index) | set(series)
    order = {v: i for i, v in enumerate(project.vakken["vak"])}
    morder = {m: i for i, m in enumerate(project.mechanisms)}
    vk = project.vakken.drop_duplicates("vak").set_index("vak")
    rows = []
    for v, m in sorted((k for k in keys if k[0] in order and k[1] in project.mechanisms),
                       key=lambda k: (morder[k[1]], order[k[0]])):
        r = vm.loc[(v, m)] if (v, m) in vm.index else None
        a_t = r["a_toets"] if r is not None else np.nan
        a_v = r["a_versterkt"] if r is not None else np.nan
        a_t = 1.0 if pd.isna(a_t) else float(a_t)
        a_v = a_t if pd.isna(a_v) else float(a_v)
        rows.append(dict(
            vak=v, mechanisme=m, normtraject=vk.at[v, "normtraject"],
            lengte_m=float(vk.at[v, "lengte_m"]), a_toets=a_t, a_versterkt=a_v,
            orientatie=(r["orientatie"] if r is not None else ""),
            robuust=(bool(r["robuustheid_mogelijk"]) if r is not None else True),
        ))
    return Prepared(pd.DataFrame(rows), series)


# --------------------------------------------------------------------------- resultaat
@dataclass
class Result:
    scenario: str
    vakken: pd.DataFrame
    totals: pd.DataFrame
    warnings: list = field(default_factory=list)
    design_year: int | None = None

    def p_total(self, normtraject=None, year=None) -> float:
        t = self.totals
        if normtraject is None:
            if t["normtraject"].nunique() != 1:
                raise ValueError("Meerdere normtrajecten: geef 'normtraject' op")
            normtraject = t["normtraject"].iloc[0]
        year = self.design_year if year is None else year
        sel = t[(t["normtraject"] == normtraject) & (t["jaar"] == year)]
        return float(sel["p_totaal"].iloc[0])

    def mechanism_p(self, mechanism, normtraject=None, year=None) -> float:
        t = self.totals
        if normtraject is None:
            normtraject = t["normtraject"].iloc[0]
        year = self.design_year if year is None else year
        sel = t[(t["normtraject"] == normtraject) & (t["jaar"] == year)]
        return float(sel[f"p_{mechanism}"].iloc[0])


def _target_beta_array(ms: MechanismSettings, mech_def, rows: pd.DataFrame, nt: pd.DataFrame):
    pn = rows["normtraject"].map(nt["p_norm"]).to_numpy(dtype=float)
    share = rows["normtraject"].map(nt["lengteaandeel"]).to_numpy(dtype=float)
    if ms.target_beta is not None:
        if isinstance(ms.target_beta, dict):
            tb = rows["normtraject"].map(ms.target_beta).to_numpy(dtype=float)
        else:
            tb = np.full(len(rows), float(ms.target_beta))
        return beta_to_p(tb)
    if ms.N is None or ms.N <= 0:
        raise ValueError("N moet > 0 zijn")
    scale = np.where(mech_def.schaalt_met_lengteaandeel, share, 1.0)
    return pn * ms.budget * scale / ms.N


def evaluate(project: Project, scenario: Scenario, prep: Prepared | None = None) -> Result:
    prep = prep or prepare(project)
    years = [int(y) for y in (scenario.years or project.years)]
    design_year = int(scenario.design_year or max(years))
    nt = project.normtrajecten.set_index("normtraject")
    warnings: list = []
    vak_frames = []
    settings_all = {**project.default_settings(), **scenario.settings}

    for mech, mdef in project.mechanisms.items():
        sub = prep.rows[prep.rows["mechanisme"] == mech].reset_index(drop=True)
        if sub.empty:
            continue
        ms = settings_all[mech]
        dy = int(ms.design_year or design_year)
        keys = list(zip(sub["vak"], sub["mechanisme"]))
        mask = np.array([scenario.actions.get(k, "keep") == "strengthen" for k in keys])
        spare_mask = np.array([scenario.actions.get(k) == "spare" for k in keys])
        robust = sub["robuust"].to_numpy(dtype=bool)
        R_def = float(ms.R)
        R_row = np.array([scenario.R_override.get(k, R_def) for k in keys], dtype=float)
        R_row = np.where(robust, R_row, 1.0)
        p_t = _target_beta_array(ms, mdef, sub, nt) / R_row
        beta_t = p_to_beta(p_t)
        beta_design, _ = prep.beta_at(mech, dy)
        dbeta = np.where(mask, beta_t - beta_design, 0.0)
        if not scenario.allow_weakening:
            dbeta = np.maximum(dbeta, 0.0)
        weakened = mask & (beta_t < beta_design - 1e-12)
        if mdef.lengte_effect:
            if ms.a_mode == "volledig":
                a_t = a_v = np.ones(len(sub))
            elif ms.a_mode == "geen":
                a_t = a_v = np.zeros(len(sub))
            else:
                a_t, a_v = sub["a_toets"].to_numpy(), sub["a_versterkt"].to_numpy()
            a = np.where(mask, a_v, a_t)
            nvak = length_factor(a, sub["lengte_m"].to_numpy(), mdef.delta_l)
        else:
            a = np.full(len(sub), np.nan)
            nvak = np.ones(len(sub))

        missing_ori = np.zeros(len(sub), dtype=bool)
        groups = None
        if mdef.groepering == "orientatie":
            ori = sub["orientatie"].to_numpy(dtype=object)
            missing_ori = np.array([o in ("", "0", "nan", None) for o in ori])
            groups = np.where(missing_ori, "?", ori).astype(object)

        for y in years:
            beta_y, used = prep.beta_at(mech, y)
            beta_new = beta_y + dbeta
            p_dsn = beta_to_p(beta_new)
            p_vak = np.minimum(1.0, p_dsn * nvak)
            valid = ~np.isnan(beta_new)
            if mdef.groepering == "orientatie" and scenario.missing_orientation == "exclude":
                valid = valid & ~missing_ori
            contrib = np.zeros(len(sub))
            frame = pd.DataFrame({
                "scenario": scenario.name, "normtraject": sub["normtraject"], "jaar": y,
                "mechanisme": mech, "vak": sub["vak"],
                "actie": np.where(mask, "versterken", np.where(spare_mask, "ontzien", "geen")),
                "beta_beoordeeld": beta_y, "beta_na": beta_new, "dbeta": dbeta,
                "jaar_gebruikt": used, "a": a, "n_vak": nvak, "p_dsn": p_dsn,
                "p_vak": np.where(np.isnan(beta_new), np.nan, p_vak),
                "groep": groups if groups is not None else "",
                "R": np.where(mask, R_row, np.nan),
                "waarschuwing": "",
            })
            for nm in sub["normtraject"].unique():
                idx = np.where((sub["normtraject"] == nm).to_numpy() & valid)[0]
                if idx.size == 0:
                    continue
                _, c = assemble(mdef.assemblage, p_vak[idx], groups[idx] if groups is not None else None)
                contrib[idx] = c
            frame["p_bijdrage"] = np.where(valid, contrib, 0.0)
            notes = np.full(len(sub), "", dtype=object)
            notes[np.isnan(beta_new)] = "geen beta"
            notes[(~np.isnan(beta_new)) & (used != y)] = "jaar niet beschikbaar: dichtstbijzijnde jaar gebruikt"
            notes[missing_ori & ~np.isnan(beta_new)] = "geen oriëntatie"
            notes[weakened] = "streefwaarde lager dan beoordeling (verzwakking)"
            frame["waarschuwing"] = notes
            frame["meegenomen"] = valid
            vak_frames.append(frame)
        if mdef.groepering == "orientatie" and missing_ori.any():
            warnings.append(
                f"{mech}: {int(missing_ori.sum())} vak(ken) zonder oriëntatie "
                f"({'niet meegenomen in assemblage' if scenario.missing_orientation == 'exclude' else 'als één groep'})")
        if weakened.any() and scenario.allow_weakening:
            warnings.append(f"{mech}: {int(weakened.sum())} versterkt(e) vak(ken) worden zwakker dan beoordeeld "
                            "(allow_weakening=True)")
        elif (mask & (beta_t < beta_design - 1e-12)).any():
            n = int((mask & (beta_t < beta_design - 1e-12)).sum())
            warnings.append(f"{mech}: {n} te versterken vak(ken) voldoen al aan de streefwaarde; ze blijven op hun "
                            "beoordeelde waarde (allow_weakening=False)")
        if np.isnan(beta_design[mask]).any():
            warnings.append(f"{mech}: versterkactie voor vak(ken) zonder beta in ontwerpjaar {dy}")

    vakken = pd.concat(vak_frames, ignore_index=True) if vak_frames else pd.DataFrame()
    totals = _totals(project, vakken, nt, scenario, years)
    if len(vakken):
        tot = totals.set_index(["normtraject", "jaar"])["p_totaal"]
        key = list(zip(vakken["normtraject"], vakken["jaar"]))
        vakken["aandeel_traject"] = vakken["p_bijdrage"].to_numpy() / tot.reindex(key).to_numpy()
    return Result(scenario.name, vakken, totals, warnings, design_year)


def _totals(project, vakken, nt, scenario, years) -> pd.DataFrame:
    rows = []
    for nm, r in nt.iterrows():
        for y in years:
            rec = {"scenario": scenario.name, "normtraject": nm, "jaar": y}
            tot = 0.0
            for mech in project.mechanisms:
                if len(vakken):
                    sel = vakken[(vakken["normtraject"] == nm) & (vakken["jaar"] == y)
                                 & (vakken["mechanisme"] == mech)]
                    p = float(sel["p_bijdrage"].sum())
                else:
                    p = 0.0
                rec[f"p_{mech}"] = p
                tot += p
            overig = float(r["overig_fractie"]) * float(r["p_norm"]) + float(r["overig_p"])
            rec["p_overig"] = overig
            tot += overig
            rec["p_totaal"] = tot
            rec["p_norm"] = float(r["p_norm"])
            rec["voldoet"] = bool(tot <= float(r["p_norm"]) * (1 + 1e-12))
            rec["T_totaal"] = 1.0 / tot if tot > 0 else np.inf
            rows.append(rec)
    return pd.DataFrame(rows)


def top_contributors(result: Result, n: int = 5, normtraject=None, year=None, mechanism=None,
                     by: str = "p_vak") -> pd.DataFrame:
    """Top-n vakken met de grootste vakkans (by='p_vak') of effectieve bijdrage (by='p_bijdrage')."""
    v = result.vakken
    year = result.design_year if year is None else year
    v = v[v["jaar"] == year]
    if normtraject is not None:
        v = v[v["normtraject"] == normtraject]
    if mechanism is not None:
        v = v[v["mechanisme"] == mechanism]
    v = v[v["meegenomen"]]
    out = v.sort_values(by, ascending=False, kind="mergesort").head(n)
    return out[["normtraject", "mechanisme", "vak", "actie", "p_dsn", "p_vak", "p_bijdrage",
                "aandeel_traject"]].reset_index(drop=True)
