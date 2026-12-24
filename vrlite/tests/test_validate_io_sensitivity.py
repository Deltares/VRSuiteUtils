import numpy as np
import pandas as pd
import pytest
from helpers import mini_project
from openpyxl import load_workbook

from vrlite import MechanismSettings, Project, Scenario, evaluate
from vrlite.cli import main
from vrlite.examples import load_poc
from vrlite.io_excel import load_project, save_project, save_results, write_template
from vrlite.sensitivity import min_R_for_norm, nr_matrix
from vrlite.validate import (
    fill_missing_years,
    fix_duplicate_betas,
    issues_frame,
    validate,
    validate_scenario,
)


def codes(project, scenario=None):
    return set(issues_frame(validate(project, scenario))["code"])


def test_clean_project_has_no_errors():
    p, _ = load_poc()
    df = issues_frame(validate(p))
    assert not (df["severity"] == "fout").any()


def test_duplicate_and_empty_names_and_unknown_references():
    vk = pd.DataFrame(
        [
            dict(vak="A", normtraject="T", lengte_m=100.0),
            dict(vak="A", normtraject="T", lengte_m=100.0),
            dict(vak="B", normtraject="ONBEKEND", lengte_m=0.0),
        ]
    )
    nt = pd.DataFrame([dict(normtraject="T", p_norm=1e-4)])
    bt = pd.DataFrame(
        [
            dict(vak="Z", mechanisme="STBI", jaar=2035, beta=5.0),
            dict(vak="A", mechanisme="XYZ", jaar=2035, beta=5.0),
        ]
    )
    p = Project.create("x", [2035], nt, vk, None, bt)
    c = codes(p)
    assert {
        "VAK_DUBBEL",
        "VAK_NORMTRAJECT",
        "VAK_LENGTE",
        "VAK_ONBEKEND",
        "MECHANISME_ONBEKEND",
    } <= c


def test_geometry_gap_overlap_and_length_mismatch():
    vk = pd.DataFrame(
        [
            dict(vak="A", normtraject="T", lengte_m=100.0, start_m=0, eind_m=100),
            dict(
                vak="B", normtraject="T", lengte_m=100.0, start_m=150, eind_m=250
            ),  # gat 50 m
            dict(vak="C", normtraject="T", lengte_m=300.0, start_m=200, eind_m=300),
        ]
    )  # overlap + lengte
    p = Project.create(
        "g",
        [2035],
        pd.DataFrame([dict(normtraject="T", p_norm=1e-4)]),
        vk,
        None,
        pd.DataFrame(
            [dict(vak=v, mechanisme="STBI", jaar=2035, beta=5.0) for v in "ABC"]
        ),
    )
    df = issues_frame(validate(p))
    assert {"VAK_GAT", "VAK_OVERLAP", "LENGTE_AFWIJKING"} <= set(df["code"])
    assert "50 m" in df[df.code == "VAK_GAT"]["message"].iloc[0]


def test_duplicate_beta_flagged_and_fixed_with_weakest():
    p = mini_project(
        [("A", "STBI", 2035, 6.0), ("A", "STBI", 2035, 4.0)], years=(2035,)
    )
    assert "BETA_DUBBEL" in codes(p)
    q = fix_duplicate_betas(p)
    assert (
        len(q.betas) == 1
        and q.betas["beta"].iloc[0] == 4.0
        and "zwakste" in q.betas["bron"].iloc[0]
    )
    assert "BETA_DUBBEL" not in codes(q)
    s = Scenario("s", settings={"STBI": MechanismSettings(N=1)})
    assert evaluate(p, s).p_total() == pytest.approx(
        evaluate(q, s).p_total()
    )  # rekenkern pakt al de zwakste


def test_missing_year_flagged_and_filled_explicitly():
    p = mini_project([("A", "STBI", 2035, 5.0)])
    assert "JAAR_ONTBREEKT" in codes(p)
    q = fill_missing_years(p, "STBI", 2035, 2085)
    assert (
        "JAAR_ONTBREEKT" not in codes(q) and (q.betas["status"] == "aanname").sum() == 1
    )


def test_missing_beta_missing_orientation_and_assumptions():
    p = mini_project(
        [("A", "GEKB", 2035, 5.0), ("B", "STBI", 2035, 5.0)],
        vakken=[("A", 100), ("B", 100)],
        years=(2035,),
    )
    c = codes(p)
    assert {"BETA_ONTBREEKT", "ORIENTATIE_ONTBREEKT"} <= c


def test_scenario_validation():
    p, sc = load_poc()
    s = sc["Basis"].copy()
    s.actions[("NIET-BESTAAND", "STBI")] = "strengthen"
    s.actions[("1", "XYZ")] = "geen"
    s.design_year = 1999
    c = {i.code for i in validate_scenario(p, s)}
    assert {
        "ACTIE_VAK_ONBEKEND",
        "ACTIE_MECH_ONBEKEND",
        "ACTIE_ONGELDIG",
        "ONTWERPJAAR",
    } <= c


# ------------------------------------------------------------------ io
def test_excel_roundtrip_reproduces_results(tmp_path):
    p, sc = load_poc()
    f = save_project(p, tmp_path / "p.xlsx")
    q = load_project(f)
    assert list(q.scenarios) == list(p.scenarios) and q.years == p.years
    for n in ("Scenario 0", "Scenario 2", "Scenario 5"):
        assert evaluate(q, q.scenarios[n]).p_total() == pytest.approx(
            evaluate(p, sc[n]).p_total(), rel=1e-12
        )
    assert q.mechanisms["GEKB"].assemblage == "GROEP_MAX_SOM"


def test_shared_poc_workbook_matches_default_dummy_csv():
    from pathlib import Path

    p, sc = load_poc()
    path = (
        Path(__file__).resolve().parents[1]
        / "examples"
        / "dummy"
        / "poc"
        / "poc_project.xlsx"
    )
    q = load_project(path)
    assert p.betas["bron"].str.startswith("Dummydata").all()
    pd.testing.assert_frame_equal(p.betas, q.betas, check_dtype=False, atol=1e-12)
    for name in sc:
        assert evaluate(q, q.scenarios[name]).p_total() == pytest.approx(
            evaluate(p, sc[name]).p_total(), rel=1e-12
        )


def test_excel_upload_can_be_loaded_without_saving(tmp_path):
    from io import BytesIO

    p, sc = load_poc()
    path = save_project(p, tmp_path / "upload.xlsx")
    q = load_project(BytesIO(path.read_bytes()))
    assert q.name == "upload"
    assert evaluate(q, q.scenarios["Scenario 0"]).p_total() == pytest.approx(
        evaluate(p, sc["Scenario 0"]).p_total(), rel=1e-12
    )


def test_roundtrip_keeps_dict_target_beta_and_overrides(tmp_path):
    p = mini_project([("A", "STPH", 2035, 3.0)], years=(2035,))
    s = Scenario(
        "t",
        design_year=2035,
        settings={
            "STPH": MechanismSettings(target_beta={"T": 4.85}, R=2, design_year=2035)
        },
        actions={("A", "STPH"): "strengthen"},
        R_override={("A", "STPH"): 3.0},
        allow_weakening=True,
    )
    p.add_scenario(s)
    q = load_project(save_project(p, tmp_path / "t.xlsx"))
    t = q.scenarios["t"]
    assert (
        t.settings["STPH"].target_beta == {"T": 4.85}
        and t.R_override[("A", "STPH")] == 3.0
    )
    assert (
        t.allow_weakening
        and t.design_year == 2035
        and t.settings["STPH"].design_year == 2035
    )


def test_template_loads_and_runs(tmp_path):
    f = write_template(tmp_path / "t.xlsx", years=(35, 85))
    p = load_project(f)
    assert p.years == [35, 85]
    r = evaluate(p, p.scenarios["Basis"])
    assert set(r.totals["jaar"]) == {35, 85} or set(r.totals["jaar"]) <= {35, 85}


def test_missing_sheet_or_column_gives_clear_error(tmp_path):
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.title = "Vakken"
    wb.save(tmp_path / "bad.xlsx")
    with pytest.raises(ValueError, match="Normtrajecten|kolom"):
        load_project(tmp_path / "bad.xlsx")


def test_results_export(tmp_path):
    p, sc = load_poc()
    res = {n: evaluate(p, sc[n]) for n in ("Scenario 0", "Scenario 4")}
    f = save_results(res, tmp_path / "res.xlsx")
    assert load_workbook(f).sheetnames == [
        "Samenvatting",
        "Vakken",
        "Top5",
        "Waarschuwingen",
    ]


def test_cli_end_to_end(tmp_path, capsys):
    p, _ = load_poc()
    f = save_project(p, tmp_path / "p.xlsx")
    assert main(["validate", str(f)]) == 0
    assert (
        main(
            [
                "run",
                str(f),
                "--scenario",
                "Scenario 0",
                "--out",
                str(tmp_path / "r.xlsx"),
            ]
        )
        == 0
    )
    assert (tmp_path / "r.xlsx").exists()
    assert main(["template", str(tmp_path / "tpl.xlsx")]) == 0


# ------------------------------------------------------------------ sensitivity
def test_min_R_gives_norm_exactly_and_is_monotone_in_N():
    p, sc = load_poc()
    s = sc["Scenario 2"]
    ns = [300, 360, 400, 500]
    r = min_R_for_norm(p, s, ns)
    assert r.is_monotonic_decreasing
    for n, rv in r.items():
        if rv > 1:
            assert evaluate(
                p, s.with_setting("STBI", N=n, R=rv)
            ).p_total() == pytest.approx(1e-4, rel=1e-6)


def test_matrix_needs_normtraject_when_ambiguous():
    nt = pd.DataFrame(
        [dict(normtraject="X", p_norm=1e-4), dict(normtraject="Y", p_norm=1e-4)]
    )
    vk = pd.DataFrame(
        [
            dict(vak="A", normtraject="X", lengte_m=100.0),
            dict(vak="B", normtraject="Y", lengte_m=100.0),
        ]
    )
    bt = pd.DataFrame(
        [dict(vak=v, mechanisme="STBI", jaar=2035, beta=5.0) for v in "AB"]
    )
    p = Project.create("m", [2035], nt, vk, None, bt)
    s = Scenario("s", settings={"STBI": MechanismSettings(N=100)}).strengthen(
        "A", "STBI"
    )
    with pytest.raises(ValueError):
        nr_matrix(p, s, [100], [1])
    assert nr_matrix(p, s, [100], [1], normtraject="X").shape == (1, 1)


def test_bandwidth_brackets_the_vak_value():
    from vrlite.sensitivity import bandwidth

    p, sc = load_poc()
    s = sc["Scenario 0"].with_setting("STBI", N=360, R=1)
    b = bandwidth(p, s)
    assert b["ondergrens"] < evaluate(p, s).p_total() <= b["bovengrens"] * (1 + 1e-12)
