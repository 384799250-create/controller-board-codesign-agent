from pathlib import Path
import json,csv,hashlib,shutil,sys,platform,zipfile
from datetime import datetime,timezone
r=Path.cwd();stage=r/'artifacts/behavior/2026-12-06-manufacturing-review';source=r/'artifacts/behavior/2026-12-06-mixed-controller';case=r/'examples/behavior/mixed-controller/manufacturing';out=Path('C:/Users/Administrator/Documents/Codex/2026-12-06/controller-board-codesign-handoff/outputs');delivery=out/'manufacturing-review';assert not delivery.exists();delivery.mkdir();kit=delivery/'supplier-review';kit.mkdir()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
shutil.copyfile(source/'pcb/release/fabrication.zip',kit/'fabrication.zip');shutil.copyfile(source/'pcb/release/pdf.pdf',kit/'pcb-layout.pdf');shutil.copyfile(source/'pcb/release/bom-utf8.tsv',kit/'bom-original-utf8.tsv');shutil.copyfile(source/'pcb/release/placement-utf8.tsv',kit/'placement-original-utf8.tsv');shutil.copyfile(case/'supplier-questions.md',kit/'供应商审核问题.md')
with(source/'pcb/release/placement-utf8.tsv').open(encoding='utf-8',newline='')as f:placement=list(csv.DictReader(f,delimiter='\t'))
by={v['Designator']:v for v in placement};records=[]
with(source/'pcb/release/bom-utf8.tsv').open(encoding='utf-8',newline='')as f:bom=list(csv.DictReader(f,delimiter='\t'))
for kind,yes in [('smd',True),('tht',False)]:
 rows=[v for v in placement if(v['SMD']=='Yes')==yes];names={v['Designator']for v in rows}
 with(kit/f'placement-{kind}.csv').open('w',encoding='utf-8-sig',newline='')as f:
  w=csv.DictWriter(f,fieldnames=['Designator','Mid X','Mid Y','Layer','Rotation']);w.writeheader()
  for v in rows:w.writerow({'Designator':v['Designator'],'Mid X':v['Mid X'].removesuffix('mm'),'Mid Y':v['Mid Y'].removesuffix('mm'),'Layer':'Top'if v['Layer']=='T'else v['Layer'],'Rotation':v['Rotation']})
 with(kit/f'bom-{kind}.csv').open('w',encoding='utf-8-sig',newline='')as f:
  w=csv.DictWriter(f,fieldnames=list(bom[0]));w.writeheader()
  for v in bom:
   group=v['Designator'].split(',');chosen=[n for n in group if n in names]
   if chosen:w.writerow({**v,'Designator':','.join(chosen),'Quantity':str(len(chosen))})
 records.append(dict(kind=kind,designators=sorted(names),count=len(names)))
assert records[0]['count']==10 and records[1]['count']==3
shutil.copyfile(stage/'visuals/thermal-pad-review.png',kit/'thermal-pad-review.png')
(kit/'source-links.md').write_text('''# 厂家来源与文件解释

- 排针C492403资料入口：https://item.szlcsc.com/datasheet/PZ254V-11-04P/502959.html
- 该页面关联XFCN A1图：https://atta.szlcsc.com/upload/public/pdf/source/20260728/FCDE680580DD89D896389311C7AED201.pdf （PZ254V-11-XX系列，4位使用表格04行）
- 模组官方v1.8：https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf （p45/p47/p48）
- 模组布局指南：https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html

BOM分组保留准确MPN/LCSC编号；SMD/THT表共13件。CPL只分组、将mm后缀移到本文声明并把T层名写为Top，未平移坐标或改变旋转；单位均为mm，Y可能为负。机器装配前请回传物理1脚/喂料旋转预览。原始UTF-8 TSV另附用于交叉检查。

fabrication.zip保留完整70孔PTH文件，没有重复via-only钻孔；其中GTP是焊膏层用于钢网审核，不是铜或阻焊。PCB图与热焊盘图供审核，不代替生产工艺批准。
''',encoding='utf-8')
params=dict(status='ready_for_inquiry_not_released_for_production',base_commit=json.loads((stage/'context.json').read_text())['base_commit'],locked=dict(controller='ESP32-S3-WROOM-1-N8R8',controller_lcsc='C2913201',headers='PZ254V-11-04P / C492403',board_mm=[50.8,45.72],layers=2,nominal_thickness_mm=1.6,nominal_copper_oz=1,substrate='FR4',all_components_top=True,assembly_counts=records),proposed=dict(pcb_quantity=5,assembled_quantity=2,finish='ENIG',soldermask='green',silkscreen='white',assembly='lead-free; 10 SMD single reflow, 3 THT after reflow'),supplier=None,quantity_confirmed=False,finish_confirmed=False,unit_price=None,total_price=None,stock_verified=False,release_gates=[dict(id=f'D{i:02d}',status='supplier_confirmation_pending',reply=None,approved_revision=None)for i in range(1,5)],physical_test='not_run',supplier_dfm='not_run',order_placed=False,payment_made=False)
save(kit/'manufacturing-parameters.json',params);save(stage/'proposed-order-parameters.json',params)
(kit/'阅读我.md').write_text('''# 询价与工程审核包

请先阅读供应商审核问题.md，逐项回复D01～D04。此包尚未生产放行，不是订单。

fabrication.zip、PCB图、SMD/THT BOM和坐标已按原工程分组；请在确认公差/过孔钢网/拼板及物料方向后再提出正式生产版本。数量5片PCB/2片组装、ENIG和颜色为报价建议，尚未确认。无需下载或运行任何代码。
''',encoding='utf-8')
# User-only bring-up files are kept outside the supplier review package.
shutil.copyfile(case/'README.md',delivery/'工艺复核.md');shutil.copyfile(case/'bringup.md',delivery/'下载与首次测试.md');shutil.copyfile(source.parent.parent.parent/'examples/behavior/mixed-controller/physical-test.md',delivery/'实板测试表.md') if False else shutil.copyfile(r/'examples/behavior/mixed-controller/physical-test.md',delivery/'实板测试表.md')
shutil.copytree(stage/'visuals',delivery/'visuals');shutil.copytree(stage/'sources',delivery/'sources');shutil.copyfile(stage/'final-geometry-review.json',delivery/'geometry-review.json');shutil.copyfile(r/'docs/verification/2026-12-06-manufacturing-review.md',delivery/'验证报告.md')
firmware=delivery/'firmware';firmware.mkdir();files=[]
for name,offset in [('bootloader.bin',0),('partitions.bin',0x8000),('firmware.bin',0x10000)]:
 shutil.copyfile(source/'compiled'/name,firmware/name);files.append(dict(file=name,offset=offset,offset_hex=hex(offset),bytes=(firmware/name).stat().st_size,sha256=sha(firmware/name)))
shutil.copyfile(source/'compiled/flasher_args.json',firmware/'original-flasher_args.json');save(firmware/'flash-plan.json',dict(status='template_not_executed',chip='esp32s3',files=files,port=None,baud=115200,before='no_reset',after='no_reset',flash_mode='dio',flash_freq='80m',flash_size='8MB',physical_bootstrap='BOOT low; pulse EN; release BOOT and pulse EN after download',original_file_mapping={'bootloader/bootloader.bin':'bootloader.bin','partition_table/partition-table.bin':'partitions.bin','mixed_controller.bin':'firmware.bin'}))
base=delivery/'runtime/examples/behavior/mixed-controller';(base/'manufacturing').mkdir(parents=True);(base/'pcb').mkdir();shutil.copyfile(case/'review.py',base/'manufacturing/review.py');shutil.copyfile(r/'examples/behavior/mixed-controller/pcb/verify_gerber.py',base/'pcb/verify_gerber.py')
(delivery/'使用说明.md').write_text('''# 打样前复核已完成，下一步送厂审核

当前可询价/送厂工程审核，尚未生产放行。重点请确认：D01成品孔/排针公差（厂家建议1.02mm，本板约1.10mm）；D02热孔盖油/钢网；D03拼板定位/天线外伸；D04准确物料和贴装方向。

- supplier-review/ 是可交给PCB/装配厂审核的资料，不包含固件或内部执行记录；同目录ZIP是其完整副本。
- 工艺复核.md / 验证报告.md 说明实际测量与限制，geometry-review.json为原始数值。
- visuals/ 内有热焊盘复核图和下载接线图。
- 下载与首次测试.md / firmware/flash-plan.json / 实板测试表.md 供实物到位后使用；全部实板项仍未执行。
- sources/ 保存公开资料原始响应与核实事实；厂家可从询价包内source-links.md访问原始来源。

数量5片PCB/2片组装、ENIG/绿油白字均为报价建议，不是已确认订单。没有发送询价、付款、下单、连接串口或烧录。旧mixed-controller验证包与Skill0.7保持原样，本包是补充资料。

本包与先前mixed-controller交付目录相邻时，可离线复测：

```powershell
python runtime/examples/behavior/mixed-controller/manufacturing/review.py --source ../mixed-controller --output work/new-geometry-review.json
```

需已有shapely且输出路径必须新建。该命令只读制造文件，不访问串口/EDA或网络。工厂回复D01～D04后，再按明确的工艺决定调整或放行，并完成实际样板验证。
''',encoding='utf-8')
save(stage/'assembly-split.json',dict(source_bom_sha256=sha(source/'pcb/release/bom-utf8.tsv'),source_placement_sha256=sha(source/'pcb/release/placement-utf8.tsv'),records=records,transformations=['UTF-8 with BOM CSV encoding','split SMD and THT by actual SMD flag','retain signed mm coordinates; remove literal mm unit suffix in CPL fields','map layer T to Top; preserve actual rotation numbers; supplier feeding orientation still unapproved']))
save(stage/'environment.json',dict(python=sys.version,platform=platform.platform(),shapely=__import__('shapely').__version__,software_installed=False))
print(json.dumps(dict(delivery=str(delivery),supplier_review_items=4,smd=10,tht=3,status='ready_for_inquiry_not_released'),ensure_ascii=True))
