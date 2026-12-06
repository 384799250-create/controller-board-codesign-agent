"""Carrier changes must preserve product copper, component identity and holes."""
import copy, csv, importlib.util, json, shutil, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location('case_panel',ROOT/'examples/behavior/mixed-controller/manufacturing/prepare_panel.py')
p=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(p)


class PanelCarrierTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory();cls.base=Path(cls.temp.name)
  cls.source=ROOT/'artifacts/behavior/2026-12-06-mixed-controller'
  cls.plan=json.loads((ROOT/'examples/behavior/mixed-controller/manufacturing/panel-plan.json').read_text())
  cls.good=cls.base/'good';cls.report=p.build(cls.source,cls.plan,cls.good)
 @classmethod
 def tearDownClass(cls):cls.temp.cleanup()
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.out=Path(self.tmp.name)/'carrier';shutil.copytree(self.good,self.out)
 def tearDown(self):self.tmp.cleanup()
 def test_product_layers_contacts_and_holes_are_preserved(self):
  self.assertTrue(all(v<1e-7 for v in self.report['product_layer_symmetric_difference_mm2'].values()))
  self.assertEqual(self.report['preserved_pth_holes'],70);self.assertEqual(self.report['preserved_components'],13)
  self.assertEqual(self.report['npth_tooling_holes'],4);self.assertFalse(self.report['manufacturing_release'])
 def test_tab_in_antenna_window_is_rejected(self):
  plan=copy.deepcopy(self.plan);plan['tabs_mm'][0]=[35,57.72,39,80]
  with self.assertRaisesRegex(ValueError,'antenna clearance'):p.geometry(plan)
 def test_fiducial_too_close_to_edge_is_rejected(self):
  plan=copy.deepcopy(self.plan);plan['fiducials_mm'][0]=[3,4]
  with self.assertRaisesRegex(ValueError,'MARK too close'):p.geometry(plan)
 def test_collinear_fiducials_are_rejected(self):
  plan=copy.deepcopy(self.plan);plan['fiducials_mm']=[[4,4],[4,40],[4,84]]
  with self.assertRaisesRegex(ValueError,'collinear'):p.geometry(plan)
 def test_board_outline_cannot_be_enlarged_for_carrier(self):
  plan=copy.deepcopy(self.plan);plan['product_bounds_source_mm'][2]=51
  with self.assertRaisesRegex(ValueError,'outline changed'):p.geometry(plan)
 def test_mirror_and_rotation_are_rejected(self):
  for field,value in [('mirror',True),('rotation_degrees',180)]:
   plan=copy.deepcopy(self.plan);plan[field]=value
   with self.assertRaisesRegex(ValueError,'mirroring'):p.geometry(plan)
 def test_missing_product_copper_is_rejected(self):
  file=self.out/'review-cam/Gerber_TopLayer.GTL';file.write_text('%FSLAX45Y45*%\n%MOMM*%\nM02*\n')
  with self.assertRaisesRegex(ValueError,'Product layer geometry changed'):p.verify(self.source,self.plan,self.out)
 def test_duplicate_plated_drill_is_rejected(self):
  file=self.out/'review-cam/Drill_PTH_Through.DRL';text=file.read_text();file.write_text(text.replace('M30','X20.00000Y20.00000\nM30'))
  with self.assertRaisesRegex(ValueError,'hole count|drill transform'):p.verify(self.source,self.plan,self.out)
 def test_wrong_cpl_rotation_is_rejected(self):
  file=self.out/'carrier-placement-smd.csv'
  with file.open(newline='')as f:rows=list(csv.DictReader(f))
  rows[0]['Rotation']='90'
  with file.open('w',newline='')as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
  with self.assertRaisesRegex(ValueError,'Rotation changed'):p.verify(self.source,self.plan,self.out)
 def test_unsupported_coordinates_and_overwrite_are_rejected(self):
  with self.assertRaisesRegex(ValueError,'Unsupported Gerber'):p.shift_gerber('%MOIN*%\nM02*',1,1)
  before=(self.out/'review-cam/Gerber_TopLayer.GTL').read_bytes()
  with self.assertRaisesRegex(ValueError,'Refusing overwrite'):p.build(self.source,self.plan,self.out)
  self.assertEqual((self.out/'review-cam/Gerber_TopLayer.GTL').read_bytes(),before)

if __name__=='__main__':unittest.main()
