"""Fetch the public Treasury data the ladder builder uses. Runs in GitHub Actions.

    python scripts/fetch_treasury.py

data/treasury/securities.json  fixed-coupon Treasury notes and bonds maturing 2027-2037, from the
                               Treasury's auction records (FiscalData, auctions_query)
data/treasury/curve.json       the daily Treasury par yield curve on the statement date (home.treasury.gov)
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "treasury"
ASOF = date(2026, 11, 30)
AUCTIONS = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/auctions_query"
            "?fields=cusip,security_type,security_term,auction_date,issue_date,maturity_date,int_rate,reopening,"
            "floating_rate,inflation_index_security"
            "&filter=security_type:in:(Note,Bond),maturity_date:gte:2027-01-01,maturity_date:lte:2037-12-31"
            "&sort=maturity_date&page[size]=10000")
BASE = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
CURVES = (BASE + "{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv",
          BASE + "all/{month}?type=daily_treasury_yield_curve&field_tdr_date_value_month={month}&page&_format=csv",
          BASE + "{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}")
# The 11/30/2026 row as published on home.treasury.gov, used only if the site refuses the runner.
SNAPSHOT = ROOT / "data" / "treasury_snapshot" / "par_yield_curve_2026-11.csv"


def get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "transition-proposal-agent (public data fetch)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def securities() -> list[dict]:
    rows = json.loads(get(AUCTIONS))["data"]
    by_cusip: dict[str, dict] = {}
    for r in rows:
        if r.get("floating_rate") == "Yes" or r.get("inflation_index_security") == "Yes":
            continue
        coupon = r.get("int_rate")
        coupon = None if coupon in (None, "null", "") else float(coupon)
        if r["issue_date"] > ASOF.isoformat() or coupon is None:
            continue  # not issued by the as-of date, or results not out yet
        s = by_cusip.setdefault(r["cusip"], {"cusip": r["cusip"], "type": r["security_type"], "term": r["security_term"],
                                             "issue_date": r["issue_date"], "maturity_date": r["maturity_date"],
                                             "coupon": coupon, "auctions": 0})
        s["auctions"] += 1
        s["issue_date"] = min(s["issue_date"], r["issue_date"])
    return sorted(by_cusip.values(), key=lambda s: (s["maturity_date"], s["cusip"]))


def curve() -> dict:
    text, source = None, "U.S. Treasury daily par yield curve rates"
    for url in CURVES:
        try:
            text = get(url.format(year=ASOF.year, month=ASOF.strftime("%Y%m"))).decode("utf-8-sig")
            break
        except Exception as e:  # noqa: BLE001
            print(f"curve fetch failed ({e}); trying the next form")
    if text is None:
        text, source = SNAPSHOT.read_text(encoding="utf-8"), source + " (published 11/30/2026 row, saved copy)"
    rows = list(csv.DictReader(io.StringIO(text)))
    dated = [(datetime.strptime(r["Date"], "%m/%d/%Y").date(), r) for r in rows]
    d, row = max((x for x in dated if x[0] <= ASOF), key=lambda x: x[0])
    yields = {k: (float(v) if v not in ("", "N/A") else None) for k, v in row.items() if k != "Date"}
    return {"date": d.isoformat(), "yields": yields, "source": source}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fetched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    secs = securities()
    (OUT / "securities.json").write_text(json.dumps({"fetched": fetched, "source": "FiscalData auctions_query",
                                                     "securities": secs}, indent=1), encoding="utf-8")
    c = curve()
    c["fetched"] = fetched
    (OUT / "curve.json").write_text(json.dumps(c, indent=1), encoding="utf-8")
    print(f"{len(secs)} notes and bonds; curve on {c['date']}")


if __name__ == "__main__":
    main()
