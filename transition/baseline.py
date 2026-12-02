"""The rules baseline: a template parser for one statement layout plus keyword rules for the note.

This is what a transition team typically builds first: it works on the custodian format it was
written for and on notes phrased the expected way. It uses the same guard and planner as the
model path, so the difference in results comes only from reading.
"""

from __future__ import annotations

import re
from datetime import datetime

import pdfplumber

from transition.plan import FIRM

# The security master a rules team maintains: symbol -> (kind, sleeve, name used in notes).
MASTER = {
    "AAPL": ("stock", "us_equity", "apple"), "MSFT": ("stock", "us_equity", "microsoft"),
    "JNJ": ("stock", "us_equity", "johnson & johnson"), "XOM": ("stock", "us_equity", "exxon"),
    "KO": ("stock", "us_equity", "coca-cola"), "PG": ("stock", "us_equity", "procter & gamble"),
    "JPM": ("stock", "us_equity", "jpmorgan"), "NVDA": ("stock", "us_equity", "nvidia"),
    "T": ("stock", "us_equity", "at&t"), "INTC": ("stock", "us_equity", "intel"),
    "HD": ("stock", "us_equity", "home depot"), "TSM": ("stock", "intl_equity", "taiwan semiconductor"),
    "NVO": ("stock", "intl_equity", "novo nordisk"), "SPY": ("etf", "us_equity", None), "QQQ": ("etf", "us_equity", None),
    "VTI": ("etf", "us_equity", None), "VEA": ("etf", "intl_equity", None), "VXUS": ("etf", "intl_equity", None),
    "AGG": ("etf", "fixed_income", None), "BND": ("etf", "fixed_income", None), "MUB": ("etf", "fixed_income", None),
    "HVGCX": ("fund", "us_equity", None), "HVGAX": ("fund", "us_equity", None), "MIVCX": ("fund", "intl_equity", None),
    "MCBCX": ("fund", "fixed_income", None), "ATFAX": ("fund", "fixed_income", None),
}

ROW = re.compile(r"^(\S+) (.+?) (\d\d/\d\d/\d{4}) ([\d,]+(?:\.\d+)?) ([\d,]+\.\d+) \$([\d,]+\.\d\d) (N/A|\$[\d,]+\.\d\d)")


def _num(s: str) -> float:
    return float(s.replace("$", "").replace(",", ""))


def _iso(mdy: str) -> str:
    return datetime.strptime(mdy, "%m/%d/%Y").date().isoformat()


def read_statement(path) -> dict:
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    st = {"account_type": "", "statement_date": FIRM["statement_date"], "total_value": 0.0, "cash": 0.0,
          "accrued_interest": 0.0, "positions": []}
    m = re.search(r"Account type: (.+?) Statement period", text)
    if m:
        st["account_type"] = m.group(1).strip()
    for label, key in (("Cash and sweep", "cash"), ("Accrued interest", "accrued_interest"), ("Total Account Value", "total_value")):
        m = re.search(label + r" \$([\d,]+\.\d\d)", text)
        if m:
            st[key] = _num(m.group(1))
    # Join a wrapped description back onto its row.
    lines = []
    for line in text.splitlines():
        if lines and ROW.match(lines[-1]) and not ROW.match(line) and not re.match(r"(Cash and sweep|Accrued interest|Total Account Value|Bond quantities)", line):
            lines[-1] += " " + line
        else:
            lines.append(line)
    by_sym: dict[str, dict] = {}
    for line in lines:
        m = ROW.match(line)
        if not m:
            continue
        sym, desc, acq, q, price, mv, basis = m.groups()
        kind, sleeve, _ = MASTER.get(sym, ("bond" if re.fullmatch(r"[0-9A-Z]{9}", sym) else "stock",
                                           "fixed_income" if re.fullmatch(r"[0-9A-Z]{9}", sym) else "us_equity", None))
        pos = by_sym.setdefault(sym, {"symbol": sym, "description": desc, "kind": kind, "sleeve": sleeve,
                                      "price": _num(price), "quantity": 0.0, "market_value": 0.0, "lots": []})
        cd = re.search(r"CDSC.*?until (\d\d/\d\d/\d{4})", line)
        pos["lots"].append({"acquired": _iso(acq), "quantity": _num(q), "cost_basis": None if basis == "N/A" else _num(basis),
                            "cdsc_until": _iso(cd.group(1)) if cd else None})
        pos["quantity"] = round(pos["quantity"] + _num(q), 3)
        pos["market_value"] = round(pos["market_value"] + _num(mv), 2)
    st["positions"] = list(by_sym.values())
    return st


AMOUNT = re.compile(r"\$?(\d[\d,]*)(k|K)?\b")


def _amount(sentence: str) -> float | None:
    m = AMOUNT.search(sentence)
    if not m:
        return None
    v = _num(m.group(1))
    return v * 1000 if m.group(2) else v


def read_note(note: str, positions: list[dict]) -> dict:
    sentences = re.split(r"(?<=[.!?])\s+", note)
    low = note.lower()
    model = "moderate"
    if any(w in low for w in ("conservative", "risk averse")):
        model = "conservative"
    elif any(w in low for w in ("growth", "aggressive")):
        model = "growth"
    model_quote = next((s for s in sentences if any(w in s.lower() for w in ("conservative", "risk averse", "growth", "aggressive", "moderate", "balanced"))), "")
    budget, budget_quote = None, None
    for s in sentences:
        if "gain" in s.lower():
            budget_quote = s
            if "no net" in s.lower() or "any net" in s.lower():
                budget = 0
            else:
                budget = _amount(s)
            break
    cash_need, cash_quote = 0, None
    for s in sentences:
        if any(w in s.lower() for w in ("tuition", "cash", "down payment", "set aside")):
            cash_need, cash_quote = _amount(s) or 0, s
            break
    holds = []
    for s in sentences:
        sl = s.lower()
        if any(w in sl for w in ("keep", "stays", "leave", "not sell", "won't sell")):
            for p in positions:
                name = MASTER.get(p["symbol"], (None, None, None))[2]
                if name and name in sl:
                    holds.append({"symbol": p["symbol"], "quote": s})
    return {"model": model, "model_quote": model_quote, "gain_budget": budget, "gain_budget_quote": budget_quote,
            "holds": holds, "cash_need": cash_need, "cash_need_quote": cash_quote}
