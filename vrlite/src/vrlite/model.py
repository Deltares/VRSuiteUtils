"""Datamodel van vrlite: project (invoer), mechanismen en scenario's (keuzes).

Alle invoer staat in vier platte tabellen (pandas DataFrames), zodat ze 1-op-1 als
Excel-tabbladen, SQLite-tabellen of (later) kaartattributen kunnen worden gebruikt:

``normtrajecten``  normtraject, p_norm, lengteaandeel, overig_fractie, overig_p
``vakken``         vak, normtraject, lengte_m, start_m, eind_m, opmerking
``vakmech``        vak, mechanisme, a_toets, a_versterkt, orientatie, robuustheid_mogelijk, opmerking
``betas``          vak, mechanisme, jaar, beta, status, bron

De vaknaam is de sleutel en blijft precies zoals de gebruiker hem aanlevert.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Iterable

import numpy as np
import pandas as pd

ACTIONS = ("strengthen", "keep", "spare")  # 'spare' (= ontzien) rekent als 'keep'
STATUSES = ("berekend", "aanname", "ontbreekt")

TABLE_COLUMNS = {
    "normtrajecten": ["normtraject", "p_norm", "lengteaandeel", "overig_fractie", "overig_p"],
    "vakken": ["vak", "normtraject", "lengte_m", "start_m", "eind_m", "opmerking"],
    "vakmech": ["vak", "mechanisme", "a_toets", "a_versterkt", "orientatie",
                "robuustheid_mogelijk", "opmerking"],
    "betas": ["vak", "mechanisme", "jaar", "beta", "status", "bron"],
}
TABLE_DEFAULTS = {
    "normtrajecten": {"lengteaandeel": 1.0, "overig_fractie": 0.0, "overig_p": 0.0},
    "vakken": {"start_m": np.nan, "eind_m": np.nan, "opmerking": ""},
    "vakmech": {"a_toets": np.nan, "a_versterkt": np.nan, "orientatie": "",
                "robuustheid_mogelijk": True, "opmerking": ""},
    "betas": {"status": "berekend", "bron": ""},
}


@dataclass
class MechanismDef:
    """Statische eigenschappen van een mechanisme (data, geen code: uitbreidbaar)."""
    code: str
    naam: str
    assemblage: str = "SOM"            # sleutel in assembly.RULES
    lengte_effect: bool = True          # opschaling doorsnede -> vak
    delta_l: float | None = 50.0        # lengte-effectmaat [m]
    schaalt_met_lengteaandeel: bool = True
    groepering: str | None = None       # 'orientatie' voor GEKB


def default_mechanisms() -> dict[str, MechanismDef]:
    return {
        "STBI": MechanismDef("STBI", "Macrostabiliteit binnenwaarts", "SOM", True, 50.0, True),
        "STPH": MechanismDef("STPH", "Piping (heave/opbarsten)", "SOM", True, 300.0, True),
        "GEKB": MechanismDef("GEKB", "Overslag/overloop (grasbekleding)", "GROEP_MAX_SOM",
                             False, None, False, "orientatie"),
    }


@dataclass
class MechanismSettings:
    """Scenario-instellingen per mechanisme.

    Streefwaarde doorsnede na versterken: ``P = p_norm * budget [* lengteaandeel] / N / R``
    (of, indien ``target_beta`` is gegeven, ``P = Phi(-target_beta) / R``).
    """
    N: float = 1.0
    budget: float = 1.0
    R: float = 1.0
    target_beta: float | dict | None = None   # vaste streef-beta (evt. per normtraject)
    a_mode: str = "vak"                        # 'vak' | 'volledig' (a=1) | 'geen' (a=0, ondergrens)
    design_year: int | None = None


@dataclass
class Scenario:
    name: str
    description: str = ""
    years: list | None = None                  # None -> project.years
    design_year: int | None = None             # None -> laatste jaar
    settings: dict = field(default_factory=dict)       # mechanisme -> MechanismSettings
    actions: dict = field(default_factory=dict)        # (vak, mechanisme) -> actie
    R_override: dict = field(default_factory=dict)     # (vak, mechanisme) -> R
    allow_weakening: bool = False
    missing_orientation: str = "exclude"       # 'exclude' | 'one_group'

    # --- hulpfuncties (geven een nieuw scenario terug; origineel blijft ongemoeid)
    def copy(self, name: str | None = None) -> "Scenario":
        new = copy.deepcopy(self)
        if name:
            new.name = name
        return new

    def with_setting(self, mechanism: str, **kw) -> "Scenario":
        new = self.copy()
        cur = new.settings.get(mechanism, MechanismSettings())
        for k, v in kw.items():
            if not hasattr(cur, k):
                raise AttributeError(f"MechanismSettings heeft geen veld '{k}'")
            setattr(cur, k, v)
        new.settings[mechanism] = cur
        return new

    def _set(self, vaks, mechs, action, name, description) -> "Scenario":
        new = self.copy(name)
        if description is not None:
            new.description = description
        mechs = [mechs] if isinstance(mechs, str) else list(mechs)
        vaks = [vaks] if isinstance(vaks, (str, int)) else list(vaks)
        for v in vaks:
            for m in mechs:
                new.actions[(str(v), m)] = action
        return new

    def strengthen(self, vaks, mechanisms, name=None, description=None) -> "Scenario":
        return self._set(vaks, mechanisms, "strengthen", name, description)

    def spare(self, vaks, mechanisms, name=None, description=None) -> "Scenario":
        """Vak(ken) ontzien: niet versterken (blijven op hun beoordeelde waarde)."""
        return self._set(vaks, mechanisms, "spare", name, description)

    def action(self, vak, mechanism) -> str:
        return self.actions.get((str(vak), mechanism), "keep")

    def strengthened(self, mechanism=None) -> list:
        return [k for k, a in self.actions.items()
                if a == "strengthen" and (mechanism is None or k[1] == mechanism)]


def _empty_table(name: str) -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype=object) for c in TABLE_COLUMNS[name]})


def normalize_table(name: str, df: pd.DataFrame | None) -> pd.DataFrame:
    """Zorg voor alle kolommen, standaardwaarden en nette typen."""
    if df is None or len(df) == 0:
        return _empty_table(name)
    df = df.copy()
    for col in TABLE_COLUMNS[name]:
        if col not in df.columns:
            if col in TABLE_DEFAULTS[name]:
                df[col] = TABLE_DEFAULTS[name][col]
            else:
                raise ValueError(f"Tabel '{name}': verplichte kolom '{col}' ontbreekt")
    df = df[TABLE_COLUMNS[name]].reset_index(drop=True)
    for col, dflt in TABLE_DEFAULTS[name].items():
        df[col] = df[col].where(df[col].notna(), dflt) if not (
            isinstance(dflt, float) and np.isnan(dflt)) else df[col]
    for col in ("vak", "normtraject", "mechanisme", "orientatie", "opmerking", "status", "bron"):
        if col in df.columns:
            df[col] = df[col].apply(lambda x: "" if pd.isna(x) else str(x).strip())
    for col in ("p_norm", "lengteaandeel", "overig_fractie", "overig_p", "lengte_m", "start_m",
                "eind_m", "a_toets", "a_versterkt", "beta"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if "jaar" in df.columns:
        df["jaar"] = pd.to_numeric(df["jaar"], errors="coerce")
    if "robuustheid_mogelijk" in df.columns:
        df["robuustheid_mogelijk"] = df["robuustheid_mogelijk"].apply(_to_bool)
    return df


def _to_bool(x) -> bool:
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return True
    return str(x).strip().lower() in ("ja", "j", "true", "1", "yes", "y", "waar")


@dataclass
class Project:
    name: str
    years: list
    normtrajecten: pd.DataFrame
    vakken: pd.DataFrame
    vakmech: pd.DataFrame
    betas: pd.DataFrame
    mechanisms: dict = field(default_factory=default_mechanisms)
    scenarios: dict = field(default_factory=dict)

    @classmethod
    def create(cls, name, years, normtrajecten, vakken, vakmech, betas, mechanisms=None,
               scenarios=None) -> "Project":
        return cls(
            name=name,
            years=[int(y) for y in years],
            normtrajecten=normalize_table("normtrajecten", normtrajecten),
            vakken=normalize_table("vakken", vakken),
            vakmech=normalize_table("vakmech", vakmech),
            betas=normalize_table("betas", betas),
            mechanisms=mechanisms or default_mechanisms(),
            scenarios=scenarios or {},
        )

    def add_scenario(self, scenario: Scenario) -> Scenario:
        self.scenarios[scenario.name] = scenario
        return scenario

    def default_settings(self) -> dict:
        return {m: MechanismSettings() for m in self.mechanisms}

    def vak_names(self) -> list:
        return list(self.vakken["vak"])
