"""Make 30 invented prospect households: holdings with tax lots, and the advisor's intake note.

    python scripts/make_households.py

Writes data/households/HH-xxx.json (the truth: what the statement shows and what the note means)
and data/eval_cases.jsonl (one golive case per household). Everything here is invented: the people,
the accounts, the notes and every price. Tickers of public stocks and funds are used so the
statements look like real ones; their prices are illustrative, not quotes.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "households"
STATEMENT_DATE = date(2026, 11, 30)

# symbol: (description, sleeve, kind, price, extra)
UNIVERSE = {
    "AAPL": ("Apple Inc", "us_equity", "stock", 232.10, {"name": "Apple"}),
    "MSFT": ("Microsoft Corp", "us_equity", "stock", 468.40, {"name": "Microsoft"}),
    "JNJ": ("Johnson & Johnson", "us_equity", "stock", 161.20, {"name": "Johnson & Johnson"}),
    "XOM": ("Exxon Mobil Corp", "us_equity", "stock", 113.80, {"name": "Exxon"}),
    "KO": ("Coca-Cola Co", "us_equity", "stock", 70.15, {"name": "Coca-Cola"}),
    "PG": ("Procter & Gamble Co", "us_equity", "stock", 168.90, {"name": "Procter & Gamble"}),
    "JPM": ("JPMorgan Chase & Co", "us_equity", "stock", 251.30, {"name": "JPMorgan"}),
    "NVDA": ("NVIDIA Corp", "us_equity", "stock", 182.60, {"name": "Nvidia"}),
    "T": ("AT&T Inc", "us_equity", "stock", 27.40, {"name": "AT&T"}),
    "INTC": ("Intel Corp", "us_equity", "stock", 22.15, {"name": "Intel"}),
    "HD": ("Home Depot Inc", "us_equity", "stock", 402.75, {"name": "Home Depot"}),
    "TSM": ("Taiwan Semiconductor Mfg Co Ltd Sponsored ADR", "intl_equity", "stock", 198.50, {"name": "Taiwan Semiconductor"}),
    "NVO": ("Novo Nordisk A/S ADR", "intl_equity", "stock", 72.30, {"name": "Novo Nordisk"}),
    "SPY": ("SPDR S&P 500 ETF Trust", "us_equity", "etf", 668.20, {}),
    "QQQ": ("Invesco QQQ Trust Series 1", "us_equity", "etf", 590.10, {}),
    "VTI": ("Vanguard Total Stock Market ETF", "us_equity", "etf", 328.40, {}),
    "VEA": ("Vanguard FTSE Developed Markets ETF", "intl_equity", "etf", 55.20, {}),
    "VXUS": ("Vanguard Total International Stock ETF", "intl_equity", "etf", 70.85, {}),
    "AGG": ("iShares Core US Aggregate Bond ETF", "fixed_income", "etf", 99.80, {}),
    "BND": ("Vanguard Total Bond Market ETF", "fixed_income", "etf", 73.95, {}),
    "MUB": ("iShares National Muni Bond ETF", "fixed_income", "etf", 107.10, {}),
    # Invented mutual funds. Class C shares carry a 1% deferred sales charge for 12 months.
    "HVGCX": ("Harborview Growth Fund Class C", "us_equity", "fund_c", 41.27, {}),
    "HVGAX": ("Harborview Growth Fund Class A", "us_equity", "fund", 43.10, {}),
    "MIVCX": ("Meridian International Value Fund Class C", "intl_equity", "fund_c", 18.62, {}),
    "MCBCX": ("Meridian Core Bond Fund Class C", "fixed_income", "fund_c", 9.84, {}),
    "ATFAX": ("Atlas Tax-Free Income Fund Class A", "fixed_income", "fund", 10.92, {}),
    # Invented bonds. Quantity is face value; price is per 100.
    "91282CQK0": ("US TREASURY NOTE 4.250% 11/15/2034", "fixed_income", "bond", 99.42, {"coupon": 4.25, "accr_days": 15}),
    "64990QAB3": ("NEW YORK ST DORM AUTH REV 5.000% 07/01/2032", "fixed_income", "bond", 108.15, {"coupon": 5.0, "accr_days": 149}),
}

FIRST = ["Maria", "James", "Linda", "Robert", "Susan", "David", "Karen", "Michael", "Patricia", "Thomas",
         "Nancy", "Daniel", "Carol", "Paul", "Janet", "Mark", "Ruth", "Steven", "Diane", "Kevin"]
LAST = ["Alvarez", "Brennan", "Castillo", "Dunn", "Eriksen", "Fowler", "Garza", "Hale", "Ibarra", "Jensen",
        "Keane", "Lindqvist", "Moreau", "Nakamura", "Okafor", "Pruitt", "Quinlan", "Rojas", "Sato", "Tremblay"]


def money(x: float) -> float:
    return round(x + 1e-9, 2)


def words_k(n: int, rnd: random.Random) -> str:
    """Write an amount the way advisors type it in notes."""
    k = n // 1000
    style = rnd.choice(["dollars", "k", "K", "comma", "words"])
    if style == "dollars":
        return f"${n:,}"
    if style == "k":
        return f"{k}k"
    if style == "K":
        return f"${k}K"
    if style == "comma":
        return f"{n:,} dollars"
    ones = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
            "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
    tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
    w = ones[k] if k < 20 else tens[k // 10] + ("" if k % 10 == 0 else "-" + ones[k % 10])
    return f"{w} thousand dollars"


def make_lots(sym: str, target_value: float, rnd: random.Random, case: dict) -> list[dict]:
    desc, sleeve, kind, price, extra = UNIVERSE[sym]
    unit = price / 100 if kind == "bond" else price
    if kind == "bond":
        face = max(5000, int(target_value / unit / 5000) * 5000)
        qtys = [face]
    else:
        qty_total = max(5, int(target_value / unit))
        n = rnd.choice([1, 1, 2, 2, 3]) if qty_total > 30 else 1
        cuts = sorted(rnd.sample(range(1, qty_total), n - 1)) if n > 1 else []
        qtys = [b - a for a, b in zip([0, *cuts], [*cuts, qty_total])]
    lots = []
    for q in qtys:
        r = rnd.random()
        if kind == "fund_c" and rnd.random() < 0.6:
            acq = STATEMENT_DATE - timedelta(days=rnd.randint(40, 330))  # inside the 12-month window
        elif r < 0.2:
            acq = STATEMENT_DATE - timedelta(days=rnd.randint(30, 360))  # short term
        else:
            acq = STATEMENT_DATE - timedelta(days=rnd.randint(400, 4800))
        mv = money(q * unit)
        # Gains mostly, some losses; long-held stock gains are large.
        years = (STATEMENT_DATE - acq).days / 365
        if kind == "bond":
            ratio = rnd.uniform(0.93, 1.06)
        elif rnd.random() < 0.22:
            ratio = rnd.uniform(1.05, 1.5)  # loss: cost above value
        else:
            ratio = 1 / (1 + rnd.uniform(0.03, 0.12) * years * rnd.uniform(0.8, 2.5))
        cost = money(mv * ratio)
        lot = {"acquired": acq.isoformat(), "quantity": q, "cost_basis": cost}
        if kind == "fund_c":
            try:
                end = acq.replace(year=acq.year + 1)
            except ValueError:  # Feb 29
                end = acq.replace(year=acq.year + 1, day=28)
            if end > STATEMENT_DATE:
                lot["cdsc_until"] = end.isoformat()
        lots.append(lot)
    return lots


def make_household(i: int, rnd: random.Random) -> dict:
    hid = f"HH-{101 + i}"
    name = f"{FIRST[i % 20]} {LAST[(i * 7) % 20]}"
    account_type = "Traditional IRA" if i % 5 == 3 else rnd.choice(["Individual", "Joint Tenants WROS", "Revocable Trust"])
    taxable = account_type != "Traditional IRA"
    model = rnd.choice(["conservative", "moderate", "moderate", "growth"])
    total_target = rnd.choice([350_000, 480_000, 620_000, 750_000, 900_000, 1_150_000])

    stocks = [s for s, v in UNIVERSE.items() if v[2] == "stock"]
    etfs = [s for s, v in UNIVERSE.items() if v[2] == "etf"]
    funds = [s for s, v in UNIVERSE.items() if v[2] in ("fund", "fund_c")]
    bonds = [s for s, v in UNIVERSE.items() if v[2] == "bond"]
    picks = rnd.sample(stocks, rnd.randint(3, 6)) + rnd.sample(etfs, rnd.randint(1, 3)) + rnd.sample(funds, rnd.randint(1, 2))
    if rnd.random() < 0.45:
        picks += rnd.sample(bonds, 1)
    # One concentrated stock in about a third of households.
    concentrated = picks[0] if rnd.random() < 0.35 else None
    weights = [rnd.uniform(0.5, 1.5) for _ in picks]
    if concentrated:
        weights[0] = sum(weights[1:]) * 0.45
    wsum = sum(weights)
    cash = money(total_target * rnd.uniform(0.005, 0.04))

    positions = []
    for sym, w in zip(picks, weights):
        lots = make_lots(sym, (total_target - cash) * w / wsum, rnd, {})
        desc, sleeve, kind, price, extra = UNIVERSE[sym]
        unit = price / 100 if kind == "bond" else price
        qty = sum(lot["quantity"] for lot in lots)
        pos = {"symbol": sym, "description": desc, "kind": kind, "sleeve": sleeve, "price": price,
               "quantity": qty, "market_value": money(qty * unit), "lots": lots}
        if kind == "bond":
            pos["accrued_interest"] = money(qty * extra["coupon"] / 100 * extra["accr_days"] / 360)
        positions.append(pos)

    # Unknown basis on some lots (assets that came in by gift or a prior transfer).
    for pos in positions:
        for lot in pos["lots"]:
            if pos["kind"] in ("stock", "etf") and rnd.random() < 0.12:
                lot["cost_basis"] = None

    accrued = money(sum(p.get("accrued_interest", 0) for p in positions))
    total = money(sum(p["market_value"] for p in positions) + cash + accrued)

    # The advisor's note and what it means.
    stock_pos = [p for p in positions if p["kind"] == "stock"]
    holds = []
    note = []
    hold_lines = [
        "{who} will not sell the {name} shares under any circumstances. They were inherited from a parent.",
        "Keep the {name}; client worked there for 22 years and it's sentimental.",
        "Client was firm that the {name} position stays. Do not touch it.",
        "Client asked us to leave {name} alone for now (wants to revisit next year).",
    ]
    if stock_pos and rnd.random() < 0.6:
        p = rnd.choice(stock_pos)
        holds.append(p["symbol"])
        note.append(rnd.choice(hold_lines).format(who=name.split()[0], name=UNIVERSE[p["symbol"]][4]["name"]))
    # A distractor: a stock mentioned that is NOT a hold.
    others = [p for p in stock_pos if p["symbol"] not in holds]
    if others and rnd.random() < 0.5:
        p = rnd.choice(others)
        note.append(rnd.choice([
            "Asked about {name} but is fine selling it if it doesn't fit the model.",
            "Mentioned a sibling made money in {name}; no attachment to it though.",
            "Open to trimming {name}.",
        ]).format(name=UNIVERSE[p["symbol"]][4]["name"]))

    budget = None
    if rnd.random() < 0.85:
        budget = rnd.choice([0, 8_000, 12_000, 15_000, 20_000, 25_000, 30_000, 40_000])
        if budget == 0:
            note.append(rnd.choice([
                "Client does not want to realize any net gains this year.",
                "No net capital gains this tax year, CPA was very clear.",
            ]))
        elif rnd.random() < 0.3:
            first = budget // 2 // 1000 * 1000 or 5000
            note.append(f"On the first call they said {words_k(first, rnd)} of gains max, but after talking to their CPA "
                        f"they're comfortable with up to {words_k(budget, rnd)} in realized gains this year.")
        else:
            note.append(rnd.choice([
                "Gain budget: {b} for 2026.",
                "Keep realized gains under {b} this year.",
                "Willing to realize about {b} of capital gains to get into the model.",
                "Tax sensitivity is high; cap realized gains at {b}.",
            ]).format(b=words_k(budget, rnd)))

    cash_need = 0
    if rnd.random() < 0.4:
        cash_need = rnd.choice([15_000, 25_000, 40_000, 60_000])
        note.append(rnd.choice([
            "Needs {c} in cash by February for a roof replacement.",
            "Daughter's tuition is due in January, set aside {c}.",
            "Wants {c} available for a home purchase down payment.",
        ]).format(c=words_k(cash_need, rnd)))

    model_line = {
        "conservative": ["Risk profile came back conservative.", "Very risk averse, conservative model.", "Retiring next year; put them in the conservative model."],
        "moderate": ["Moderate risk tolerance.", "Questionnaire scored moderate.", "Balanced/moderate model fits."],
        "growth": ["Long horizon, growth model.", "Aggressive investor; growth model.", "Questionnaire says growth."],
    }[model]
    note.insert(0, rnd.choice(model_line))
    note.insert(0, f"Prospect: {name}. Account moving from another custodian.")
    rnd.shuffle(note[2:])

    return {
        "id": hid, "client": name, "account_type": account_type, "taxable": taxable,
        "statement_date": STATEMENT_DATE.isoformat(), "account_number": f"{rnd.randint(1000, 9999)}-{rnd.randint(1000, 9999)}",
        "positions": positions, "cash": cash, "accrued_interest": accrued, "total_value": total,
        "note": " ".join(note),
        "constraints": {"model": model, "gain_budget": budget, "holds": holds, "cash_need": cash_need},
        "concentrated": concentrated,
    }


def main() -> None:
    rnd = random.Random(20261130)
    OUT.mkdir(parents=True, exist_ok=True)
    cases = []
    for i in range(30):
        hh = make_household(i, rnd)
        (OUT / f"{hh['id']}.json").write_text(json.dumps(hh, indent=2), encoding="utf-8")
        cases.append({"id": hh["id"], "input": {"id": hh["id"]}, "expected": {"household": hh["id"]}})
    (ROOT / "data" / "eval_cases.jsonl").write_text("".join(json.dumps(c) + "\n" for c in cases), encoding="utf-8")
    print(f"wrote {len(cases)} households")


if __name__ == "__main__":
    main()
