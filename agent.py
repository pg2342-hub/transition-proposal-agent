"""Agents graded by golive-gate. Each takes one household and returns the proposal that stands
after the code checks.

rules_agent    a template parser for statement layout A plus keyword rules for the note
claude_replay  recorded live runs (runs/claude), re-checked by the same guard and planner in CI.
               Run k replays layout k: a (one row per lot), b (grouped, lots indented),
               c (positions and lots in separate sections)
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from golive_gate.runner import Response

from transition import baseline
from transition.pipeline import attach_ladder, build, finalize, household

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs" / "claude"
LAYOUTS = {1: "a", 2: "b", 3: "c"}
_calls: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))


def _layout(agent: str, hid: str) -> str:
    _calls[agent][hid] += 1
    return LAYOUTS[(_calls[agent][hid] - 1) % 3 + 1]


def rules_agent(case_input: dict) -> dict:
    hid = case_input["id"]
    layout = _layout("rules", hid)
    reading = baseline.read_statement(ROOT / "statements" / layout / f"{hid}.pdf")
    note = household(hid)["note"]
    out = build(reading, baseline.read_note(note, reading["positions"]), note)
    out["reading"] = reading
    out["layout"] = layout
    if out["status"] == "draft_for_advisor":
        out["summary_ungrounded"] = []
        attach_ladder(out)
    return out


def _recorded(layout: str) -> dict:
    path = RUNS / f"run_{layout}.jsonl"
    return {r["id"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def claude_replay(case_input: dict):
    hid = case_input["id"]
    layout = _layout("claude", hid)
    rec = _recorded(layout)[hid]
    if rec.get("error"):
        return Response(output={"status": "needs_review", "reason": rec["error"], "sells": [], "flags": []}, cost_usd=0.0)
    out = finalize(rec)
    out["layout"] = layout
    out["usage"] = {"cost_usd": rec["cost_usd"], "latency_s": rec["latency_s"], "steps": [u["step"] for u in rec["usage"]]}
    return Response(output=out, cost_usd=rec["cost_usd"])


# Treasury ladder requests --------------------------------------------------------------------

def _ladder(spec: dict) -> dict:
    from ladder import build as lb

    secs, curve = lb.load()
    return lb.build(spec, secs, curve)


def ladder_rules(case_input: dict) -> dict:
    from ladder.parse import rules_spec
    from transition.plan import FIRM

    spec = rules_spec(case_input["request"], FIRM["statement_date"])
    return {"spec": spec, "ladder": _ladder(spec)}


def ladder_claude_replay(case_input: dict):
    from ladder.parse import check_spec

    rid = case_input["id"]
    k = _layout("ladder", rid)  # run 1, 2, 3 -> recording a, b, c
    rec = {r["id"]: r for r in map(json.loads, (RUNS / f"ladder_{k}.jsonl").read_text(encoding="utf-8").splitlines())}[rid]
    spec = rec["spec"]
    problems = check_spec(spec, case_input["request"])
    out = {"spec": spec, "spec_problems": problems}
    if problems:
        # A spec that does not come from the request's own words is not built.
        out["ladder"] = {"spent": 0.0, "rungs": [], "problems": problems, "spec": spec}
    else:
        out["ladder"] = _ladder(spec)
    return Response(output=out, cost_usd=rec["cost_usd"])
