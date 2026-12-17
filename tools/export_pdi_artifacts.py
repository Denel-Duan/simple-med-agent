"""Package the completed local PDI experiment for code/result review."""
import argparse
import json
from pathlib import Path
import shutil


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--results',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    src=args.results;dest=args.report
    for p in src.iterdir():
        if not p.is_file():continue
        folder=dest/('models' if p.suffix=='.joblib' else 'evidence')
        folder.mkdir(parents=True,exist_ok=True)
        shutil.copy2(p,folder/p.name)
    code=src/'source'
    for relative in ('tools/run_pdi_comparison.py','tools/report_pdi_comparison.py','tools/verify_pdi_results.py',
                     'rhdl_tier1/pdi_models.py','rhdl_tier1/features.py','rhdl_tier1/phospholipid_input.py',
                     'experiments/pdi/config.json','experiments/pdi/EXPERIMENT_PLAN.md'):
        target=code/relative
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():
            shutil.copy2(root/relative,target) # Preserve the original executed snapshot after audit amendments.
    # Save only actual model input fields of the two existing generated examples.
    run=json.loads((root/'docs/inverse-design/constraints-v2/fixed_process_example/run.json').read_text(encoding='utf-8'))
    recipes=[c['recipe'] for c in run['candidates']]
    query_path=root/'examples/pdi/generated_candidates.json'
    query_path.parent.mkdir(parents=True,exist_ok=True)
    query_path.write_text(json.dumps(recipes,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'packaged':str(dest),'model_files':[p.name for p in (dest/'models').iterdir()]}))


if __name__=='__main__':main()
