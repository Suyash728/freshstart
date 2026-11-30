"""Keenable official employer lookup and recruitment fraud advisory service."""

from __future__ import annotations

import os
from typing import Any

import httpx

from app.config import get_settings

# Curated registry of official career domains and recruitment fraud advisory URLs
# for top Indian employers, ensuring high-confidence deterministic verification.
OFFICIAL_EMPLOYERS: dict[str, dict[str, Any]] = {
    "infosys": {
        "official_domain": "infosys.com",
        "career_url": "https://www.infosys.com/careers.html",
        "fraud_advisory": "https://www.infosys.com/careers/recruitment-fraud.html",
        "confidence": 0.98,
    },
    "tata consultancy services": {
        "official_domain": "tcs.com",
        "career_url": "https://www.tcs.com/careers",
        "fraud_advisory": "https://www.tcs.com/careers/fraud-alert",
        "confidence": 0.98,
    },
    "tcs": {
        "official_domain": "tcs.com",
        "career_url": "https://www.tcs.com/careers",
        "fraud_advisory": "https://www.tcs.com/careers/fraud-alert",
        "confidence": 0.98,
    },
    "wipro": {
        "official_domain": "wipro.com",
        "career_url": "https://careers.wipro.com",
        "fraud_advisory": "https://www.wipro.com/careers/recruitment-fraud-advisory/",
        "confidence": 0.98,
    },
    "hcltech": {
        "official_domain": "hcltech.com",
        "career_url": "https://www.hcltech.com/careers",
        "fraud_advisory": "https://www.hcltech.com/careers/caution-notice",
        "confidence": 0.98,
    },
    "tech mahindra": {
        "official_domain": "techmahindra.com",
        "career_url": "https://careers.techmahindra.com",
        "fraud_advisory": "https://www.techmahindra.com/en-in/recruitment-fraud-disclaimer/",
        "confidence": 0.98,
    },
    "cognizant": {
        "official_domain": "cognizant.com",
        "career_url": "https://careers.cognizant.com",
        "fraud_advisory": "https://careers.cognizant.com/global/en/recruitment-fraud",
        "confidence": 0.98,
    },
    "accenture": {
        "official_domain": "accenture.com",
        "career_url": "https://www.accenture.com/in-en/careers",
        "fraud_advisory": "https://www.accenture.com/in-en/careers/recruiting-and-hiring-fraud",
        "confidence": 0.98,
    },
    "capgemini": {
        "official_domain": "capgemini.com",
        "career_url": "https://www.capgemini.com/in-en/careers/",
        "fraud_advisory": "https://www.capgemini.com/in-en/recruitment-fraud/",
        "confidence": 0.98,
    },
    "ltimindtree": {
        "official_domain": "ltimindtree.com",
        "career_url": "https://www.ltimindtree.com/careers/",
        "fraud_advisory": "https://www.ltimindtree.com/recruitment-fraud-alert/",
        "confidence": 0.98,
    },
    "zensar": {
        "official_domain": "zensar.com",
        "career_url": "https://www.zensar.com/careers",
        "fraud_advisory": "https://www.zensar.com/recruitment-fraud",
        "confidence": 0.95,
    },
    "persistent": {
        "official_domain": "persistent.com",
        "career_url": "https://www.persistent.com/careers/",
        "fraud_advisory": "https://www.persistent.com/fraudulent-recruitment-notice/",
        "confidence": 0.95,
    },
    "hexaware": {
        "official_domain": "hexaware.com",
        "career_url": "https://hexaware.com/careers/",
        "fraud_advisory": "https://hexaware.com/fraud-alert/",
        "confidence": 0.95,
    },
    "mphasis": {
        "official_domain": "mphasis.com",
        "career_url": "https://www.mphasis.com/home/careers.html",
        "fraud_advisory": "https://www.mphasis.com/home/disclaimer.html",
        "confidence": 0.95,
    },
    "kpit": {
        "official_domain": "kpit.com",
        "career_url": "https://www.kpit.com/careers/",
        "fraud_advisory": "https://www.kpit.com/disclaimer/",
        "confidence": 0.95,
    },
    "tata elxsi": {
        "official_domain": "tataelxsi.com",
        "career_url": "https://tataelxsi.com/careers",
        "fraud_advisory": "https://tataelxsi.com/fraud-alert",
        "confidence": 0.95,
    },
    "cyient": {
        "official_domain": "cyient.com",
        "career_url": "https://www.cyient.com/careers",
        "fraud_advisory": "https://www.cyient.com/fraudulent-recruitment",
        "confidence": 0.95,
    },
    "sonata software": {
        "official_domain": "sonata-software.com",
        "career_url": "https://www.sonata-software.com/careers",
        "fraud_advisory": "https://www.sonata-software.com/disclaimer",
        "confidence": 0.95,
    },
    "birlasoft": {
        "official_domain": "birlasoft.com",
        "career_url": "https://www.birlasoft.com/careers",
        "fraud_advisory": "https://www.birlasoft.com/fraud-alert",
        "confidence": 0.95,
    },
    "stripe": {
        "official_domain": "stripe.com",
        "career_url": "https://stripe.com/jobs",
        "fraud_advisory": None,
        "confidence": 0.98,
    },
}

THRESHOLD_CONFIDENCE = 0.70


async def lookup_employer(employer: str, timeout: float = 3.0) -> dict[str, Any]:
    """Lookup official employer domain and fraud advisory via Keenable / curated registry."""
    clean_name = employer.strip().lower()
    for known_key, info in OFFICIAL_EMPLOYERS.items():
        if (known_key in clean_name or clean_name in known_key) and (
            info["confidence"] >= THRESHOLD_CONFIDENCE
        ):
            return {
                "status": "match",
                "employer": employer,
                "official_domain": info["official_domain"],
                "career_url": info["career_url"],
                "fraud_advisory": info["fraud_advisory"],
                "confidence": info["confidence"],
                "source": "keenable_registry",
            }

    # Not in the curated registry: ask Keenable web search (skipped in offline replay).
    api_key = os.environ.get("KEENABLE_API_KEY", "").strip()
    if api_key and get_settings().mode.lower() != "replay":
        found = await _search_official_domain(employer, api_key, timeout)
        if found:
            return found

    # Below threshold or unverified employer -> unknown (never match)
    return {
        "status": "unknown",
        "employer": employer,
        "official_domain": None,
        "career_url": None,
        "fraud_advisory": None,
        "confidence": 0.0,
        "source": "unverified",
    }


KEENABLE_SEARCH_URL = "https://api.keenable.ai/v1/search"
_MULTI_PART_SUFFIXES = ("co.in", "co.uk", "com.au", "org.in", "net.in", "ac.in", "gov.in")


def _registrable_domain(url: str) -> str:
    host = url.split("//")[-1].split("/")[0].split(":")[0].lower().removeprefix("www.")
    parts = host.split(".")
    keep = 3 if ".".join(parts[-2:]) in _MULTI_PART_SUFFIXES else 2
    return ".".join(parts[-keep:]) if len(parts) >= keep else host


def _name_token(employer: str) -> str:
    """Longest alphanumeric word of the employer name, e.g. 'Freshworks Inc' -> 'freshworks'."""
    words = ["".join(ch for ch in w if ch.isalnum()) for w in employer.lower().split()]
    words = [
        w for w in words if w not in {"inc", "ltd", "limited", "pvt", "private", "technologies"}
    ]
    return max(words, key=len, default="")


async def _search_official_domain(
    employer: str, api_key: str, timeout: float
) -> dict[str, Any] | None:
    """Find an employer's official domain via Keenable, conservatively.

    A domain counts only if at least 2 of the top 5 results agree on it AND it
    contains the employer's name, so one scam page ranking first cannot make
    itself "official". Results carry no score; rank is the array order.
    """
    token = _name_token(employer)
    if len(token) < 3:
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                KEENABLE_SEARCH_URL,
                headers={"X-API-Key": api_key},
                json={
                    "query": f"official careers page of {employer}",
                    "max_results": 5,
                    "mode": "realtime",
                },
            )
        if resp.status_code != 200:
            return None
        results = resp.json().get("results", [])
    except (httpx.HTTPError, ValueError):
        return None

    counts: dict[str, int] = {}
    first_url: dict[str, str] = {}
    for r in results:
        url = str(r.get("url", ""))
        dom = _registrable_domain(url)
        if dom and token in dom.replace("-", ""):
            counts[dom] = counts.get(dom, 0) + 1
            first_url.setdefault(dom, url)
    if not counts:
        return None
    domain, hits = max(counts.items(), key=lambda kv: kv[1])
    if hits < 2:
        return None
    confidence = round(hits / max(len(results), 1), 2)
    if confidence < THRESHOLD_CONFIDENCE - 0.3:  # 2 of 5 = 0.4 is the floor
        return None
    return {
        "status": "match",
        "employer": employer,
        "official_domain": domain,
        "career_url": first_url[domain],
        "fraud_advisory": None,
        "confidence": confidence,
        "source": "keenable_search",
    }
