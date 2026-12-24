import numpy as np
import pytest

from helpers import mini_project
from vrlite import MechanismSettings, Scenario, beta_to_p, evaluate, p_to_beta


def scen(mechs, **kw):
    s = Scenario("s", **kw)
    s.settings = mechs
    return s


def test_whole_line_is_lifted_with_delta_beta():
    """Afspraak: beta 4 (2035) en 3 (2085), ontwerp 2085 op beta 4 -> 5 en 4."""
    p = mini_project([("A", "GEKB", 2035, 4.0), ("A", "GEKB", 2085, 3.0)],
                     vakmech=[dict(vak="A", mechanisme="GEKB", orientatie="ZW")])
    s = scen({"GEKB": MechanismSettings(target_beta=4.0)}, design_year=2085).strengthen("A", "GEKB")
    r = evaluate(p, s)
    v = r.vakken.set_index("jaar")
    assert v.loc[2035, "beta_na"] == pytest.approx(5.0)
    assert v.loc[2085, "beta_na"] == pytest.approx(4.0)
    assert v.loc[2085, "dbeta"] == pytest.approx(1.0)


def test_target_from_n_budget_r_and_robustness_flag():
    p = mini_project([("A", "STBI", 2035, 3.0), ("B", "STBI", 2035, 3.0)], vakken=[("A", 50), ("B", 50)],
                     vakmech=[dict(vak="A", mechanisme="STBI", robuustheid_mogelijk=True),
                              dict(vak="B", mechanisme="STBI", robuustheid_mogelijk=False)], years=(2035,))
    s = scen({"STBI": MechanismSettings(N=500, R=10)}).strengthen(["A", "B"], "STBI")
    v = evaluate(p, s).vakken.set_index("vak")
    assert v.at["A", "p_dsn"] == pytest.approx(1e-4 / 500 / 10, rel=1e-9)   # Pnorm/(N*R)
    assert v.at["B", "p_dsn"] == pytest.approx(1e-4 / 500, rel=1e-9)        # geen robuustheid -> Pnorm/N


def test_R_override_per_vak_and_budget_and_share():
    p = mini_project([("A", "STBI", 2035, 3.0), ("B", "STBI", 2035, 3.0)], vakken=[("A", 50), ("B", 50)],
                     share=0.5, years=(2035,))
    s = scen({"STBI": MechanismSettings(N=100, budget=0.4, R=2)}).strengthen(["A", "B"], "STBI")
    s.R_override[("B", "STBI")] = 8
    v = evaluate(p, s).vakken.set_index("vak")
    base = 1e-4 * 0.4 * 0.5 / 100
    assert v.at["A", "p_dsn"] == pytest.approx(base / 2, rel=1e-9)
    assert v.at["B", "p_dsn"] == pytest.approx(base / 8, rel=1e-9)


def test_never_weaken_by_default_and_flag():
    p = mini_project([("A", "STBI", 2035, 6.0)], years=(2035,))
    s = scen({"STBI": MechanismSettings(N=1)}).strengthen("A", "STBI")      # eis beta 3.72 < beoordeeld 6
    r = evaluate(p, s)
    assert r.vakken["beta_na"].iloc[0] == pytest.approx(6.0)
    assert any("voldoen al" in w for w in r.warnings)
    s2 = s.copy(); s2.allow_weakening = True
    r2 = evaluate(p, s2)
    assert r2.vakken["beta_na"].iloc[0] == pytest.approx(p_to_beta(1e-4))
    assert any("zwakker" in w for w in r2.warnings)


def test_length_effect_uses_a_toets_or_a_versterkt():
    p = mini_project([("A", "STBI", 2035, 5.0)], vakken=[("A", 500)], years=(2035,),
                     vakmech=[dict(vak="A", mechanisme="STBI", a_toets=0.5, a_versterkt=1.0)])
    keep = evaluate(p, scen({"STBI": MechanismSettings(N=1)}))
    assert keep.vakken["n_vak"].iloc[0] == pytest.approx(5.0)                 # 0.5*500/50
    st = evaluate(p, scen({"STBI": MechanismSettings(N=1)}).with_setting("STBI", target_beta=5.0).strengthen("A", "STBI"))
    assert st.vakken["n_vak"].iloc[0] == pytest.approx(10.0)                  # 1.0*500/50


def test_a_mode_bounds():
    p = mini_project([("A", "STBI", 2035, 5.0)], vakken=[("A", 500)], years=(2035,),
                     vakmech=[dict(vak="A", mechanisme="STBI", a_toets=0.2)])
    lo = evaluate(p, scen({"STBI": MechanismSettings(a_mode="geen")})).vakken["n_vak"].iloc[0]
    hi = evaluate(p, scen({"STBI": MechanismSettings(a_mode="volledig")})).vakken["n_vak"].iloc[0]
    assert lo == 1.0 and hi == 10.0


def test_year_fallback_is_flagged():
    p = mini_project([("A", "STBI", 2035, 5.0)])
    r = evaluate(p, scen({"STBI": MechanismSettings(N=1)}))
    v = r.vakken.set_index("jaar")
    assert v.loc[2085, "beta_beoordeeld"] == 5.0 and v.loc[2085, "jaar_gebruikt"] == 2035
    assert "dichtstbijzijnde" in v.loc[2085, "waarschuwing"]


def test_missing_orientation_policy():
    p = mini_project([("A", "GEKB", 2035, 4.0), ("B", "GEKB", 2035, 4.5)], vakken=[("A", 100), ("B", 100)],
                     vakmech=[dict(vak="A", mechanisme="GEKB", orientatie="ZW"), dict(vak="B", mechanisme="GEKB")],
                     years=(2035,))
    ex = evaluate(p, scen({"GEKB": MechanismSettings()}))
    assert ex.mechanism_p("GEKB") == pytest.approx(beta_to_p(4.0))               # B telt niet mee
    one = evaluate(p, scen({"GEKB": MechanismSettings()}, missing_orientation="one_group"))
    assert one.mechanism_p("GEKB") == pytest.approx(beta_to_p(4.0) + beta_to_p(4.5))  # ZW + '?'


def test_gekb_group_max_sum_and_overig_and_total():
    p = mini_project([("A", "GEKB", 2035, 4.0), ("B", "GEKB", 2035, 4.5), ("C", "GEKB", 2035, 5.0)],
                     vakken=[("A", 100), ("B", 100), ("C", 100)], overig=0.3,
                     vakmech=[dict(vak="A", mechanisme="GEKB", orientatie="ZW"),
                              dict(vak="B", mechanisme="GEKB", orientatie="ZW"),
                              dict(vak="C", mechanisme="GEKB", orientatie="NW")], years=(2035,))
    r = evaluate(p, scen({"GEKB": MechanismSettings()}))
    assert r.mechanism_p("GEKB") == pytest.approx(beta_to_p(4.0) + beta_to_p(5.0))
    assert r.p_total() == pytest.approx(beta_to_p(4.0) + beta_to_p(5.0) + 0.3e-4)
    top = r.vakken.set_index("vak")["p_bijdrage"]
    assert top["B"] == 0 and top["A"] > 0


def test_normtrajecten_are_independent_and_target_beta_dict():
    import pandas as pd
    from vrlite import Project
    vk = pd.DataFrame([dict(vak="A", normtraject="X", lengte_m=100.0), dict(vak="B", normtraject="Y", lengte_m=100.0)])
    bt = pd.DataFrame([dict(vak=v, mechanisme="STPH", jaar=2035, beta=3.0) for v in "AB"])
    nt = pd.DataFrame([dict(normtraject="X", p_norm=1e-4), dict(normtraject="Y", p_norm=1/3000)])
    p = Project.create("m", [2035], nt, vk, None, bt)
    s = Scenario("s", settings={"STPH": MechanismSettings(target_beta={"X": 4.85, "Y": 4.76})}).strengthen(["A", "B"], "STPH")
    r = evaluate(p, s)
    v = r.vakken.set_index("vak")
    assert v.at["A", "beta_na"] == pytest.approx(4.85) and v.at["B", "beta_na"] == pytest.approx(4.76)
    assert set(r.totals["normtraject"]) == {"X", "Y"}


def test_missing_beta_vak_does_not_count_and_is_flagged():
    p = mini_project([("A", "STBI", 2035, 5.0)], vakken=[("A", 100), ("B", 100)], years=(2035,))
    r = evaluate(p, scen({"STBI": MechanismSettings(N=1)}))
    assert len(r.vakken) == 1


def test_scenario_helpers_do_not_mutate_original():
    s = Scenario("s")
    s2 = s.strengthen("A", "STBI", name="s2")
    s3 = s2.spare("A", "STBI", name="s3")
    assert s.actions == {} and s2.action("A", "STBI") == "strengthen" and s3.action("A", "STBI") == "spare"
