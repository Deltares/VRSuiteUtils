"""Lokale Streamlit-UI; projectdata blijft uitsluitend in het sessiegeheugen."""

from __future__ import annotations

import math
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd
import streamlit as st
from openpyxl.utils.exceptions import InvalidFileException

from vrlite.calc import evaluate, top_contributors
from vrlite.io_excel import load_project
from vrlite.model import MechanismSettings, Project, Scenario
from vrlite.validate import Issue, issues_frame, validate

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "dummy"
ACTION_LABELS = {"keep": "behouden", "strengthen": "versterken", "spare": "ontzien"}
ACTION_CODES = {label: code for code, label in ACTION_LABELS.items()}


def safe_scenario(scenario: Scenario) -> Scenario:
    result = scenario.copy()
    result.allow_weakening = False
    return result


def checked_issues(project: Project, scenario: Scenario) -> pd.DataFrame:
    issues = validate(project, scenario)
    for code, settings in scenario.settings.items():
        for field, value, lower, upper in (
            ("N", settings.N, 0, math.inf),
            ("R", settings.R, 1, math.inf),
            ("budget", settings.budget, 0, 1),
        ):
            valid = value is not None and math.isfinite(value)
            valid = valid and (value >= lower if field == "R" else value > lower)
            if not valid or value > upper:
                issues.append(
                    Issue(
                        "fout",
                        "UI_INSTELLING",
                        f"{code}: ongeldige {field} ({value}).",
                        mechanisme=code,
                        suggestie="Gebruik N > 0, R >= 1 en 0 < budget <= 1.",
                    )
                )
    for (vak, code), value in scenario.R_override.items():
        if not math.isfinite(value) or value < 1:
            issues.append(
                Issue(
                    "fout",
                    "UI_R_OVERRIDE",
                    f"Vak '{vak}': R_override moet >= 1 zijn.",
                    vak,
                    code,
                    "Corrigeer R_override in de invoerwerkmap.",
                )
            )
    if not (scenario.years or project.years):
        issues.append(Issue("fout", "UI_JAREN", "Geen zichtjaren beschikbaar."))
    if project.betas["beta"].dropna().empty:
        issues.append(
            Issue(
                "fout",
                "UI_BETAS",
                "Geen beta's beschikbaar om door te rekenen.",
                suggestie="Vul minimaal een beta in de invoerwerkmap in.",
            )
        )
    return issues_frame(issues)


def action_table(
    project: Project, scenario: Scenario, normtraject: str
) -> pd.DataFrame:
    vakken = project.vakken[project.vakken["normtraject"] == normtraject]["vak"]
    keys = pd.concat(
        [
            project.vakmech[["vak", "mechanisme"]],
            project.betas[["vak", "mechanisme"]],
            pd.DataFrame(list(scenario.actions), columns=["vak", "mechanisme"]),
        ]
    ).drop_duplicates()
    keys = keys[keys["vak"].isin(vakken)].copy()
    keys["actie"] = [
        ACTION_LABELS.get(scenario.action(vak, code), scenario.action(vak, code))
        for vak, code in keys.itertuples(index=False, name=None)
    ]
    return keys.reset_index(drop=True)


def open_project() -> None:
    st.sidebar.header("1. Open project")
    source = st.sidebar.selectbox("Bron", ["POC dummy", "ZWO dummy", "Eigen Excel"])
    uploaded = (
        st.sidebar.file_uploader("Excel-invoerwerkmap", type=["xlsx"])
        if source == "Eigen Excel"
        else None
    )
    st.sidebar.caption("Uploads blijven in deze sessie; de app slaat ze niet op.")
    if st.sidebar.button(
        "Open project", disabled=source == "Eigen Excel" and uploaded is None
    ):
        for key in list(st.session_state):
            if key in (
                "project",
                "scope",
                "baseline",
                "working",
                "results",
                "source_label",
                "scenario_name",
            ) or key.startswith(("N-", "R-", "budget-", "actions-")):
                del st.session_state[key]
        st.session_state.generation = st.session_state.get("generation", 0) + 1
        try:
            if source == "Eigen Excel":
                project = load_project(BytesIO(uploaded.getvalue()))
                label = uploaded.name
            else:
                code = "poc" if source == "POC dummy" else "zwo"
                path = EXAMPLES / code / f"{code}_project.xlsx"
                project = load_project(path)
                label = path.name
        except (ValueError, OSError, BadZipFile, InvalidFileException, KeyError) as exc:
            st.sidebar.error(f"Project kon niet worden geopend: {exc}")
            return
        st.session_state.project = project
        st.session_state.source_label = f"{source}: {label}"


def edit_scenario(
    project: Project, working: Scenario, normtraject: str, key: str, blocked: bool
) -> Scenario:
    st.subheader("3. Pas scenario aan")
    st.caption(
        "Wijzigingen worden pas toegepast na de knop hieronder. Het bronbestand blijft ongewijzigd."
    )
    with st.form(f"scenario-{key}"):
        settings = {}
        for code in project.mechanisms:
            original = st.session_state.baseline.settings.get(code, MechanismSettings())
            st.markdown(f"**{code}**")
            cols = st.columns(3)
            N = cols[0].number_input(
                f"N {code}", value=float(original.N), key=f"N-{code}-{key}"
            )
            R = cols[1].number_input(
                f"R {code}", value=float(original.R), key=f"R-{code}-{key}"
            )
            budget = cols[2].number_input(
                f"Budget {code}",
                value=float(original.budget),
                format="%.4f",
                key=f"budget-{code}-{key}",
            )
            if original.target_beta is not None:
                st.caption(
                    f"{code}: vaste streef-beta {original.target_beta}; N en budget worden hiervoor niet gebruikt."
                )
            settings[code] = (N, R, budget)
        edited = st.data_editor(
            action_table(project, working, normtraject),
            disabled=["vak", "mechanisme"],
            hide_index=True,
            column_config={
                "actie": st.column_config.SelectboxColumn(
                    "Actie", options=list(ACTION_CODES), required=True
                )
            },
            key=f"actions-{key}-{normtraject}",
        )
        submitted = st.form_submit_button("Toepassen en doorrekenen", disabled=blocked)
    if submitted:
        candidate = safe_scenario(working)
        for code, (N, R, budget) in settings.items():
            candidate = candidate.with_setting(code, N=N, R=R, budget=budget)
        for vak, code, action in edited.itertuples(index=False, name=None):
            candidate.actions[(vak, code)] = ACTION_CODES[action]
        st.session_state.working = candidate
        st.session_state.pop("results", None)
        issues = checked_issues(project, candidate)
        if (issues["severity"] == "fout").any():
            st.error("Niet doorgerekend: corrigeer de fouten op het tabblad Controle.")
        else:
            try:
                st.session_state.results = (
                    evaluate(project, st.session_state.baseline),
                    evaluate(project, candidate),
                )
            except (ValueError, KeyError) as exc:
                st.error(f"Scenario kon niet worden doorgerekend: {exc}")
        return candidate
    return working


def show_results(normtraject: str, year: int) -> None:
    st.subheader("4. Resultaat")
    if "results" not in st.session_state:
        st.info("Nog geen actueel resultaat. Pas het scenario toe en reken door.")
        return
    baseline, result = st.session_state.results
    st.caption(
        "Resultaten van de laatst toegepaste instellingen; nog niet ingediende formulierwijzigingen zijn niet meegenomen."
    )
    row = result.totals[
        (result.totals["normtraject"] == normtraject) & (result.totals["jaar"] == year)
    ].iloc[0]
    probability = result.p_total(normtraject, year)
    previous = baseline.p_total(normtraject, year)
    cols = st.columns(3)
    cols[0].metric(
        "Trajectfaalkans",
        f"{probability:.3e}",
        f"{probability - previous:+.3e}",
        delta_color="inverse",
    )
    cols[1].metric("Norm", f"{row['p_norm']:.3e}")
    cols[2].metric("Uitgangsscenario", f"{previous:.3e}")
    if probability <= row["p_norm"]:
        st.success("Voldoet aan de norm.")
    else:
        st.warning("Voldoet niet aan de norm.")
    st.caption(
        f"Normtraject {normtraject} | Zichtjaar {year} | Ontwerpjaar {result.design_year}"
    )
    for warning in dict.fromkeys([*baseline.warnings, *result.warnings]):
        st.warning(warning)
    contributions = pd.DataFrame(
        {
            "Uitgangsscenario": {
                column[2:]: baseline.mechanism_p(column[2:], normtraject, year)
                for column in row.index
                if column.startswith("p_")
                and column not in ("p_norm", "p_totaal", "p_overig")
            },
            "Aangepast": {
                column[2:]: result.mechanism_p(column[2:], normtraject, year)
                for column in row.index
                if column.startswith("p_")
                and column not in ("p_norm", "p_totaal", "p_overig")
            },
        }
    )
    st.bar_chart(contributions, color=["#080c80", "#00b389"])
    st.dataframe(contributions)
    st.subheader("Belangrijkste vakken")
    st.dataframe(
        top_contributors(
            result, n=5, normtraject=normtraject, year=year, by="p_bijdrage"
        ),
        hide_index=True,
    )
    details = result.vakken[
        (result.vakken["normtraject"] == normtraject) & (result.vakken["jaar"] == year)
    ]
    st.subheader("Details per vak en mechanisme")
    st.dataframe(
        details[
            [
                "vak",
                "mechanisme",
                "actie",
                "beta_beoordeeld",
                "beta_na",
                "dbeta",
                "p_vak",
                "aandeel_traject",
                "waarschuwing",
            ]
        ],
        hide_index=True,
    )


def main() -> None:
    st.set_page_config(page_title="VRTOOL-Lite", layout="wide")
    st.title("VRTOOL-Lite")
    st.caption("Openen · controleren · aanpassen | Lokale verkenning zonder kosten")
    open_project()
    if "project" not in st.session_state:
        st.info(
            "Open een dummyvoorbeeld of upload een eigen Excel-invoerwerkmap om te beginnen."
        )
        return
    project = st.session_state.project
    st.info(st.session_state.source_label)
    if not project.scenarios:
        st.error(
            "Geen scenario's aanwezig. Voeg een scenario toe in de Excel-invoerwerkmap."
        )
        return
    name = st.sidebar.selectbox(
        "Uitgangsscenario", list(project.scenarios), key="scenario_name"
    )
    scope = (st.session_state.generation, name)
    if st.session_state.get("scope") != scope:
        st.session_state.scope = scope
        st.session_state.baseline = safe_scenario(project.scenarios[name])
        st.session_state.working = safe_scenario(project.scenarios[name])
        st.session_state.pop("results", None)
    baseline = st.session_state.baseline
    if project.scenarios[name].allow_weakening:
        st.warning(
            "Dit scenario stond verzwakking toe. In de UI is dit uitgeschakeld, ook voor het uitgangsscenario."
        )
    project_issues = checked_issues(project, baseline)
    if project.normtrajecten.empty or not (baseline.years or project.years):
        st.error("Geen normtrajecten of zichtjaren beschikbaar.")
        st.dataframe(project_issues, hide_index=True)
        return
    normtraject = st.sidebar.selectbox(
        "Normtraject", project.normtrajecten["normtraject"].drop_duplicates().tolist()
    )
    year = st.sidebar.selectbox("Zichtjaar", baseline.years or project.years)
    control, scenario, results = st.tabs(["Controle", "Scenario", "Resultaat"])
    working = st.session_state.working
    with scenario:
        values = [
            value
            for ms in working.settings.values()
            for value in (ms.N, ms.R, ms.budget)
        ]
        if any(value is None or not math.isfinite(value) for value in values):
            st.error(
                "Niet-eindige instellingen: corrigeer N, R en budget in de invoerwerkmap."
            )
        else:
            working = edit_scenario(
                project,
                working,
                normtraject,
                f"{scope[0]}-{name}",
                (project_issues["severity"] == "fout").any(),
            )
    with control:
        st.subheader("2. Controleer invoer en scenario")
        issues = checked_issues(project, working)
        counts = issues["severity"].value_counts()
        st.write(
            f"Fouten: {counts.get('fout', 0)} | Waarschuwingen: {counts.get('waarschuwing', 0)} | Info: {counts.get('info', 0)}"
        )
        if (issues["severity"] == "fout").any():
            st.error("Doorrekenen is geblokkeerd totdat de fouten zijn opgelost.")
        elif issues.empty:
            st.success("Geen meldingen.")
        else:
            st.info("Geen blokkerende fouten. Controleer de onderstaande meldingen.")
        st.dataframe(issues, hide_index=True)
    with results:
        show_results(normtraject, year)


if __name__ == "__main__":
    main()
