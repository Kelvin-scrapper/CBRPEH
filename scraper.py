"""
CBRPEH scraper — CommBank Replicated Portfolio & Equity Hedge

Source: Commonwealth Bank of Australia Investor Results page
URL: https://www.commbank.com.au/about-us/investors/results.html

Finds "Results Presentation" PDFs (Full Year and Half Year), locates the
"Replicated portfolio (RP) & equity hedge" table via pdfplumber, and extracts
8 values per report:

  Row: Domestic equity hedge → balance ($bn), avg tractor (%), exit tractor (%), term (years)
  Row: Deposit hedge         → balance ($bn), avg tractor (%), exit tractor (%), term (years)

Period mapping from report type and year:
  Half Year, year Y → ["{Y-1}-Q3", "{Y-1}-Q4"]
  Full Year, year Y → ["{Y}-Q1",   "{Y}-Q2"]

Usage:
  cd CBRPEH
  python scraper.py
"""

import os
import re
import requests
import pdfplumber
from bs4 import BeautifulSoup

PAGE_URL = "https://www.commbank.com.au/about-us/investors/results.html"
BASE_URL = "https://www.commbank.com.au"


def _determine_periods(link_text: str, href: str) -> list:
    """Return [period_str, ...] for a given presentation link."""
    # Determine report type from link text
    lt = link_text.lower()
    if "half year" in lt:
        report_type = "half"
    elif "full year" in lt:
        report_type = "full"
    else:
        return []

    # Extract year: try URL folder /investors/YYYY/ first
    m = re.search(r"/investors/(\d{4})/", href)
    if m:
        year = int(m.group(1))
    else:
        # Try /results/(fy|1h|2h)(\d{2})/
        m = re.search(r"/results/(?:fy|1h|2h)(\d{2})/", href, re.IGNORECASE)
        if m:
            year = 2000 + int(m.group(1))
        else:
            # Fallback: year from link text
            m = re.search(r"\b(20\d{2})\b", link_text)
            if m:
                year = int(m.group(1))
            else:
                return []

    if report_type == "half":
        return [f"{year - 1}-Q3", f"{year - 1}-Q4"]
    else:
        return [f"{year}-Q1", f"{year}-Q2"]


def _parse_rp_table(text: str) -> dict | None:
    """
    Extract 8 values from the RP & equity hedge table page.
    Returns {"domeq_bal", "dep_bal", "domeq_avtrac", "dep_avtrac",
             "domeq_extrac", "dep_extrac", "domeq_term", "dep_term"} or None.
    """
    normalized = " ".join(text.split())

    # Pattern: label $Xbn Y% Z% W years
    domeq_m = re.search(
        r"Domestic equity hedge\s+\$([\d.]+)bn\s+([\d.]+)%\s+([\d.]+)%\s+(\d+)\s*years",
        normalized,
        re.IGNORECASE,
    )
    dep_m = re.search(
        r"Deposit hedge\s+\$([\d.]+)bn\s+([\d.]+)%\s+([\d.]+)%\s+(\d+)\s*years",
        normalized,
        re.IGNORECASE,
    )

    if not domeq_m or not dep_m:
        return None

    return {
        "domeq_bal":    float(domeq_m.group(1)),
        "dep_bal":      float(dep_m.group(1)),
        "domeq_avtrac": float(domeq_m.group(2)),
        "dep_avtrac":   float(dep_m.group(2)),
        "domeq_extrac": float(domeq_m.group(3)),
        "dep_extrac":   float(dep_m.group(3)),
        "domeq_term":   float(domeq_m.group(4)),
        "dep_term":     float(dep_m.group(4)),
    }


def _extract_from_pdf(pdf_path: str) -> dict | None:
    """Find the RP & equity hedge page and extract 8 values."""
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if "replicated portfolio" in text.lower() and "equity hedge" in text.lower():
                values = _parse_rp_table(text)
                if values:
                    return values
    return None


def fetch_rates(downloads_dir: str = "downloads") -> dict:
    """
    Fetch CBA RP & equity hedge data from investor results page.

    Returns:
        {"records": [{"date": "YYYY-QX", "domeq_bal", "dep_bal",
                      "domeq_avtrac", "dep_avtrac", "domeq_extrac",
                      "dep_extrac", "domeq_term", "dep_term"}, ...]}
    """
    os.makedirs(downloads_dir, exist_ok=True)
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    r = requests.get(PAGE_URL, headers=headers, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    # Find "Results Presentation" PDF links only
    presentation_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True)
        if "results presentation" in text.lower() and "pdf" in href.lower():
            if href.startswith("/"):
                href = BASE_URL + href
            presentation_links.append((text, href))

    print(f"[scraper] Found {len(presentation_links)} results presentation PDF(s)")

    records = []
    seen_periods = set()

    for link_text, pdf_url in presentation_links:
        periods = _determine_periods(link_text, pdf_url)
        if not periods:
            print(f"[scraper] Cannot determine periods from: {link_text!r}")
            continue

        # Skip if already have this period pair
        if all(p in seen_periods for p in periods):
            print(f"[scraper] Skipping already-processed periods: {periods}")
            continue

        filename = os.path.basename(pdf_url.replace("%20", "_"))
        pdf_path = os.path.join(downloads_dir, filename)

        if not os.path.exists(pdf_path):
            print(f"[scraper] Downloading {link_text!r}...")
            resp = requests.get(pdf_url, headers=headers, timeout=120)
            resp.raise_for_status()
            with open(pdf_path, "wb") as f:
                f.write(resp.content)
        else:
            print(f"[scraper] Using cached {filename}")

        print(f"[scraper] Extracting from {filename}...")
        values = _extract_from_pdf(pdf_path)
        if not values:
            print(f"[scraper] WARNING: Could not extract values from {filename}")
            continue

        for period in periods:
            if period not in seen_periods:
                records.append(
                    {
                        "date":         period,
                        "domeq_bal":    values["domeq_bal"],
                        "dep_bal":      values["dep_bal"],
                        "domeq_avtrac": values["domeq_avtrac"],
                        "dep_avtrac":   values["dep_avtrac"],
                        "domeq_extrac": values["domeq_extrac"],
                        "dep_extrac":   values["dep_extrac"],
                        "domeq_term":   values["domeq_term"],
                        "dep_term":     values["dep_term"],
                    }
                )
                seen_periods.add(period)

        print(
            f"[scraper]   {periods}: domeq=${values['domeq_bal']}bn/{values['domeq_term']}yr "
            f"dep=${values['dep_bal']}bn/{values['dep_term']}yr"
        )

    records.sort(key=lambda r: r["date"])
    return {"records": records}


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    result = fetch_rates()
    for rec in result["records"]:
        print(rec)
