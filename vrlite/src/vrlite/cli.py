"""Commandoregel: ``python -m vrlite <commando>``."""
from __future__ import annotations

import argparse
import sys

from .calc import evaluate, prepare
from .io_excel import load_project, save_results, write_template
from .validate import issues_frame, validate


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="vrlite", description="Trajectfaalkans bij versterken/ontzien van dijkvakken")
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("template", help="lege invoerwerkmap schrijven")
    t.add_argument("out")
    t.add_argument("--years", default="2035,2085")
    v = sub.add_parser("validate", help="invoer controleren")
    v.add_argument("project")
    r = sub.add_parser("run", help="scenario's doorrekenen")
    r.add_argument("project")
    r.add_argument("--scenario", action="append", help="naam (meerdere keren op te geven); standaard alle")
    r.add_argument("--out", default="resultaten.xlsx")
    a = ap.parse_args(argv)

    if a.cmd == "template":
        print(write_template(a.out, years=[int(y) for y in a.years.split(",")]))
        return 0
    proj = load_project(a.project)
    if a.cmd == "validate":
        df = issues_frame(validate(proj))
        print(df.to_string(index=False) if len(df) else "Geen meldingen.")
        return 1 if (df["severity"] == "fout").any() else 0
    names = a.scenario or list(proj.scenarios)
    prep = prepare(proj)
    res = {n: evaluate(proj, proj.scenarios[n], prep) for n in names}
    for n, rr in res.items():
        print(rr.totals.to_string(index=False))
    print(save_results(res, a.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
