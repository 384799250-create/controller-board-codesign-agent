"""Manufacturing parser tests use real exports plus changes that matter to process review."""
import importlib.util,json,math,shutil,tempfile,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];SRC=ROOT/'artifacts/behavior/2026-12-06-mixed-controller';PATH=ROOT/'examples/behavior/mixed-controller/manufacturing/review.py'
spec=importlib.util.spec_from_file_location('manufacturing_review',PATH);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class ManufacturingReviewTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.result,_=m.review(SRC)
  with zipfile.ZipFile(SRC/'pcb/release/fabrication.zip')as z:cls.mask=z.read('Gerber_TopSolderMaskLayer.GTS').decode()
 def test_round_rectangle_macro_dimensions(self):
  macro=next(l for l in self.mask.splitlines()if l.startswith('%AM'))
  shape,items=m.mask_geometry('%FSLAX45Y45*%\n%MOMM*%\n'+macro+'\n%ADD10RoundRect,0.1X-0.5X1X0.5X1*%\nG54D10*\nG01X0Y0D03*\nM02*')
  self.assertEqual(len(items),1);self.assertAlmostEqual(shape.area,2+6*.05+math.pi*.05**2,places=5);self.assertEqual(tuple(round(v,6)for v in shape.bounds),(-.55,-1.05,.55,1.05))
 def test_unknown_macro_is_rejected(self):
  with self.assertRaisesRegex(ValueError,'Unknown aperture macro'):m.mask_geometry(self.mask.replace('%AMRoundRect*','%AMOther*'))
 def test_unhandled_mask_polarity_is_rejected(self):
  with self.assertRaisesRegex(ValueError,'Unsupported mask operation'):m.mask_geometry(self.mask.replace('M02*','%LPC*%\nM02*'))
 def test_actual_counts_and_coverage(self):
  d=self.result;self.assertEqual(d['all_vias']['count'],58);self.assertEqual(d['all_vias']['top_drills_with_mask_opening'],0);self.assertEqual(d['all_vias']['bottom_drills_with_mask_opening'],0);self.assertEqual(d['all_vias']['drills_intersecting_paste'],0);self.assertEqual(d['thermal_pad']['thermal_vias'],16);self.assertAlmostEqual(d['thermal_pad']['paste_fraction_of_cluster_envelope'],.5307582232,places=8)
 def test_actual_geometric_minima(self):
  d=self.result['manufacturing'];self.assertAlmostEqual(d['min_nominal_via_annulus_mm'],.1524);self.assertAlmostEqual(d['min_copper_to_board_edge_mm'],.3302);self.assertGreater(d['min_drill_edge_spacing_mm'],.508);self.assertEqual(d['silkscreen_overlap_with_top_mask_opening_mm2'],0)
 def test_new_mask_opening_over_via_is_detected(self):
  with tempfile.TemporaryDirectory()as tmp:
   dst=Path(tmp);shutil.copytree(SRC/'pcb/release',dst/'pcb/release');(dst/'pcb/final-project/pcb').mkdir(parents=True);shutil.copyfile(SRC/'pcb/final-project/pcb/PCB2.epcb2',dst/'pcb/final-project/pcb/PCB2.epcb2');shutil.copyfile(SRC/'pcb/reopened-readback.json',dst/'pcb/reopened-readback.json')
   archive=dst/'pcb/release/fabrication.zip'
   with zipfile.ZipFile(archive)as z:data={n:z.read(n)for n in z.namelist()}
   text=data['Gerber_TopSolderMaskLayer.GTS'].decode();text=text.replace('G01X762000Y-2286000D03*','G01X1219200Y1625600D03*');data['Gerber_TopSolderMaskLayer.GTS']=text.encode()
   with zipfile.ZipFile(archive,'w')as z:
    for n,b in data.items():z.writestr(n,b)
   changed,_=m.review(dst)
   self.assertGreater(changed['all_vias']['top_drills_with_mask_opening'],0)
   self.assertEqual(changed['all_vias']['bottom_drills_with_mask_opening'],0)
if __name__=='__main__':unittest.main()
