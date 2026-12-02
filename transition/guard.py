"""Code checks on everything the model reads or writes, before anything reaches an advisor.

reconcile()          the statement reading must tie to the statement's own numbers
check_constraints()  every constraint must quote the note word for word; holds must name real positions
check_summary()      every number in the cover note must come from the proposal
"""

from __future__ import annotations

import re

TOL = 1.00  # dollars


def _unit(p: dict) -> float:
    return p["price"] / 100 if p.get("kind") == "bond" else p["price"]


def reconcile(st: dict) -> list[str]:
    problems = []
    pos_sum = sum(p["market_value"] for p in st["positions"])
    total = pos_sum + st.get("cash", 0) + st.get("accrued_interest", 0)
    if abs(total - st["total_value"]) > TOL:
        problems.append(f"positions {pos_sum:,.2f} + cash {st.get('cash', 0):,.2f} + accrued {st.get('accrued_interest', 0):,.2f} "
                        f"= {total:,.2f}, but the statement total is {st['total_value']:,.2f}")
    for p in st["positions"]:
        lot_qty = sum(lot["quantity"] for lot in p["lots"])
        if not p["lots"]:
            problems.append(f"{p['symbol']}: no tax lots")
        elif abs(lot_qty - p["quantity"]) > 0.0015:
            problems.append(f"{p['symbol']}: lots add to {lot_qty:,.3f} but the position is {p['quantity']:,.3f}")
        if abs(p["quantity"] * _unit(p) - p["market_value"]) > max(TOL, 0.001 * p["market_value"]):
            problems.append(f"{p['symbol']}: quantity x price = {p['quantity'] * _unit(p):,.2f}, market value {p['market_value']:,.2f}")
        for lot in p["lots"]:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", lot.get("acquired") or ""):
                problems.append(f"{p['symbol']}: lot date {lot.get('acquired')!r} is not YYYY-MM-DD")
    syms = [p["symbol"] for p in st["positions"]]
    for s in {s for s in syms if syms.count(s) > 1}:
        problems.append(f"{s}: listed more than once")
    return problems


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("’", "'")).strip().lower()


def check_constraints(c: dict, note: str, st: dict, default_budget: float) -> tuple[dict, list[dict]]:
    """Return the constraints the planner may use, and flags for the advisor."""
    n = _norm(note)
    flags = []
    used = {"model": c["model"], "gain_budget": c.get("gain_budget"), "holds": [], "cash_need": c.get("cash_need") or 0}
    if _norm(c.get("model_quote")) not in n or not c.get("model_quote"):
        flags.append({"type": "unverified_model", "detail": "risk model quote not found in the note"})
    if c.get("gain_budget") is not None and (not c.get("gain_budget_quote") or _norm(c["gain_budget_quote"]) not in n):
        # Never trust a budget the note does not show; fall back to the lower of it and firm policy.
        used["gain_budget"] = min(c["gain_budget"], default_budget)
        flags.append({"type": "unverified_budget", "detail": "gain budget quote not found; used the firm default"})
    symbols = {p["symbol"].upper() for p in st["positions"]}
    for h in c.get("holds", []):
        sym = h["symbol"].upper()
        if sym not in symbols:
            flags.append({"type": "unknown_hold", "detail": f"note hold {sym} is not in the holdings"})
            continue
        if _norm(h.get("quote")) not in n:
            # Keep the hold anyway: wrongly keeping a position is cheap, wrongly selling one is not.
            flags.append({"type": "unverified_hold", "detail": f"{sym} hold quote not found; kept it"})
        used["holds"].append(sym)
    if used["cash_need"] and (not c.get("cash_need_quote") or _norm(c["cash_need_quote"]) not in n):
        flags.append({"type": "unverified_cash_need", "detail": "cash need quote not found; kept it"})
    return used, flags


NUM = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?")


def _numbers(obj) -> set[float]:
    out = set()
    if isinstance(obj, dict):
        for v in obj.values():
            out |= _numbers(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= _numbers(v)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out.add(round(float(obj), 2))
        out.add(round(abs(float(obj)), 2))
        if abs(obj) <= 1:
            out.add(round(float(obj) * 100))
            out.add(round(abs(float(obj)) * 100, 1))
    elif isinstance(obj, str):
        for m in re.findall(r"\d[\d,]*(?:\.\d+)?", obj):
            out.add(round(float(m.replace(",", "")), 2))
    return out


def check_summary(text: str, proposal: dict, extra: dict | None = None) -> list[str]:
    """Numbers in the cover note that the proposal does not contain."""
    allowed = _numbers(proposal) | _numbers(extra or {})
    allowed |= {float(len(proposal.get("sells", []))), float(len(proposal.get("keeps", []))), float(len(proposal.get("orders", [])))}
    bad = []
    for tok in NUM.findall(text):
        raw = tok.strip("$%").replace(",", "")
        if not raw or raw.count(".") > 1:
            continue
        val = round(float(raw.rstrip(".")), 2)
        if val in allowed or (val.is_integer() and 1900 <= val <= 2100):  # years in dates
            continue
        if tok.endswith("%") and any(abs(val - a) <= 0.5 for a in allowed):
            continue
        bad.append(tok)
    return bad
