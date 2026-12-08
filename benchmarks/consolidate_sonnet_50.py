"""Rebuild the December 2026 comparison without modifying existing run files.

Run with .venv/bin/python benchmarks/consolidate_sonnet_50.py.
Manual source snapshots are Library text reads, not byte-identical downloads.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks import heuristic_judge as judge
from benchmarks.run_benchmark_50 import REQUIRED_RISK_FIELDS, validate_risk_format

FULL = ROOT / 'benchmarks/results/benchmark_50_blind/full'
SOURCES = ROOT / 'benchmarks/sonnet_manual_sources'
OUT = FULL / 'consolidated'
MODELS = ['gemini', 'gpt-oss', 'llama-3.3-70b-instruct', 'prism-no-help', 'prism', 'sonnet']
BRIEFS = json.loads((ROOT / 'resources/datasets/benchmark_inputs_50.json').read_text())['benchmark_products']
IDS = [b['id'] for b in BRIEFS]
BY_ID = {b['id']: b for b in BRIEFS}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def schema(data, pid):
    valid, errors = validate_risk_format(data, pid)
    errors = list(errors)
    deviations = []
    if not isinstance(data, dict):
        return errors, deviations
    if set(data) - {'product_id', 'risks'}:
        deviations.append({'path': '$', 'extra_fields': sorted(set(data)-{'product_id','risks'})})
    for i, risk in enumerate(data.get('risks', []), 1):
        if not isinstance(risk, dict):
            continue
        extra = sorted(set(risk) - set(REQUIRED_RISK_FIELDS))
        if extra:
            deviations.append({'path': f'risks[{i-1}]', 'rank': risk.get('rank'), 'extra_fields': extra})
        if type(risk.get('rank')) is not int:
            errors.append(f'risk {i}: rank must be an integer')
        for key in set(REQUIRED_RISK_FIELDS) - {'rank', 'assumptions'}:
            if not isinstance(risk.get(key), str) or not risk[key].strip():
                errors.append(f'risk {i}: {key} must be a nonempty string')
        if isinstance(risk.get('assumptions'), list) and not all(isinstance(a, str) for a in risk['assumptions']):
            errors.append(f'risk {i}: assumptions must contain strings')
    return errors, deviations


def extract(snapshot):
    raw = snapshot['content']
    cleaned = raw
    transformations = []
    if '&#x20;' in cleaned:
        cleaned = html.unescape(cleaned)
        transformations.append('HTML entity decoding (Markdown encoding artifacts)')
    if '\\\n' in cleaned:
        cleaned = cleaned.replace('\\\n', '\n')
        transformations.append('Removed Markdown hard-break backslashes')
    start = cleaned.index('{')
    data, end = json.JSONDecoder().raw_decode(cleaned[start:])
    assert isinstance(data, dict) and set(data) == {'results'}
    trailing = cleaned[start+end:].strip()
    assert trailing in ('', '```'), repr(trailing)
    transformations.append('Removed introductory prose / surrounding Markdown fences where present')
    return data['results'], transformations


def score(record):
    data = record.get('parsed_json')
    errors, deviations = schema(data, record['product_id'])
    risks = data.get('risks', []) if isinstance(data, dict) else []
    result = judge.evaluate_single_run(record, BY_ID[record['product_id']])
    result.update(required_schema_valid=not errors, strict_schema_valid=not errors and not deviations,
                  validation_errors=errors, schema_deviations=deviations,
                  elapsed_seconds=record.get('elapsed_seconds'), cost_usd=record.get('cost_usd'),
                  protocol=record['collection_metadata']['protocol'])
    usage = record.get('token_usage') or {}
    if record['model_key'] in ('prism', 'prism-no-help') and not any(v for v in usage.values() if isinstance(v, (int, float))):
        result['cost_usd'] = None
        result['cost_unavailable_reason'] = 'Original zero cost was calculated from untracked all-zero token usage; not evidence of free execution.'
    result['falsifiability'] = [judge.score_validation_test(r.get('validation_test', '')) for r in risks]
    result['grounding'] = [judge.score_specificity_and_grounding(r, BY_ID[record['product_id']]) for r in risks]
    result['taxonomy'] = judge.score_taxonomy_diversity(risks)
    result['risk_count'] = len(risks)
    result['runner_padding_risks'] = [r['rank'] for r in risks if re.fullmatch(r'Residual Risk \d+', r.get('title', '')) and r.get('mechanism') == 'System experiences unhandled operating state']
    return result


def average(values):
    return round(mean(values), 6) if values else None


def aggregate(rows):
    steps = [x for r in rows for x in r['steps']]
    tests = [x for r in rows for x in r['falsifiability']]
    grounding = [x for r in rows for x in r['grounding']]
    times = [r['elapsed_seconds'] for r in rows if r['elapsed_seconds'] is not None]
    costs = [r['cost_usd'] for r in rows if r['cost_usd'] is not None]
    return {'products': len(rows), 'risks': sum(r['risk_count'] for r in rows),
            'mean_causal_steps': average(steps), 'mode_causal_steps': Counter(steps).most_common(1)[0][0],
            'cascading_ratio': sum(r['cascading_count'] for r in rows)/len(steps),
            'mean_taxonomy_categories_of_6': average([r['covered_categories'] for r in rows]),
            'mean_taxonomy_entropy': average([r['taxonomy']['shannon_entropy'] for r in rows]),
            'grounding_terms_per_risk': average([x['brief_token_matches'] for x in grounding]),
            'grounding_score_100': average([x['score'] for x in grounding]),
            'required_format_valid_count': sum(r['required_schema_valid'] for r in rows),
            'strict_format_valid_count': sum(r['strict_schema_valid'] for r in rows),
            'falsifiability_score_100': average([x['score'] for x in tests]),
            'falsifiability_verb_and_metric_ratio': average([int(x['has_verb'] and x['has_metric']) for x in tests]),
            'latency_observed_n': len(times), 'mean_observed_latency_seconds': average(times),
            'cost_recorded_n': len(costs), 'mean_recorded_estimated_cost_usd': average(costs),
            'total_recorded_estimated_cost_usd': round(sum(costs), 6) if costs else None,
            'runner_padding_risks': sum(len(r['runner_padding_risks']) for r in rows)}


def main():
    baseline = OUT/'validation_report.json'
    if baseline.exists():
        before = json.loads(baseline.read_text())['original_file_sha256']
    else:
        original_files = sorted(f for f in FULL.glob('*.json') if not f.name.startswith('.'))
        before = {str(f.relative_to(ROOT)): digest(f) for f in original_files}
    records = []
    for f in sorted(FULL.glob('*__*__run*.json')):
        if f.name.startswith('.'):
            continue
        r = json.loads(f.read_text())
        if r['model_key'] not in MODELS:
            continue
        if r.get('collection_metadata', {}).get('protocol') == 'manual_five_product_batch':
            continue
        r['collection_metadata'] = {'protocol': 'original_single_product', 'batch_size': 1,
                                    'source_file': str(f.relative_to(ROOT)), 'source_sha256': digest(f)}
        records.append(r)
    manifest = []
    for batch_index, f in enumerate(sorted(SOURCES.glob('batch_*.json'))):
        snapshot = json.loads(f.read_text())
        products, transformations = extract(snapshot)
        expected = IDS[15+batch_index*5:20+batch_index*5]
        assert [p['product_id'] for p in products] == expected
        metadata = {'protocol': 'manual_five_product_batch', 'batch_size': 5,
                    'batch_id': f.stem, 'batch_product_ids': expected,
                    'source_name': snapshot['source_name'], 'library_file_id': snapshot['library_file_id'],
                    'source_snapshot': str(f.relative_to(ROOT)), 'source_snapshot_sha256': digest(f),
                    'source_representation': 'complete Library text read; raw byte download failed DNS',
                    'transformations': transformations, 'model_identity_provenance': 'user supplied Sonnet 4.6 attribution; not API verified',
                    'prompt_and_context_independence': 'not independently verified',
                    'generation_timestamp': None, 'unknown_fields': ['elapsed_seconds', 'token_usage', 'settings', 'cost_usd']}
        manifest.append(metadata)
        for product in products:
            pid = product['product_id']
            errors, deviations = schema(product, pid)
            assert not errors, (pid, errors)
            r = {'product_id': pid, 'product_name': BY_ID[pid]['name'], 'model_key': 'sonnet',
                 'exact_model_name': 'claude-sonnet-4-6', 'display_name': 'Claude Sonnet 4.6 (manual batch; thinking unknown)',
                 'settings': None, 'run_number': 1, 'timestamp': None, 'elapsed_seconds': None,
                 'status': 'success', 'format_valid': True, 'validation_errors': errors,
                 'token_usage': None, 'cost_usd': None, 'raw_response': json.dumps(product, ensure_ascii=False),
                 'parsed_json': product, 'cached': False, 'collection_metadata': metadata,
                 'schema_deviations': deviations, 'strict_schema_valid': not deviations}
            target = FULL / f'{pid}__sonnet__run1.json'
            if target.exists():
                assert json.loads(target.read_text()) == r, f'Refusing to overwrite {target}'
            else:
                write(target, r)
            records.append(r)
    records.sort(key=lambda r: (r['product_id'], r['model_key'], r['run_number']))
    counts = Counter((r['model_key'], r['product_id']) for r in records)
    duplicates = [list(k) for k,v in counts.items() if v > 1]
    assert not duplicates
    sonnet = [r for r in records if r['model_key'] == 'sonnet']
    assert {r['product_id'] for r in sonnet} == set(IDS) and len(sonnet) == 50
    scores = [score(r) for r in records]
    missing = {m: [pid for pid in IDS if (m,pid) not in counts] for m in MODELS}
    validation = {'unique_products_per_system': {m: len({r['product_id'] for r in records if r['model_key']==m}) for m in MODELS},
                  'product_system_evaluations': len(records), 'risk_scenarios': sum(s['risk_count'] for s in scores),
                  'target_evaluations': 300, 'target_risks': 1500, 'missing_product_ids': missing,
                  'duplicate_product_system_records': duplicates,
                  'malformed_results': [s for s in scores if s['validation_errors']],
                  'schema_deviations': [{'model_key': s['model_key'], 'product_id': s['product_id'], 'deviations': s['schema_deviations']} for s in scores if s['schema_deviations']],
                  'required_schema_pass_count': sum(s['required_schema_valid'] for s in scores),
                  'strict_schema_pass_count': sum(s['strict_schema_valid'] for s in scores),
                  'original_files_unchanged': all(digest(ROOT/p)==h for p,h in before.items()),
                  'original_file_sha256': before, 'ready_for_matched_comparisons': True,
                  'sonnet_expected_response_ids_missing': sorted(set(IDS)-{r['parsed_json']['product_id'] for r in sonnet}),
                  'sonnet_unexpected_response_ids': sorted({r['parsed_json']['product_id'] for r in sonnet}-set(IDS)),
                  'comparison_readiness_note': 'Strict matched cohorts omit malformed response IDs; full cohort sensitivity retains envelope attribution with errors flagged.',
                  'complete_six_system_50_product_dataset': not any(missing.values())}
    assert validation['original_files_unchanged']
    shared = {'schema_version': 1, 'excluded_model_keys': ['opus'], 'source_batches': manifest,
              'repository': 'https://github.com/Mrun9/PRISM.git',
              'source_checkout_commit': '158b8b49cd22ae83f2fa0c334f4d2c0e6943a702',
              'github_verification': 'Default-branch benchmark_summary.json fetched via GitHub; blob SHA 2868264ddf3f503acb784569edac64288ac545d8 matches the local original summary. Original per-run files read from local checkout.',
              'validation': validation, 'cost_provenance': 'Original costs are benchmark token-rate estimates, not verified bills; PRISM uses aggregate tokens as input and does not include verified full research/tool costs.'}
    write(FULL/'sonnet_50_products.json', {**shared, 'results': sonnet})
    write(FULL/'benchmark_combined_results.json', {**shared, 'results': records})
    write(OUT/'validation_report.json', validation)
    comparisons = {}
    for name, requested, models in [('original_single_product_strict_matched', IDS[:15], MODELS),
                                     ('original_15_envelope_attribution_sensitivity', IDS[:15], MODELS),
                                     ('extended_35_batched_sonnet', IDS[15:], [m for m in MODELS if m!='prism'])]:
        matched = [pid for pid in requested if all((m,pid) in counts for m in models)]
        if name == 'original_single_product_strict_matched':
            matched = [pid for pid in matched if all(s['required_schema_valid'] for s in scores if s['product_id']==pid)]
        comparisons[name] = {'product_ids': matched, 'models': {m: aggregate([s for s in scores if s['model_key']==m and s['product_id'] in matched]) for m in models}}
    write(OUT/'comparison_metrics.json', {'comparisons': comparisons, 'scored_records': scores,
        'limitations': ['Causal steps are regex transition counts capped at four; cascading means at least two estimated steps.',
                       'Taxonomy uses keyword matches and defaults unmatched risks to hardware.',
                       'Grounding is lexical overlap, not correctness; falsifiability is verb/metric/length matching, not human validation.',
                       'The judge double-counts arrow markers where patterns overlap; unchanged for reproducibility.',
                       'Unknown timing/cost is null and excluded from means. Costs are original estimates, not invoices.',
                       'Manual batches have unverified prompt/context independence and unknown thinking settings.',
                       'Runner-created Residual Risk placeholders are counted and flagged, not silently removed.']})
    command = '.venv/bin/python benchmarks/run_benchmark_50.py --models prism --count 50 --output-dir benchmarks/results/benchmark_50_blind/full --run-number 1 --workers 1'
    lines = ['# PRISM consolidated comparison', '',
             f'{len(records)} product-system evaluations; {validation["risk_scenarios"]} risks. Opus excluded.', '',
             'Sonnet: 50 unique envelope product IDs and 250 risks. All 35 added responses pass the required schema. Original product 9 has response product_id b50_tire_camera rather than b50_09_tire_camera; preserved without correction. Thus only 49 expected IDs occur inside Sonnet responses. Product 30 risk 3 retains extra trigger_detail. Unknown manual telemetry remains null.', '',
             'Across all systems: 264/265 pass required schema and 263/265 pass strict schema. No duplicate product-system records. Primary original single-product comparison excludes product 9 for every system (14 strictly matched products); a separate 15-product sensitivity uses original envelope attribution and flags the malformed response.', '',
             'Research-enabled PRISM is missing products 16–50. Matched comparisons are ready; the complete 300-evaluation / 1,500-risk target is not complete.', '']
    for name,c in comparisons.items():
        lines += [f'## {name}', '', f'Matched products: {len(c["product_ids"])}. Protocols must be reported separately.', '',
                  '| System | N | Mean causal steps | Cascade % | Categories /6 | Grounding terms/risk | Required / strict format | Falsifiability /100 | Latency s (N) | Estimated cost/product (N) |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        for m,a in c['models'].items():
            latency = 'N/A' if not a['latency_observed_n'] else f'{a["mean_observed_latency_seconds"]:.2f} ({a["latency_observed_n"]})'
            cost = 'N/A' if not a['cost_recorded_n'] else f'${a["mean_recorded_estimated_cost_usd"]:.6f} ({a["cost_recorded_n"]})'
            lines.append(f'| {m} | {a["products"]} | {a["mean_causal_steps"]:.2f} | {a["cascading_ratio"]*100:.1f} | {a["mean_taxonomy_categories_of_6"]:.2f} | {a["grounding_terms_per_risk"]:.2f} | {a["required_format_valid_count"]} / {a["strict_format_valid_count"]} | {a["falsifiability_score_100"]:.2f} | {latency} | {cost} |')
    lines += ['', '## Interpretation and provenance', '',
              'These are deterministic text heuristics, not validated measures of real causal quality. Causal steps count regex markers (capped at four); arrows may match overlapping patterns. Taxonomy uses six keyword sets, defaulting unmatched risks to hardware. Grounding counts brief token overlap; falsifiability checks empirical verbs, metric patterns, and length. Required validity uses the runner plus explicit types and nonempty strings; strict validity additionally rejects extra fields.', '',
              'The stock judge CLI includes Opus and turns null telemetry into zero. This consolidation calls its scoring functions directly, excludes Opus, calls its otherwise-unused falsifiability function, and preserves null telemetry. The original judge and score files are unchanged.', '',
              'Original costs are token-rate estimates rather than verified charges. PRISM and PRISM-No-Help contain zero cost derived from all-zero token usage: preserved in source records but treated as unavailable in comparisons. They do not establish actual model or research/tool costs. Manual model identity is user attributed; exact thinking settings, original prompt and context independence are unverified. Batch source snapshots preserve complete Library text reads, not byte-identical original uploads; direct downloads failed DNS. Only Markdown/HTML artifacts and surrounding prose were removed. Generated risk text was not rewritten.', '',
              f'Runner-created padding risks detected: {sum(len(s["runner_padding_risks"]) for s in scores)} (included and flagged in scored records).', '',
              '## Resume research-enabled PRISM', '', 'From the repository root:', '', '```sh', command, '```', '',
              'Default skip-existing behavior returns successful run-1 files without rewriting them. The 15 existing PRISM records are successful, so this executes only products 16–50. Do not add --no-skip-existing. The runner refreshes benchmark_summary.json/.md, which include all original systems, including Opus; use the consolidated comparison for the Opus-free evaluation. Archive those summaries before running if their exact bytes must remain unchanged.', '',
              'For a resume that also preserves original summary files, use .venv/bin/python benchmarks/resume_research_16_50.py instead. It calls the existing runner per product, skips successful records, refuses to replace any existing unsuccessful file, and does not write summaries.', '',
              'After resuming, rerun this consolidation to update matched comparisons. API-backed research runs were not launched as part of this consolidation.']
    (OUT/'comparison_report.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({k:v for k,v in validation.items() if k!='original_file_sha256'}, indent=2))


if __name__ == '__main__':
    main()
