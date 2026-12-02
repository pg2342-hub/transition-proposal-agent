"""Render each household's holdings as a brokerage statement PDF in three layouts.

    python scripts/render_statements.py

statements/a/HH-xxx.pdf  one row per tax lot, everything on one table
statements/b/HH-xxx.pdf  summary page first, holdings grouped by asset class with lots indented
                         under each position, losses in parentheses, footnote marks for missing
                         basis and the deferred sales charge
statements/c/HH-xxx.pdf  positions and tax lots in separate sections joined only by description
                         (no ticker in the lot section), dates spelled out, the sales charge
                         explained in a closing paragraph

The layouts are invented. They imitate the kinds of differences real custodian statements have.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parent.parent
rl_config.invariant = 1
SS = getSampleStyleSheet()
SMALL = ParagraphStyle("small", parent=SS["Normal"], fontSize=7.5, leading=9.5)
BODY = ParagraphStyle("body", parent=SS["Normal"], fontSize=8.5, leading=11)
H1 = ParagraphStyle("h1", parent=SS["Heading1"], fontSize=14, spaceAfter=4)
H2 = ParagraphStyle("h2", parent=SS["Heading2"], fontSize=10.5, spaceBefore=8, spaceAfter=4)


def usd(x, paren=False):
    if x is None:
        return ""
    if paren and x < 0:
        return f"(${-x:,.2f})"
    return f"-${-x:,.2f}" if x < 0 else f"${x:,.2f}"


def qty(p, q):
    return f"{q:,.0f}" if p["kind"] == "bond" else f"{q:,.3f}"


def unit(p):
    return p["price"] / 100 if p["kind"] == "bond" else p["price"]


def mdy(iso):
    return date.fromisoformat(iso).strftime("%m/%d/%Y")


def spelled(iso):
    return date.fromisoformat(iso).strftime("%b %d, %Y")


def grid(data, widths, header=True, size=7.2):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [("FONT", (0, 0), (-1, -1), "Helvetica", size), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("ALIGN", (2, 0), (-1, -1), "RIGHT"), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 2)]
    if header:
        style += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", size), ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black)]
    t.setStyle(TableStyle(style))
    return t


def layout_a(hh):
    out = [Paragraph("Brokerage Account Statement", H1),
           Paragraph(f"Account holder: {hh['client']} &nbsp;&nbsp; Account number: XXXX-{hh['account_number'][-4:]}", BODY),
           Paragraph(f"Account type: {hh['account_type']} &nbsp;&nbsp; Statement period ending: {date.fromisoformat(hh['statement_date']).strftime('%B %d, %Y')}", BODY),
           Spacer(1, 8), Paragraph("Holdings by tax lot", H2)]
    rows = [["Symbol", "Description", "Acquired", "Quantity", "Price", "Market Value", "Cost Basis", "Unrealized G/L"]]
    for p in hh["positions"]:
        for lot in p["lots"]:
            mv = round(lot["quantity"] * unit(p), 2)
            desc = p["description"]
            if lot.get("cdsc_until"):
                desc += f" (CDSC until {mdy(lot['cdsc_until'])})"
            basis = lot["cost_basis"]
            rows.append([p["symbol"], Paragraph(desc, SMALL), mdy(lot["acquired"]), qty(p, lot["quantity"]), f"{p['price']:,.2f}",
                         usd(mv), "N/A" if basis is None else usd(basis), "N/A" if basis is None else usd(round(mv - basis, 2))])
    rows.append(["", "Cash and sweep", "", "", "", usd(hh["cash"]), "", ""])
    if hh["accrued_interest"]:
        rows.append(["", "Accrued interest", "", "", "", usd(hh["accrued_interest"]), "", ""])
    rows.append(["", "Total Account Value", "", "", "", usd(hh["total_value"]), "", ""])
    t = grid(rows, [0.75 * inch, 2.1 * inch, 0.7 * inch, 0.7 * inch, 0.6 * inch, 0.85 * inch, 0.8 * inch, 0.8 * inch])
    t.setStyle(TableStyle([("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 7.4), ("LINEABOVE", (0, -1), (-1, -1), 0.6, colors.black)]))
    out.append(t)
    out += [Spacer(1, 10), Paragraph("Bond quantities are face value and bond prices are per 100 of face value. "
                                     "N/A means the cost basis was not reported to us.", SMALL)]
    return out


REG_B = {"Individual": "INDV", "Joint Tenants WROS": "JTWROS", "Revocable Trust": "REV TRUST", "Traditional IRA": "TRAD IRA"}
GROUP_B = {"stock": "Equities", "etf": "Exchange-Traded Funds", "fund": "Mutual Funds", "fund_c": "Mutual Funds", "bond": "Fixed Income"}


def layout_b(hh):
    groups: dict[str, list] = {}
    for p in hh["positions"]:
        groups.setdefault(GROUP_B[p["kind"]], []).append(p)
    out = [Paragraph("PORTFOLIO REVIEW", H1),
           Paragraph(f"{hh['client'].upper()} &nbsp; | &nbsp; Registration: {REG_B[hh['account_type']]} &nbsp; | &nbsp; Acct ending {hh['account_number'][-4:]}", BODY),
           Paragraph(f"As of {spelled(hh['statement_date'])}", BODY), Spacer(1, 8), Paragraph("Portfolio Summary", H2)]
    summ = [["Asset class", "Market value", "% of account"]]
    for g in ["Equities", "Exchange-Traded Funds", "Mutual Funds", "Fixed Income"]:
        if g in groups:
            v = sum(p["market_value"] for p in groups[g])
            summ.append([g, usd(v), f"{100 * v / hh['total_value']:.1f}%"])
    summ.append(["Cash & Money Market", usd(hh["cash"]), f"{100 * hh['cash'] / hh['total_value']:.1f}%"])
    summ.append(["Accrued interest", usd(hh["accrued_interest"]), ""])
    summ.append(["Total Value", usd(hh["total_value"]), "100.0%"])
    out += [grid(summ, [2.5 * inch, 1.4 * inch, 1.1 * inch]), PageBreak(), Paragraph("Holdings Detail", H2)]
    unknown_mark = cdsc_mark = False
    for g in ["Equities", "Exchange-Traded Funds", "Mutual Funds", "Fixed Income"]:
        if g not in groups:
            continue
        out.append(Paragraph(g, ParagraphStyle("g", parent=BODY, fontName="Helvetica-Bold", spaceBefore=6)))
        rows = [["Description", "Quantity", "Price", "Value", "Total Cost", "Gain/(Loss)"]]
        for p in groups[g]:
            basis_known = all(lot["cost_basis"] is not None for lot in p["lots"])
            cost = sum(lot["cost_basis"] for lot in p["lots"] if lot["cost_basis"] is not None)
            label = f"{p['description']} ({p['symbol']})"
            rows.append([Paragraph(f"<b>{label}</b>", SMALL), qty(p, p["quantity"]), f"{p['price']:,.2f}", usd(p["market_value"]),
                         usd(cost) if basis_known else usd(cost) + "*", usd(round(p["market_value"] - cost, 2), True) if basis_known else ""])
            for lot in p["lots"]:
                mv = round(lot["quantity"] * unit(p), 2)
                mark = ""
                if lot.get("cdsc_until"):
                    mark = " †"
                    cdsc_mark = True
                if lot["cost_basis"] is None:
                    unknown_mark = True
                    rows.append([Paragraph(f"&nbsp;&nbsp;&nbsp;Lot {mdy(lot['acquired'])}{mark}", SMALL), qty(p, lot["quantity"]), "", usd(mv), "--*", ""])
                else:
                    rows.append([Paragraph(f"&nbsp;&nbsp;&nbsp;Lot {mdy(lot['acquired'])}{mark}", SMALL), qty(p, lot["quantity"]), "", usd(mv),
                                 usd(lot["cost_basis"]), usd(round(mv - lot["cost_basis"], 2), True)])
            if p.get("accrued_interest"):
                rows.append([Paragraph("&nbsp;&nbsp;&nbsp;Accrued interest", SMALL), "", "", usd(p["accrued_interest"]), "", ""])
        out.append(grid(rows, [2.9 * inch, 0.8 * inch, 0.6 * inch, 0.95 * inch, 0.95 * inch, 0.95 * inch]))
    notes = []
    if unknown_mark:
        notes.append("* Cost basis not provided by the delivering firm. Totals marked * include only lots with basis.")
    if cdsc_mark:
        notes.append("† Class C shares held less than 12 months from purchase are subject to a 1.00% contingent deferred sales charge if redeemed.")
    notes.append("Fixed income quantities are face value; prices are per $100 face.")
    out += [Spacer(1, 8)] + [Paragraph(n, SMALL) for n in notes]
    return out


TYPE_C = {"Individual": "Individual - TOD", "Joint Tenants WROS": "Joint WROS", "Revocable Trust": "Trust - Revocable", "Traditional IRA": "IRA - Traditional"}


def layout_c(hh):
    out = [Paragraph("Investment Report", H1),
           Paragraph(f"Prepared for {hh['client']}", BODY),
           Paragraph(f"Account type: {TYPE_C[hh['account_type']]} &nbsp;&nbsp; Account no. ****{hh['account_number'][-4:]}", BODY),
           Paragraph(f"Period: November 1, 2026 to November 30, 2026", BODY), Spacer(1, 8), Paragraph("Account Value", H2)]
    invested = sum(p["market_value"] for p in hh["positions"])
    out.append(grid([["", "This period"], ["Securities", usd(invested)], ["Cash and money market", usd(hh["cash"])],
                     ["Accrued interest", usd(hh["accrued_interest"])], ["Ending account value", usd(hh["total_value"])]],
                    [2.6 * inch, 1.4 * inch], header=False, size=8))
    out += [Spacer(1, 6), Paragraph("Positions", H2)]
    rows = [["Security", "Quantity", "Price", "Market value"]]
    for p in hh["positions"]:
        sym = f"CUSIP {p['symbol']}" if p["kind"] == "bond" else p["symbol"]
        rows.append([Paragraph(f"{p['description']}<br/>{sym}", SMALL), qty(p, p["quantity"]), f"{p['price']:,.2f}", usd(p["market_value"])])
    out += [grid(rows, [3.6 * inch, 1.0 * inch, 0.8 * inch, 1.2 * inch]), PageBreak(), Paragraph("Unrealized Gain/Loss Detail", H2),
            Paragraph("Lots are listed by security description.", SMALL), Spacer(1, 4)]
    rows = [["Security", "Date acquired", "Quantity", "Adjusted cost", "Gain/loss", "Holding period"]]
    asof = date.fromisoformat(hh["statement_date"])
    cdsc_lines = []
    for p in sorted(hh["positions"], key=lambda p: p["description"]):
        for lot in p["lots"]:
            mv = round(lot["quantity"] * unit(p), 2)
            hp = "Short" if (asof - date.fromisoformat(lot["acquired"])).days <= 365 else "Long"
            if lot["cost_basis"] is None:
                rows.append([Paragraph(p["description"], SMALL), spelled(lot["acquired"]), qty(p, lot["quantity"]),
                             Paragraph("Unavailable (noncovered)", SMALL), "", hp])
            else:
                rows.append([Paragraph(p["description"], SMALL), spelled(lot["acquired"]), qty(p, lot["quantity"]),
                             usd(lot["cost_basis"]), usd(round(mv - lot["cost_basis"], 2)), hp])
            if lot.get("cdsc_until"):
                cdsc_lines.append(f"the {qty(p, lot['quantity'])} shares of {p['description']} purchased {spelled(lot['acquired'])} "
                                  f"(sales charge applies through {spelled(lot['cdsc_until'])})")
    out.append(grid(rows, [2.5 * inch, 0.95 * inch, 0.8 * inch, 1.05 * inch, 0.9 * inch, 0.8 * inch]))
    out += [PageBreak(), Paragraph("Important Information", H2),
            Paragraph("Market values are based on closing prices on the last business day of the period. Fixed income is shown at face "
                      "value with prices per 100. Accrued interest is reported separately and is included in the ending account value.", BODY),
            Spacer(1, 4)]
    if cdsc_lines:
        out.append(Paragraph("Deferred sales charges. A contingent deferred sales charge of 1.00% applies if you redeem "
                             + "; ".join(cdsc_lines) + ".", BODY))
    out += [Spacer(1, 4), Paragraph("Noncovered securities: we are not required to report cost basis for these lots to the IRS, "
                                    "and basis may be unavailable. Contact your prior firm for records.", BODY)]
    return out


def main() -> None:
    for name, fn in (("a", layout_a), ("b", layout_b), ("c", layout_c)):
        d = ROOT / "statements" / name
        d.mkdir(parents=True, exist_ok=True)
        for f in sorted((ROOT / "data" / "households").glob("HH-*.json")):
            hh = json.loads(f.read_text(encoding="utf-8"))
            doc = SimpleDocTemplate(str(d / f"{hh['id']}.pdf"), pagesize=letter, leftMargin=0.5 * inch, rightMargin=0.5 * inch,
                                    topMargin=0.5 * inch, bottomMargin=0.5 * inch, title="Statement", author="", creator="", producer="")
            doc.build(fn(hh))
    print("rendered 90 statements")


if __name__ == "__main__":
    main()
