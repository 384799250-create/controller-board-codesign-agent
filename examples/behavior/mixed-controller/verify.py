"""Verify this bounded mixed-input case against actual schematic, PCB and firmware evidence."""
import argparse,csv,hashlib,json,re,struct,sys,zipfile
from pathlib import Path

def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(v,msg):
 if not v:raise ValueError(msg)
def same_rules(a,b,path=()):
 # Native save/reopen serializes unbounded maxValue 0 as null and rounds
 # mm-to-mil conversions (<0.000001mm). No positive limit or enable flag changes.
 if path and path[-1]=='maxValue' and a==0 and b is None:return True
 if isinstance(a,dict)and isinstance(b,dict):return a.keys()==b.keys()and all(same_rules(a[k],b[k],path+(k,))for k in a)
 if isinstance(a,list)and isinstance(b,list):return len(a)==len(b)and all(same_rules(x,y,path+(i,))for i,(x,y)in enumerate(zip(a,b)))
 if isinstance(a,(float,int))and not isinstance(a,bool)and isinstance(b,(float,int))and not isinstance(b,bool):return abs(a-b)<.000001
 return a==b

def canonical(v):return {k:sorted(set(p))for k,p in v.items()}
def exported_nets(data):
 nets={}
 for c in data['components'].values():
  for p in c['pinInfoMap'].values():
   if p['net']:nets.setdefault(p['net'],[]).append(c['props']['Designator']+'.'+p['number'])
 return canonical(nets)
def verify(evidence,case=None):
 case=case or Path(__file__).resolve().parent;expected=load(case/'acceptance.json');total=load(case/'design.json');hw=load(case/'hardware.json');inv=load(case/'inventory.json');sel=load(case/'selection.json');workflow=total['workflow']
 need(inv['locked']==[{'id':'output_header','model':'PZ254V-11-04P_C492403','lcsc_id':'C492403','pins':{'1':'OUTPUT_1','2':'OUTPUT_2','3':'OUTPUT_3','4':'OUTPUT_4'}}],'Initial locked inventory changed')
 need(sel['requirements']['requested_model']['value']is None and sel['requirements']['allowed_models']['value']is None,'Controller was preselected')
 need(workflow=={'entry':'mixed','locked_components':['output_header'],'generate_firmware':True,'reference_source':'logic4_reference','reference_modification':'allowed'},'Mixed workflow/firmware options changed')
 need(total['project']['mode']=='codesign' and hw['project']['mode']=='hardware_only' and hw['workflow']=={**workflow,'generate_firmware':False} and hw['firmware']is None,'Bad hardware projection')
 for field in load(case/'handoff.json')['unchanged_fields']:need(total[field]==hw[field],'Dropped shared contract: '+field)
 chosen=load(evidence/'selection/selection-report.json')['selected'];need(chosen['model']==expected['model']=='ESP32-S3-WROOM-1-N8R8' and chosen['flash_kib']==8192 and chosen['psram_kib']==8192,'Wrong actual selection')
 generated=evidence/'generated';report=load(generated/'generation-report.json');need(load(generated/'input.json')==hw,'Stale hardware artifact input')
 need(report['status']=='schematic_verified' and report['part_count']==13 and report['session_cleanup']=='passed','Schematic incomplete')
 for k in ['library_identity','runtime_match','eda','schematic_drc','reopen']:need(report['checks'][k]=='passed','Schematic check missing: '+k)
 need(all(report['checks'][k]=='not_run'for k in ['pcb','firmware_build','hardware_test']),'Subtask report overclaims')
 enet=load(generated/'exports/netlist.enet');need(len(enet['components'])==13 and exported_nets(enet)==canonical(expected['nets']),'Schematic nets differ')
 pcb=evidence/'pcb';read=load(pcb/'reopened-readback.json');reopen=load(pcb/'reopen-summary.json');drc=read['drc']
 need(drc['state']=='passed' and drc['totalCount']==0 and drc['failedItems']==0 and drc['violations']==[] and len(drc['groups'])==8 and all(v['count']==0 for v in drc['groups']),'PCB DRC incomplete')
 need(same_rules(load(pcb/'inspect.json')['rules'],read['rules']),'DRC rules changed')
 need(reopen['status']=='passed' and reopen['project_bytes_unchanged'] and reopen['owned_session_closed'],'PCB not reopened/closed')
 need(load(pcb/'format-final.json')['ok'] and load(pcb/'format-final.json')['summary']['error']==0,'PCB strict format failed')
 for rel,digest in reopen['project_files_sha256'].items():need(sha(pcb/'final-project'/rel)==digest,'Reopened PCB project stale: '+rel)
 need(load(pcb/'reopened-schematic.json')['passed'] and canonical(load(pcb/'reopened-schematic.json')['actualNets'])==canonical(expected['nets']),'Associated schematic mismatch')
 components={c['designator']:c for c in read['components']};need(len(components)==13 and sum(len(c['pads'])for c in components.values())==79,'PCB parts/pads missing')
 nets={}
 for c in components.values():
  for p in c['pads']:
   if p['net']:nets.setdefault(p['net'],[]).append(c['designator']+'.'+p['number'])
 need(canonical(nets)==canonical(expected['nets']),'PCB pad nets differ from schematic')
 need(sum(p['number']=='41' and p['net']=='GND'for p in components['U1']['pads'])==9,'Module EPAD incomplete')
 need([p['net']for p in sorted(components['J2']['pads'],key=lambda p:int(p['number']))]==['OUT_1','OUT_2','OUT_3','OUT_4'],'Locked header channel order changed')
 need(abs(components['U1']['x']-1000)<.01 and abs(components['U1']['y']-300)<.01 and components['U1']['rotation']==0,'Module antenna placement changed')
 need(components['U1']['y']+414.25>700,'Antenna overlaps baseboard')
 need(len(read['lines'])>=150 and len(read['vias'])==58 and {p['layer']for p in read['pours']}=={1,2},'Routing/copper missing')
 need(all(l['width']>=9.99 for l in read['lines'])and all(v['hole']>=11.99 and v['diameter']>=23.99 for v in read['vias']),'Manufacturing minimum violated')
 layers=read['stackup']['layers'];need({l['layerId']for l in layers if l['kind']=='copper'}=={1,2}and abs(read['stackup']['totalThickness']*.0254-1.6)<.001,'Wrong layer stack')
 release=pcb/'release';pcb_enet=load(release/'netlist.enet');need(exported_nets(pcb_enet)==canonical(expected['nets']),'Manufacturing netlist stale')
 by={c['props']['Designator']:c['props']for c in pcb_enet['components'].values()}
 need(by['U1']['Manufacturer Part']==expected['model']and by['U1']['Supplier Part']=='C2913201','Wrong manufactured module')
 need(by['J2']['Manufacturer Part']=='PZ254V-11-04P'and by['J2']['Supplier Part']=='C492403','Locked header replaced')
 with (release/'bom-utf8.tsv').open(encoding='utf-8',newline='')as f:bom=list(csv.DictReader(f,delimiter='\t'))
 need(sum(int(r['Quantity'])for r in bom)==13,'BOM count mismatch')
 with (release/'placement-utf8.tsv').open(encoding='utf-8',newline='')as f:placements=list(csv.DictReader(f,delimiter='\t'))
 need({r['Designator']for r in placements}==set(components),'Placement missing parts')
 for r in placements:
  c=components[r['Designator']];need(abs(float(r['Mid X'].removesuffix('mm'))-c['x']*.0254)<.001 and abs(float(r['Mid Y'].removesuffix('mm'))-c['y']*.0254)<.001,'Placement coordinates changed')
 with zipfile.ZipFile(release/'fabrication.zip')as z:
  need(set(z.namelist())=={'Gerber_TopLayer.GTL','Gerber_BottomLayer.GBL','Gerber_TopSilkscreenLayer.GTO','Gerber_BottomSilkscreenLayer.GBO','Gerber_TopSolderMaskLayer.GTS','Gerber_BottomSolderMaskLayer.GBS','Gerber_TopPasteMaskLayer.GTP','Gerber_BoardOutlineLayer.GKO','Drill_PTH_Through.DRL'},'Incomplete/duplicate fabrication layers')
 for rel,h in load(pcb/'release-hashes.json').items():need(sha(release/rel)==h,'Manufacturing file changed: '+rel)
 originals=load(evidence/'reference-source-hashes.json');need(len(originals)==12,'Reference set changed')
 for rel,h in originals.items():need(sha(evidence/'reference-source'/rel)==h,'Reference modified: '+rel)
 for item in load(case/'source-map.json')['files']:
  need(sha(case/'firmware'/item['destination'])==item['adapted_sha256']and originals[item['source']]==item['reference_sha256'],'Adaptation provenance differs')
 for rel,h in load(evidence/'build-source-hashes.json').items():need(sha(case/'firmware'/rel)==h,'Delivered source differs from built input: '+rel)
 env=load(evidence/'build-environment.json');need(env['build_exit_code']==0 and set(env['created'])==set(env['removed']),'Build failed/mapping leaked')
 for rel,h in env['output_files_sha256'].items():need(sha(evidence/'compiled'/rel)==h,'Built artifact changed: '+rel)
 header=(case/'firmware/src/board_config.h').read_text();macros=dict(re.findall(r'^#define (BOARD_\w+) (\d+)$',header,re.M));pins={p['id']:p for p in total['pins']}
 for b in total['interface_bindings']:need(macros['BOARD_'+b['symbol']+'_GPIO']==pins[b['controller_pin']]['name'][4:],'Firmware binding stale')
 need([macros['BOARD_OUTPUT_'+str(i)+'_GPIO']for i in range(1,5)]==['4','5','6','7'],'Output allocation changed')
 cfg=dict(l.split('=',1)for l in(evidence/'compiled/sdkconfig.resolved.txt').read_text().splitlines()if '='in l and not l.startswith('#'))
 for k,v in {'CONFIG_IDF_TARGET':'"esp32s3"','CONFIG_ESPTOOLPY_FLASHSIZE_8MB':'y','CONFIG_ESPTOOLPY_FLASHMODE_QIO':'y','CONFIG_ESPTOOLPY_FLASHFREQ_80M':'y','CONFIG_SPIRAM':'y','CONFIG_SPIRAM_MODE_OCT':'y','CONFIG_SPIRAM_SPEED_80M':'y','CONFIG_SPIRAM_BOOT_INIT':'y','CONFIG_ESP_CONSOLE_NONE':'y'}.items():need(cfg.get(k)==v,'Actual SDK mismatch: '+k)
 image=(evidence/'compiled/firmware.bin').read_bytes();need(image[0]==0xe9 and image[2]==2 and image[3]==0x3f and int.from_bytes(image[12:14],'little')==9,'Wrong ESP32S3 image boot profile')
 elf=(evidence/'compiled/firmware.elf').read_bytes();need(elf[:6]==b'\x7fELF\x01\x01'and int.from_bytes(elf[18:20],'little')==94,'Wrong Xtensa ELF')
 partitions={};data=(evidence/'compiled/partitions.bin').read_bytes()
 for off in range(0,len(data),32):
  magic=int.from_bytes(data[off:off+2],'little')
  if magic==0xebeb:need(hashlib.md5(data[:off]).digest()==data[off+16:off+32],'Partition checksum mismatch');break
  if magic!=0x50aa:break
  _,_,_,start,size,name,_=struct.unpack('<HBBII16sI',data[off:off+32]);partitions[name.rstrip(b'\0').decode()]=[start,size]
 need(partitions=={'nvs':[0x9000,0x6000],'phy_init':[0xf000,0x1000],'factory':[0x10000,0x300000]}and len(image)<=0x300000,'Wrong partition/image size')
 for tag in ['04-target-build','35-native-core-compile-fixed','36-native-core-run','34-image-info','38-independent-gerber-contours','39-contract-sync']:
  record=load(evidence/'commands'/(tag+'.json'));need(record['exit_code']==0,'Required check did not run: '+tag)
  for stream in ['stdout','stderr']:need(sha(evidence/'commands'/(tag+'.'+stream+'.txt'))==record[stream+'_sha256'],'Changed command evidence')
 return dict(status='bounded_mixed_delivery_verified',entry='mixed',initial_locks=['output_header'],recommended_controller=expected['model'],parts=13,nets=10,firmware_build='passed',pcb_drc='passed',pcb_format='passed',manufacturing_geometry='independently checked in recorded command 38; rerun pcb/verify_gerber.py for a fresh geometry check',physical_test='not_run',physical_reason='No fabricated/assembled hardware available',firmware_bytes=len(image))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
 try:print(json.dumps(verify(a.evidence),ensure_ascii=True,indent=2))
 except (OSError,ValueError,KeyError,TypeError,IndexError)as e:print(json.dumps(dict(status='failed',error=str(e)),ensure_ascii=True));sys.exit(1)
