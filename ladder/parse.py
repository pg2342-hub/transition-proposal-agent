"""Turn an advisor's ladder request into a spec, and check it against the request's own words."""

from __future__ import annotations

import re
import time

from transition.reader import MODEL, PRICE_IN, PRICE_OUT, _tool_input

TOOL = {
    "name": "submit_ladder_spec",
    "description": "Submit the Treasury ladder the advisor asked for.",
    "input_schema": {
        "type": "object",
        "properties": {
            "amount": {"type": "number", "description": "Dollars to put into the ladder itself, after any carve-outs the request names"},
            "rungs": {"type": "integer"},
            "spacing_months": {"type": "integer", "description": "Months between maturities: 12 annual, 6 semiannual, 3 quarterly"},
            "first_maturity": {"type": "string", "description": "YYYY-MM-DD target for the first maturity; use the last day of the month when only a month is given"},
            "quote": {"type": "string", "description": "The request's exact words this spec comes from"},
        },
        "required": ["amount", "rungs", "spacing_months", "first_maturity", "quote"],
    },
}

SYSTEM = ("You set up Treasury ladders for a wealth firm. Read the advisor's request and return the ladder spec. "
          "Today is {asof}. 'Next' month or year means the first one after today. If the request does not say when the "
          "first rung matures, put it one spacing interval after today.")


def parse(client, request: str, asof: str) -> tuple[dict, dict]:
    t0 = time.time()
    resp = client.messages.create(model=MODEL, max_tokens=1500, system=SYSTEM.format(asof=asof),
                                  messages=[{"role": "user", "content": request}],
                                  tools=[TOOL], tool_choice={"type": "tool", "name": "submit_ladder_spec"})
    u = resp.usage
    usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens, "latency_s": round(time.time() - t0, 2),
             "cost_usd": round(u.input_tokens * PRICE_IN + u.output_tokens * PRICE_OUT, 5)}
    return _tool_input(resp, "submit_ladder_spec"), usage


def amounts_in(text: str) -> set[float]:
    """Every dollar amount the request states, in the ways advisors write them."""
    out = set()
    for num, suffix in re.findall(r"\$?(\d[\d,]*(?:\.\d+)?)\s*(k|K|m|M|million|thousand)?\b", text):
        v = float(num.replace(",", ""))
        if suffix in ("k", "K", "thousand"):
            v *= 1000
        elif suffix in ("m", "M", "million"):
            v *= 1_000_000
        out.add(round(v, 2))
    return out


def check_spec(spec: dict, request: str) -> list[str]:
    problems = []
    stated = amounts_in(request)
    derived = stated | {round(a - b, 2) for a in stated for b in stated} | {round(a / 2, 2) for a in stated}
    if round(float(spec["amount"]), 2) not in derived:
        problems.append(f"amount {spec['amount']:,.2f} does not come from the request")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", spec.get("first_maturity", "")):
        problems.append("first maturity is not a date")
    if spec["spacing_months"] not in (1, 3, 6, 12):
        problems.append(f"spacing {spec['spacing_months']} months is not a ladder spacing")
    if spec["rungs"] < 2 or spec["rungs"] * spec["spacing_months"] > 360:
        problems.append(f"{spec['rungs']} rungs at {spec['spacing_months']} months is out of range")
    q = re.sub(r"\s+", " ", spec.get("quote", "")).strip().lower()
    if not q or q not in re.sub(r"\s+", " ", request).lower():
        problems.append("quote not found in the request")
    return problems


def rules_spec(request: str, asof: str) -> dict:
    """The keyword baseline: first dollar amount, 'N-year' means N annual rungs starting a year out."""
    from datetime import date

    from ladder.build import add_months

    amt = next(iter(sorted(amounts_in(request), reverse=True)), 0.0)
    m = re.search(r"(\d+)[- ]year", request)
    years = int(m.group(1)) if m else 5
    return {"amount": amt, "rungs": years, "spacing_months": 12,
            "first_maturity": add_months(date.fromisoformat(asof), 12).isoformat(), "quote": request}
