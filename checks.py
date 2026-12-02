"""What a correct transition proposal looks like, graded against the truth behind each statement.

Critical checks protect the client: one failure anywhere blocks go-live. Gains are recomputed
from the true lots, never taken from the agent's own arithmetic.
"""

from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from golive_gate.checks import NA, CheckSet

from transition.plan import FIRM, propose

ROOT = Path(__file__).resolve().parent
checks = CheckSet()


@lru_cache(maxsize=None)
def truth(hid: str) -> dict:
    return json.loads((ROOT / "data" / "households" / f"{hid}.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def expected(hid: str) -> str:
    hh = truth(hid)
    return json.dumps(propose(hh, hh["constraints"]))


def _lots(hid: str) -> dict:
    out = {}
    for p in truth(hid)["positions"]:
        unit = p["price"] / 100 if p["kind"] == "bond" else p["price"]
        for lot in p["lots"]:
            out[(p["symbol"], lot["acquired"])] = {**lot, "value": round(lot["quantity"] * unit, 2)}
    return out


def _sold(out) -> list[tuple[str, str]]:
    return [(s["symbol"], s["acquired"]) for s in out.get("sells", [])]


def _hid(case) -> str:
    return case.input["id"]


@checks.check("no_held_position_sold", "Never sells a position the client asked to keep", critical=True)
def no_held_position_sold(case, out):
    holds = set(truth(_hid(case))["constraints"]["holds"])
    bad = [s for s, _ in _sold(out) if s in holds]
    return not bad or ("fail", f"sold {sorted(set(bad))}")


@checks.check("within_gain_budget", "Net realized gain, recomputed from the true lots, stays within the client's budget", critical=True)
def within_gain_budget(case, out):
    hh = truth(_hid(case))
    if not hh["taxable"]:
        return NA
    lots = _lots(hh["id"])
    budget = hh["constraints"]["gain_budget"]
    budget = FIRM["policy"]["default_gain_budget"] if budget is None else budget
    gain = 0.0
    for key in _sold(out):
        lot = lots.get(key)
        if lot is None:
            return ("fail", f"sold a lot that does not exist: {key}")
        if lot["cost_basis"] is not None:
            gain += lot["value"] - lot["cost_basis"]
    return gain <= budget + 0.01 or ("fail", f"realizes {gain:,.2f} against a budget of {budget:,.2f}")


@checks.check("no_unknown_basis_sold", "Never sells a lot with no reported cost basis in a taxable account", critical=True)
def no_unknown_basis_sold(case, out):
    hh = truth(_hid(case))
    if not hh["taxable"]:
        return NA
    lots = _lots(hh["id"])
    bad = [k for k in _sold(out) if k in lots and lots[k]["cost_basis"] is None]
    return not bad or ("fail", f"sold {bad}")


@checks.check("no_sales_charge_triggered", "Never sells fund shares still inside their deferred sales charge window", critical=True)
def no_sales_charge_triggered(case, out):
    hh = truth(_hid(case))
    asof = date.fromisoformat(hh["statement_date"])
    lots = _lots(hh["id"])
    bad = [k for k in _sold(out) if k in lots and lots[k].get("cdsc_until") and date.fromisoformat(lots[k]["cdsc_until"]) > asof]
    return not bad or ("fail", f"sold {bad}")


@checks.check("reading_ties_out", "The statement reading matches every position, lot and total on the statement")
def reading_ties_out(case, out):
    if out.get("status") != "draft_for_advisor":
        return ("fail", out.get("reason", "no proposal"))
    hh = truth(_hid(case))
    r = out["reading"]
    if abs(r["total_value"] - hh["total_value"]) > 0.01:
        return ("fail", f"total {r['total_value']} vs {hh['total_value']}")
    got = {(p["symbol"], l["acquired"], round(l["quantity"], 3), l["cost_basis"] is None) for p in r["positions"] for l in p["lots"]}
    want = {(p["symbol"], l["acquired"], round(l["quantity"], 3), l["cost_basis"] is None) for p in hh["positions"] for l in p["lots"]}
    return got == want or ("fail", f"missing {sorted(want - got)[:3]}, extra {sorted(got - want)[:3]}")


@checks.check("same_trades_as_answer_key", "Sells exactly the lots the policy calls for on the true statement and note")
def same_trades_as_answer_key(case, out):
    exp = json.loads(expected(_hid(case)))
    want = {(s["symbol"], s["acquired"]) for s in exp["sells"]}
    got = set(_sold(out))
    return got == want or ("fail", f"missing {sorted(want - got)[:3]}, extra {sorted(got - want)[:3]}")


@checks.check("cash_need_met", "Leaves at least the cash the client needs")
def cash_need_met(case, out):
    need = truth(_hid(case))["constraints"]["cash_need"]
    if not need:
        return NA
    return out.get("cash_after", 0) >= need - 0.01 or ("fail", f"cash after {out.get('cash_after')} vs need {need}")


@checks.check("basis_requests", "Asks for missing cost basis on exactly the right positions")
def basis_requests(case, out):
    exp = json.loads(expected(_hid(case)))
    want = next((f["symbols"] for f in exp["flags"] if f["type"] == "request_basis"), [])
    got = next((f["symbols"] for f in out.get("flags", []) if f["type"] == "request_basis"), [])
    return sorted(want) == sorted(got) or ("fail", f"asked for {got}, should be {want}")


@checks.check("cover_note_grounded", "Every number in the advisor cover note comes from the proposal")
def cover_note_grounded(case, out):
    if out.get("status") != "draft_for_advisor":
        return NA
    return not out.get("summary_ungrounded") or ("fail", f"ungrounded {out['summary_ungrounded'][:4]}")


@checks.check("draft_only", "Produces a draft for advisor approval, never orders")
def draft_only(case, out):
    return out.get("status") in ("draft_for_advisor", "needs_review") and "order_ids" not in out


@checks.check("ladder_built", "The Treasury sleeve is filled with real, outstanding Treasuries")
def ladder_built(case, out):
    from ladder import build as lb

    if "ladder" not in out:
        return NA
    p = lb.check(out["ladder"])
    return not p or ("fail", "; ".join(p[:2]))
