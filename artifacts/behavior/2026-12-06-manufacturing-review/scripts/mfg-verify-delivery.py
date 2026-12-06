from pathlib import Path
import csv,json,hashlib,subprocess,sys,zipfile
r=Path.cwd();stage=r/'artifacts/behavior/2026-12-06-manufacturing-review';out=Path('C:/Users/Administrator/Documents/Codex/2026-12-06/controller-board-codesign-handoff/outputs');delivery=out/'manufacturing-review';kit=delivery/'supplier-review'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
original=load(stage/'context.json')['input_files_sha256'];assert all(sha(r/p)==h for p,h in original.items())
archive=load(out/'mixed-controller-archives.json')
for key in ['delivery','skill']:assert sha(Path(archive[key+'_archive']))==archive[key+'_sha256']
installed=Path('C:/Users/Administrator/.codex/skills/controller-board-codesign');manifest=load(installed/'package-manifest.json');assert manifest['package_version']=='0.7'and len(manifest['files_sha256'])==227;assert all(sha(installed/p)==h for p,h in manifest['files_sha256'].items())
inputs=load(stage/'context.json')['input_files_sha256'];assert sha(kit/'fabrication.zip')==inputs['artifacts/behavior/2026-12-06-mixed-controller/pcb/release/fabrication.zip']
allnames=[]
for kind,count in [('smd',10),('tht',3)]:
 with(kit/f'bom-{kind}.csv').open(encoding='utf-8-sig',newline='')as f:rows=list(csv.DictReader(f));names=[n for v in rows for n in v['Designator'].split(',')];assert sum(int(v['Quantity'])for v in rows)==count
 with(kit/f'placement-{kind}.csv').open(encoding='utf-8-sig',newline='')as f:cp=list(csv.DictReader(f));assert len(cp)==count and {v['Designator']for v in cp}==set(names)
 allnames+=names
assert len(allnames)==len(set(allnames))==13
plan=load(delivery/'firmware/flash-plan.json');assert [v['offset']for v in plan['files']]==[0,0x8000,0x10000]
for v in plan['files']:assert sha(delivery/'firmware'/v['file'])==v['sha256']and(delivery/'firmware'/v['file']).stat().st_size==v['bytes']
# These three binary files are sufficient for the existing documented build;
# explicit manual-reset choices were checked against esptool --help, not a device.
check=stage/'relocated-check';check.mkdir();cmd=[sys.executable,str(delivery/'runtime/examples/behavior/mixed-controller/manufacturing/review.py'),'--source',str(out/'mixed-controller'),'--output',str(check/'geometry.json')];v=subprocess.run(cmd,cwd=delivery,capture_output=True)
for stream,data in [('stdout',v.stdout),('stderr',v.stderr)]:(check/(stream+'.txt')).write_bytes(data)
(check/'command.json').write_text(json.dumps(dict(command=cmd,cwd=str(delivery),exit_code=v.returncode,stdout_sha256=sha(check/'stdout.txt'),stderr_sha256=sha(check/'stderr.txt')),indent=2));assert v.returncode==0,(v.stdout,v.stderr);assert load(check/'geometry.json')==load(stage/'final-geometry-review.json')
record=dict(status='passed',source_input_files_unchanged=len(original),old_archives_unchanged=True,installed_skill_version='0.7',installed_manifest_files_unchanged=227,exact_fabrication_bytes='passed',assembly_bom_cpl_split='passed_10_smd_3_tht',firmware_identity_and_offsets='passed',relocated_fresh_geometry='passed',physical_operations='none',supplier_dfm='not_run')
(stage/'verification-summary.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps(record))
