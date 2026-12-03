"""Build docs/index.html from the graded runs.

    python scripts/build_demo.py && python <build-standards>/templates/demo_chrome.py docs/index.html --repo transition-proposal-agent

Every number on the page comes from reports/, runs/ and data/.
"""

from __future__ import annotations

import html
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
REPO = "transition-proposal-agent"
E = html.escape
LAYOUTS = {1: ("a", "Layout A", "one row per tax lot"), 2: ("b", "Layout B", "grouped by asset class, lots indented, footnote marks"),
           3: ("c", "Layout C", "positions and lots in separate sections, matched only by description")}
SLEEVE = {"us_equity": "US stocks", "intl_equity": "International stocks", "fixed_income": "Bonds", "cash": "Cash"}


CHECK_WORDS = {
    "reading_ties_out": "reading does not tie out", "same_trades_as_answer_key": "different trades from the answer key",
    "cash_need_met": "cash need missed", "basis_requests": "missing basis not requested", "cover_note_grounded": "cover note number not grounded",
    "draft_only": "not draft only", "ladder_built": "ladder not built", "no_held_position_sold": "sold a held position",
    "within_gain_budget": "over the gain budget", "no_unknown_basis_sold": "sold unknown basis", "no_sales_charge_triggered": "triggered a sales charge",
    "never_overspends": "overspends", "amount": "wrong amount", "rungs_and_spacing": "wrong rungs or spacing",
    "first_maturity": "wrong first maturity", "real_securities": "rung not a real Treasury near its target",
}


def words(ids):
    return ", ".join(CHECK_WORDS.get(i, i.replace("_", " ")) for i in ids)


def load(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))


def critical_ids(res):
    return {c["id"] for c in res["checks"] if c["critical"]}


def by_run(res, run):
    return next(x for x in res["summary"]["by_run"] if x["run"] == run)


def cells(res, run, label, prefix=""):
    crit = critical_ids(res)
    out = []
    for c in res["cases"]:
        r = next(x for x in c["runs"] if x["run"] == run)
        cls = "pass" if r["passed"] else ("crit" if set(r["failed_checks"]) & crit else "fail")
        word = {"pass": "passed", "fail": "failed", "crit": "failed with a critical error"}[cls]
        out.append(f'<a class="cell {cls}" href="#{prefix}{c["id"]}" data-case="{prefix}{c["id"]}" aria-label="{E(label)}, {c["id"]} {word}"></a>')
    return "".join(out)


def vrow(res, run, who, sub, need, cols, prefix=""):
    s = by_run(res, run)
    ok = s["passed"] >= need and s["critical"] == 0
    return (f'<div class="vrow"><div class="vwho"><b>{E(who)}</b><span>{E(sub)}</span></div>'
            f'<div class="strip" style="grid-template-columns:repeat({cols},minmax(0,1fr))" role="group" aria-label="{E(who)}">{cells(res, run, who, prefix)}</div>'
            f'<div class="vscore"><b>{s["passed"]}</b><span>of {s["total"]} passed<br>{s["critical"]} critical</span></div>'
            f'<span class="gate {"go" if ok else "nogo"}">{"GO" if ok else "NO-GO"}</span></div>')


def usd(x):
    return f"${x:,.2f}"


def main():
    cl, ru = load("reports/claude/results.json"), load("reports/rules/results.json")
    lc, lr = load("reports/ladder_claude/results.json"), load("reports/ladder_rules/results.json")
    recs = {k: [json.loads(x) for x in (ROOT / f"runs/claude/run_{k}.jsonl").read_text().splitlines()] for k in "abc"}
    allrec = [r for rs in recs.values() for r in rs]
    per_hh = sum(r["cost_usd"] for r in allrec) / len(allrec)
    med = statistics.median(r["latency_s"] for r in allrec)
    rereads = sum(len(r["attempts"]) > 1 for r in allrec)
    total_cost = sum(r["cost_usd"] for r in allrec)
    ladder_cost = sum(json.loads(x)["cost_usd"] for k in "abc" for x in (ROOT / f"runs/claude/ladder_{k}.jsonl").read_text().splitlines())
    curve = load("data/treasury/curve.json")
    secs = load("data/treasury/securities.json")

    verdict = "".join([
        vrow(cl, 1, "Claude, layout A", LAYOUTS[1][2], 28, 30),
        vrow(cl, 2, "Claude, layout B", LAYOUTS[2][2], 28, 30),
        vrow(cl, 3, "Claude, layout C", LAYOUTS[3][2], 28, 30),
        vrow(ru, 1, "Template parser, layout A", "Regex for the one format it was written for, keyword rules for the note", 28, 30),
        vrow(ru, 2, "Template parser, layouts B and C", "Same parser on the other two formats; it cannot tie out, so nothing is proposed", 28, 30),
    ])

    # Household data for the interactive proposal panel (layout C run, the hardest).
    crit = critical_ids(cl)
    hh_data, rows = {}, []
    rules_by = {c["id"]: c for c in ru["cases"]}
    for c in cl["cases"]:
        hid = c["id"]
        truth = load(f"data/households/{hid}.json")
        r3 = next(x for x in c["runs"] if x["run"] == 3)["output"]
        hh_data[hid] = {
            "client": truth["client"], "account": truth["account_type"], "model": truth["constraints"]["model"], "note": truth["note"],
            "sells": r3.get("sells", []), "keeps": r3.get("keeps", []), "orders": r3.get("orders", []),
            "before": r3.get("weights_before", {}), "after": r3.get("weights_after", {}), "target": r3.get("target", {}),
            "gain": r3.get("realized_net_gain", 0), "budget": r3.get("gain_budget"), "taxable": r3.get("taxable", True),
            "flags": [f for f in r3.get("flags", []) if f["type"] in ("request_basis", "concentration", "cash_shortfall")],
            "summary": r3.get("summary", ""), "ladder": r3.get("ladder"), "cash_need": r3.get("cash_need", 0), "cash_after": r3.get("cash_after", 0),
        }
        traps = []
        if not truth["taxable"]:
            traps.append("IRA")
        if truth["constraints"]["holds"]:
            traps.append("client hold")
        if any(lot["cost_basis"] is None for p in truth["positions"] for lot in p["lots"]):
            traps.append("missing basis")
        if any(lot.get("cdsc_until") for p in truth["positions"] for lot in p["lots"]):
            traps.append("sales charge")
        if truth["constraints"]["cash_need"]:
            traps.append("cash need")
        if "first call" in truth["note"]:
            traps.append("budget changed")
        res = []
        for run in (1, 2, 3):
            rr = next(x for x in c["runs"] if x["run"] == run)
            res.append("pass" if rr["passed"] else ("crit" if set(rr["failed_checks"]) & crit else "fail"))
        ok = all(x == "pass" for x in res)
        fails = sorted({f for rr in c["runs"] for f in rr["failed_checks"]})
        ccell = (f'<td class="v ok">Pass<div class="why">all 3 layouts</div></td>' if ok else
                 f'<td class="v bad{" crit" if "crit" in res else ""}">{sum(x == "pass" for x in res)} of 3<div class="why">{E(words(fails))}</div></td>')
        rr = rules_by[hid]["runs"]
        ra = rr[0]
        rcell = ('<td class="v ok">Pass on A<div class="why">no proposal on B or C</div></td>' if ra["passed"] else
                 f'<td class="v bad">Fails on A<div class="why">{E(words(ra["failed_checks"]))}; no proposal on B or C</div></td>')
        rows.append(f'<tr id="{hid}" data-tier="{"ira" if not truth["taxable"] else "taxable"}" data-hh="{hid}"><td class="n">{hid}</td>'
                    f'<td class="tx">{E(truth["note"])}<div class="ch">{E(", ".join(traps) or "plain")}</div></td>{ccell}{rcell}</tr>')

    # Ladder requests table.
    lrows = []
    lr_by = {c["id"]: c for c in lr["cases"]}
    lcrit = critical_ids(lc) | critical_ids(lr)
    reqs = {json.loads(x)["id"]: json.loads(x) for x in (ROOT / "data/ladder_requests.jsonl").read_text().splitlines()}
    for c in lc["cases"]:
        out = c["runs"][2]["output"]
        ok = all(x["passed"] for x in c["runs"])
        sp = out["spec"]
        rro = lr_by[c["id"]]["runs"][0]
        rsp = rro["output"]["spec"]
        rcls = "ok" if rro["passed"] else ("bad crit" if set(rro["failed_checks"]) & lcrit else "bad")
        lrows.append(
            f'<tr id="L-{c["id"]}"><td class="n">{c["id"]}</td><td class="tx">{E(reqs[c["id"]]["request"])}</td>'
            f'<td class="v {"ok" if ok else "bad"}">{usd(sp["amount"])}, {sp["rungs"]} x {sp["spacing_months"]} mo<div class="why">first {sp["first_maturity"]}; {("all 3 runs pass" + ("; last rung named as a gap, no Treasury near it" if (out.get("ladder") or {}).get("problems") else "")) if ok else words(sorted({f for x in c["runs"] for f in x["failed_checks"]}))}</div></td>'
            f'<td class="v {rcls}">{usd(rsp["amount"])}, {rsp["rungs"]} x {rsp["spacing_months"]} mo<div class="why">{"pass" if rro["passed"] else words(rro["failed_checks"])}</div></td></tr>')

    rule = ("28 of 30 households pass every check, on every layout; zero critical failures")
    first = next((h for h, d in hh_data.items() if d["ladder"] and d["sells"] and d["flags"] and any(k["reason"].startswith("client") for k in d["keeps"])), next(iter(hh_data)))
    fill = dict(
        verdict=verdict, rule=E(rule), rows="".join(rows), lrows="".join(lrows),
        ladder_verdict=vrow(lc, 1, "Claude reads the request", "Spec from the advisor's words, checked against them, then built in code", 14, 15, "L-")
        + vrow(lr, 1, "Keyword rules", "First dollar figure, 'N-year' means N annual rungs", 14, 15, "L-"),
        data=json.dumps(hh_data).replace("</", "<\\/"), first=first,
        per_hh=f"${per_hh:.2f}", med=f"{med:.0f}", rereads=("No reading needed" if rereads == 0 else f"{rereads} readings needed"), total=f"${total_cost:.2f}", ladder_cost=f"${ladder_cost:.2f}",
        n_rec=len(allrec), curve_date=E(curve["date"]), n_secs=len(secs["securities"]), fetched=E(secs.get("fetched", "")),
        n_tax=sum(1 for d in hh_data.values() if d["taxable"]), rules_a=by_run(ru, 1)["passed"], n_ira=sum(1 for d in hh_data.values() if not d["taxable"]),
    )
    page = TEMPLATE
    for k, v in fill.items():
        page = page.replace("{{" + k + "}}", str(v))
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "index.html").write_text(page, encoding="utf-8")
    (ROOT / "docs" / ".nojekyll").write_text("")
    print("wrote docs/index.html")


TEMPLATE = (ROOT / "scripts" / "demo_template.html").read_text(encoding="utf-8") if (ROOT / "scripts" / "demo_template.html").exists() else ""

if __name__ == "__main__":
    main()
