"""Excel-invoer/-uitvoer: één werkmap = één project (Excelachtige invoer voor fase 1/2).

Tabbladen: Instructies, Normtrajecten, Mechanismen, Vakken, VakMechanisme, Betas,
Scenarios, ScenarioMechanismen, Acties. Kolomnamen staan in :data:`SHEETS`.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .model import (ACTIONS, MechanismDef, MechanismSettings, Project, Scenario, TABLE_COLUMNS,
                    default_mechanisms, normalize_table)

SHEETS = {
    "Normtrajecten": TABLE_COLUMNS["normtrajecten"],
    "Mechanismen": ["code", "naam", "assemblage", "lengte_effect", "delta_l_m",
                    "schaalt_met_lengteaandeel", "groepering"],
    "Vakken": TABLE_COLUMNS["vakken"],
    "VakMechanisme": TABLE_COLUMNS["vakmech"],
    "Betas": TABLE_COLUMNS["betas"],
    "Scenarios": ["scenario", "omschrijving", "jaren", "ontwerpjaar", "allow_weakening", "ontbrekende_orientatie"],
    "ScenarioMechanismen": ["scenario", "mechanisme", "N", "budget", "R", "target_beta", "a_modus", "ontwerpjaar"],
    "Acties": ["scenario", "vak", "mechanisme", "actie", "R_override"],
}
HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(name="Arial", bold=True, color="FFFFFF")
BODY_FONT = Font(name="Arial", size=10)
INPUT_FONT = Font(name="Arial", size=10, color="0000FF")

INSTRUCTIES = [
    "vrlite – invoerwerkmap",
    "",
    "Vul de tabbladen in; kolommen met blauwe tekst zijn invoer. De vaknamen zijn vrij (uw eigen indeling) en moeten overal identiek zijn.",
    "Normtrajecten: p_norm = norm als faalkans (1/10000 = 1E-4). lengteaandeel = deel van het normtraject dat de vakken beslaan (1 = alles).",
    "Mechanismen: STBI, STPH, GEKB zijn standaard. assemblage = SOM | MAX | GROEP_MAX_SOM | ONAFHANKELIJK. Nieuwe mechanismen: extra rij.",
    "Vakken: vak (eigen naam), normtraject, lengte_m (verplicht); start_m/eind_m (optioneel, meters langs de dijkpaalas) voor de geometriecontrole.",
    "VakMechanisme: a_toets / a_versterkt = fractie van het vak die gevoelig is (leeg = 1; 0 = geen lengte-effect), orientatie (alleen GEKB),",
    "    robuustheid_mogelijk (ja/nee: mag R worden toegepast als het vak wordt versterkt).",
    "Betas: betrouwbaarheidsindex (doorsnede) per vak, mechanisme en zichtjaar. Meerdere rijen mogelijk; bij dubbele waarden geldt de zwakste.",
    "Zichtjaren zijn vrije getallen (bv. 2035 en 2085, of 35 en 85); Scenarios.jaren bevat bv. '2035,2085'.",
    "Scenarios / ScenarioMechanismen / Acties: per scenario N, budget (ω), R (standaard), per vak actie = versterken | ontzien | geen en optioneel R_override.",
    "Streefwaarde doorsnede na versterken: P = p_norm * budget * lengteaandeel / N / R  (of Φ(-target_beta)/R). De hele beta-lijn door de tijd gaat",
    "    omhoog met dbeta = streef-beta - beta(ontwerpjaar). Is het vak al beter dan de streefwaarde, dan blijft het ongewijzigd (tenzij allow_weakening).",
]

_ACTIE_UI = {"strengthen": "versterken", "spare": "ontzien", "keep": "geen"}
_ACTIE_INT = {"versterken": "strengthen", "ontzien": "spare", "geen": "keep", "strengthen": "strengthen",
              "spare": "spare", "keep": "keep"}


# ------------------------------------------------------------------------------ schrijven
def _write_sheet(ws, columns, rows, input_cols=True, widths=None):
    ws.append(columns)
    for c in ws[1]:
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r in rows:
        ws.append([_xl(x) for x in r])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = INPUT_FONT if input_cols else BODY_FONT
    for i, col in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(i)].width = (widths or {}).get(col, max(12, len(col) + 3))
    ws.freeze_panes = "A2"


def _xl(x):
    if x is None:
        return None
    if isinstance(x, (np.floating, float)):
        return None if np.isnan(x) else float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x


def _mech_rows(project):
    return [[d.code, d.naam, d.assemblage, "ja" if d.lengte_effect else "nee",
             d.delta_l, "ja" if d.schaalt_met_lengteaandeel else "nee", d.groepering or ""]
            for d in project.mechanisms.values()]


def _scenario_rows(project):
    sc, sm, ac = [], [], []
    for s in project.scenarios.values():
        sc.append([s.name, s.description, ",".join(str(y) for y in (s.years or project.years)),
                   s.design_year, "ja" if s.allow_weakening else "nee", s.missing_orientation])
        for m, ms in s.settings.items():
            tb = json.dumps(ms.target_beta) if isinstance(ms.target_beta, dict) else ms.target_beta
            sm.append([s.name, m, ms.N, ms.budget, ms.R, tb, ms.a_mode, ms.design_year])
        for (v, m), a in s.actions.items():
            ac.append([s.name, v, m, _ACTIE_UI[a], s.R_override.get((v, m))])
        for (v, m), r in s.R_override.items():
            if (v, m) not in s.actions:
                ac.append([s.name, v, m, "geen", r])
    return sc, sm, ac


def save_project(project: Project, path) -> Path:
    path = Path(path)
    wb = Workbook()
    ws = wb.active
    ws.title = "Instructies"
    for i, t in enumerate(INSTRUCTIES, start=1):
        ws.cell(i, 1, t).font = Font(name="Arial", bold=(i == 1), size=14 if i == 1 else 10)
    ws.column_dimensions["A"].width = 150
    ws.cell(len(INSTRUCTIES) + 2, 1, f"Project: {project.name}   |   Zichtjaren: {', '.join(map(str, project.years))}")
    sc, sm, ac = _scenario_rows(project)
    data = {
        "Normtrajecten": project.normtrajecten.values.tolist(),
        "Mechanismen": _mech_rows(project),
        "Vakken": project.vakken.values.tolist(),
        "VakMechanisme": [[*r[:5], "ja" if r[5] else "nee", r[6]] for r in project.vakmech.values.tolist()],
        "Betas": project.betas.values.tolist(),
        "Scenarios": sc, "ScenarioMechanismen": sm, "Acties": ac,
    }
    for name, cols in SHEETS.items():
        w = wb.create_sheet(name)
        _write_sheet(w, cols, data[name], widths={"omschrijving": 60, "opmerking": 40, "bron": 40, "naam": 34})
    # keuzelijsten
    dv = DataValidation(type="list", formula1='"versterken,ontzien,geen"', allow_blank=False)
    wb["Acties"].add_data_validation(dv)
    dv.add("D2:D5000")
    dv2 = DataValidation(type="list", formula1='"ja,nee"', allow_blank=True)
    wb["VakMechanisme"].add_data_validation(dv2)
    dv2.add("F2:F5000")
    dv3 = DataValidation(type="list", formula1='"berekend,aanname,ontbreekt"', allow_blank=True)
    wb["Betas"].add_data_validation(dv3)
    dv3.add("E2:E50000")
    wb["Betas"].cell(1, 7, "jaren_project").font = Font(name="Arial", color="808080")
    wb["Betas"].cell(2, 7, ",".join(map(str, project.years))).font = Font(name="Arial", color="808080")
    wb.save(path)
    return path


def write_template(path, years=(2035, 2085), mechanisms=None) -> Path:
    """Lege invoerwerkmap met één voorbeeldregel per tabblad."""
    p = Project.create(
        "Nieuw project", list(years),
        pd.DataFrame([dict(normtraject="41-1", p_norm=1e-4)]),
        pd.DataFrame([dict(vak="voorbeeld-1", normtraject="41-1", lengte_m=500.0, start_m=0.0, eind_m=500.0)]),
        pd.DataFrame([dict(vak="voorbeeld-1", mechanisme="STBI", a_toets=1.0, robuustheid_mogelijk=True)]),
        pd.DataFrame([dict(vak="voorbeeld-1", mechanisme="STBI", jaar=years[0], beta=5.0, status="aanname",
                           bron="voorbeeld")]),
        mechanisms or default_mechanisms())
    s = Scenario("Basis", "Voorbeeldscenario", settings={"STBI": MechanismSettings(N=500, R=1)},
                 actions={("voorbeeld-1", "STBI"): "strengthen"})
    p.add_scenario(s)
    return save_project(p, path)


# ------------------------------------------------------------------------------ lezen
def _read(wb, name, cols, required=True):
    if name not in wb.sheetnames:
        if required:
            raise ValueError(f"Tabblad '{name}' ontbreekt")
        return pd.DataFrame(columns=cols)
    ws = wb[name]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return pd.DataFrame(columns=cols)
    hdr = [str(h).strip() if h is not None else "" for h in rows[0]]
    missing = [c for c in cols if c not in hdr]
    if missing:
        raise ValueError(f"Tabblad '{name}': kolom(men) ontbreken: {', '.join(missing)}")
    idx = [hdr.index(c) for c in cols]
    data = [[r[i] if i < len(r) else None for i in idx] for r in rows[1:]
            if any(v is not None and str(v).strip() != "" for v in (r[i] if i < len(r) else None for i in idx))]
    return pd.DataFrame(data, columns=cols)


def _yes(x, default=True):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return default
    return str(x).strip().lower() in ("ja", "j", "true", "1", "yes", "waar")


def _num(x):
    if x is None or (isinstance(x, float) and np.isnan(x)) or str(x).strip() == "":
        return None
    return float(x)


def _str(x, default=""):
    return default if x is None or (isinstance(x, float) and np.isnan(x)) or str(x).strip() == "" else str(x).strip()


def _int(x):
    v = _num(x)
    return None if v is None else int(round(v))


def load_project(path) -> Project:
    """Lees een pad of een binaire werkmapstream, zonder tussenbestand."""
    wb = load_workbook(path, data_only=True)
    nt = _read(wb, "Normtrajecten", SHEETS["Normtrajecten"])
    vk = _read(wb, "Vakken", SHEETS["Vakken"])
    vm = _read(wb, "VakMechanisme", SHEETS["VakMechanisme"], required=False)
    bt = _read(wb, "Betas", SHEETS["Betas"])
    mech_df = _read(wb, "Mechanismen", SHEETS["Mechanismen"], required=False)
    mechs = default_mechanisms()
    if len(mech_df):
        mechs = {}
        for _, r in mech_df.iterrows():
            mechs[str(r["code"]).strip()] = MechanismDef(
                code=str(r["code"]).strip(), naam=str(r["naam"] or ""), assemblage=str(r["assemblage"]).strip().upper(),
                lengte_effect=_yes(r["lengte_effect"]), delta_l=_num(r["delta_l_m"]),
                schaalt_met_lengteaandeel=_yes(r["schaalt_met_lengteaandeel"]),
                groepering=(str(r["groepering"]).strip() or None) if r["groepering"] else None)
    for col in ("robuustheid_mogelijk",):
        if col in vm.columns:
            vm[col] = vm[col].apply(lambda x: _yes(x, True))
    years = set(pd.to_numeric(bt["jaar"], errors="coerce").dropna().astype(int))
    ws_b = wb["Betas"]
    if ws_b.max_column >= 7 and ws_b.cell(1, 7).value == "jaren_project" and ws_b.cell(2, 7).value:
        years |= {int(float(y)) for y in str(ws_b.cell(2, 7).value).split(",") if y.strip()}
    years = sorted(years)
    sc_df = _read(wb, "Scenarios", SHEETS["Scenarios"], required=False)
    sm_df = _read(wb, "ScenarioMechanismen", SHEETS["ScenarioMechanismen"], required=False)
    ac_df = _read(wb, "Acties", SHEETS["Acties"], required=False)
    name = (
        Path(path).stem
        if isinstance(path, (str, Path))
        else Path(getattr(path, "name", "upload.xlsx")).stem
    )
    proj = Project.create(name, years, nt, vk, vm, bt, mechs)
    for _, r in sc_df.iterrows():
        yrs = [int(float(y)) for y in _str(r["jaren"]).replace(";", ",").split(",") if y.strip()] or None
        s = Scenario(str(r["scenario"]), _str(r["omschrijving"]), years=yrs,
                     design_year=_int(r["ontwerpjaar"]),
                     allow_weakening=_yes(r["allow_weakening"], False),
                     missing_orientation=_str(r["ontbrekende_orientatie"], "exclude"))
        for _, m in sm_df[sm_df["scenario"] == s.name].iterrows():
            tb = m["target_beta"]
            if isinstance(tb, str) and tb.strip():
                tb = json.loads(tb) if tb.strip().startswith("{") else float(tb)
            else:
                tb = _num(tb)
            s.settings[str(m["mechanisme"])] = MechanismSettings(
                N=_num(m["N"]) or 1.0, budget=_num(m["budget"]) or 1.0, R=_num(m["R"]) or 1.0, target_beta=tb,
                a_mode=_str(m["a_modus"], "vak"),
                design_year=_int(m["ontwerpjaar"]))
        for _, a in ac_df[ac_df["scenario"] == s.name].iterrows():
            key = (str(a["vak"]).strip(), str(a["mechanisme"]).strip())
            s.actions[key] = _ACTIE_INT.get(str(a["actie"]).strip().lower(), "keep")
            if _num(a["R_override"]) is not None:
                s.R_override[key] = _num(a["R_override"])
        proj.add_scenario(s)
    return proj


# ------------------------------------------------------------------------------ resultaten
def save_results(results: dict, path, top_n: int = 5) -> Path:
    """results: {scenarionaam: Result}. Schrijft Samenvatting, Vakken en Top-N."""
    from .calc import top_contributors
    path = Path(path)
    summ = pd.concat([r.totals for r in results.values()], ignore_index=True)
    vak = pd.concat([r.vakken for r in results.values()], ignore_index=True)
    top = pd.concat([top_contributors(r, n=top_n).assign(scenario=n) for n, r in results.items()], ignore_index=True)
    warn = pd.DataFrame([(n, w) for n, r in results.items() for w in r.warnings], columns=["scenario", "waarschuwing"])
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        summ.to_excel(xw, sheet_name="Samenvatting", index=False)
        vak.to_excel(xw, sheet_name="Vakken", index=False)
        top.to_excel(xw, sheet_name=f"Top{top_n}", index=False)
        warn.to_excel(xw, sheet_name="Waarschuwingen", index=False)
        for ws in xw.book.worksheets:
            for c in ws[1]:
                c.fill, c.font = HEADER_FILL, HEADER_FONT
            ws.freeze_panes = "A2"
            for i in range(1, ws.max_column + 1):
                ws.column_dimensions[get_column_letter(i)].width = 16
    return path
