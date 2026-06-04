from __future__ import annotations

import json
from typing import Any

import httpx
from claude_agent_sdk import tool

_HEADERS = {"User-Agent": "chokepoint-agent/0.1 (research tool)"}
_CIK_MAP: dict[str, str] = {}


@tool(
    "sec_lookup_cik",
    "Look up the SEC CIK number for a company ticker symbol. Returns the CIK and company name.",
    {"ticker": str},
)
async def sec_lookup_cik(args: dict[str, Any]) -> dict[str, Any]:
    global _CIK_MAP
    ticker = args["ticker"].upper()

    if not _CIK_MAP:
        url = "https://data.sec.gov/api/xbrl/companytickers.json"
        async with httpx.AsyncClient(headers=_HEADERS, timeout=15) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
        _CIK_MAP = {v["ticker"].upper(): str(v["cik_str"]).zfill(10) for v in data.values()}

    if ticker not in _CIK_MAP:
        return {
            "content": [{"type": "text", "text": f"Ticker {ticker} not found in SEC EDGAR."}],
            "is_error": True,
        }

    cik = _CIK_MAP[ticker]
    source_url = "https://data.sec.gov/api/xbrl/companytickers.json"
    return {
        "content": [{
            "type": "text",
            "text": f"CIK for {ticker}: {cik}\nSource: {source_url}",
        }]
    }


@tool(
    "sec_get_filings",
    "Get recent SEC filings (10-K, 10-Q, 8-K) for a company by CIK. Returns filing dates, accession numbers, and document URLs.",
    {"cik": str, "form_type": str},
)
async def sec_get_filings(args: dict[str, Any]) -> dict[str, Any]:
    cik = args["cik"].zfill(10)
    form_type = args.get("form_type", "10-K")
    url = f"https://data.sec.gov/submissions/CIK{cik}.json"

    async with httpx.AsyncClient(headers=_HEADERS, timeout=15) as client:
        resp = await client.get(url)
        if resp.status_code != 200:
            return {
                "content": [{"type": "text", "text": f"SEC API error {resp.status_code} for CIK {cik}"}],
                "is_error": True,
            }
        data = resp.json()

    filings = data.get("filings", {}).get("recent", {})
    forms = filings.get("form", [])
    dates = filings.get("filingDate", [])
    accessions = filings.get("accessionNumber", [])
    company_name = data.get("name", "Unknown")

    matches = [
        {"form": f, "date": d, "accession": a.replace("-", ""),
         "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{a.replace('-', '')}/{a}.txt"}
        for f, d, a in zip(forms, dates, accessions)
        if f == form_type
    ][:5]

    if not matches:
        return {
            "content": [{"type": "text", "text": f"No {form_type} filings found for {company_name} (CIK {cik})."}],
        }

    lines = [f"{company_name} (CIK {cik}) — {form_type} filings:"]
    for m in matches:
        lines.append(f"  {m['date']}: {m['url']}")
    lines.append(f"Source: {url}")

    return {"content": [{"type": "text", "text": "\n".join(lines)}]}


@tool(
    "sec_fetch_filing",
    "Fetch and extract text from a SEC filing URL. Returns the first ~8000 characters focusing on risk factors and supplier/customer concentration disclosures.",
    {"url": str},
)
async def sec_fetch_filing(args: dict[str, Any]) -> dict[str, Any]:
    url = args["url"]

    async with httpx.AsyncClient(headers=_HEADERS, timeout=30, follow_redirects=True) as client:
        resp = await client.get(url)
        if resp.status_code != 200:
            return {
                "content": [{"type": "text", "text": f"HTTP {resp.status_code} fetching {url}"}],
                "is_error": True,
            }
        raw = resp.text

    # Strip HTML tags for readability
    import re
    text = re.sub(r"<[^>]+>", " ", raw)
    text = re.sub(r"\s+", " ", text).strip()

    # Try to find Risk Factors or supplier/customer sections
    lower = text.lower()
    for marker in ["risk factor", "supplier", "customer concentration", "single source"]:
        idx = lower.find(marker)
        if idx != -1:
            excerpt = text[max(0, idx - 200): idx + 4000]
            break
    else:
        excerpt = text[:4000]

    return {
        "content": [{
            "type": "text",
            "text": f"[Source: {url}]\n\n{excerpt}",
        }]
    }
