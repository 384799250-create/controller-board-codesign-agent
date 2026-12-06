"""Replay selection examples at their declared date, including synthetic quotes."""

import argparse
from datetime import date
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from codesign_agent.__main__ import read_spec, write_json
from codesign_agent.selection import select_modules

parser=argparse.ArgumentParser()
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
expected=json.loads((ROOT/'examples/selection/expected.json').read_text(encoding='utf-8'))
args.output.mkdir(parents=True,exist_ok=False)
summary={'mode':'replay_at_declared_date; fixture prices are not current market prices',
         'evaluation_date':expected['evaluation_date'],'runs':[]}
for name,(status,model) in expected['cases'].items():
    request,digest=read_spec(ROOT/'examples/selection'/(name+'.json'))
    result=select_modules(request,today=date.fromisoformat(expected['evaluation_date']))
    result['input_sha256']=digest
    write_json(args.output/(name+'.json'),result)
    actual_model=result['selected']['model'] if result['selected'] else None
    passed=result['status']==status and actual_model==model
    summary['runs'].append({'case':name,'status':result['status'],'selected':actual_model,'passed':passed})
write_json(args.output/'summary.json',summary)
print(json.dumps(summary,ensure_ascii=False,indent=2))
raise SystemExit(0 if all(r['passed'] for r in summary['runs']) else 1)
