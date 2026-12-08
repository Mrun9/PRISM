"""Resume only missing research PRISM products without overwriting any existing file."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.run_benchmark_50 import run_single_benchmark_case


def main():
    output = ROOT / 'benchmarks/results/benchmark_50_blind/full'
    products = json.loads((ROOT / 'resources/datasets/benchmark_inputs_50.json').read_text())['benchmark_products'][15:50]
    for product in products:
        path = output / f'{product["id"]}__prism__run1.json'
        if path.exists():
            record = json.loads(path.read_text())
            if record.get('status') != 'success':
                raise RuntimeError(f'Refusing to overwrite existing unsuccessful result: {path}')
            print(f'Skipped completed {product["id"]}', flush=True)
            continue
        result = run_single_benchmark_case(product, 'prism', output, run_number=1, skip_existing=True)
        print(f'{product["id"]}: {result["status"]}; valid={result["format_valid"]}', flush=True)
        if result['status'] != 'success':
            raise RuntimeError(f'Run failed; preserved result at {path}. Stopping for inspection.')


if __name__ == '__main__':
    main()
