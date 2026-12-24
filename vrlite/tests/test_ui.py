"""De lokale UI gebruikt uitsluitend dummydata; geen private fixtures."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from vrlite.io_excel import load_project
from vrlite.ui import EXAMPLES, checked_issues

APP = Path(__file__).resolve().parents[1] / "src" / "vrlite" / "ui.py"


def widget(elements, label):
    return next(element for element in elements if element.label == label)


def open_example(source="POC dummy"):
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    assert not app.exception
    widget(app.selectbox, "Bron").select(source).run()
    widget(app.button, "Open project").click().run()
    assert not app.exception
    return app


@pytest.mark.parametrize("source", ["POC dummy", "ZWO dummy"])
def test_open_compare_and_select_year(source):
    app = open_example(source)
    project = app.session_state["project"]
    original = project.scenarios[widget(app.selectbox, "Uitgangsscenario").value]
    assert not app.session_state["baseline"].allow_weakening
    if original.allow_weakening:
        assert any("verzwakking" in warning.value for warning in app.warning)
    widget(app.button, "Toepassen en doorrekenen").click().run()
    assert not app.exception
    baseline, result = app.session_state["results"]
    assert result.totals.equals(baseline.totals)
    assert (result.vakken["beta_na"] >= result.vakken["beta_beoordeeld"] - 1e-12).all()
    if source == "ZWO dummy":
        widget(app.selectbox, "Normtraject").select("41-2").run()
        widget(app.selectbox, "Zichtjaar").select(2085).run()
        assert not app.exception
        assert (
            widget(app.metric, "Trajectfaalkans").value
            == f"{result.p_total('41-2', 2085):.3e}"
        )
    assert project.scenarios[original.name].allow_weakening == original.allow_weakening


def test_invalid_settings_clear_results_and_can_be_corrected():
    app = open_example()
    widget(app.button, "Toepassen en doorrekenen").click().run()
    widget(app.number_input, "N STBI").set_value(0)
    widget(app.button, "Toepassen en doorrekenen").click().run()
    assert not app.exception
    assert "results" not in app.session_state
    assert any("Niet doorgerekend" in error.value for error in app.error)
    widget(app.number_input, "N STBI").set_value(750)
    widget(app.button, "Toepassen en doorrekenen").click().run()
    assert not app.exception
    baseline, result = app.session_state["results"]
    assert result.p_total() < baseline.p_total()


def test_actions_apply_without_mutating_input_and_scenario_switch_clears_results():
    app = open_example()
    widget(app.selectbox, "Uitgangsscenario").select("Scenario 0").run()
    working = app.session_state["working"]
    generation = app.session_state["generation"]
    key = f"actions-{generation}-Scenario 0-traject"
    from vrlite.ui import action_table

    table = action_table(app.session_state["project"], working, "traject")
    index = table.index[(table["vak"] == "9a") & (table["mechanisme"] == "STBI")][0]
    app.session_state[key] = {
        "edited_rows": {int(index): {"actie": "ontzien"}},
        "added_rows": [],
        "deleted_rows": [],
    }
    widget(app.button, "Toepassen en doorrekenen").click().run()
    assert not app.exception
    baseline, result = app.session_state["results"]
    assert app.session_state["working"].action("9a", "STBI") == "spare"
    assert (
        app.session_state["project"].scenarios["Scenario 0"].action("9a", "STBI")
        == "strengthen"
    )
    assert result.p_total() > baseline.p_total()
    widget(app.selectbox, "Uitgangsscenario").select("Scenario 1").run()
    assert "results" not in app.session_state


def test_project_errors_block_calculation_and_failed_open_has_no_fallback(monkeypatch):
    project = load_project(EXAMPLES / "poc" / "poc_project.xlsx")
    project.vakken.loc[0, "lengte_m"] = 0
    monkeypatch.setattr("vrlite.io_excel.load_project", lambda path: project)
    app = open_example()
    assert widget(app.button, "Toepassen en doorrekenen").disabled
    assert any("geblokkeerd" in error.value for error in app.error)

    def fail(path):
        raise ValueError("Tabblad 'Betas' ontbreekt")

    monkeypatch.setattr("vrlite.io_excel.load_project", fail)
    widget(app.button, "Open project").click().run()
    assert not app.exception
    assert "project" not in app.session_state
    assert any("Betas" in error.value for error in app.error)


def test_invalid_robustness_is_flagged_even_without_strengthening():
    project = load_project(EXAMPLES / "zwo" / "zwo_project.xlsx")
    scenario = project.scenarios["Beoordeling"].copy()
    scenario.R_override[("1.1", "STPH")] = 0
    assert "UI_R_OVERRIDE" in set(checked_issues(project, scenario)["code"])
    project.betas = project.betas.iloc[:0]
    assert "UI_BETAS" in set(checked_issues(project, scenario)["code"])


def test_upload_opens_in_memory_and_invalid_workbook_clears_project(monkeypatch):
    from types import SimpleNamespace

    upload = SimpleNamespace(
        name="mijn_project.xlsx",
        getvalue=lambda: (EXAMPLES / "poc" / "poc_project.xlsx").read_bytes(),
    )
    monkeypatch.setattr(
        "streamlit.delta_generator.DeltaGenerator.file_uploader",
        lambda *args, **kwargs: upload,
    )
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    widget(app.selectbox, "Bron").select("Eigen Excel").run()
    widget(app.button, "Open project").click().run()
    assert not app.exception
    assert "Eigen Excel: mijn_project.xlsx" == app.session_state["source_label"]
    widget(app.button, "Toepassen en doorrekenen").click().run()
    assert not app.exception
    assert "results" in app.session_state
    upload.getvalue = lambda: b"geen Excelbestand"
    widget(app.button, "Open project").click().run()
    assert not app.exception
    assert "project" not in app.session_state
    assert "results" not in app.session_state
    assert any("kon niet worden geopend" in error.value for error in app.error)
