"""Reject regressions in the completed mixed-input evidence and manufacturing output."""
import importlib.util,json,shutil,tempfile,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];CASE=ROOT/'examples/behavior/mixed-controller';EVIDENCE=ROOT/'artifacts/behavior/2026-12-06-mixed-controller'
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
v=module('mixed_verify',CASE/'verify.py')
class MixedDeliveryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();cls.base=Path(cls.tmp.name);cls.case=cls.base/'case';cls.ev=cls.base/'evidence';shutil.copytree(CASE,cls.case,ignore=shutil.ignore_patterns('.pio','__pycache__','sdkconfig.n8r8'));shutil.copytree(EVIDENCE,cls.ev)
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def reject(self,path,edit,pattern):
  raw=path.read_bytes();data=v.load(path);edit(data);path.write_text(json.dumps(data),encoding='utf-8')
  try:
   with self.assertRaisesRegex(ValueError,pattern):v.verify(self.ev,self.case)
  finally:path.write_bytes(raw)
 def test_real_case(self):self.assertEqual(v.verify(self.ev,self.case)['status'],'bounded_mixed_delivery_verified')
 def test_locked_header_replaced(self):self.reject(self.case/'inventory.json',lambda d:d['locked'][0].update(model='OTHER'),'locked inventory')
 def test_controller_prelocked(self):self.reject(self.case/'selection.json',lambda d:d['requirements']['requested_model'].update(value='ESP32-S3-WROOM-1-N8R8'),'preselected')
 def test_source_permission_dropped(self):self.reject(self.case/'design.json',lambda d:d['workflow'].update(reference_modification='forbidden'),'options changed')
 def test_channel_order_changed(self):
  def edit(d):
   c=next(c for c in d['components']if c['designator']=='J2');c['pads'][0]['net']='OUT_4'
  self.reject(self.ev/'pcb/reopened-readback.json',edit,'pad nets')
 def test_incomplete_routing(self):self.reject(self.ev/'pcb/reopened-readback.json',lambda d:d.update(lines=[]),'Routing/copper')
 def test_failed_drc_not_hidden_by_passed(self):self.reject(self.ev/'pcb/reopened-readback.json',lambda d:d['drc'].update(failedItems=1),'DRC incomplete')
 def test_changed_rules(self):
  def edit(d):d['rules']['unexpected_relaxed_rule']=True
  self.reject(self.ev/'pcb/reopened-readback.json',edit,'rules changed')
 def test_bad_antenna_placement(self):self.reject(self.ev/'pcb/reopened-readback.json',lambda d:next(c for c in d['components']if c['designator']=='U1').update(y=0),'antenna placement')
 def test_stale_bin(self):
  p=self.ev/'compiled/firmware.bin';raw=p.read_bytes();p.write_bytes(raw[:-1])
  try:
   with self.assertRaisesRegex(ValueError,'Built artifact changed'):v.verify(self.ev,self.case)
  finally:p.write_bytes(raw)
 def test_stale_built_source(self):
  p=self.case/'firmware/src/main.c';raw=p.read_bytes();p.write_bytes(raw+b'\n')
  try:
   with self.assertRaisesRegex(ValueError,'provenance differs'):v.verify(self.ev,self.case)
  finally:p.write_bytes(raw)

class GerberGeometryTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  try:cls.g=module('mixed_gerber',CASE/'pcb/verify_gerber.py')
  except ModuleNotFoundError as e:raise unittest.SkipTest('Independent Gerber tests need shapely: '+str(e))
 def run_changed(self,transform,pattern):
  with tempfile.TemporaryDirectory()as tmp:
   p=Path(tmp);shutil.copyfile(EVIDENCE/'pcb/release/gerber.zip',p/'gerber.zip')
   with zipfile.ZipFile(EVIDENCE/'pcb/release/fabrication.zip')as src,zipfile.ZipFile(p/'fabrication.zip','w')as dst:
    data={n:src.read(n)for n in src.namelist()};transform(data)
    for n,b in data.items():dst.writestr(n,b)
   with self.assertRaisesRegex(ValueError,pattern):self.g.verify(p,EVIDENCE/'pcb/reopened-readback.json')
 def test_real_copper_connectivity(self):self.assertEqual(self.g.verify(EVIDENCE/'pcb/release',EVIDENCE/'pcb/reopened-readback.json')['nets'],10)
 def test_duplicate_drill_export(self):self.run_changed(lambda d:d.update({'extra.DRL':d['Drill_PTH_Through.DRL']}),'Duplicate drill')
 def test_shifted_outline(self):self.run_changed(lambda d:d.update({'Gerber_BoardOutlineLayer.GKO':d['Gerber_BoardOutlineLayer.GKO'].replace(b'X5080000',b'X5000000')}),'Wrong board outline')
 def test_missing_header_drill(self):self.run_changed(lambda d:d.update({'Drill_PTH_Through.DRL':d['Drill_PTH_Through.DRL'].replace(b'X5.08Y-22.86\n',b'')}),'Missing/duplicate holes')
 def test_missing_top_routes(self):
  def change(d):
   s=d['Gerber_TopLayer.GTL'].decode();start=s.index('G04 Track Start*');end=s.index('G04 Track End*');d['Gerber_TopLayer.GTL']=(s[:start]+s[end:]).encode()
  self.run_changed(change,'open network|short between')
if __name__=='__main__':unittest.main()
