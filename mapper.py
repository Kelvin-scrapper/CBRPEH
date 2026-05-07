"""
CBRPEH mapper — CommBank Replicated Portfolio & Equity Hedge

Raw source: CBA Full Year and Half Year Results Presentation PDFs.
Append model: load existing xlsx, deduplicate by YYYY-QX period, sort ascending.

Output format: AfricaAI 2-header-row, quarterly-append model.
  Row 0: timeseries CODEs
  Row 1: timeseries descriptions
  Row 2+: YYYY-QX | domeq_bal | dep_bal | domeq_avtrac | dep_avtrac |
                    domeq_extrac | dep_extrac | domeq_term | dep_term

Column order:
  [0] date                          (YYYY-QX)
  [1] CBRPEH.DOMEQ.BAL.Q            — Domestic equity hedge: Balance ($bn)
  [2] CBRPEH.DEP.BAL.Q              — Deposit hedge: Balance ($bn)
  [3] CBRPEH.DOMEQ.AVTRAC.Q         — Domestic equity hedge: Average tractor (%)
  [4] CBRPEH.DEP.AVTRAC.Q           — Deposit hedge: Average tractor (%)
  [5] CBRPEH.DOMEQ.EXTRAC.Q         — Domestic equity hedge: Exit tractor rate (%)
  [6] CBRPEH.DEP.EXTRAC.Q           — Deposit hedge: Exit tractor rate (%)
  [7] CBRPEH.DOMEQ.INVTERM.Q        — Domestic equity hedge: Investment term (years)
  [8] CBRPEH.DEP.INVTERM.Q          — Deposit hedge: Investment term (years)
"""

import sys

import openpyxl
import pandas as pd

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

COLUMN_HEADERS = {
    "codes": [
        None,
        "CBRPEH.DOMEQ.BAL.Q",
        "CBRPEH.DEP.BAL.Q",
        "CBRPEH.DOMEQ.AVTRAC.Q",
        "CBRPEH.DEP.AVTRAC.Q",
        "CBRPEH.DOMEQ.EXTRAC.Q",
        "CBRPEH.DEP.EXTRAC.Q",
        "CBRPEH.DOMEQ.INVTERM.Q",
        "CBRPEH.DEP.INVTERM.Q",
    ],
    "descriptions": [
        None,
        "Domestic equity hedge: Balance",
        "Deposit hedge: Balance",
        "Domestic equity hedge: Average tractor",
        "Deposit hedge: Average tractor",
        "Domestic equity hedge: Exit tractor rate",
        "Deposit hedge: Exit tractor rate",
        "Domestic equity hedge: Investment term",
        "Deposit hedge: Investment term",
    ],
}


def _load_existing(existing_path: str) -> list:
    """Load data rows (row 2+) from an existing xlsx."""
    wb = openpyxl.load_workbook(existing_path)
    ws = wb.active
    rows = []
    for row in ws.iter_rows(min_row=3, values_only=True):
        if row[0] is not None:
            rows.append(list(row[:9]))
    return rows


def map_to_output(scraped: dict, existing_path: str = None) -> pd.DataFrame:
    """
    Merge scraped records into existing history and return a sorted DataFrame
    in AfricaAI 2-header-row format.

    scraped: {"records": [{"date": "YYYY-QX", "domeq_bal", "dep_bal",
                           "domeq_avtrac", "dep_avtrac", "domeq_extrac",
                           "dep_extrac", "domeq_term", "dep_term"}, ...]}
    """
    rows = []

    if existing_path:
        rows = _load_existing(existing_path)
        print(f"[mapper] Loaded {len(rows)} existing rows")

    existing_dates = {str(r[0]) for r in rows}
    new_count = 0

    if scraped and scraped.get("records"):
        for rec in scraped["records"]:
            d = rec["date"]
            if d not in existing_dates:
                rows.append(
                    [
                        d,
                        rec.get("domeq_bal"),
                        rec.get("dep_bal"),
                        rec.get("domeq_avtrac"),
                        rec.get("dep_avtrac"),
                        rec.get("domeq_extrac"),
                        rec.get("dep_extrac"),
                        rec.get("domeq_term"),
                        rec.get("dep_term"),
                    ]
                )
                existing_dates.add(d)
                new_count += 1

    if new_count:
        rows.sort(key=lambda r: str(r[0]))
        print(f"[mapper] Appended {new_count} new row(s)")
    else:
        print("[mapper] No new rows to append")

    out_rows = [COLUMN_HEADERS["codes"], COLUMN_HEADERS["descriptions"]] + rows
    return pd.DataFrame(out_rows)


def build_metadata_rows() -> list:
    units = {
        "CBRPEH.DOMEQ.BAL.Q":     "Billions of AUD",
        "CBRPEH.DEP.BAL.Q":       "Billions of AUD",
        "CBRPEH.DOMEQ.AVTRAC.Q":  "Percent",
        "CBRPEH.DEP.AVTRAC.Q":    "Percent",
        "CBRPEH.DOMEQ.EXTRAC.Q":  "Percent",
        "CBRPEH.DEP.EXTRAC.Q":    "Percent",
        "CBRPEH.DOMEQ.INVTERM.Q": "Years",
        "CBRPEH.DEP.INVTERM.Q":   "Years",
    }
    meta = []
    for code, desc in zip(COLUMN_HEADERS["codes"][1:], COLUMN_HEADERS["descriptions"][1:]):
        meta.append(
            {
                "CODE":              code,
                "DESCRIPTION":       desc,
                "FREQUENCY":         "Q",
                "UNIT":              units.get(code, ""),
                "SOURCE":            "Commonwealth Bank of Australia (CommBank)",
                "SOURCE_URL":        "https://www.commbank.com.au/about-us/investors/results.html",
                "NEXT_RELEASE_DATE": "",
            }
        )
    return meta
