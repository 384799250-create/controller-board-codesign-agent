"""Exercise real CLI recommendation/choice transitions without starting EDA."""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
output=args.output.resolve()
output.mkdir(parents=True,exist_ok=False)
environment=os.environ.copy()
environment['PYTHONIOENCODING']='utf-8'
cases=[
    ('primary','s3_memory',[],0,'recommended','ESP32-S3-WROOM-1-N8R8'),
    ('choose-untested','s3_memory',['--choose-model','ESP32-S3-WROOM-1-N16R8'],0,'selected','ESP32-S3-WROOM-1-N16R8'),
    ('model-lock-conflict','s3_memory',['--choose-model','ESP32-S3-WROOM-1-N16R8','--design-spec','examples/hardware/s3_gpio_breakout.json'],1,'selected','ESP32-S3-WROOM-1-N16R8'),
    ('family-ready','s3_memory',['--choose-model','ESP32-S3-WROOM-1-N16R8','--design-spec','examples/hardware/s3_n16r8_gpio.json'],0,'selected','ESP32-S3-WROOM-1-N16R8'),
    ('known-recipe','s3_memory',['--choose-model','ESP32-S3-WROOM-1-N8R8','--design-spec','examples/hardware/s3_gpio_breakout.json'],0,'selected','ESP32-S3-WROOM-1-N8R8'),
    ('wifi-options','wifi_small',[],0,'recommended','ESP32-C3-WROOM-02-N4'),
    ('tie','antenna_choice',[],1,'needs_choice',None),
    ('resolve-tie','antenna_choice',['--choose-model','ESP32-C3-WROOM-02U-N4'],0,'selected','ESP32-C3-WROOM-02U-N4'),
    ('hard-conflict','gpio35',['--choose-model','ESP32-S3-WROOM-1-N8R8'],2,None,None),
]
runs=[]
for name,source,extra,exit_code,status,model in cases:
    command=[sys.executable,'-m','codesign_agent','select',f'examples/selection/{source}.json',*extra,'--output',str(output/name)]
    started=datetime.now(timezone.utc).isoformat()
    done=subprocess.run(command,cwd=ROOT,capture_output=True,env=environment)
    record={'command':command,'started_at':started,'exit_code':done.returncode,
            'stdout':done.stdout.decode('utf-8'),'stderr':done.stderr.decode('utf-8')}
    (output/(name+'-command.json')).write_bytes((json.dumps(record,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    passed=done.returncode==exit_code
    if status is not None and (output/name/'selection-report.json').is_file():
        report=json.loads((output/name/'selection-report.json').read_text(encoding='utf-8'))
        actual_model=report['selected']['model'] if report['selected'] else None
        passed &= report['status']==status and actual_model==model
        if name=='model-lock-conflict':
            passed &= report['handoff']['status']=='blocked' and not(output/name/'selected-spec.json').exists()
        if name in ('known-recipe','family-ready'):
            passed &= (output/name/'selected-spec.json').is_file()
    elif status is not None:
        passed=False
    else:
        passed &= not(output/name).exists()
    runs.append({'case':name,'exit_code':done.returncode,'passed':passed})
summary={'eda':'not_run','firmware_build':'not_run','hardware_test':'not_run','runs':runs}
(output/'summary.json').write_bytes((json.dumps(summary,indent=2)+'\n').encode('utf-8'))
print(json.dumps(summary,indent=2))
raise SystemExit(0 if all(r['passed'] for r in runs) else 1)
