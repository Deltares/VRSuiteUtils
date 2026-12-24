"""Testcase 1: fictieve data met de structuur van de Excel-POC.

Alle beta's en bijbehorende kansen zijn synthetisch, geen beoordelingsresultaten.
Alle drie de mechanismen (STBI, GEKB, STPH) zijn volledig meegenomen; het
traject heeft 1 norm (1/10.000) en 48% 'overig'.

Mapping van de POC-kolommen op het vrlite-datamodel:
  STBI-DSN (toetskansen C)        -> beta STBI (doorsnede)       a_toets  = toetskansen D
  versterking D                   -> a_versterkt                 robuustheid_mogelijk = versterking N
  GEKB vakkans (toetskansen F)    -> beta GEKB (geen lengte-effect), oriëntatie ZW/NW
  STPH vakkans (toetskansen H)    -> beta STPH (a = 0: waarde is al vakkans)
  versterken (G / J)              -> actie 'strengthen' in het scenario
De POC versterkt een vak altijd *tot* de streefwaarde, ook als het vak al beter was
(één fictief vak, nr. 37). Gebruik daarom ``allow_weakening=True`` voor exacte gelijkheid.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..model import MechanismSettings, Project, Scenario, default_mechanisms
from ..reliability import p_to_beta

DATA = Path(__file__).parent / "data" / "poc_vakken.csv"
YEAR = 2035

# 9a/9b = Westeinde E, 17 = Korenaer G1, 49 = Ketensedijk M
POC_SCENARIOS = {
    "Scenario 0": (
        "Toegepaste faalkansverdeling beoordeling – geen deeltrajecten ontzien",
        [],
    ),
    "Scenario 1": ("Ketensedijk M ontzien", ["49"]),
    "Scenario 2": ("Westeinde E en Ketensedijk M ontzien", ["9a", "9b", "49"]),
    "Scenario 3": ("Korenaer G1 en Ketensedijk M ontzien", ["17", "49"]),
    "Scenario 4": (
        "Westeinde E, Korenaer G1 en Ketensedijk M ontzien",
        ["9a", "9b", "17", "49"],
    ),
    "Scenario 5": ("Westeinde E en Korenaer G1 ontzien", ["9a", "9b", "17"]),
}
SENSITIVE = ["9a", "9b", "17", "49"]


def load_poc(N: float = 500, R: float = 10, path: Path | None = None):
    """Geeft (project, scenarios) met dummydata; path kan een eigen CSV zijn."""
    df = pd.read_csv(
        path or DATA,
        dtype={"vak": str, "deeltraject": str, "orientatie": str},
        keep_default_na=False,
        na_values=[""],
    )
    df["orientatie"] = df["orientatie"].fillna("")
    vakken = pd.DataFrame(
        {
            "vak": df["vak"],
            "normtraject": "traject",
            "lengte_m": df["lengte_m"],
            "opmerking": "deeltraject " + df["deeltraject"],
        }
    )
    stbi_dsn = df["stbi_dsn"].astype(float).copy()

    vm, bt = [], []
    for i, r in df.iterrows():
        rob_stbi = str(r["robuust_stbi"]).strip() == "ja"
        if r["vak"] in (
            "9a",
            "9b",
        ):  # robuustheid mogelijk bij versterken (type II, afspraak)
            rob_stbi = True
        vm.append(
            dict(
                vak=r["vak"],
                mechanisme="STBI",
                a_toets=r["a_toets"],
                a_versterkt=r["a_versterkt"],
                robuustheid_mogelijk=rob_stbi,
            )
        )
        bt.append(
            dict(
                vak=r["vak"],
                mechanisme="STBI",
                jaar=YEAR,
                beta=float(p_to_beta(stbi_dsn[i])),
                status="berekend",
                bron="Dummydata STBI",
            )
        )
        vm.append(
            dict(
                vak=r["vak"],
                mechanisme="GEKB",
                orientatie=r["orientatie"],
                robuustheid_mogelijk=True,
            )
        )
        bt.append(
            dict(
                vak=r["vak"],
                mechanisme="GEKB",
                jaar=YEAR,
                beta=float(p_to_beta(r["gekb_vak"])),
                bron="Dummydata GEKB",
            )
        )
        if not pd.isna(r["stph_vak"]):
            vm.append(
                dict(vak=r["vak"], mechanisme="STPH", a_toets=0.0, a_versterkt=0.0)
            )
            bt.append(
                dict(
                    vak=r["vak"],
                    mechanisme="STPH",
                    jaar=YEAR,
                    beta=float(p_to_beta(r["stph_vak"])),
                    bron="Dummydata STPH",
                )
            )
    nt = pd.DataFrame(
        [
            dict(
                normtraject="traject",
                p_norm=1e-4,
                lengteaandeel=1.0,
                overig_fractie=0.48,
            )
        ]
    )
    project = Project.create(
        "POC dummydata",
        [YEAR],
        nt,
        vakken,
        pd.DataFrame(vm),
        pd.DataFrame(bt),
        default_mechanisms(),
    )

    base = Scenario(
        "Basis",
        "Versterkingsset uit de POC (G=ja, J=ja); 9a, 9b, 17, 49 ontzien",
        years=[YEAR],
        allow_weakening=True,
    )
    base.settings = {
        "STBI": MechanismSettings(N=N, budget=1.0, R=R),
        "GEKB": MechanismSettings(N=2, budget=0.24, R=2),
        "STPH": MechanismSettings(N=500, budget=1.0, R=1),
    }
    stbi_set = [v for v, a in zip(df["vak"], df["stbi_versterken"]) if a == "ja"]
    gekb_set = [v for v, a in zip(df["vak"], df["gekb_versterken"]) if a == "ja"]
    base = base.strengthen(stbi_set, "STBI").strengthen(gekb_set, "GEKB")
    project.add_scenario(base)
    scenarios = {"Basis": base}
    for name, (desc, spared) in POC_SCENARIOS.items():
        s = base.strengthen(SENSITIVE, "STBI", name=name, description=desc)
        if spared:
            s = s.spare(spared, "STBI")
        scenarios[name] = s
        project.add_scenario(s)
    return project, scenarios
