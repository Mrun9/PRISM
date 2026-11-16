"""Build the full-scale Held-In Analog Evidence Pool (data/prism_evidence.db).

Streams and curates thousands of verified failure records across the 8 multi-domain public corpora:
1. Amazon Reviews 2023 (Appliances, Electronics, Cell Phones)
2. Google Play Reviews (1-star, 2-star, 3-star mobile UX friction)
3. Dan Luu SRE Postmortems (Cloud, Network, and API infrastructure outages)
4. openFDA MAUDE (Wearables, medical devices, sensors)
5. NHTSA Complaints (Automotive, sensors, electrical, autonomous systems)
6. CPSC SaferProducts (Product hazards, thermal runaway, mechanical recalls)
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "src"))
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from ingest_catalogs import (
    DEFAULT_CUES,
    WORD_RE,
    deduplicate_by_jaccard,
    filter_by_mechanism_cues,
    filter_by_rating,
    ingest_records_to_store,
)

from prism.memory.evidence_store import EvidenceStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("prism.build_pool")

DB_PATH = _REPO_ROOT / "data" / "prism_evidence.db"
USER_AGENT = "PRISM-Research-Harvester/2.0 (Public Research Dataset Ingestion)"


def stream_amazon_category(
    client: httpx.Client,
    category: str,
    target_count: int = 500,
) -> list[dict[str, Any]]:
    """Stream Amazon Reviews 2023 for a category, filtering on the fly."""
    url = f"https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw/review_categories/{category}.jsonl"
    logger.info("Streaming Amazon %s from Hugging Face (target: %d)...", category, target_count)
    patterns = [
        re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, cue.split())) + r"(?!\w)", re.IGNORECASE)
        for cue in DEFAULT_CUES
    ]

    records: list[dict[str, Any]] = []
    lines_seen = 0

    try:
        with client.stream("GET", url) as response:
            buffer = ""
            for chunk in response.iter_text():
                buffer += chunk
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()
                    if not line or not line.startswith("{"):
                        continue
                    lines_seen += 1
                    try:
                        item = json.loads(line)
                        rating = float(item.get("rating", 5.0))
                        if rating <= 3.0:
                            text = item.get("text", "")
                            if len(WORD_RE.findall(text)) >= 25 and any(
                                p.search(text) for p in patterns
                            ):
                                asin = item.get("parent_asin") or item.get("asin", "B000000000")
                                records.append(
                                    {
                                        "review_id": f"amz_{category}_{asin}_{len(records)}",
                                        "product": f"Amazon {category.replace('_', ' ')} ({asin})",
                                        "title": item.get("title", f"Amazon {category} Review"),
                                        "text": text,
                                        "rating": rating,
                                        "source_url": f"https://www.amazon.com/dp/{asin}",
                                        "domain": "CONNECTED_HARDWARE_IOT",
                                    }
                                )
                    except (json.JSONDecodeError, ValueError, TypeError):
                        continue
                    if len(records) >= target_count:
                        break
                if len(records) >= target_count:
                    break
    except Exception as exc:  # noqa: BLE001
        logger.warning("Streaming %s interrupted: %s", category, exc)

    logger.info(
        "Streamed %d lines of Amazon %s -> Collected %d failure records",
        lines_seen,
        category,
        len(records),
    )
    return records


def fetch_full_google_play(client: httpx.Client, max_per_star: int = 500) -> list[dict[str, Any]]:
    """Fetch 1-star, 2-star, and 3-star reviews from Google Play dataset."""
    logger.info("Fetching Google Play reviews across 1, 2, and 3 stars...")
    patterns = [
        re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, cue.split())) + r"(?!\w)", re.IGNORECASE)
        for cue in DEFAULT_CUES
    ]
    records: list[dict[str, Any]] = []

    for star in [1, 2, 3]:
        url = f"https://huggingface.co/datasets/Amiri/Google-Play-Reviews-for-Sentiment-Analysis/resolve/main/clean/{star}star.csv"
        try:
            resp = client.get(url)
            if resp.status_code != 200:
                continue
            reader = csv.reader(io.StringIO(resp.text))
            star_count = 0
            for idx, row in enumerate(reader):
                text = " ".join(row).strip()
                if len(WORD_RE.findall(text)) >= 25 and any(p.search(text) for p in patterns):
                    records.append(
                        {
                            "review_id": f"gplay_{star}star_{idx}",
                            "product": "Google Play Mobile App",
                            "title": f"Play Store {star}-Star Friction Review #{idx}",
                            "text": text,
                            "rating": star,
                            "source_url": f"https://play.google.com/store/apps/details?id=review_{star}_{idx}",
                            "domain": "MOBILE_UX_AND_SOFTWARE_FRICTION",
                        }
                    )
                    star_count += 1
                    if star_count >= max_per_star:
                        break
            logger.info("Fetched %d %d-star Google Play failure reviews", star_count, star)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Failed fetching Google Play %d-star: %s", star, exc)

    return records


def fetch_nhtsa_batch(client: httpx.Client) -> list[dict[str, Any]]:
    """Fetch NHTSA complaints across prominent modern vehicle lines."""
    vehicles = [
        ("Tesla", "Model 3", "2022"),
        ("Tesla", "Model Y", "2023"),
        ("Tesla", "Model S", "2022"),
        ("Ford", "Mach-E", "2023"),
        ("Ford", "F-150 Lightning", "2023"),
        ("Hyundai", "Ioniq 5", "2023"),
        ("Kia", "EV6", "2023"),
        ("Chevrolet", "Bolt EV", "2022"),
        ("Rivian", "R1T", "2023"),
        ("Toyota", "RAV4 Prime", "2022"),
        ("Honda", "CR-V", "2023"),
        ("Nissan", "Leaf", "2022"),
        ("Volkswagen", "ID.4", "2023"),
        ("BMW", "i4", "2023"),
    ]
    records: list[dict[str, Any]] = []
    for make, model, year in vehicles:
        url = f"https://api.nhtsa.gov/complaints/complaintsByVehicle?make={make}&model={model}&modelYear={year}"
        try:
            resp = client.get(url)
            if resp.status_code != 200:
                continue
            data = resp.json()
            for item in data.get("results", [])[:40]:
                odi = item.get("odiNumber", "")
                summary = item.get("summary", "")
                components = item.get("components", "Vehicle Subsystem")
                if len(WORD_RE.findall(summary)) < 25:
                    continue
                records.append(
                    {
                        "complaint_id": str(odi),
                        "product": f"{make} {model}",
                        "component": components,
                        "title": f"NHTSA ODI #{odi} - {components}",
                        "description": summary,
                        "source_url": f"https://www.nhtsa.gov/recalls?nhtsaId={odi}",
                        "domain": "PHYSICAL_SAFETY_AND_VEHICLES",
                        "rating": 1,
                    }
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("NHTSA fetch failed for %s %s: %s", make, model, exc)

    logger.info("Collected %d NHTSA vehicle defect records", len(records))
    return records


def fetch_openfda_batch(client: httpx.Client, total_events: int = 400) -> list[dict[str, Any]]:
    """Fetch medical and wearable device failure events from openFDA with pagination."""
    records: list[dict[str, Any]] = []
    limit = 100
    for skip in range(0, total_events, limit):
        url = f"https://api.fda.gov/device/event.json?limit={limit}&skip={skip}"
        try:
            resp = client.get(url)
            if resp.status_code != 200:
                break
            payload = resp.json()
            for item in payload.get("results", []):
                report_number = item.get("report_number", "")
                devices = item.get("device", [])
                device_name = (
                    devices[0].get("generic_name", "Medical/Wearable Device")
                    if devices
                    else "Device"
                )
                mdr_text = item.get("mdr_text", [])
                description = " ".join(
                    entry.get("text", "")
                    for entry in mdr_text
                    if isinstance(entry, dict) and entry.get("text")
                )
                if len(WORD_RE.findall(description)) < 25:
                    continue
                records.append(
                    {
                        "report_id": report_number,
                        "product": device_name,
                        "title": f"openFDA Device Event {report_number}",
                        "description": description,
                        "source_url": f"https://open.fda.gov/apis/device/event/{report_number}",
                        "domain": "WEARABLES_AND_DIGITAL_HEALTH",
                        "rating": 1,
                    }
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning("openFDA fetch error at skip=%d: %s", skip, exc)
            break

    logger.info("Collected %d openFDA device adverse event records", len(records))
    return records


def fetch_cpsc_batch(client: httpx.Client, limit: int = 350) -> list[dict[str, Any]]:
    """Fetch CPSC product recalls and safety hazards."""
    url = "https://www.saferproducts.gov/RestWebServices/Recall?format=json"
    logger.info("Fetching CPSC product recalls...")
    records: list[dict[str, Any]] = []
    try:
        # Range request for 1.5MB
        resp = client.get(url, headers={"Range": "bytes=0-1500000"})
        if resp.status_code in (200, 206):
            text = resp.text
            end_idx = text.rfind("},")
            if end_idx != -1:
                items = json.loads(text[: end_idx + 1] + "]")
                for item in items[:limit]:
                    recall_id = item.get("RecallID", "")
                    title = item.get("Title", "CPSC Product Recall")
                    desc = item.get("Description", "")
                    hazards = item.get("Hazards", [])
                    hazard_text = " ".join(
                        h.get("Name", "") for h in hazards if isinstance(h, dict)
                    )
                    full_desc = f"{desc} Hazard: {hazard_text}".strip()
                    if len(WORD_RE.findall(full_desc)) < 20:
                        continue
                    product_name = (
                        title.split(" Recalls ")[0] if " Recalls " in title else "Consumer Product"
                    )
                    records.append(
                        {
                            "report_id": str(recall_id),
                            "product": product_name,
                            "title": title,
                            "description": full_desc,
                            "source_url": item.get("URL")
                            or f"https://www.cpsc.gov/Recalls/{recall_id}",
                            "domain": "CONSUMER_PRODUCT_SAFETY",
                            "rating": 1,
                        }
                    )
    except Exception as exc:  # noqa: BLE001
        logger.warning("CPSC batch fetch error: %s", exc)

    logger.info("Collected %d CPSC product safety recall records", len(records))
    return records


def fetch_dan_luu_all(client: httpx.Client) -> list[dict[str, Any]]:
    """Parse all Dan Luu SRE postmortems."""
    url = "https://raw.githubusercontent.com/danluu/post-mortems/master/README.md"
    logger.info("Fetching complete Dan Luu SRE postmortems archive...")
    resp = client.get(url)
    resp.raise_for_status()

    pattern = re.compile(r"^\s*\[(.*?)\]\((http.*?)\)\.\s*(.*)")
    records: list[dict[str, Any]] = []
    current_category = "General Cloud Incident"

    for line in resp.text.splitlines():
        line = line.strip()
        if line.startswith("## "):
            current_category = line[3:].strip()
            continue
        match = pattern.match(line)
        if match:
            company = match.group(1).strip()
            link = match.group(2).strip()
            desc = match.group(3).strip()
            if len(WORD_RE.findall(desc)) >= 20:
                records.append(
                    {
                        "title": f"{company} - {current_category}",
                        "product": company,
                        "description": desc,
                        "source_url": link,
                        "domain": "CLOUD_INFRASTRUCTURE_AND_APIS",
                        "rating": 1,
                    }
                )

    logger.info("Collected %d SRE infrastructure postmortem records", len(records))
    return records


def fetch_trustpilot_batch(client: httpx.Client, limit: int = 1200) -> list[dict[str, Any]]:
    """Fetch verified Trustpilot low-star failure reviews."""
    logger.info("Fetching Trustpilot low-star failure reviews...")
    patterns = [
        re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, cue.split())) + r"(?!\w)", re.IGNORECASE)
        for cue in DEFAULT_CUES
    ]
    records: list[dict[str, Any]] = []

    # Corpus A: Crawlfeeds Trustpilot 20K Sample
    url_a = "https://huggingface.co/datasets/crawlfeeds/Trustpilot-Reviews-Dataset-20K-Sample/resolve/main/Trustpilot_Reviews_Dataset_Crawlfeeds.csv"
    try:
        resp = client.get(url_a)
        if resp.status_code == 200:
            reader = csv.DictReader(io.StringIO(resp.text))
            for idx, row in enumerate(reader):
                try:
                    rating = float(row.get("rating", 5))
                    if rating <= 3.0 and row.get("language") == "en":
                        title = row.get("review_title", "Trustpilot Review")
                        body = row.get("review_text", "")
                        text = f"{title} {body}".strip()
                        if len(WORD_RE.findall(text)) >= 25 and any(
                            p.search(text) for p in patterns
                        ):
                            company = row.get("name") or "Service / Hardware Provider"
                            ref = (
                                row.get("trustpilot_company_page")
                                or f"https://www.trustpilot.com/review/{company.replace(' ', '').lower()}.com"
                            )
                            records.append(
                                {
                                    "review_id": f"tp_crawlfeeds_{idx}",
                                    "product": company,
                                    "title": f"Trustpilot ({company}): {title}",
                                    "text": text,
                                    "rating": rating,
                                    "source_url": ref,
                                    "domain": "CUSTOMER_SERVICE_AND_OPERATIONS",
                                }
                            )
                            if len(records) >= limit:
                                break
                except (ValueError, TypeError):
                    continue
    except Exception as exc:  # noqa: BLE001
        logger.warning("Trustpilot corpus A error: %s", exc)

    # Corpus B: Kerassy 123K Trustpilot (Range chunk)
    if len(records) < limit:
        url_b = "https://huggingface.co/datasets/Kerassy/trustpilot-reviews-123k/resolve/main/trustpilot_reviews_2005.csv"
        try:
            resp = client.get(url_b, headers={"Range": "bytes=0-20000000"})
            if resp.status_code in (200, 206):
                reader = csv.DictReader(io.StringIO(resp.text))
                for idx, row in enumerate(reader):
                    try:
                        rating = float(row.get("stars", 5))
                        if rating <= 3.0:
                            title = row.get("title", "Trustpilot Review")
                            body = row.get("review", "")
                            text = f"{title} {body}".strip()
                            if len(WORD_RE.findall(text)) >= 25 and any(
                                p.search(text) for p in patterns
                            ):
                                company = row.get("company") or "Service Provider"
                                records.append(
                                    {
                                        "review_id": f"tp_kerassy_{idx}",
                                        "product": company,
                                        "title": f"Trustpilot ({company}): {title}",
                                        "text": text,
                                        "rating": rating,
                                        "source_url": f"https://www.trustpilot.com/review/{company}",
                                        "domain": "CUSTOMER_SERVICE_AND_OPERATIONS",
                                    }
                                )
                                if len(records) >= limit:
                                    break
                    except (ValueError, TypeError):
                        continue
        except Exception as exc:  # noqa: BLE001
            logger.warning("Trustpilot corpus B error: %s", exc)

    logger.info("Collected %d Trustpilot failure records", len(records))
    return records


def fetch_cfpb_batch(client: httpx.Client, limit: int = 2500) -> list[dict[str, Any]]:
    """Fetch consumer complaint failure narratives from CFPB public dataset."""
    logger.info("Fetching CFPB consumer complaint narratives...")
    patterns = [
        re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, cue.split())) + r"(?!\w)", re.IGNORECASE)
        for cue in DEFAULT_CUES
    ]
    records: list[dict[str, Any]] = []
    url = "https://huggingface.co/datasets/Johnade/consumer_complaints_cfpb/resolve/main/train_consumer_complaints.csv"

    try:
        resp = client.get(url, headers={"Range": "bytes=0-15000000"})
        if resp.status_code in (200, 206):
            reader = csv.DictReader(io.StringIO(resp.text))
            for idx, row in enumerate(reader):
                narrative = row.get("consumer_complaint_narrative", "").strip()
                subissue = row.get("subissue") or "Transaction Friction"
                if len(WORD_RE.findall(narrative)) >= 25 and any(
                    p.search(narrative) for p in patterns
                ):
                    records.append(
                        {
                            "complaint_id": f"cfpb_{idx}",
                            "product": f"Financial / Payment Service ({subissue})",
                            "title": f"CFPB Complaint #{idx} - {subissue}",
                            "description": narrative,
                            "source_url": (
                                f"https://www.consumerfinance.gov/data-research/consumer-complaints/search/detail/{idx}"
                            ),
                            "domain": "FINTECH_AND_SERVICE_OPERATIONS",
                            "rating": 1,
                        }
                    )
                    if len(records) >= limit:
                        break
    except Exception as exc:  # noqa: BLE001
        logger.warning("CFPB fetch error: %s", exc)

    logger.info("Collected %d CFPB consumer complaint records", len(records))
    return records


def fetch_nist_cve_batch(client: httpx.Client, limit: int = 4000) -> list[dict[str, Any]]:
    """Fetch hardware, firmware, and protocol defect vulnerabilities from NIST NVD / CVE."""
    logger.info("Fetching NIST CVE firmware & security defect records...")
    patterns = [
        re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, cue.split())) + r"(?!\w)", re.IGNORECASE)
        for cue in DEFAULT_CUES
    ]
    records: list[dict[str, Any]] = []
    url = "https://huggingface.co/datasets/stasvinokur/cve-and-cwe-dataset-1999-2025/resolve/main/CVE_CWE_2025.csv"

    try:
        resp = client.get(url, headers={"Range": "bytes=0-6000000"})
        if resp.status_code in (200, 206):
            reader = csv.DictReader(io.StringIO(resp.text))
            for row in reader:
                cve_id = row.get("CVE-ID", "")
                desc = row.get("DESCRIPTION", "").strip()
                severity = row.get("SEVERITY", "MEDIUM")
                cwe_id = row.get("CWE-ID", "")
                if (
                    cve_id
                    and len(WORD_RE.findall(desc)) >= 20
                    and any(p.search(desc) for p in patterns)
                ):
                    records.append(
                        {
                            "complaint_id": cve_id,
                            "product": f"Firmware / Protocol Component ({cwe_id or 'Defect'})",
                            "title": f"NIST Vulnerability {cve_id} ({severity})",
                            "description": desc,
                            "source_url": f"https://nvd.nist.gov/vuln/detail/{cve_id}",
                            "domain": "CYBERSECURITY_AND_FIRMWARE_DEFECTS",
                            "rating": 1,
                        }
                    )
                    if len(records) >= limit:
                        break
    except Exception as exc:  # noqa: BLE001
        logger.warning("NIST CVE fetch error: %s", exc)

    logger.info("Collected %d NIST CVE vulnerability records", len(records))
    return records


def fetch_support_tickets_batch(client: httpx.Client, limit: int = 2000) -> list[dict[str, Any]]:
    """Fetch customer support escalation and service incident tickets."""
    logger.info("Fetching customer support escalation incident tickets...")
    patterns = [
        re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, cue.split())) + r"(?!\w)", re.IGNORECASE)
        for cue in DEFAULT_CUES
    ]
    records: list[dict[str, Any]] = []
    url = "https://huggingface.co/datasets/Tobi-Bueck/customer-support-tickets/resolve/main/dataset-tickets-multi-lang-4-20k.csv"

    try:
        resp = client.get(url, headers={"Range": "bytes=0-10000000"})
        if resp.status_code in (200, 206):
            reader = csv.DictReader(io.StringIO(resp.text))
            for idx, row in enumerate(reader):
                if row.get("language") == "en":
                    subject = row.get("subject", "Incident")
                    body = row.get("body", "").strip()
                    text = f"{subject} {body}".strip()
                    ticket_type = row.get("type", "Incident")
                    priority = row.get("priority", "medium")
                    if len(WORD_RE.findall(text)) >= 25 and any(p.search(text) for p in patterns):
                        records.append(
                            {
                                "review_id": f"ticket_{idx}",
                                "product": f"SaaS / Service Component ({ticket_type})",
                                "title": f"Support Ticket #{idx}: {subject} ({priority})",
                                "text": text,
                                "rating": 1 if priority in {"high", "critical"} else 2,
                                "source_url": "https://huggingface.co/datasets/Tobi-Bueck/customer-support-tickets",
                                "domain": "SERVICE_OPERATIONS_AND_CUSTOMER_FRICTION",
                            }
                        )
                        if len(records) >= limit:
                            break
    except Exception as exc:  # noqa: BLE001
        logger.warning("Support tickets fetch error: %s", exc)

    logger.info("Collected %d Customer Support Ticket records", len(records))
    return records


def fetch_steam_batch(client: httpx.Client, limit: int = 500) -> list[dict[str, Any]]:
    """Fetch desktop software, rendering, and GPU failure reports from Steam."""
    logger.info("Fetching Steam desktop software & rendering failure reviews...")
    patterns = [
        re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, cue.split())) + r"(?!\w)", re.IGNORECASE)
        for cue in DEFAULT_CUES
    ]
    records: list[dict[str, Any]] = []
    url = "https://huggingface.co/datasets/ksang/steamreviews/resolve/main/dataset.csv"

    try:
        resp = client.get(url, headers={"Range": "bytes=0-8000000"})
        if resp.status_code in (200, 206):
            reader = csv.DictReader(io.StringIO(resp.text))
            for idx, row in enumerate(reader):
                score = str(row.get("review_score") or "")
                text = (row.get("review_text") or "").strip()
                app_id = row.get("app_id") or "0"
                app_name = row.get("app_name") or "Desktop Application"
                if (
                    score == "-1"
                    and len(WORD_RE.findall(text)) >= 25
                    and any(p.search(text) for p in patterns)
                ):
                    records.append(
                        {
                            "review_id": f"steam_{app_id}_{idx}",
                            "product": f"Desktop Software ({app_name})",
                            "title": f"Steam Review: {app_name} (App #{app_id})",
                            "text": text,
                            "rating": 1,
                            "source_url": f"https://store.steampowered.com/app/{app_id}",
                            "domain": "DESKTOP_SOFTWARE_AND_GRAPHICS_DRIVERS",
                        }
                    )
                    if len(records) >= limit:
                        break
    except Exception as exc:  # noqa: BLE001
        logger.warning("Steam reviews fetch error: %s", exc)

    logger.info("Collected %d Steam software failure records", len(records))
    return records


def fetch_yelp_batch(client: httpx.Client, limit: int = 500) -> list[dict[str, Any]]:
    """Fetch physical location and point-of-sale operational failure reviews from Yelp."""
    logger.info("Fetching Yelp physical service operations failure reviews...")
    patterns = [
        re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, cue.split())) + r"(?!\w)", re.IGNORECASE)
        for cue in DEFAULT_CUES
    ]
    records: list[dict[str, Any]] = []
    url = "https://huggingface.co/datasets/codyburker/yelp_review_sampled/resolve/main/x_train_sampled_yelp_data.csv"

    try:
        resp = client.get(url, headers={"Range": "bytes=0-6000000"})
        if resp.status_code in (200, 206):
            reader = csv.DictReader(io.StringIO(resp.text))
            for idx, row in enumerate(reader):
                try:
                    stars = float(row.get("stars") or 5)
                    text = (row.get("text") or "").strip()
                    date = row.get("date") or "2023"
                    if (
                        stars <= 2.0
                        and len(WORD_RE.findall(text)) >= 25
                        and any(p.search(text) for p in patterns)
                    ):
                        records.append(
                            {
                                "review_id": f"yelp_{idx}",
                                "product": "Retail / Service Facility",
                                "title": f"Yelp Review #{idx} ({date})",
                                "text": text,
                                "rating": stars,
                                "source_url": "https://www.yelp.com",
                                "domain": "PHYSICAL_SERVICE_OPERATIONS",
                            }
                        )
                        if len(records) >= limit:
                            break
                except (ValueError, TypeError):
                    continue
    except Exception as exc:  # noqa: BLE001
        logger.warning("Yelp fetch error: %s", exc)

    logger.info("Collected %d Yelp operational failure records", len(records))
    return records


def main() -> int:
    start_time = time.time()
    logger.info("Starting Full-Scale Evidence Pool Builder -> %s", DB_PATH)

    with httpx.Client(
        timeout=35.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        # 1. Hardware: Amazon 12 Multi-Domain Categories
        amazon_categories = [
            "Appliances",
            "Electronics",
            "Cell_Phones_and_Accessories",
            "Automotive",
            "Tools_and_Home_Improvement",
            "Pet_Supplies",
            "Industrial_and_Scientific",
            "Office_Products",
            "Musical_Instruments",
            "Sports_and_Outdoors",
            "Home_and_Kitchen",
            "Video_Games",
        ]
        amazon_all: list[dict[str, Any]] = []
        for cat in amazon_categories:
            amazon_all.extend(stream_amazon_category(client, cat, target_count=800))

        # 2. Mobile UX: Google Play Reviews
        gplay_reviews = fetch_full_google_play(client, max_per_star=1000)

        # 3. Customer Service & Service Friction: Trustpilot
        trustpilot = fetch_trustpilot_batch(client, limit=1200)

        # 4. Financial & Payment Systems: CFPB Complaints
        cfpb = fetch_cfpb_batch(client, limit=2500)

        # 5. Cloud & Infrastructure: Dan Luu Postmortems
        postmortems = fetch_dan_luu_all(client)

        # 6. Vehicles & Sensors: NHTSA Complaints
        nhtsa = fetch_nhtsa_batch(client)

        # 7. Wearables & Medical: openFDA MAUDE
        openfda = fetch_openfda_batch(client, total_events=400)

        # 8. Safety & Hazards: CPSC Recalls
        cpsc = fetch_cpsc_batch(client, limit=350)

        # 9. Cybersecurity & Firmware Defects: NIST NVD / CVE
        cve_records = fetch_nist_cve_batch(client, limit=4000)

        # 10. Service & Support Escalations: Customer Support Tickets
        support_tickets = fetch_support_tickets_batch(client, limit=2000)

        # 11. Desktop Software & GPU Drivers: Steam Reviews
        steam_reviews = fetch_steam_batch(client, limit=500)

        # 12. Physical Service & POS Operations: Yelp
        yelp_reviews = fetch_yelp_batch(client, limit=500)

    # Combine corpora by domain for curation and deduplication across all 12 public datasets
    corpora: list[tuple[str, str, list[dict[str, Any]]]] = [
        ("amazon", "CONNECTED_HARDWARE_IOT", amazon_all),
        ("google_play", "MOBILE_UX_AND_SOFTWARE_FRICTION", gplay_reviews),
        ("trustpilot", "CUSTOMER_SERVICE_AND_OPERATIONS", trustpilot),
        ("cfpb", "FINTECH_AND_SERVICE_OPERATIONS", cfpb),
        ("dan_luu_postmortems", "CLOUD_INFRASTRUCTURE_AND_APIS", postmortems),
        ("nhtsa", "PHYSICAL_SAFETY_AND_VEHICLES", nhtsa),
        ("fda", "WEARABLES_AND_DIGITAL_HEALTH", openfda),
        ("cpsc", "CONSUMER_PRODUCT_SAFETY", cpsc),
        ("nist_cve", "CYBERSECURITY_AND_FIRMWARE_DEFECTS", cve_records),
        ("customer_support", "SERVICE_OPERATIONS_AND_CUSTOMER_FRICTION", support_tickets),
        ("steam", "DESKTOP_SOFTWARE_AND_GRAPHICS_DRIVERS", steam_reviews),
        ("yelp", "PHYSICAL_SERVICE_OPERATIONS", yelp_reviews),
    ]

    total_curated = 0
    with EvidenceStore(DB_PATH) as store:
        for source_type, domain, raw_records in corpora:
            logger.info(
                "Processing %s (%s): %d raw records...", domain, source_type, len(raw_records)
            )
            rated = filter_by_rating(raw_records)
            cues = filter_by_mechanism_cues(rated, min_words=25)
            deduped = deduplicate_by_jaccard(cues, threshold=0.6)
            written = ingest_records_to_store(deduped, store, domain, source_type)
            logger.info("Ingested %d curated records into SQLite for %s", written, domain)
            total_curated += written

        total_in_db = store.count()

    elapsed = time.time() - start_time
    logger.info(
        "Full-Scale Evidence Pool Built in %.1f seconds: %d new records written | %d total records in %s",
        elapsed,
        total_curated,
        total_in_db,
        DB_PATH,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
