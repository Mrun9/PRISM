"""Build the six-cohort comparison input without running or scoring any model."""

from __future__ import annotations

import json

from complete_prism_research import BASE, CONSOLIDATED, DATASET, ROOT, atomic_json

COHORTS = (
    "prism",
    "prism-no-help",
    "gemini",
    "gpt-oss",
    "llama-3.3-70b-instruct",
    "sonnet",
)
DEST = CONSOLIDATED / "six_cohort_comparison_inputs.json"


def main() -> None:
    products = json.loads(DATASET.read_text())["benchmark_products"]
    entries = []
    issues = []
    for product in products:
        for cohort in COHORTS:
            path = BASE / f"{product['id']}__{cohort}__run1.json"
            if not path.is_file():
                issues.append(f"Missing: {path.relative_to(ROOT)}")
                continue
            record = json.loads(path.read_text())
            if (
                record.get("product_id") != product["id"]
                or record.get("product_name") != product["name"]
            ):
                issues.append(f"Product mismatch: {path.relative_to(ROOT)}")
            entries.append(record)
    if len(entries) != 300 or any(s.startswith("Missing:") for s in issues):
        raise RuntimeError(f"Incomplete comparison: {len(entries)}/300 records; {issues}")
    atomic_json(
        DEST,
        {
            "cohorts": list(COHORTS),
            "product_count": len(products),
            "record_count": len(entries),
            "records": entries,
            "notes": "Generation records only; no PRISM-generated evaluation scores. Historical Opus files are excluded. Existing Sonnet format issues are retained and flagged in the original validation report.",
            "issues": issues,
        },
    )
    print(f"Saved {len(entries)} records to {DEST}")


if __name__ == "__main__":
    main()
