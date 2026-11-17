"""Curate public failure records and add them to PRISM's evidence store."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "src"))

from prism.contracts.evidence import EvidenceItem, EvidenceSourceType
from prism.memory.evidence_store import EvidenceStore

DEFAULT_CUES = {
    # 1. Mechanical, Structural & Physical (FMEA: Mechanical Obstruction, Fracture, Wear, Thermal)
    "jam",
    "jams",
    "jammed",
    "jamming",
    "stall",
    "stalls",
    "stalled",
    "stalling",
    "shear",
    "shears",
    "sheared",
    "shearing",
    "strip",
    "strips",
    "stripped",
    "stripping",
    "crack",
    "cracks",
    "cracked",
    "cracking",
    "fracture",
    "fractures",
    "fractured",
    "shatter",
    "shattered",
    "tear",
    "tears",
    "torn",
    "bend",
    "bends",
    "bent",
    "warp",
    "warps",
    "warped",
    "buckle",
    "buckled",
    "snag",
    "snags",
    "snagged",
    "bind",
    "binds",
    "binding",
    "seize",
    "seizes",
    "seized",
    "seizing",
    "loose",
    "loosened",
    "wobble",
    "wobbly",
    "rattle",
    "rattling",
    "detach",
    "detached",
    "dislodge",
    "dislodged",
    "overheat",
    "overheats",
    "overheated",
    "overheating",
    "burn",
    "burns",
    "burned",
    "burnt",
    "burning",
    "melt",
    "melts",
    "melted",
    "melting",
    "scorch",
    "scorched",
    "smoke",
    "smoking",
    "leak",
    "leaks",
    "leaked",
    "leaking",
    "leakage",
    "seep",
    "seeps",
    "seeped",
    "seeping",
    "drip",
    "drips",
    "dripped",
    "spill",
    "spills",
    "spilled",
    "overflow",
    "overflows",
    "overflowed",
    "clog",
    "clogs",
    "clogged",
    "clogging",
    "blockage",
    "blocked",
    "rupture",
    "ruptured",
    "grind",
    "grinds",
    "grinding",
    # 2. Electrical, Battery & Power (FMEA: Electrical Fault, Degradation)
    "shut off",
    "shut down",
    "shuts off",
    "shuts down",
    "power down",
    "powers down",
    "turn off",
    "turns off",
    "blackout",
    "brownout",
    "drain",
    "drains",
    "drained",
    "draining",
    "deplete",
    "depleted",
    "depleting",
    "won't charge",
    "wont charge",
    "not charging",
    "short circuit",
    "shorted",
    "shorting",
    "spark",
    "sparks",
    "sparked",
    "sparking",
    "flicker",
    "flickers",
    "flickered",
    "flickering",
    "blown fuse",
    "voltage drop",
    # 3. Software, Firmware & Connectivity (ISO/IEC 25010: Reliability, Performance, Interoperability)
    "crash",
    "crashes",
    "crashed",
    "crashing",
    "freeze",
    "freezes",
    "frozen",
    "freezing",
    "lockup",
    "locked up",
    "hang",
    "hangs",
    "hung",
    "hanging",
    "force close",
    "force quit",
    "disconnect",
    "disconnects",
    "disconnected",
    "disconnecting",
    "connection drop",
    "lost connection",
    "offline",
    "unpaired",
    "pairing failure",
    "desync",
    "desynchronized",
    "out of sync",
    "sync issue",
    "timed out",
    "timeout",
    "timeouts",
    "latency",
    "lag",
    "laggy",
    "lagging",
    "delay",
    "delayed",
    "glitch",
    "glitches",
    "glitched",
    "corrupt",
    "corrupted",
    "corruption",
    "memory leak",
    "boot loop",
    "infinite loop",
    "reboot",
    "reboots",
    "rebooted",
    "rebooting",
    "restart",
    "restarts",
    "restarted",
    "restarting",
    "unresponsive",
    "false alarm",
    "false alarms",
    "false positive",
    "false positives",
    "alert fatigue",
    "nuisance notification",
    "muted",
    # 4. Operations, Access & Human Friction (Norman / FMEA: Systemic Operational Lockout)
    "outage",
    "outages",
    "downtime",
    "server down",
    "service down",
    "lockout",
    "locked out",
    "unauthorized",
    "access denied",
    "kicked out",
    "logged out",
    "overcharge",
    "overcharged",
    "double charge",
    "double billed",
    "refund refused",
    "refused",
    "workaround",
    "workarounds",
    "manual reset",
    "factory reset",
    # 5. Physical Safety, Hazards & Transport (CPSC, NHTSA, FDA)
    "hazard",
    "injury",
    "electric shock",
    "shocked",
    "fire hazard",
    "choking hazard",
    "chemical burn",
    "off-gassing",
    "toxic fumes",
    "brake failure",
    "loss of steering",
    "steering lock",
    "phantom braking",
    "unintended acceleration",
    "airbag failure",
    "stalled on highway",
}
STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "but",
    "by",
    "for",
    "from",
    "had",
    "has",
    "have",
    "i",
    "in",
    "into",
    "is",
    "it",
    "its",
    "of",
    "on",
    "or",
    "our",
    "that",
    "the",
    "their",
    "there",
    "these",
    "this",
    "to",
    "was",
    "were",
    "with",
    "you",
    "your",
}
WORD_RE = re.compile(r"\b[\w]+(?:['’-][\w]+)*\b", re.UNICODE)


def _first_text(record: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _body(record: dict[str, Any]) -> str:
    body = _first_text(
        record,
        "text",
        "content",
        "complaint_what_happened",
        "summary",
        "ReportDescription",
        "body",
        "description",
    )
    if body:
        return body
    mdr_text = record.get("mdr_text")
    entries = mdr_text if isinstance(mdr_text, list) else [mdr_text]
    return " ".join(
        entry["text"].strip()
        for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("text"), str) and entry["text"].strip()
    )


def _product(record: dict[str, Any]) -> str:
    product = _first_text(
        record,
        "parent_asin",
        "appId",
        "product",
        "ProductCategory",
        "generic_name",
        "product_ref",
        "analog_product",
    )
    if product:
        return product
    devices = record.get("device")
    entries = devices if isinstance(devices, list) else [devices]
    return next(
        (
            entry["generic_name"].strip()
            for entry in entries
            if isinstance(entry, dict)
            and isinstance(entry.get("generic_name"), str)
            and entry["generic_name"].strip()
        ),
        "",
    )


def filter_by_rating(records: list[dict], max_rating: int = 3) -> list[dict]:
    """Keep low-rated reviews, negative sentiment, and unrated incident records."""
    filtered: list[dict] = []
    for record in records:
        raw_sentiment = next(
            (
                record[key]
                for key in ("sentiment", "sentiment_label", "label")
                if record.get(key) is not None
            ),
            "",
        )
        sentiment = str(raw_sentiment).strip().casefold()
        negative = (
            sentiment in {"negative", "neg", "very negative", "1", "0"}
            or record.get("negative") is True
        )
        rating = next(
            (
                record[key]
                for key in ("rating", "score", "star_rating")
                if record.get(key) is not None
            ),
            None,
        )
        if rating is not None:
            try:
                if float(rating) <= max_rating or negative:
                    filtered.append(record)
            except (TypeError, ValueError):
                continue
            continue
        if not sentiment or negative:
            filtered.append(record)
    return filtered


def filter_by_mechanism_cues(
    records: list[dict], min_words: int = 25, cues: set[str] | None = None
) -> list[dict]:
    """Require a substantive body and at least one whole-word failure cue."""
    active_cues = DEFAULT_CUES if cues is None else cues
    patterns = [
        re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, cue.casefold().split())) + r"(?!\w)")
        for cue in active_cues
        if cue.strip()
    ]
    return [
        record
        for record in records
        if len(WORD_RE.findall(_body(record))) >= min_words
        and any(pattern.search(_body(record).casefold()) for pattern in patterns)
    ]


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in (word.casefold() for word in WORD_RE.findall(text))
        if token not in STOP_WORDS
    }


def deduplicate_by_jaccard(records: list[dict], threshold: float = 0.6) -> list[dict]:
    """Merge connected near-duplicate groups within a product and domain."""
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must be between 0 and 1")
    parents = list(range(len(records)))
    tokens = [_tokens(_body(record)) for record in records]
    partitions: dict[tuple[str, str], list[int]] = defaultdict(list)

    def root(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for index, record in enumerate(records):
        key = (str(record.get("domain", "")).casefold(), _product(record).casefold())
        partitions[key].append(index)

    for indices in partitions.values():
        for offset, left in enumerate(indices):
            for right in indices[offset + 1 :]:
                union = tokens[left] | tokens[right]
                similarity = len(tokens[left] & tokens[right]) / len(union) if union else 0.0
                if similarity >= threshold:
                    parents[root(right)] = root(left)

    groups: dict[int, list[int]] = defaultdict(list)
    for index in range(len(records)):
        groups[root(index)].append(index)
    winners = {
        max(indices, key=lambda index: (len(WORD_RE.findall(_body(records[index]))), -index))
        for indices in groups.values()
    }
    return [record for index, record in enumerate(records) if index in winners]


def _source_type(value: str) -> EvidenceSourceType:
    aliases = {
        "amazon": EvidenceSourceType.APP_REVIEWS,
        "amazon_reviews_2023": EvidenceSourceType.APP_REVIEWS,
        "google_play": EvidenceSourceType.APP_REVIEWS,
        "google_play_reviews": EvidenceSourceType.APP_REVIEWS,
        "trustpilot": EvidenceSourceType.APP_REVIEWS,
        "trustpilot_reviews": EvidenceSourceType.APP_REVIEWS,
        "steam": EvidenceSourceType.APP_REVIEWS,
        "steam_reviews": EvidenceSourceType.APP_REVIEWS,
        "yelp": EvidenceSourceType.APP_REVIEWS,
        "yelp_reviews": EvidenceSourceType.APP_REVIEWS,
        "reviews": EvidenceSourceType.APP_REVIEWS,
        "cfpb": EvidenceSourceType.COMPLAINT_DATASET,
        "customer_support": EvidenceSourceType.COMPLAINT_DATASET,
        "customer_support_tickets": EvidenceSourceType.COMPLAINT_DATASET,
        "nhtsa": EvidenceSourceType.COMPLAINT_DATASET,
        "fda": EvidenceSourceType.COMPLAINT_DATASET,
        "cpsc": EvidenceSourceType.COMPLAINT_DATASET,
        "cve": EvidenceSourceType.INDUSTRY_BENCHMARK,
        "nist_cve": EvidenceSourceType.INDUSTRY_BENCHMARK,
        "postmortem": EvidenceSourceType.INDUSTRY_BENCHMARK,
        "dan_luu_postmortems": EvidenceSourceType.INDUSTRY_BENCHMARK,
    }
    normalized = value.strip().casefold().replace("-", "_")
    try:
        return aliases.get(normalized) or EvidenceSourceType(normalized.upper())
    except ValueError as exc:
        choices = ", ".join(member.value for member in EvidenceSourceType)
        raise ValueError(
            f"Unknown source type {value!r}; choose {choices} or a dataset alias"
        ) from exc


def ingest_records_to_store(
    records: list[dict], evidence_store: EvidenceStore, domain: str, source_type: str
) -> int:
    """Validate and persist a batch of curated records; return the number written."""
    source = _source_type(source_type)
    items: list[EvidenceItem] = []
    for record in records:
        content = _body(record)
        if not content:
            continue
        product = _product(record)
        raw_id = next(
            (
                str(record[key])
                for key in ("id", "review_id", "complaint_id", "event_key", "report_id")
                if record.get(key) is not None
            ),
            "",
        )
        reference = _first_text(record, "source_reference", "source_url", "url", "link")
        if not reference:
            reference = f"{source_type}:{raw_id or product or domain}"
        digest = hashlib.sha256(
            f"{source.value}\0{domain}\0{reference}\0{content}".encode()
        ).hexdigest()[:24]
        title = _first_text(record, "title", "canonical_title", "issue", "component")
        category = _first_text(
            record, "taxonomy_category", "taxonomy_dimension", "issue", "component"
        )
        items.append(
            EvidenceItem(
                id=f"catalog_{digest}",
                source_type=source,
                source_reference=reference,
                domain=domain,
                taxonomy_category=category,
                title_or_context=title or product or domain,
                content=content,
                # Corpus ingestion proves only that a record was obtained. Source
                # verification requires an explicit item-level review upstream.
                verified=record.get("source_verified") is True,
            )
        )
    evidence_store.add_items(items)
    return len(items)


def _read_records(path: Path) -> list[dict[str, Any]]:
    suffixes = path.suffixes
    opener = gzip.open if suffixes and suffixes[-1] == ".gz" else open
    format_suffix = (
        suffixes[-2] if suffixes and suffixes[-1] == ".gz" and len(suffixes) > 1 else path.suffix
    )
    with opener(path, "rt", encoding="utf-8") as handle:
        if format_suffix in {".jsonl", ".ndjson"}:
            records = [json.loads(line) for line in handle if line.strip()]
        elif format_suffix == ".csv":
            records = list(csv.DictReader(handle))
        elif format_suffix in {".md", ".txt"}:
            records = [{"title": path.stem, "text": handle.read(), "source_reference": str(path)}]
        elif format_suffix == ".json":
            payload = json.load(handle)
            if isinstance(payload, list):
                records = payload
            elif isinstance(payload, dict):
                records = next(
                    (
                        payload[key]
                        for key in ("records", "reviews", "items", "results")
                        if isinstance(payload.get(key), list)
                    ),
                    [payload],
                )
            else:
                raise ValueError("JSON input must contain records or a record list")
        else:
            raise ValueError(f"Unsupported input format: {path}")
    if not all(isinstance(record, dict) for record in records):
        raise ValueError("Every input record must be a JSON object")
    return records


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Curate failure records into PRISM evidence")
    parser.add_argument("--input-file", type=Path, required=True)
    parser.add_argument("--source-type", required=True)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--min-words", type=int, default=25)
    parser.add_argument("--db-path", type=Path, default=Path("./data/prism_evidence.db"))
    args = parser.parse_args(argv)
    try:
        records = _read_records(args.input_file)
        records = filter_by_rating(records)
        records = filter_by_mechanism_cues(records, min_words=args.min_words)
        records = deduplicate_by_jaccard(records)
        with EvidenceStore(args.db_path) as store:
            count = ingest_records_to_store(records, store, args.domain, args.source_type)
    except (OSError, ValueError, TypeError) as exc:
        parser.exit(1, f"Error: {exc}\n")
    print(f"Ingested {count} evidence records into {args.db_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
