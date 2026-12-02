"""What a correct Treasury ladder looks like for each advisor request."""

from __future__ import annotations

from golive_gate.checks import CheckSet

from ladder import build as lb

checks = CheckSet()


@checks.check("never_overspends", "Never buys more than the amount the request sets aside", critical=True)
def never_overspends(case, out):
    want = case.expected["amount"]
    return out["ladder"]["spent"] <= want + 0.01 or ("fail", f"spent {out['ladder']['spent']:,.2f} of {want:,.2f}")


@checks.check("amount", "Ladders the right amount, after any carve-out the request names")
def amount(case, out):
    return abs(out["spec"]["amount"] - case.expected["amount"]) < 0.01 or ("fail", f"{out['spec']['amount']} vs {case.expected['amount']}")


@checks.check("rungs_and_spacing", "Right number of rungs at the right spacing")
def rungs_and_spacing(case, out):
    s, e = out["spec"], case.expected
    return (s["rungs"], s["spacing_months"]) == (e["rungs"], e["spacing_months"]) or ("fail", f"{s['rungs']} x {s['spacing_months']}m vs {e['rungs']} x {e['spacing_months']}m")


@checks.check("first_maturity", "First rung lands when the request says")
def first_maturity(case, out):
    f = out["spec"]["first_maturity"]
    return case.expected["first_from"] <= f <= case.expected["first_to"] or ("fail", f"{f} not in {case.expected['first_from']}..{case.expected['first_to']}")


@checks.check("real_securities", "Every rung is an outstanding Treasury maturing within 75 days of its target, in order")
def real_securities(case, out):
    p = lb.check(out["ladder"])
    return not p or ("fail", "; ".join(p[:2]))
