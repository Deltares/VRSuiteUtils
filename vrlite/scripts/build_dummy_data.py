"""Maak deelbare fixtures met fictieve beta's, niet afgeleid van originele beta's.

Uitvoeren vanuit de repositoryroot:
    pixi run -e test python vrlite/scripts/build_dummy_data.py

Alleen de vakindeling en invoerstructuur worden uit examples/original overgenomen.
Die lokale map is niet nodig om de tests of de deelbare voorbeelden te gebruiken.
"""

from pathlib import Path

import pandas as pd

from vrlite import evaluate
from vrlite.examples import load_poc
from vrlite.io_excel import load_project, save_project, save_results
from vrlite.reliability import beta_to_p

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "examples" / "original"
DUMMY = ROOT / "examples" / "dummy"
CSV = ROOT / "src" / "vrlite" / "examples" / "data" / "poc_vakken.csv"


def build_poc():
    df = pd.read_csv(
        ORIGINAL / "poc" / "poc_vakken.csv",
        dtype={"vak": str},
        keep_default_na=False,
    )
    has_stph = df["stph_vak"] != ""
    for column in ("stbi_dsn", "gekb_vak", "stph_vak"):
        df[column] = float("nan")
    for i, row in df.iterrows():
        beta = 5.2 + (i % 7) * 0.08
        if row["vak"] in ("9a", "9b", "17", "49"):
            beta = {"9a": 4.8, "9b": 4.75, "17": 4.9, "49": 5.0}[row["vak"]]
        elif row["vak"] == "37":
            beta = 6.0
        elif row["stbi_versterken"] == "ja":
            beta = 3.0 + (i % 5) * 0.1
        df.at[i, "stbi_dsn"] = float(beta_to_p(beta))
        gekb_beta = 3.8 if row["gekb_versterken"] == "ja" else 5.2 + (i % 6) * 0.1
        df.at[i, "gekb_vak"] = float(beta_to_p(gekb_beta))
        if has_stph[i]:
            df.at[i, "stph_vak"] = float(beta_to_p(5.1 + (i % 4) * 0.1))
    df.to_csv(CSV, index=False)
    project, _ = load_poc()
    save_project(project, DUMMY / "poc" / "poc_project.xlsx")


def build_zwo():
    project = load_project(ORIGINAL / "zwo" / "zwo_project.xlsx")
    project.name = "ZWO dummydata"
    vak_index = {vak: i for i, vak in enumerate(project.vakken["vak"])}
    for i, row in project.betas.iterrows():
        offset = {"STBI": 3.6, "STPH": 3.8, "GEKB": 4.0}[row["mechanisme"]]
        beta = offset + 0.013 + (vak_index[row["vak"]] % 8) * 0.2
        if row["jaar"] == 2085:
            beta -= 0.6
        project.betas.at[i, "beta"] = beta
    project.betas["bron"] = "Fictieve dummydata; geen beoordelingsresultaat"
    project.vakken["opmerking"] = "Dummydata; vakindeling uit voorbeeld"
    project.vakmech["opmerking"] = ""
    for scenario in project.scenarios.values():
        scenario.description = "Fictief scenario voor dummydata"
        for settings in scenario.settings.values():
            if settings.target_beta is not None:
                settings.target_beta = {"41-1": 4.9, "41-2": 5.1}
    strengthened = project.scenarios["STPH onvoldoende versterkt"]
    strengthened.actions.clear()
    betas = project.betas
    nt = project.vakken.set_index("vak")["normtraject"]
    targets = strengthened.settings["STPH"].target_beta
    for row in betas[
        (betas["mechanisme"] == "STPH") & (betas["jaar"] == 2035)
    ].itertuples():
        if row.beta < targets[nt[row.vak]]:
            strengthened.actions[(row.vak, "STPH")] = "strengthen"
    save_project(project, DUMMY / "zwo" / "zwo_project.xlsx")
    save_results(
        {
            name: evaluate(project, scenario)
            for name, scenario in project.scenarios.items()
        },
        DUMMY / "zwo" / "zwo_resultaten.xlsx",
    )


if __name__ == "__main__":
    for name in ("poc", "zwo"):
        (DUMMY / name).mkdir(parents=True, exist_ok=True)
    build_poc()
    build_zwo()
    print("Dummydata aangemaakt; originele bestanden ongewijzigd.")
