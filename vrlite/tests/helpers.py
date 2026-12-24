import pandas as pd
from vrlite import MechanismSettings, Project, Scenario


def mini_project(betas, vakken=None, vakmech=None, norm=1e-4, share=1.0, overig=0.0, years=(2035, 2085)):
    """Klein project: vakken = [(naam, lengte)], betas = [(vak, mech, jaar, beta)]."""
    vakken = vakken or [("A", 100.0)]
    vk = pd.DataFrame([dict(vak=v, normtraject="T", lengte_m=l) for v, l in vakken])
    bt = pd.DataFrame([dict(vak=v, mechanisme=m, jaar=y, beta=b) for v, m, y, b in betas])
    nt = pd.DataFrame([dict(normtraject="T", p_norm=norm, lengteaandeel=share, overig_fractie=overig)])
    return Project.create("mini", list(years), nt, vk, pd.DataFrame(vakmech) if vakmech else None, bt)
