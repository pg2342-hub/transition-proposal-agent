import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from golive_gate.cases import Case  # noqa: E402

import checks_ladder as CL  # noqa: E402
from ladder import build as lb  # noqa: E402
from ladder.parse import check_spec, rules_spec  # noqa: E402

REQS = [json.loads(line) for line in (ROOT / "data" / "ladder_requests.jsonl").read_text().splitlines()]


@pytest.fixture(autouse=True)
def fixture_data(monkeypatch):
    if not (lb.DATA / "securities.json").exists():
        monkeypatch.setattr(lb, "DATA", ROOT / "tests" / "fixtures" / "treasury")


def spec_from(e):
    return {"amount": e["amount"], "rungs": e["rungs"], "spacing_months": e["spacing_months"], "first_maturity": e["first_to"]}


def test_answer_key_ladders_pass_every_check():
    secs, curve = lb.load()
    for r in REQS:
        spec = spec_from(r["expected"]) | {"quote": r["request"]}
        out = {"spec": spec, "ladder": lb.build(spec, secs, curve)}
        case = Case(id=r["id"], input={}, expected=r["expected"])
        res = {c.id: c.run(case, out).result for c in CL.checks}
        assert all(v == "pass" for v in res.values()), (r["id"], res, out["ladder"]["problems"])
        assert check_spec(spec, r["request"]) == [], r["id"]


def test_price_at_coupon_yield_is_par():
    sec = {"maturity_date": "2031-11-30", "coupon": 4.5}
    assert abs(lb.price(sec, lb.date(2026, 11, 30), 4.5) - 100) < 0.05


def test_spec_with_an_amount_not_in_the_request_is_refused():
    r = REQS[0]
    spec = spec_from(r["expected"]) | {"amount": 275000, "quote": r["request"]}
    assert any("amount" in p for p in check_spec(spec, r["request"]))


def test_rules_baseline_misses_carve_outs():
    r = next(x for x in REQS if x["id"] == "LR-07")
    assert rules_spec(r["request"], "2026-11-30")["amount"] != r["expected"]["amount"]
