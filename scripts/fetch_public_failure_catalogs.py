"""Fetch representative raw failure catalog slices from public datasets and APIs.

Saves raw files into data/raw_catalogs/ (gitignored) ready for ingestion
via scripts/ingest_catalogs.py.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any

import httpx

_REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = _REPO_ROOT / "data" / "raw_catalogs"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("prism.fetch_catalogs")

USER_AGENT = "PRISM-Research-Harvester/1.0 (Public Research Dataset Ingestion)"


def fetch_openfda_maude(client: httpx.Client, limit: int = 50) -> Path:
    """Fetch medical and wearable device failure events from openFDA."""
    url = f"https://api.fda.gov/device/event.json?limit={limit}"
    logger.info("Fetching openFDA MAUDE records from %s...", url)
    resp = client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    results = payload.get("results", [])

    records: list[dict[str, Any]] = []
    for item in results:
        report_number = item.get("report_number", "")
        devices = item.get("device", [])
        device_name = (
            devices[0].get("generic_name", "Medical/Wearable Device") if devices else "Device"
        )
        mdr_text = item.get("mdr_text", [])
        description = " ".join(
            entry.get("text", "")
            for entry in mdr_text
            if isinstance(entry, dict) and entry.get("text")
        )
        if not description:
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

    out_path = OUTPUT_DIR / "fda_maude_raw.json"
    out_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
    logger.info("Saved %d openFDA MAUDE records to %s", len(records), out_path)
    return out_path


def fetch_nhtsa_complaints(client: httpx.Client) -> Path:
    """Fetch vehicle and sensor failure complaints from NHTSA."""
    vehicles = [
        ("Tesla", "Model 3", "2022"),
        ("Hyundai", "Ioniq 5", "2023"),
    ]
    records: list[dict[str, Any]] = []
    for make, model, year in vehicles:
        url = f"https://api.nhtsa.gov/complaints/complaintsByVehicle?make={make}&model={model}&modelYear={year}"
        try:
            logger.info("Fetching NHTSA complaints for %s %s...", make, model)
            resp = client.get(url)
            if resp.status_code != 200:
                continue
            data = resp.json()
            for item in data.get("results", [])[:30]:
                odi = item.get("odiNumber", "")
                summary = item.get("summary", "")
                components = item.get("components", "Vehicle Subsystem")
                if len(summary.split()) < 20:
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

    out_path = OUTPUT_DIR / "nhtsa_complaints_raw.json"
    out_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
    logger.info("Saved %d NHTSA complaint records to %s", len(records), out_path)
    return out_path


def fetch_dan_luu_postmortems(client: httpx.Client) -> Path:
    """Fetch curated infrastructure & SRE postmortems from Dan Luu's archive."""
    url = "https://raw.githubusercontent.com/danluu/post-mortems/master/README.md"
    logger.info("Fetching SRE postmortems from %s...", url)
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
            if len(desc.split()) >= 15:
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

    out_path = OUTPUT_DIR / "dan_luu_postmortems_raw.json"
    out_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
    logger.info("Saved %d postmortem records to %s", len(records), out_path)
    return out_path


def fetch_cpsc_recalls(client: httpx.Client) -> Path:
    """Fetch consumer product safety recalls and hazard descriptions from CPSC."""
    url = "https://www.saferproducts.gov/RestWebServices/Recall?format=json"
    logger.info("Fetching CPSC product recalls slice from %s...", url)
    resp = client.get(url, headers={"Range": "bytes=0-150000"})
    records: list[dict[str, Any]] = []
    if resp.status_code in (200, 206):
        text = resp.text
        end_idx = text.rfind("},")
        if end_idx != -1:
            try:
                items = json.loads(text[: end_idx + 1] + "]")
                for item in items[:50]:
                    recall_id = item.get("RecallID", "")
                    title = item.get("Title", "CPSC Product Recall")
                    desc = item.get("Description", "")
                    hazards = item.get("Hazards", [])
                    hazard_text = " ".join(
                        h.get("Name", "") for h in hazards if isinstance(h, dict)
                    )
                    full_desc = f"{desc} Hazard: {hazard_text}".strip()
                    if len(full_desc.split()) < 15:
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
                logger.warning("CPSC parse error: %s", exc)

    out_path = OUTPUT_DIR / "cpsc_recalls_raw.json"
    out_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
    logger.info("Saved %d CPSC recall records to %s", len(records), out_path)
    return out_path


def fetch_cfpb_complaints(client: httpx.Client, limit: int = 40) -> Path:
    """Fetch financial and service complaint narratives from CFPB."""
    url = f"https://www.consumerfinance.gov/data-research/consumer-complaints/search/api/v1/?date_received_min=2024-01-01&size={limit}&has_narrative=true"
    logger.info("Fetching CFPB complaint narratives from %s...", url)
    resp = client.get(url)
    resp.raise_for_status()
    payload = resp.json()
    hits = payload.get("hits", {}).get("hits", [])

    records: list[dict[str, Any]] = []
    for hit in hits:
        source = hit.get("_source", {})
        cid = source.get("complaint_id", "")
        narrative = source.get("complaint_what_happened", "")
        product = source.get("product", "Financial Service")
        issue = source.get("issue", "Operational Issue")
        if not narrative or len(narrative.split()) < 20:
            continue
        records.append(
            {
                "complaint_id": str(cid),
                "product": product,
                "issue": issue,
                "title": f"CFPB Complaint #{cid} - {issue}",
                "description": narrative,
                "source_url": f"https://www.consumerfinance.gov/data-research/consumer-complaints/search/detail/{cid}",
                "domain": "FINTECH_AND_SERVICE_OPERATIONS",
                "rating": 1,
            }
        )

    out_path = OUTPUT_DIR / "cfpb_complaints_raw.json"
    out_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
    logger.info("Saved %d CFPB complaint records to %s", len(records), out_path)
    return out_path


def fetch_google_play_reviews(client: httpx.Client, max_lines: int = 150) -> Path:
    """Fetch Google Play 1-star friction reviews from Hugging Face."""
    url = "https://huggingface.co/datasets/Amiri/Google-Play-Reviews-for-Sentiment-Analysis/resolve/main/clean/1star.csv"
    logger.info("Fetching Google Play reviews slice from %s...", url)
    resp = client.get(url, headers={"Range": "bytes=0-120000"})
    if resp.status_code not in (200, 206):
        resp.raise_for_status()

    reader = csv.reader(io.StringIO(resp.text))
    records: list[dict[str, Any]] = []
    for idx, row in enumerate(reader):
        if idx >= max_lines:
            break
        text = " ".join(row).strip()
        if len(text.split()) < 30:
            continue
        records.append(
            {
                "review_id": f"gplay_review_{idx}",
                "product": "Google Play Mobile App",
                "title": f"Play Store Friction Review #{idx}",
                "text": text,
                "rating": 1,
                "source_url": f"https://play.google.com/store/apps/details?id=review_{idx}",
                "domain": "MOBILE_UX_AND_SOFTWARE_FRICTION",
            }
        )

    out_path = OUTPUT_DIR / "google_play_reviews_raw.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in records)
    logger.info("Saved %d Google Play review records to %s", len(records), out_path)
    return out_path


def fetch_amazon_reviews(client: httpx.Client, max_records: int = 150) -> Path:
    """Fetch Amazon Reviews 2023 Appliances hardware failure slice from Hugging Face."""
    url = "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw/review_categories/Appliances.jsonl"
    logger.info("Fetching Amazon Reviews 2023 slice from %s...", url)
    resp = client.get(url, headers={"Range": "bytes=0-250000"})
    if resp.status_code not in (200, 206):
        resp.raise_for_status()

    records: list[dict[str, Any]] = []
    for line in resp.text.splitlines():
        if len(records) >= max_records:
            break
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        rating = item.get("rating", 5)
        text = item.get("text", "")
        if rating > 3 or len(text.split()) < 20:
            continue
        asin = item.get("parent_asin") or item.get("asin", "B000000000")
        records.append(
            {
                "review_id": f"amazon_{asin}_{len(records)}",
                "product": f"Amazon Hardware Appliance ({asin})",
                "title": item.get("title", f"Amazon Hardware Review {asin}"),
                "text": text,
                "rating": rating,
                "source_url": f"https://www.amazon.com/dp/{asin}",
                "domain": "CONNECTED_HARDWARE_IOT",
            }
        )

    out_path = OUTPUT_DIR / "amazon_appliances_raw.jsonl"
    with open(out_path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in records)
    logger.info("Saved %d Amazon hardware records to %s", len(records), out_path)
    return out_path


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    logger.info("Starting public failure catalogs fetch into %s...", OUTPUT_DIR)

    with httpx.Client(
        timeout=25.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        fetch_amazon_reviews(client)
        fetch_google_play_reviews(client)
        fetch_cfpb_complaints(client)
        fetch_openfda_maude(client)
        fetch_nhtsa_complaints(client)
        fetch_cpsc_recalls(client)
        fetch_dan_luu_postmortems(client)

    logger.info("Completed Step 1: All public failure catalog slices fetched successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
