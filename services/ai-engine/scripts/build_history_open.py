#!/usr/bin/env python3
"""Build data/history_open.csv (step 20 P2-F) from the step-20 research files (research_notes/, kept locally).

Only openly licensed series go in; bitcoin never does (owner decision 21 Dec 2026: fetched at run time, testnet only). Only full
months: the current month is added when it closes. Re-run after each month end to extend the file.
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
NOTES = ROOT / "research_notes" / "Step 20 build"
OUT = Path(__file__).resolve().parents[1] / "data" / "history_open.csv"

HEADER = """# history_open.csv - month-end series for Constella's "best and worst 12 months" (step 20). Past results, not a forecast.
# LICENCE: this file is a derived database made available under the Open Database License (ODbL) 1.0
# (https://opendatacommons.org/licenses/odbl/1-0/), because it contains data derived from Banco Central do Brasil (ODbL).
# SOURCES (attribution required by each):
#  tbill_index: return of rolling US 13-week Treasury bills, from U.S. Treasury Daily Treasury Bill Rates (coupon-equivalent
#    yield, last business day of the month), https://home.treasury.gov - US government work, public domain. Derived:
#    index[m] = index[m-1] * (1 + yield[m-1]/100 * days/365). What the USTRY token holds, before its own costs.
#  cetes_usd_index: rolling 28-day CETES in pesos (Banco de Mexico, SIE series SF43936) divided by the FIX peso rate
#    (SF43718), rebased to 100 at 2021-12. Source: Banco de Mexico, https://www.banxico.org.mx (public use and reproduction
#    authorised with the source and its web address cited). Derived.
#  tesouro_usd_index: Brazil's Selic rate compounded daily (Banco Central do Brasil, SGS series 11) divided by the PTAX
#    dollar rate (SGS series 1), rebased to 100 at 2021-12. Source: Banco Central do Brasil, SGS, https://api.bcb.gov.br
#    (ODbL 1.0). Derived. A proxy for Tesouro Selic, what the TESOURO token holds, before its own costs.
#  nbu_xau_uah_oz, nbu_usd_uah: Source: National Bank of Ukraine, official hryvnia exchange rate and accounting price of
#    banking metals, https://bank.gov.ua/en/open-data (free use including commercial, with a reference to the source).
#    The rate set on the month's last business day. gold_usd = nbu_xau_uah_oz / nbu_usd_uah (derived, US$ per troy ounce).
# Built by services/ai-engine/scripts/build_history_open.py.
"""


def main() -> None:
    hist = {}
    with open(NOTES / "price_history.csv", newline="") as f:
        for r in csv.DictReader(line for line in f if not line.startswith("#")):
            hist[r["month"]] = r
    gold = {}
    for line in (NOTES / "open_price_sources.md").read_text().splitlines():
        m = re.match(r"^\| (\d{4}-\d{2}) \| (\d{4}-\d{2}-\d{2}) \| ([\d.]+) \| ([\d.]+) \| ([\d.]+) \|", line)
        if m:
            gold[m.group(1)] = (m.group(2), m.group(3), m.group(4))
    months = sorted(m for m in hist if m in gold and "partial" not in m)
    full = [m for m in months if not hist[m]["as_of"].endswith(("-18", "-21")) or m < "2026-12"]
    full = [m for m in full if m < "2026-12"]  # December 2026 is not over
    rows = []
    for m in full:
        h, (set_on, xau, usd) = hist[m], gold[m]
        rows.append({"month": m, "as_of": h["as_of"], "tbill_index": h["tbill_3m_index"], "cetes_usd_index": h["cetes_usd_index"],
                     "tesouro_usd_index": h["tesouro_usd_index"], "nbu_set_on": set_on, "nbu_xau_uah_oz": xau, "nbu_usd_uah": usd,
                     "gold_usd": f"{float(xau) / float(usd):.2f}"})
    with open(OUT, "w", newline="") as f:
        f.write(HEADER)
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT} ({len(rows)} months, {rows[0]['month']} to {rows[-1]['month']})")


if __name__ == "__main__":
    sys.exit(main())
