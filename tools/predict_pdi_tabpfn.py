"""Local-only TabPFN PDI inference; point estimates without calibrated guarantees."""
import argparse
import json
from pathlib import Path

from run_pdi_tabpfn import feature_frame,np,pd,torch
from joblib import load
from threadpoolctl import threadpool_limits


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',type=Path,required=True)
    parser.add_argument('--recipes',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    bundle=load(args.model)
    recipes=json.loads(args.recipes.read_text(encoding='utf-8-sig'))
    if isinstance(recipes,dict):recipes=[recipes]
    x,cats=feature_frame(recipes,bundle['dictionary'],bundle['fields'])
    for key in x:
        if key not in cats:x[key]=pd.to_numeric(x[key],errors='raise').astype(float)
    torch.set_num_threads(4)
    with threadpool_limits(limits=4):prediction=np.maximum(0,bundle['model'].predict(x[bundle['columns']]))
    out=pd.DataFrame({'predicted_pdi':prediction,'model_version':bundle['version'],
                      'status':'research_only_not_experimentally_validated'})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8-sig',newline='') as stream:out.to_csv(stream,index=False)
    print(out.to_json(orient='records'))


if __name__=='__main__':main()
