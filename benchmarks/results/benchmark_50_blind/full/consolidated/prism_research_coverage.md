# Research-enabled PRISM coverage

Successful products: 50/50. Newly completed: 35. Failed or missing: none.

Execution duration this invocation: 2852.9 seconds. Web queries: 105; pool queries: 152; fetched web sources: 58. Counts cover all 35 new successful traces.

Methodology: same `run_prism_research_run` pipeline, model, web backend and budget defaults as the original 15; each new product uses a fresh in-memory snapshot of the source evidence database to prevent cross-product leakage and preserve the original database. Prompt and completion token counts are backend estimates; actual API cost and individual agent raw responses are unavailable.

Final comparison cohorts: research-enabled PRISM, PRISM-No-Help, Gemini, GPT-OSS 120B, Llama 3.3 70B Instruct, Claude Sonnet 4.6. Historical Opus files retained, excluded from new comparisons.

Pipeline trace status: 7 complete, 28 partial among the 35 new runs. Partial runs recovered from recorded retrieval errors and still produced schema-valid five-risk reports under the original runner's success rule. 11 new runs fetched zero web pages.
