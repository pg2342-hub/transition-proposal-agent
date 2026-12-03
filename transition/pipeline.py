"""One household, end to end: read the statement, read the note, plan, write the cover note.

record_live() calls the model and keeps everything it returned. finalize() turns a recording into
the proposal an advisor sees, re-running every code check, so CI can grade recorded runs without
an API key and a check change re-grades old runs.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from transition import guard, plan, reader

ROOT = Path(__file__).resolve().parent.parent


def household(hid: str) -> dict:
    return json.loads((ROOT / "data" / "households" / f"{hid}.json").read_text(encoding="utf-8"))


def statement_pdf(hid: str, layout: str) -> bytes:
    return (ROOT / "statements" / layout / f"{hid}.pdf").read_bytes()


def record_live(client, hid: str, layout: str) -> dict:
    hh = household(hid)
    usage = []
    reading, u = reader.read_statement(client, statement_pdf(hid, layout))
    usage.append({"step": "read_statement", **u})
    attempts = [reading]
    problems = guard.reconcile(reading)
    if problems:
        reading, u = reader.read_statement(client, statement_pdf(hid, layout), "\n".join(problems), reading)
        usage.append({"step": "reread_statement", **u})
        attempts.append(reading)
    constraints, u = reader.read_note(client, hh["note"], reading["positions"])
    usage.append({"step": "read_note", **u})
    proposal = build(reading, constraints, hh["note"])
    summary = ""
    if proposal["status"] == "draft_for_advisor":
        summary, u = reader.write_summary(client, proposal, hh["client"])
        usage.append({"step": "write_summary", **u})
    return {"id": hid, "layout": layout, "attempts": attempts, "constraints": constraints, "summary": summary,
            "usage": usage, "cost_usd": round(sum(x["cost_usd"] for x in usage), 5),
            "latency_s": round(sum(x["latency_s"] for x in usage), 2)}


def build(reading: dict, constraints: dict, note: str) -> dict:
    problems = guard.reconcile(reading)
    if problems:
        return {"status": "needs_review", "reason": "statement reading does not tie out", "problems": problems,
                "sells": [], "keeps": [], "orders": [], "flags": [], "summary": ""}
    used, flags = guard.check_constraints(constraints, note, reading, plan.FIRM["policy"]["default_gain_budget"])
    proposal = plan.propose(reading, used)
    proposal["flags"] = flags + proposal["flags"]
    proposal["constraints_used"] = used
    return proposal


def attach_ladder(proposal: dict) -> None:
    """Fill the model's Treasury sleeve with real securities when the Treasury data is present."""
    from datetime import date

    from ladder import build as lb

    order = next((o for o in proposal.get("orders", []) if o["fund"] == "TREASURY LADDER"), None)
    if not order or not (lb.DATA / "securities.json").exists():
        return
    secs, curve = lb.load()
    spec = lb.default_spec(order["amount"], proposal["model"], date.fromisoformat(curve["date"]))
    if spec:
        proposal["ladder"] = lb.build(spec, secs, curve)


def template_summary(p: dict) -> str:
    keeps = sorted({k["symbol"] for k in p["keeps"]})
    return (f"Sell {len(p['sells'])} lots for ${p['proceeds']:,.2f}, realizing ${p['realized_net_gain']:,.2f} of net gains. "
            f"Keep {', '.join(keeps) if keeps else 'nothing'} for the reasons listed. Review the flags before approving.")


def plain(text: str) -> str:
    """Display cleanup only: drop a bold title line and markdown bold; numbers are untouched."""
    text = re.sub(r"^\s*\*\*[^*\n]+\*\*\s*\n+", "", text or "")
    return text.replace("**", "").strip()


def finalize(rec: dict) -> dict:
    hh = household(rec["id"])
    proposal = build(rec["attempts"][-1], rec["constraints"], hh["note"])
    if proposal["status"] == "draft_for_advisor":
        bad = guard.check_summary(rec.get("summary", ""), proposal)
        if bad or not rec.get("summary"):
            proposal["summary"] = template_summary(proposal)
            proposal["flags"].append({"type": "summary_replaced", "detail": f"ungrounded numbers {bad}"})
        else:
            proposal["summary"] = plain(rec["summary"])
        proposal["summary_ungrounded"] = bad
    attach_ladder(proposal)
    proposal["reading"] = rec["attempts"][-1]
    proposal["rereads"] = len(rec["attempts"]) - 1
    return proposal
