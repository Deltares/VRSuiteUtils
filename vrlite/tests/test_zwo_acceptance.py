"""ZWO-regressie met fictieve beta's, niet met de vertrouwelijke memo-referenties."""

from pathlib import Path

import pytest
from scipy.stats import norm

from vrlite import MechanismSettings, Scenario, evaluate
from vrlite.io_excel import load_project
from vrlite.validate import issues_frame, validate

FILE = (
    Path(__file__).resolve().parents[1]
    / "examples"
    / "dummy"
    / "zwo"
    / "zwo_project.xlsx"
)


@pytest.fixture(scope="module")
def zwo():
    return load_project(FILE)


def bounds(mode):
    return Scenario(
        f"grens-{mode}",
        years=[2035],
        settings={
            "STBI": MechanismSettings(N=1, a_mode=mode),
            "STPH": MechanismSettings(N=1, a_mode=mode),
            "GEKB": MechanismSettings(N=2, budget=0.24),
        },
    )


def test_project_structure(zwo):
    assert zwo.years == [2035, 2085] and len(zwo.vakken) == 34
    assert set(zwo.normtrajecten["normtraject"]) == {"41-1", "41-2"}


def test_gekb_41_1_is_weakest_cross_section(zwo):
    r = evaluate(zwo, bounds("vak"))
    assert r.mechanism_p("GEKB", "41-1", 2035) == pytest.approx(
        norm.sf(4.013), rel=1e-12
    )
    s = Scenario("85", years=[2085], settings=bounds("vak").settings)
    assert evaluate(zwo, s).mechanism_p("GEKB", "41-1", 2085) == pytest.approx(
        norm.sf(3.413), rel=1e-12
    )


@pytest.mark.parametrize("mode", ["geen", "volledig"])
def test_stbi_assembly_matches_sum_of_weakest_dummy_betas(zwo, mode):
    r = evaluate(zwo, bounds(mode))
    beta = zwo.betas[zwo.betas["mechanisme"] == "STBI"].groupby("vak")["beta"].min()
    for nt in ("41-1", "41-2"):
        vakken = zwo.vakken[zwo.vakken["normtraject"] == nt].set_index("vak")
        beta_nt = beta.reindex(vakken.index).dropna()
        factor = (
            1
            if mode == "geen"
            else (vakken.loc[beta_nt.index, "lengte_m"] / 50).clip(lower=1)
        )
        assert r.mechanism_p("STBI", nt, 2035) == pytest.approx(
            (norm.sf(beta_nt) * factor).sum(), rel=1e-12
        )


def test_stph_vakken_before_and_after_strengthening(zwo):
    r = evaluate(zwo, bounds("volledig"))
    s = zwo.scenarios["STPH onvoldoende versterkt"].copy()
    s.years = [2035]
    s.settings["STPH"].a_mode = "volledig"
    r2 = evaluate(zwo, s)
    beta = zwo.betas[
        (zwo.betas["mechanisme"] == "STPH") & (zwo.betas["jaar"] == 2035)
    ].set_index("vak")["beta"]
    for nt in ("41-1", "41-2"):
        vakken = zwo.vakken[zwo.vakken["normtraject"] == nt].set_index("vak")
        beta_nt = beta.reindex(vakken.index).dropna()
        factor = (vakken.loc[beta_nt.index, "lengte_m"] / 300).clip(lower=1)
        target = s.settings["STPH"].target_beta[nt]
        assert r.mechanism_p("STPH", nt, 2035) == pytest.approx(
            (norm.sf(beta_nt) * factor).sum(), rel=1e-12
        )
        assert r2.mechanism_p("STPH", nt, 2035) == pytest.approx(
            (norm.sf(beta_nt.clip(lower=target)) * factor).sum(), rel=1e-12
        )
        assert r2.mechanism_p("STPH", nt, 2035) < r.mechanism_p("STPH", nt, 2035)


def test_multi_year_shift_for_strengthened_vakken(zwo):
    """Ontwerp op 2085: 2035-beta schuift mee omhoog met dezelfde dbeta."""
    s = zwo.scenarios["STPH onvoldoende versterkt"].copy()
    s.years = [2035, 2085]
    s.design_year = 2085
    s.settings["STPH"].design_year = 2085
    v = evaluate(zwo, s).vakken
    v = v[(v["mechanisme"] == "STPH") & (v["actie"] == "versterken")]
    assert len(v) > 0
    d = v.pivot(index="vak", columns="jaar", values="dbeta")
    assert (abs(d[2035] - d[2085]) < 1e-12).all()
    targets = s.settings["STPH"].target_beta
    last = v[v["jaar"] == 2085]
    assert (last["beta_na"] >= last["normtraject"].map(targets) - 1e-9).all()


def test_validation_flags_preserved_inconsistencies(zwo):
    df = issues_frame(validate(zwo))
    assert "BETA_DUBBEL" in set(df["code"])  # STBI-rijen die in één ZWO-vak vallen
    assert "AANNAMES" in set(df["code"]) and "JAAR_ONTBREEKT" in set(df["code"])
    assert not (df["severity"] == "fout").any()
