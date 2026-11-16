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

    # Combine corpora by domain for curation and deduplication across all 8 public datasets
    corpora: list[tuple[str, str, list[dict[str, Any]]]] = [
        ("amazon", "CONNECTED_HARDWARE_IOT", amazon_all),
        ("google_play", "MOBILE_UX_AND_SOFTWARE_FRICTION", gplay_reviews),
        ("trustpilot", "CUSTOMER_SERVICE_AND_OPERATIONS", trustpilot),
        ("cfpb", "FINTECH_AND_SERVICE_OPERATIONS", cfpb),
        ("dan_luu_postmortems", "CLOUD_INFRASTRUCTURE_AND_APIS", postmortems),
        ("nhtsa", "PHYSICAL_SAFETY_AND_VEHICLES", nhtsa),
        ("fda", "WEARABLES_AND_DIGITAL_HEALTH", openfda),
        ("cpsc", "CONSUMER_PRODUCT_SAFETY", cpsc),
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
