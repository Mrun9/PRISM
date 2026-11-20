# Fifty product briefs for a blind risk-discovery comparison

`resources/datasets/benchmark_inputs_50.json` contains **inputs only**: 50 fictional
product concepts in 10 domains. It has no failure-mode answer key. Each domain has one
sparse brief, two medium briefs, and two detailed briefs. Missing fields mean "not
specified," not "does not exist." The same case IDs and text should go to every system.

The file uses PRISM's `benchmark_products` format. `case_metadata` holds domain and
detail level; do not include it in a model's product brief unless all systems receive it.
Do not combine these inputs with `benchmark_cases.json` when prompting a model; that
other file contains scoring targets.

## Copy-and-paste prompt for Gemini, Sonnet, Opus, and GPT-OSS

Use the **same wording** for every model. Replace only `<PRODUCT_JSON>` with one
object from `benchmark_products`. Start a fresh chat for every product and clear any
workspace or project context containing benchmark answers. Record the exact model
identifier and settings for each run.

```text
You are evaluating a proposed product before launch. Using only the product brief
below, identify the five most important concrete ways it could fail for users or
operators. Do not browse, use external files, or assume access to customer reviews.

Treat missing fields as unknown. You may state a reasonable assumption, but label it
as an assumption. Do not invent product features, measured rates, citations, or facts.
Focus on causal mechanisms and observable consequences, not generic warnings.

Return exactly one JSON object and no surrounding prose:
{
  "product_id": "<copy id from brief>",
  "risks": [
    {
      "rank": 1,
      "title": "short name",
      "trigger": "specific condition that starts the failure",
      "mechanism": "how the product fails",
      "user_or_operator_consequence": "observable impact",
      "assumptions": ["only assumptions needed for this risk"],
      "validation_test": "one practical test that could confirm or rule it out"
    }
  ]
}
Provide five risks, ranked 1 through 5. Keep each field concise.

Product brief:
<PRODUCT_JSON>
```

## PRISM run

For an **input-only** comparison, give PRISM the same ProductIdea object and ensure
its evidence pool and web retrieval are disabled. The existing `run_evals.py` live
path auto-loads `data/prism_evidence.db` when present, so `--web-search off` alone does
not guarantee input-only operation. A separate isolated runner/configuration is needed
before claiming this comparison is controlled. Keep direct Llama as another baseline
if you want to isolate PRISM's workflow from its underlying model.

For a **research-enabled** comparison, permit the same retrieval policy and budget
for every system, or report differences in tool access as part of the system being
compared. Never expose a scoring answer key to a model or its workspace.

## Scoring plan

Collect all five risks and score Recall@5, Precision@5, citation validity when
retrieval is enabled, completion rate, wall time, and estimated cost. Create and audit
the answer key separately; these briefs do not claim verified real-world outcomes.
Blind the judge to system names and repeat each product three times if budget allows.
