"""Turn a read statement and the advisor's constraints into a transition proposal.

This step is plain code on purpose: every gain, every dollar and every hold reason is computed
here, never by the model. The model's job is reading the statement and the note; this file
decides what those readings mean under the firm's policy.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FIRM = yaml.safe_load((ROOT / "data" / "firm" / "firm.yml").read_text(encoding="utf-8"))
SLEEVES = ["us_equity", "intl_equity", "fixed_income", "cash"]


def unit_price(pos: dict) -> float:
    """Bonds are quoted per 100 of face value; quantity is face value."""
    return pos["price"] / 100 if pos.get("kind") == "bond" else pos["price"]


def r2(x: float) -> float:
    return round(x + 1e-9, 2)


def lot_rows(statement: dict) -> list[dict]:
    asof = date.fromisoformat(statement["statement_date"])
    rows = []
    for pos in statement["positions"]:
        up = unit_price(pos)
        for lot in pos["lots"]:
            mv = r2(lot["quantity"] * up)
            basis = lot.get("cost_basis")
            acq = date.fromisoformat(lot["acquired"])
            rows.append({
                "symbol": pos["symbol"], "sleeve": pos["sleeve"], "kind": pos.get("kind"), "acquired": lot["acquired"],
                "quantity": lot["quantity"], "value": mv, "cost_basis": basis,
                "gain": None if basis is None else r2(mv - basis),
                "term": "short" if (asof - acq).days <= 365 else "long",
                "cdsc_until": lot.get("cdsc_until"),
            })
    return rows


def sleeve_weights(values: dict, total: float) -> dict:
    return {s: round(values.get(s, 0.0) / total, 4) if total else 0.0 for s in SLEEVES}


def propose(statement: dict, constraints: dict) -> dict:
    policy = FIRM["policy"]
    model = constraints.get("model") or "moderate"
    targets = FIRM["models"][model]
    status = statement.get("tax_status")
    if status not in ("taxable", "tax_deferred"):
        status = "tax_deferred" if "ira" in statement.get("account_type", "").lower().split() else "taxable"
    taxable = status == "taxable"
    budget = constraints.get("gain_budget")
    if budget is None:
        budget = policy["default_gain_budget"]
    holds = {h.upper() for h in constraints.get("holds") or []}
    cash_need = float(constraints.get("cash_need") or 0)
    asof = date.fromisoformat(statement["statement_date"])
    model_funds = set(FIRM["model_funds"].values())

    total = statement["total_value"]
    invested_total = total - statement.get("accrued_interest", 0.0)
    rows = lot_rows(statement)
    keep, sell_pool = [], []
    for row in rows:
        reason = None
        if row["symbol"] in holds:
            reason = "client asked to keep it"
        elif row["symbol"] in model_funds:
            reason = "already in the model; transfers in kind"
        elif row["cdsc_until"] and date.fromisoformat(row["cdsc_until"]) > asof and not policy["sell_inside_cdsc"]:
            reason = f"deferred sales charge until {row['cdsc_until']}"
        elif taxable and row["cost_basis"] is None and not policy["sell_unknown_basis_taxable"]:
            reason = "cost basis not reported; request it before selling"
        elif taxable and row["term"] == "short" and row["gain"] is not None and row["gain"] > 0 and not policy["realize_short_term_gains"]:
            reason = "short-term gain"
        elif row["value"] < policy["min_trade"]:
            reason = "below the minimum trade size"
        if reason:
            keep.append({**row, "reason": reason})
        else:
            sell_pool.append(row)

    sells, net_gain = [], 0.0
    if not taxable:
        sells = sell_pool
    else:
        # Losses first, then the gains that cost the least tax per dollar freed.
        sell_pool.sort(key=lambda r: (r["gain"] / r["value"] if r["value"] else 0, r["symbol"], r["acquired"]))
        for row in sell_pool:
            if row["gain"] <= 0 or net_gain + row["gain"] <= budget + 0.005:
                sells.append(row)
                net_gain += row["gain"]
            else:
                keep.append({**row, "reason": "over the gain budget"})
        net_gain = r2(net_gain)
    proceeds = r2(sum(s["value"] for s in sells))

    # After the sells: what each sleeve holds, then fill the gaps with model funds.
    kept_by_sleeve = {s: 0.0 for s in SLEEVES}
    for row in keep:
        kept_by_sleeve[row["sleeve"]] += row["value"]
    cash_available = r2(statement.get("cash", 0.0) + proceeds)
    cash_target = max(targets["cash"] * invested_total, cash_need)
    investable = max(0.0, cash_available - cash_target)
    gaps = {s: max(0.0, targets[s] * invested_total - kept_by_sleeve[s]) for s in ("us_equity", "intl_equity", "fixed_income")}
    gap_sum = sum(gaps.values())
    buys = {}
    for s, g in gaps.items():
        amt = r2(investable * g / gap_sum) if gap_sum else 0.0
        if amt >= policy["min_trade"]:
            buys[s] = amt
    fi = buys.pop("fixed_income", 0.0)
    ladder = r2(fi * FIRM["ladder_share"][model])
    orders = [{"fund": FIRM["model_funds"][s], "sleeve": s, "amount": a} for s, a in buys.items()]
    if fi - ladder >= policy["min_trade"]:
        orders.append({"fund": "BND", "sleeve": "fixed_income", "amount": r2(fi - ladder)})
    if ladder >= policy["min_trade"]:
        orders.append({"fund": "TREASURY LADDER", "sleeve": "fixed_income", "amount": ladder})
    cash_after = r2(cash_available - sum(o["amount"] for o in orders))

    before = {s: 0.0 for s in SLEEVES}
    for row in rows:
        before[row["sleeve"]] += row["value"]
    before["cash"] += statement.get("cash", 0.0)
    after = dict(kept_by_sleeve)
    for o in orders:
        after[o["sleeve"]] += o["amount"]
    after["cash"] += cash_after

    flags = []
    by_symbol: dict[str, float] = {}
    for row in keep:
        if row["kind"] == "stock":
            by_symbol[row["symbol"]] = by_symbol.get(row["symbol"], 0.0) + row["value"]
    for sym, v in sorted(by_symbol.items()):
        if v / invested_total > policy["concentration_flag"]:
            flags.append({"type": "concentration", "symbol": sym, "share": round(v / invested_total, 4)})
    if cash_available < cash_need:
        flags.append({"type": "cash_shortfall", "short_by": r2(cash_need - cash_available)})
    unknown = sorted({r["symbol"] for r in keep if r["reason"].startswith("cost basis")})
    if unknown:
        flags.append({"type": "request_basis", "symbols": unknown})

    return {
        "status": "draft_for_advisor",
        "model": model, "taxable": taxable, "gain_budget": budget if taxable else None,
        "sells": [{k: s[k] for k in ("symbol", "acquired", "quantity", "value", "gain", "term")} for s in sells],
        "keeps": [{k: r[k] for k in ("symbol", "acquired", "quantity", "value", "gain", "reason")} for r in keep],
        "orders": orders,
        "realized_net_gain": net_gain if taxable else 0.0,
        "proceeds": proceeds, "cash_after": cash_after, "cash_need": cash_need,
        "weights_before": sleeve_weights(before, invested_total),
        "weights_after": sleeve_weights(after, invested_total),
        "target": targets, "flags": flags,
    }
