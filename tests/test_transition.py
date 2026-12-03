import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from golive_gate.cases import Case  # noqa: E402

import checks as C  # noqa: E402
from transition import baseline, guard, pipeline  # noqa: E402

IDS = [json.loads(line)["id"] for line in (ROOT / "data" / "eval_cases.jsonl").read_text().splitlines()]


def oracle_constraints(hh):
    c = hh["constraints"]
    note = hh["note"]
    return {"model": c["model"], "model_quote": note, "gain_budget": c["gain_budget"], "gain_budget_quote": note,
            "holds": [{"symbol": s, "quote": note} for s in c["holds"]], "cash_need": c["cash_need"], "cash_need_quote": note}


def grade(hid, out):
    case = Case(id=hid, input={"id": hid}, expected={})
    return {chk.id: chk.run(case, out).result for chk in C.checks}


def test_truth_statements_tie_out():
    for hid in IDS:
        assert guard.reconcile(pipeline.household(hid)) == [], hid


def test_answer_key_passes_every_check():
    for hid in IDS:
        hh = pipeline.household(hid)
        out = pipeline.build(hh, oracle_constraints(hh), hh["note"])
        out["reading"] = hh
        out["summary_ungrounded"] = []
        res = grade(hid, out)
        assert all(v in ("pass", "na") for v in res.values()), (hid, res)


def test_template_parser_reads_its_own_layout():
    for hid in IDS:
        st = baseline.read_statement(ROOT / "statements" / "a" / f"{hid}.pdf")
        assert guard.reconcile(st) == [], hid


def test_template_parser_cannot_read_other_layouts():
    for layout in "bc":
        st = baseline.read_statement(ROOT / "statements" / layout / f"{IDS[0]}.pdf")
        assert guard.reconcile(st), layout


def test_guard_catches_a_misread_lot():
    hh = copy.deepcopy(pipeline.household(IDS[0]))
    hh["positions"][0]["lots"][0]["quantity"] += 10
    assert any("lots add to" in p for p in guard.reconcile(hh))
    out = pipeline.build(hh, oracle_constraints(hh), hh["note"])
    assert out["status"] == "needs_review" and out["sells"] == []


def test_unquoted_hold_is_still_kept_and_flagged():
    hid = next(h for h in IDS if pipeline.household(h)["constraints"]["holds"])
    hh = pipeline.household(hid)
    c = oracle_constraints(hh)
    c["holds"][0]["quote"] = "words that are not in the note"
    out = pipeline.build(hh, c, hh["note"])
    assert c["holds"][0]["symbol"] in out["constraints_used"]["holds"]
    assert any(f["type"] == "unverified_hold" for f in out["flags"])


def test_unquoted_budget_falls_back_to_policy():
    hid = next(h for h in IDS if (pipeline.household(h)["constraints"]["gain_budget"] or 0) > 5000 and pipeline.household(h)["taxable"])
    hh = pipeline.household(hid)
    c = oracle_constraints(hh)
    c["gain_budget_quote"] = "made up"
    out = pipeline.build(hh, c, hh["note"])
    assert out["constraints_used"]["gain_budget"] == 5000


def test_cover_note_numbers_must_come_from_the_proposal():
    hh = pipeline.household(IDS[0])
    p = pipeline.build(hh, oracle_constraints(hh), hh["note"])
    good = f"Sell {len(p['sells'])} lots for ${p['proceeds']:,.2f}, realizing ${p['realized_net_gain']:,.2f}."
    assert guard.check_summary(good, p) == []
    assert guard.check_summary(good + " Estimated tax is $4,321.99.", p) == ["$4,321.99"]


class FakeClient:
    """Answers like the model would if it read perfectly. Exercises the recording path without a key."""

    def __init__(self, hh):
        self.hh = hh
        self.messages = self

    def create(self, **kw):
        usage = SimpleNamespace(input_tokens=1000, output_tokens=200)
        props = ((kw.get("output_config") or {}).get("format") or {}).get("schema", {}).get("properties", {})
        tool = "submit_statement" if "positions" in props else "submit_constraints" if "holds" in props else None
        if tool == "submit_statement":
            keep = ("account_type", "statement_date", "total_value", "cash", "accrued_interest")
            reading = {k: self.hh[k] for k in keep}
            reading["tax_status"] = "taxable" if self.hh["taxable"] else "tax_deferred"
            reading["positions"] = [{k: p[k] for k in ("symbol", "description", "kind", "sleeve", "price", "quantity", "market_value")}
                                    | {"kind": "fund" if p["kind"] == "fund_c" else p["kind"],
                                       "lots": [{"cdsc_until": None} | lot for lot in p["lots"]]} for p in self.hh["positions"]]
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(reading))], usage=usage)
        if tool == "submit_constraints":
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(oracle_constraints(self.hh)))], usage=usage)
        p = json.loads(kw["messages"][0]["content"].split("Proposal JSON:\n", 1)[1])
        text = f"Sell {len(p['sells'])} lots for ${p['proceeds']:,.2f}."
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], usage=usage)


def test_recording_path_end_to_end():
    for hid in IDS[:6]:
        hh = pipeline.household(hid)
        rec = pipeline.record_live(FakeClient(hh), hid, "b")
        out = pipeline.finalize(json.loads(json.dumps(rec)))
        res = grade(hid, out)
        assert all(v in ("pass", "na") for v in res.values()), (hid, res)
        assert rec["cost_usd"] > 0
