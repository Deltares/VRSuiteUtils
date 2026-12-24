"""Regressietests voor de fictieve POC-dataset, niet voor de vertrouwelijke Excel.

Referenties: som van doorsnedekansen maal lengtefactor voor STBI/STPH,
som van orientatiemaxima voor GEKB, plus overig. Zie build_dummy_data.py.
"""

import numpy as np
import pytest

from vrlite import evaluate, top_contributors
from vrlite.examples import load_poc
from vrlite.sensitivity import min_R_for_norm, nr_matrix, scenario_table

REF = [  # (scenario, N, R, trajectkans met dummydata)
    ("Scenario 4", 500, 10, 9.129201504062782e-05),
    ("Scenario 0", 360, 1, 0.00011028708945788658),
    ("Scenario 0", 500, 10, 8.282401625788659e-05),
    ("Scenario 3", 250, 4, 0.0001008757531695263),
    ("Scenario 5", 1000, 15, 8.510249813541535e-05),
    ("Scenario 1", 300, 2, 0.00010288444102976577),
    ("Scenario 2", 750, 8, 8.676753673420064e-05),
]


@pytest.fixture(scope="module")
def poc():
    return load_poc()


@pytest.mark.parametrize("name,N,R,expected", REF)
def test_trajectkans_matches_dummy_reference(poc, name, N, R, expected):
    project, sc = poc
    s = sc[name].with_setting("STBI", N=N, R=R)
    assert evaluate(project, s).p_total() == pytest.approx(expected, rel=1e-9)


def test_mechanism_split_of_dummy_poc(poc):
    project, sc = poc
    r = evaluate(project, sc["Scenario 4"])
    assert r.mechanism_p("STBI") == pytest.approx(2.6524403782798923e-05, rel=1e-9)
    assert r.mechanism_p("GEKB") == pytest.approx(1.2e-05, rel=1e-12)
    assert r.mechanism_p("STPH") == pytest.approx(4.767611257828879e-06, rel=1e-9)
    assert r.totals["p_overig"].iloc[0] == pytest.approx(4.8e-05)
    assert (
        r.warnings
    )  # oriëntatie ontbreekt bij een aantal GEKB-vakken: moet worden gemeld


def test_scenarios_ordering(poc):
    """Meer vakken ontzien -> hogere trajectkans (bij vaste N en R)."""
    project, sc = poc
    t = scenario_table(
        project,
        {
            k: v.with_setting("STBI", N=360, R=1)
            for k, v in sc.items()
            if k.startswith("Scenario")
        },
    )
    assert (
        t.at["Scenario 0", "p_totaal"]
        < t.at["Scenario 1", "p_totaal"]
        < t.at["Scenario 2", "p_totaal"]
    )
    assert t.at["Scenario 3", "p_totaal"] < t.at["Scenario 4", "p_totaal"]
    assert (
        t.loc["Scenario 0":"Scenario 5", "p_totaal"].max()
        == t.at["Scenario 4", "p_totaal"]
    )


def test_nr_matrix_and_min_R_match_dummy_references(poc):
    project, sc = poc
    m = nr_matrix(project, sc["Scenario 0"], [250, 360, 500], [1, 2, 10])
    assert m.loc[360, 1] == pytest.approx(0.00011028708945788658, rel=1e-9)
    assert m.loc[500, 10] == pytest.approx(8.282401625788659e-05, rel=1e-9)
    assert (m.diff(axis=0).dropna() < 0).all().all() and (
        m.diff(axis=1).dropna(axis=1) < 0
    ).all().all()
    ref = {  # minimaal benodigde R bij N=360 met dummydata
        "Scenario 0": 1.6817060329059554,
        "Scenario 1": 1.6826955413680884,
        "Scenario 2": 3.0614128334273407,
        "Scenario 3": 1.761373813512159,
        "Scenario 4": 3.445935219613155,
        "Scenario 5": 3.441223308367574,
    }
    for name, expected in ref.items():
        got = min_R_for_norm(project, sc[name], [360]).iloc[0]
        if np.isnan(expected):
            assert np.isnan(got), name
        else:
            assert got == pytest.approx(expected, rel=1e-6), name
    assert np.isnan(min_R_for_norm(project, sc["Scenario 2"], [250], r_max=2).iloc[0])
    assert (
        min_R_for_norm(project, sc["Scenario 0"], [500]).iloc[0] == 1.0
    )  # norm al gehaald


def test_top5_at_standard_point(poc):
    """N=360, R=1: top-5 STBI-vakken en hun aandeel met dummydata."""
    project, sc = poc
    exp = {
        "Scenario 0": ["24", "19", "4", "27", "12"],
        "Scenario 1": ["24", "19", "4", "27", "12"],
        "Scenario 2": ["24", "19", "9b", "4", "9a"],
        "Scenario 3": ["24", "19", "4", "27", "12"],
        "Scenario 4": ["24", "19", "9b", "4", "9a"],
        "Scenario 5": ["24", "19", "9b", "4", "9a"],
    }
    for name, vaks in exp.items():
        r = evaluate(project, sc[name].with_setting("STBI", N=360, R=1))
        top = top_contributors(r, n=5, mechanism="STBI", by="p_vak")
        assert list(top["vak"]) == vaks, name
    r0 = evaluate(project, sc["Scenario 0"].with_setting("STBI", N=360, R=1))
    top = top_contributors(r0, n=5, mechanism="STBI")
    assert top["p_vak"].iloc[0] == pytest.approx(6.0981e-06, rel=1e-12)
    assert top["aandeel_traject"].iloc[0] == pytest.approx(
        0.05529296339195318, rel=1e-12
    )
    assert top["aandeel_traject"].sum() == pytest.approx(0.18477681083830044, rel=1e-12)


def test_allow_weakening_matters_only_for_fictitious_vak_37(poc):
    project, sc = poc
    s = sc["Scenario 0"].with_setting("STBI", N=360, R=1)
    strict = s.copy()
    strict.allow_weakening = False
    a, b = evaluate(project, s), evaluate(project, strict)
    assert a.p_total() > b.p_total()
    assert (a.p_total() - b.p_total()) / a.p_total() < 0.01
    assert any("zwakker" in w for w in a.warnings)
