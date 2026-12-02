"""Build a Treasury ladder from real, outstanding Treasury securities.

The securities come from the Treasury's public auction records (scripts/fetch_treasury.py);
prices are indicative, computed from the Treasury par yield curve on the as-of date, not dealer
quotes. Everything here is plain code: the model only turns an advisor's sentence into a spec.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "treasury"

# Curve column -> years to maturity.
TENORS = {"1 Mo": 1 / 12, "2 Mo": 2 / 12, "3 Mo": 0.25, "4 Mo": 4 / 12, "6 Mo": 0.5, "1 Yr": 1, "2 Yr": 2, "3 Yr": 3,
          "5 Yr": 5, "7 Yr": 7, "10 Yr": 10, "20 Yr": 20, "30 Yr": 30}


def load() -> tuple[list[dict], dict]:
    secs = json.loads((DATA / "securities.json").read_text(encoding="utf-8"))
    curve = json.loads((DATA / "curve.json").read_text(encoding="utf-8"))
    return secs["securities"], curve


def curve_yield(curve: dict, years: float) -> float:
    pts = sorted((TENORS[k], v) for k, v in curve["yields"].items() if k in TENORS and v is not None)
    if years <= pts[0][0]:
        return pts[0][1]
    for (t0, y0), (t1, y1) in zip(pts, pts[1:]):
        if t0 <= years <= t1:
            return y0 + (y1 - y0) * (years - t0) / (t1 - t0)
    return pts[-1][1]


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise ValueError(d)


def price(sec: dict, asof: date, ytm_pct: float) -> float:
    """Clean price per 100 for a semiannual coupon note or bond, or a discount bill, at a yield."""
    mat = date.fromisoformat(sec["maturity_date"])
    years = (mat - asof).days / 365.25
    y = ytm_pct / 100
    c = (sec.get("coupon") or 0) / 100
    if c == 0:
        return 100 / (1 + y * years) if years <= 1 else 100 / (1 + y / 2) ** (2 * years)
    # Coupon dates step back from maturity every six months.
    flows, d = [], mat
    while d > asof:
        flows.append(d)
        d = add_months(d, -6)
    prev = d
    pv = 0.0
    for when in flows:
        n = (when - asof).days / 182.625
        pv += (100 * c / 2) / (1 + y / 2) ** n
    pv += 100 / (1 + y / 2) ** ((mat - asof).days / 182.625)
    accrued = 100 * c / 2 * (asof - prev).days / max(1, (flows[-1] - prev).days)
    return round(pv - accrued, 4)


def pick(secs: list[dict], target: date, asof: date, window_days: int = 75) -> dict | None:
    """The outstanding note or bond maturing closest to the target date, within the window."""
    best = None
    for s in secs:
        if s["type"] not in ("Note", "Bond"):
            continue
        mat = date.fromisoformat(s["maturity_date"])
        if mat <= asof or abs((mat - target).days) > window_days:
            continue
        key = (abs((mat - target).days), -(s.get("coupon") or 0), s["cusip"])
        if best is None or key < best[0]:
            best = (key, s)
    return best[1] if best else None


def build(spec: dict, secs: list[dict], curve: dict) -> dict:
    """spec: amount, rungs, spacing_months, first_maturity (YYYY-MM-DD)."""
    asof = date.fromisoformat(curve["date"])
    amount, rungs = float(spec["amount"]), int(spec["rungs"])
    per_rung = amount / rungs
    first = date.fromisoformat(spec["first_maturity"])
    rows, problems = [], []
    for i in range(rungs):
        target = add_months(first, i * int(spec["spacing_months"]))
        sec = pick(secs, target, asof)
        if sec is None:
            problems.append(f"no outstanding note or bond within 75 days of {target.isoformat()}")
            continue
        mat = date.fromisoformat(sec["maturity_date"])
        ytm = round(curve_yield(curve, (mat - asof).days / 365.25), 3)
        px = price(sec, asof, ytm)
        face = int(per_rung / (px / 100) // 1000 * 1000)
        cost = round(face * px / 100, 2)
        rows.append({"target": target.isoformat(), "cusip": sec["cusip"], "type": sec["type"], "term": sec.get("term"),
                     "coupon": sec.get("coupon"), "maturity_date": sec["maturity_date"], "indicative_yield": ytm,
                     "indicative_price": round(px, 3), "face": face, "cost": cost,
                     "annual_income": round(face * (sec.get("coupon") or 0) / 100, 2)})
    spent = round(sum(r["cost"] for r in rows), 2)
    return {"asof": asof.isoformat(), "curve_date": curve["date"], "spec": spec, "rungs": rows, "spent": spent,
            "left_in_cash": round(amount - spent, 2), "annual_income": round(sum(r["annual_income"] for r in rows), 2),
            "problems": problems}


def default_spec(amount: float, model: str, asof: date) -> dict | None:
    """The firm's default ladder for a model's Treasury sleeve: annual rungs, first one about a year out."""
    rungs = {"conservative": 5, "moderate": 3}.get(model)
    if not rungs or amount < 1000 * rungs:
        return None
    return {"amount": round(amount, 2), "rungs": rungs, "spacing_months": 12, "first_maturity": add_months(asof, 12).isoformat()}


def check(ladder: dict) -> list[str]:
    """Code checks every ladder must pass."""
    out = []
    spec = ladder["spec"]
    if ladder["spent"] > float(spec["amount"]) + 0.01:
        out.append(f"spends {ladder['spent']:,.2f} of {float(spec['amount']):,.2f}")
    if len(ladder["rungs"]) != int(spec["rungs"]):
        out.append(f"{len(ladder['rungs'])} rungs built of {spec['rungs']}")
    mats = [r["maturity_date"] for r in ladder["rungs"]]
    if mats != sorted(mats) or len(set(mats)) != len(mats):
        out.append("rung maturities are not strictly increasing")
    for r in ladder["rungs"]:
        if abs((date.fromisoformat(r["maturity_date"]) - date.fromisoformat(r["target"])).days) > 75:
            out.append(f"{r['cusip']} matures more than 75 days from its target")
    return out + ladder["problems"]

