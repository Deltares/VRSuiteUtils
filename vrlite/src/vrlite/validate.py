"""Consistentiecontrole van de invoer (fase 2).

De tool probeert de vakindeling van de gebruiker *niet* te veranderen, maar markeert
inconsistenties en doet per melding een voorstel voor een oplossing.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

from .model import ACTIONS, Project, Scenario

SEVERITIES = ("fout", "waarschuwing", "info")


@dataclass
class Issue:
    severity: str
    code: str
    message: str
    vak: str = ""
    mechanisme: str = ""
    suggestie: str = ""


def issues_frame(issues) -> pd.DataFrame:
    cols = ["severity", "code", "vak", "mechanisme", "message", "suggestie"]
    if not issues:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame([asdict(i) for i in issues])[cols]
    order = {s: i for i, s in enumerate(SEVERITIES)}
    return df.sort_values("severity", key=lambda s: s.map(order), kind="mergesort").reset_index(drop=True)


def validate(project: Project, scenario: Scenario | None = None, length_tol: float = 0.05,
             gap_tol_m: float = 1.0, beta_range=(0.0, 12.0)) -> list[Issue]:
    I: list[Issue] = []
    add = lambda *a, **k: I.append(Issue(*a, **k))
    vk, nt, vm, bt = project.vakken, project.normtrajecten, project.vakmech, project.betas
    known_mech = set(project.mechanisms)

    # ---- normtrajecten
    if nt.empty:
        add("fout", "NORMTRAJECT_LEEG", "Geen normtrajecten gedefinieerd.",
            suggestie="Voeg minimaal één normtraject met p_norm toe.")
    for _, r in nt.iterrows():
        if not (0 < r["p_norm"] < 1):
            add("fout", "NORM_ONGELDIG", f"Normtraject '{r['normtraject']}': p_norm={r['p_norm']} ligt niet in (0,1).",
                suggestie="Geef de norm als faalkans, bv. 1/10000 = 1E-4.")
        if not (0 < r["lengteaandeel"] <= 1):
            add("waarschuwing", "LENGTEAANDEEL", f"Normtraject '{r['normtraject']}': lengteaandeel={r['lengteaandeel']}.",
                suggestie="Gebruik een waarde in (0,1]; 1 = het hele normtraject wordt beschouwd.")
    if nt["normtraject"].duplicated().any():
        add("fout", "NORMTRAJECT_DUBBEL", "Dubbele normtraject-namen.")

    # ---- vakken
    names = vk["vak"]
    for v in names[names.eq("")].index:
        add("fout", "VAK_NAAM_LEEG", f"Rij {v + 2} in Vakken heeft geen naam.", suggestie="Vul een vaknaam in.")
    for v in sorted(set(names[names.duplicated(keep=False) & names.ne("")])):
        add("fout", "VAK_DUBBEL", f"Vaknaam '{v}' komt meerdere keren voor in Vakken.", vak=v,
            suggestie="Maak de naam uniek (bv. suffix a/b) of verwijder het dubbele vak.")
    for _, r in vk.iterrows():
        if r["normtraject"] not in set(nt["normtraject"]):
            add("fout", "VAK_NORMTRAJECT", f"Vak '{r['vak']}' hoort bij onbekend normtraject '{r['normtraject']}'.",
                vak=r["vak"], suggestie="Kies een bestaand normtraject of voeg het toe.")
        if not (r["lengte_m"] > 0):
            add("fout", "VAK_LENGTE", f"Vak '{r['vak']}' heeft geen positieve lengte.", vak=r["vak"],
                suggestie="Vul de lengte in, of laat hem afleiden uit start_m/eind_m.")
        if pd.notna(r["start_m"]) and pd.notna(r["eind_m"]) and r["eind_m"] <= r["start_m"]:
            add("fout", "VAK_GEOMETRIE", f"Vak '{r['vak']}': eind_m <= start_m.", vak=r["vak"],
                suggestie="Controleer de dijkpaal/hectometrering van het vak.")
        if pd.notna(r["start_m"]) and pd.notna(r["eind_m"]) and r["lengte_m"] > 0:
            geo = r["eind_m"] - r["start_m"]
            if geo > 0 and abs(geo - r["lengte_m"]) / r["lengte_m"] > length_tol:
                add("waarschuwing", "LENGTE_AFWIJKING",
                    f"Vak '{r['vak']}': lengte {r['lengte_m']:.0f} m wijkt >{length_tol:.0%} af van "
                    f"eind-start ({geo:.0f} m).", vak=r["vak"],
                    suggestie="Controleer welke lengte klopt; de rekenkern gebruikt lengte_m.")
    # gaten/overlap per normtraject
    g = vk.dropna(subset=["start_m", "eind_m"])
    for nm, sub in g.groupby("normtraject"):
        sub = sub.sort_values("start_m")
        prev = None
        for _, r in sub.iterrows():
            if prev is not None:
                d = r["start_m"] - prev["eind_m"]
                if d > gap_tol_m:
                    add("waarschuwing", "VAK_GAT", f"Gat van {d:.0f} m tussen vak '{prev['vak']}' en '{r['vak']}'.",
                        vak=r["vak"], suggestie="Voeg een vak toe of schuif de grens op.")
                elif d < -gap_tol_m:
                    add("waarschuwing", "VAK_OVERLAP",
                        f"Vak '{prev['vak']}' en '{r['vak']}' overlappen {-d:.0f} m.", vak=r["vak"],
                        suggestie="Splits op de overlap of pas een grens aan.")
            prev = r

    vak_set = set(names)
    # ---- vakmech / betas verwijzen naar bestaande vakken en mechanismen
    for tbl, label in ((vm, "VakMechanisme"), (bt, "Betas")):
        for m in sorted(set(tbl["mechanisme"]) - known_mech):
            add("fout", "MECHANISME_ONBEKEND", f"{label}: mechanisme '{m}' is niet gedefinieerd.", mechanisme=m,
                suggestie="Voeg het mechanisme toe aan Mechanismen (assemblageregel, lengte-effect).")
        for v in sorted(set(tbl["vak"]) - vak_set):
            add("fout", "VAK_ONBEKEND", f"{label}: vak '{v}' komt niet voor in Vakken.", vak=v,
                suggestie="Corrigeer de naam of voeg het vak toe (andere vakindeling bij dit mechanisme?).")

    # ---- betas
    bad = bt[bt["beta"].isna() & bt["status"].ne("ontbreekt")]
    for _, r in bad.iterrows():
        add("fout", "BETA_GEEN_GETAL", f"Beta voor vak '{r['vak']}' ({r['mechanisme']}, {r['jaar']}) is geen getal.",
            vak=r["vak"], mechanisme=r["mechanisme"], suggestie="Vul een getal in of zet de status op 'ontbreekt'.")
    lo, hi = beta_range
    for _, r in bt.dropna(subset=["beta"]).iterrows():
        if not (lo <= r["beta"] <= hi):
            add("waarschuwing", "BETA_BEREIK", f"Beta {r['beta']:.2f} voor vak '{r['vak']}' ({r['mechanisme']}, "
                f"{int(r['jaar'])}) valt buiten [{lo:g}, {hi:g}].", vak=r["vak"], mechanisme=r["mechanisme"],
                suggestie="Controleer of dit een beta is (geen veiligheidsfactor of faalkans).")
    dup = bt.dropna(subset=["beta"]).groupby(["vak", "mechanisme", "jaar"]).size()
    for (v, m, y), n in dup[dup > 1].items():
        vals = bt[(bt.vak == v) & (bt.mechanisme == m) & (bt.jaar == y)]["beta"].tolist()
        add("waarschuwing", "BETA_DUBBEL",
            f"Vak '{v}' heeft {n} beta's voor {m} in {int(y)} ({', '.join(f'{x:.2f}' for x in vals)}).",
            vak=v, mechanisme=m,
            suggestie=f"Zwakste profiel wordt gebruikt (β={min(vals):.2f}). Of splits het vak op de grens.")
    # dekking per vak x mechanisme
    active = sorted(set(bt["mechanisme"]) & known_mech)
    years = set(project.years)
    have = bt.dropna(subset=["beta"]).groupby(["vak", "mechanisme"])["jaar"].apply(lambda s: set(s.astype(int)))
    for m in active:
        miss_all, miss_year = [], {}
        for v in names[names.ne("")].drop_duplicates():
            ys = have.get((v, m))
            if ys is None:
                miss_all.append(v)
            else:
                for y in sorted(years - ys):
                    miss_year.setdefault(y, []).append(v)
        for v in miss_all:
            add("waarschuwing", "BETA_ONTBREEKT", f"Vak '{v}' heeft geen beta voor {m}; het vak telt niet mee.",
                vak=v, mechanisme=m, suggestie="Vul een beta in (evt. status 'aanname') of laat het vak bewust leeg.")
        for y, vs in miss_year.items():
            ex = ", ".join(vs[:5]) + (" ..." if len(vs) > 5 else "")
            add("info", "JAAR_ONTBREEKT",
                f"{m}: {len(vs)} vak(ken) hebben geen beta voor {y} (o.a. {ex}); de waarde van het dichtstbijzijnde "
                f"jaar wordt aangehouden.", mechanisme=m,
                suggestie=f"Vul {y} in, of kopieer met fill_missing_years() als expliciete aanname.")
    # status aannames
    n_ass = int((bt["status"] == "aanname").sum())
    if n_ass:
        add("info", "AANNAMES", f"{n_ass} beta('s) hebben status 'aanname'.",
            suggestie="Controleer deze waarden en leg de bron vast in de kolom 'bron'.")

    # ---- oriëntatie (alleen mechanismen die groeperen)
    for m, d in project.mechanisms.items():
        if d.groepering == "orientatie" and m in active:
            ori = vm[vm["mechanisme"] == m].set_index("vak")["orientatie"]
            miss = [v for v in names.drop_duplicates() if v and (v not in ori.index or ori.get(v, "") in ("", "0"))]
            if miss:
                add("waarschuwing", "ORIENTATIE_ONTBREEKT",
                    f"{m}: {len(miss)} vak(ken) zonder oriëntatie (o.a. {', '.join(miss[:5])}).",
                    mechanisme=m,
                    suggestie="Vul de oriëntatie (bv. ZW/NW) per vak in; zonder oriëntatie tellen ze niet mee "
                              "in de MAX-per-oriëntatie-assemblage.")

    # ---- scenario
    if scenario is not None:
        I.extend(validate_scenario(project, scenario))
    return I


def validate_scenario(project: Project, scenario: Scenario) -> list[Issue]:
    I: list[Issue] = []
    vak_set = set(project.vakken["vak"])
    for (v, m), a in scenario.actions.items():
        if a not in ACTIONS:
            I.append(Issue("fout", "ACTIE_ONGELDIG", f"Scenario '{scenario.name}': actie '{a}' onbekend.", v, m,
                           f"Kies uit {', '.join(ACTIONS)}."))
        if v not in vak_set:
            I.append(Issue("fout", "ACTIE_VAK_ONBEKEND", f"Scenario '{scenario.name}': actie voor onbekend vak '{v}'.",
                           v, m, "Corrigeer de vaknaam."))
        if m not in project.mechanisms:
            I.append(Issue("fout", "ACTIE_MECH_ONBEKEND", f"Scenario '{scenario.name}': onbekend mechanisme '{m}'.",
                           v, m, "Corrigeer het mechanisme."))
    used = {m for (_, m), a in scenario.actions.items() if a == "strengthen"}
    for m in sorted(used & set(project.mechanisms)):
        ms = scenario.settings.get(m)
        if ms is None:
            I.append(Issue("waarschuwing", "INSTELLING_ONTBREEKT",
                           f"Scenario '{scenario.name}': geen N/budget/R voor {m}; standaard (1) wordt gebruikt.",
                           "", m, "Stel N, budget en R in."))
        elif ms.target_beta is None and not (ms.N and ms.N > 0):
            I.append(Issue("fout", "N_ONGELDIG", f"Scenario '{scenario.name}': N voor {m} moet > 0 zijn.", "", m, ""))
        if ms is not None and ms.R is not None and ms.R < 1:
            I.append(Issue("waarschuwing", "R_KLEINER_DAN_1",
                           f"Scenario '{scenario.name}': R={ms.R} < 1 maakt de eis soepeler.", "", m,
                           "Gebruik R >= 1 voor robuust ontwerpen."))
    years = scenario.years or project.years
    if scenario.design_year and scenario.design_year not in years:
        I.append(Issue("fout", "ONTWERPJAAR", f"Scenario '{scenario.name}': ontwerpjaar niet in zichtjaren.", "", "",
                       "Kies een ontwerpjaar uit de zichtjaren."))
    return I


# --------------------------------------------------------------------------- eenvoudige oplossingen
def fix_duplicate_betas(project: Project) -> Project:
    """Houd per vak/mechanisme/jaar alleen de zwakste (laagste) beta en noteer dat in de bron."""
    bt = project.betas.reset_index(drop=True).copy()
    ok = bt.dropna(subset=["beta"])
    n = ok.groupby(["vak", "mechanisme", "jaar"])["beta"].transform("size")
    idx = ok.assign(_n=n).sort_values("beta", kind="mergesort").drop_duplicates(
        ["vak", "mechanisme", "jaar"], keep="first")
    keep = idx.copy()
    multi = keep["_n"] > 1
    keep.loc[multi, "bron"] = keep.loc[multi, "bron"].apply(lambda b: (b + "; " if b else "") + "zwakste van meerdere")
    keep = keep.drop(columns="_n").sort_index()
    rest = bt[bt["beta"].isna()]
    new = pd.concat([keep, rest]).sort_index().reset_index(drop=True)
    return Project(**{**project.__dict__, "betas": new})


def fill_missing_years(project: Project, mechanism: str, source_year: int, target_year: int,
                       status: str = "aanname") -> Project:
    """Kopieer beta's van source_year naar target_year waar die ontbreken (expliciete aanname)."""
    bt = project.betas
    src = bt[(bt["mechanisme"] == mechanism) & (bt["jaar"] == source_year)]
    have = set(bt[(bt["mechanisme"] == mechanism) & (bt["jaar"] == target_year)]["vak"])
    add = src[~src["vak"].isin(have)].copy()
    add["jaar"] = target_year
    add["status"] = status
    add["bron"] = add["bron"].apply(lambda b: (b + "; " if b else "") + f"overgenomen van {source_year}")
    new = pd.concat([bt, add], ignore_index=True)
    return Project(**{**project.__dict__, "betas": new})
