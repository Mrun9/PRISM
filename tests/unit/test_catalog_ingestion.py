"""Unit tests for the catalog curation and ingestion pipeline (TASK-7.1)."""

from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path

import pytest

from prism.contracts.evidence import EvidenceSourceType
from prism.memory.evidence_store import EvidenceStore
from scripts.ingest_catalogs import (
    _read_records,
    _source_type,
    deduplicate_by_jaccard,
    filter_by_mechanism_cues,
    filter_by_rating,
    ingest_records_to_store,
    main,
)

# ---------------------------------------------------------------------------
# File Format Reading Tests
# ---------------------------------------------------------------------------


def test_read_records_json_list(tmp_path: Path):
    file_path = tmp_path / "reviews.json"
    records = [{"text": "Sample 1", "rating": 2}, {"text": "Sample 2", "rating": 1}]
    file_path.write_text(json.dumps(records), encoding="utf-8")
    loaded = _read_records(file_path)
    assert len(loaded) == 2
    assert loaded[0]["text"] == "Sample 1"


def test_read_records_json_dict_wrapper(tmp_path: Path):
    file_path = tmp_path / "wrapped.json"
    payload = {"records": [{"text": "Inside wrapper", "score": 2}]}
    file_path.write_text(json.dumps(payload), encoding="utf-8")
    loaded = _read_records(file_path)
    assert len(loaded) == 1
    assert loaded[0]["text"] == "Inside wrapper"


def test_read_records_jsonl_and_ndjson(tmp_path: Path):
    for ext in (".jsonl", ".ndjson"):
        file_path = tmp_path / f"feed{ext}"
        file_path.write_text('{"text": "Line 1"}\n{"text": "Line 2"}\n', encoding="utf-8")
        loaded = _read_records(file_path)
        assert len(loaded) == 2
        assert loaded[1]["text"] == "Line 2"


def test_read_records_csv(tmp_path: Path):
    file_path = tmp_path / "complaints.csv"
    with open(file_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "text", "rating"])
        writer.writeheader()
        writer.writerow({"id": "1", "text": "CSV review 1", "rating": "1"})
        writer.writerow({"id": "2", "text": "CSV review 2", "rating": "3"})
    loaded = _read_records(file_path)
    assert len(loaded) == 2
    assert loaded[0]["id"] == "1"
    assert loaded[1]["rating"] == "3"


def test_read_records_txt_and_markdown(tmp_path: Path):
    for ext in (".txt", ".md"):
        file_path = tmp_path / f"postmortem{ext}"
        file_path.write_text("Detailed postmortem report text.", encoding="utf-8")
        loaded = _read_records(file_path)
        assert len(loaded) == 1
        assert "postmortem report text" in loaded[0]["text"]
        assert loaded[0]["title"] == "postmortem"


def test_read_records_gzipped_files(tmp_path: Path):
    # Test .jsonl.gz
    jsonl_gz = tmp_path / "stream.jsonl.gz"
    with gzip.open(jsonl_gz, "wt", encoding="utf-8") as f:
        f.write('{"text": "Gzipped jsonl line 1"}\n{"text": "Gzipped jsonl line 2"}\n')
    loaded = _read_records(jsonl_gz)
    assert len(loaded) == 2
    assert loaded[0]["text"] == "Gzipped jsonl line 1"

    # Test .csv.gz
    csv_gz = tmp_path / "data.csv.gz"
    with gzip.open(csv_gz, "wt", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["text", "score"])
        writer.writeheader()
        writer.writerow({"text": "Gzipped CSV", "score": "2"})
    loaded_csv = _read_records(csv_gz)
    assert len(loaded_csv) == 1
    assert loaded_csv[0]["text"] == "Gzipped CSV"


def test_read_records_unsupported_format(tmp_path: Path):
    file_path = tmp_path / "unsupported.pdf"
    file_path.write_text("Dummy binary content", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported input format"):
        _read_records(file_path)


# ---------------------------------------------------------------------------
# Rating and Sentiment Filter Tests
# ---------------------------------------------------------------------------


def test_filter_by_rating_standard_and_sentiment():
    records = [
        {"id": "r1", "rating": 1, "text": "Terrible"},
        {"id": "r2", "rating": 2.5, "text": "Poor"},
        {"id": "r3", "rating": 3, "text": "Average"},
        {"id": "r4", "rating": 4, "text": "Good"},
        {"id": "r5", "rating": 5, "text": "Great"},
        {"id": "r6", "score": 2, "text": "Buggy"},
        {"id": "r7", "star_rating": 3, "text": "Mediocre"},
        {
            "id": "r8",
            "rating": 5,
            "sentiment": "negative",
            "text": "Misleading",
        },  # 5 stars but negative
        {"id": "r9", "sentiment": "neg", "text": "Unrated negative"},
        {"id": "r10", "sentiment": "positive", "text": "Unrated positive"},
        {"id": "r11", "text": "Neutral unrated incident report"},
    ]
    filtered = filter_by_rating(records, max_rating=3)
    kept_ids = [r["id"] for r in filtered]
    assert "r1" in kept_ids
    assert "r2" in kept_ids
    assert "r3" in kept_ids
    assert "r6" in kept_ids
    assert "r7" in kept_ids
    assert "r8" in kept_ids  # Negative sentiment overrides
    assert "r9" in kept_ids  # Negative sentiment kept
    assert "r11" in kept_ids  # Unrated incident kept
    assert "r4" not in kept_ids  # 4 stars dropped
    assert "r5" not in kept_ids  # 5 stars dropped
    assert "r10" not in kept_ids  # Positive unrated dropped


# ---------------------------------------------------------------------------
# Mechanism Cue and Word Count Filter Tests
# ---------------------------------------------------------------------------


def test_filter_by_mechanism_cues():
    long_no_cue = (
        "This is an exceptionally long review describing how deeply unhappy I was with the overall delivery "
        "experience and packaging because the box arrived crushed and the customer service representative "
        "did not answer my simple questions and kept putting me on hold for over thirty minutes which made "
        "me extremely frustrated and angry with this whole purchasing process and company."
    )
    assert len(long_no_cue.split()) > 50

    short_with_cue = "The motor jammed and stopped."  # < 50 words
    assert len(short_with_cue.split()) < 50

    long_with_cue = (
        "We bought this device for our kitchen counter and initially it seemed to operate fine. "
        "However after two weeks of continuous daily usage the dispensing mechanism completely jammed "
        "because the small plastic gear could not handle the torque required to rotate the internal hopper wheel. "
        "We tried cleaning it thoroughly but it failed again immediately."
    )
    assert len(long_with_cue.split()) > 50

    records = [
        {"id": "1", "text": long_no_cue},
        {"id": "2", "text": short_with_cue},
        {"id": "3", "text": long_with_cue},
        {"id": "4", "text": long_with_cue.replace("jammed", "pyjama")},  # Substring non-match
    ]
    filtered = filter_by_mechanism_cues(records, min_words=50)
    assert len(filtered) == 1
    assert filtered[0]["id"] == "3"


def test_filter_by_mechanism_cues_multiword_phrase():
    long_text = (
        "Every single morning when our Wi-Fi router reboots, the connection to the cloud server "
        "is lost and the internal software gets stuck. The connection timed out repeatedly and "
        "never recovered until we performed a hard power cycle. Having to do this every day is unacceptable "
        "for a premium hardware device."
    )
    assert len(long_text.split()) > 20
    records = [{"id": "timed_out_review", "text": long_text}]
    filtered = filter_by_mechanism_cues(records, min_words=20)
    assert len(filtered) == 1


# ---------------------------------------------------------------------------
# Jaccard Deduplication Tests
# ---------------------------------------------------------------------------


def test_deduplicate_by_jaccard_groups_near_duplicates():
    text_a = (
        "The rotary dispenser motor stalled when trying to push large kibble through the narrow funnel. "
        "The gears stripped and the pet missed dinner entirely."
    )
    text_b = (
        "The rotary dispenser motor stalled when trying to push large kibble through the narrow chute. "
        "The gears stripped and my dog missed dinner entirely."
    )
    text_c = (
        "Basement Wi-Fi signal drops constantly, causing the app to report false available washers. "
        "Walked down four flights of stairs carrying two full baskets."
    )

    records = [
        {"id": "rec_1", "product": "Feeder", "domain": "Hardware", "text": text_a},
        {
            "id": "rec_2",
            "product": "Feeder",
            "domain": "Hardware",
            "text": text_b,
        },  # Near duplicate
        {
            "id": "rec_3",
            "product": "Feeder",
            "domain": "Hardware",
            "text": text_c,
        },  # Different failure
    ]

    deduped = deduplicate_by_jaccard(records, threshold=0.6)
    assert len(deduped) == 2
    kept_ids = {r["id"] for r in deduped}
    assert "rec_3" in kept_ids
    assert len(kept_ids.intersection({"rec_1", "rec_2"})) == 1


def test_deduplicate_by_jaccard_partitions_by_product_and_domain():
    text = "The internal battery died after three days and device refused to turn back on."
    # Same complaint across two DIFFERENT products must NOT be merged
    records = [
        {"id": "p1", "product": "Smart Backpack", "domain": "Hardware", "text": text},
        {"id": "p2", "product": "Smart Pet Feeder", "domain": "Hardware", "text": text},
    ]
    deduped = deduplicate_by_jaccard(records, threshold=0.5)
    assert len(deduped) == 2


def test_deduplicate_by_jaccard_invalid_threshold():
    with pytest.raises(ValueError, match="threshold must be between 0 and 1"):
        deduplicate_by_jaccard([], threshold=1.5)


# ---------------------------------------------------------------------------
# Source Type Mapping and Ingestion Tests
# ---------------------------------------------------------------------------


def test_source_type_aliases():
    assert _source_type("amazon") == EvidenceSourceType.APP_REVIEWS
    assert _source_type("google_play") == EvidenceSourceType.APP_REVIEWS
    assert _source_type("cfpb") == EvidenceSourceType.COMPLAINT_DATASET
    assert _source_type("nhtsa") == EvidenceSourceType.COMPLAINT_DATASET
    assert _source_type("fda") == EvidenceSourceType.COMPLAINT_DATASET
    assert _source_type("cpsc") == EvidenceSourceType.COMPLAINT_DATASET
    assert _source_type("dan_luu_postmortems") == EvidenceSourceType.INDUSTRY_BENCHMARK
    assert _source_type("WEB_SEARCH") == EvidenceSourceType.WEB_SEARCH


def test_source_type_invalid():
    with pytest.raises(ValueError, match="Unknown source type"):
        _source_type("invalid_fake_source")


def test_ingest_records_to_store_populates_sqlite(tmp_path: Path):
    db_path = tmp_path / "test_ingest.db"
    store = EvidenceStore(db_path)

    records = [
        {
            "id": "rev_001",
            "text": "The motor stalled on 14mm kibble and stripped plastic gears.",
            "title": "Auger Jam Issue",
            "parent_asin": "B08PETLIBRO",
            "taxonomy_category": "OPERATIONS_AND_SCALABILITY",
            "source_url": "https://amazon.com/dp/B08PETLIBRO",
        },
        {
            "id": "rev_002",
            "content": "Optical sensor dust coating triggered 20 false jam alarms daily.",
            "generic_name": "Pet Feeder Sensor",
            "issue": "USER_BEHAVIOR",
        },
    ]

    count = ingest_records_to_store(
        records, store, domain="Connected Hardware", source_type="amazon"
    )
    assert count == 2
    assert store.count() == 2

    # Query back using FTS5 search
    results = store.search("stripped gears")
    assert len(results) >= 1
    assert results[0].domain == "Connected Hardware"
    assert results[0].verified is False
    assert results[0].taxonomy_category == "OPERATIONS_AND_SCALABILITY"
    assert results[0].source_type == EvidenceSourceType.APP_REVIEWS

    store.close()


# ---------------------------------------------------------------------------
# CLI End-to-End Test
# ---------------------------------------------------------------------------


def test_cli_ingest_catalogs(tmp_path: Path):
    input_file = tmp_path / "reviews.jsonl"
    body = (
        "We used this pet feeder for several weeks without any trouble until one afternoon "
        "when the dispensing chute became completely jammed by larger than normal kibble. "
        "The internal drive motor stalled and the gears made a horrible grinding noise until it broke. "
        "Our pet was left without food until we returned home late in the evening."
    )
    input_file.write_text(
        json.dumps({"id": "cli_1", "text": body, "rating": 1, "product": "Feeder"}) + "\n",
        encoding="utf-8",
    )
    db_path = tmp_path / "cli_evidence.db"

    exit_code = main(
        [
            "--input-file",
            str(input_file),
            "--source-type",
            "amazon",
            "--domain",
            "Connected Hardware",
            "--db-path",
            str(db_path),
        ]
    )
    assert exit_code == 0

    with EvidenceStore(db_path) as store:
        assert store.count() == 1
        item = store.search("grinding noise")[0]
        assert item.verified is False
        assert item.domain == "Connected Hardware"


def test_ingestion_requires_explicit_source_verification():
    with EvidenceStore(":memory:") as store:
        ingest_records_to_store(
            [
                {"text": "Motor stalled", "source_url": "https://example.com/product"},
                {
                    "text": "Sensor failed",
                    "source_url": "https://example.com/review/123",
                    "source_verified": True,
                },
            ],
            store,
            domain="hardware",
            source_type="amazon",
        )
        assert store.search("motor")[0].verified is False
        assert store.search("sensor")[0].verified is True
