"""JLC import preparation must keep exact parts and electrical channel identity."""
import csv,importlib.util,json,shutil,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location('jlc_prepare',ROOT/'examples/behavior/mixed-controller/manufacturing/prepare_jlc_bom.py');m=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(m)
class JlcBomTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);src=ROOT/'artifacts/behavior/2026-12-06-mixed-controller/pcb/release';self.bom=self.base/'bom.tsv';self.cpl=self.base/'cpl.tsv';self.cat=self.base/'catalog.json';shutil.copyfile(src/'bom-utf8.tsv',self.bom);shutil.copyfile(src/'placement-utf8.tsv',self.cpl);shutil.copyfile(ROOT/'artifacts/behavior/2026-12-06-jlc-bom/catalog-observations.json',self.cat);self.out=self.base/'new-output'
 def tearDown(self):self.tmp.cleanup()
 def prepare(self):return m.prepare(self.bom,self.cpl,self.cat,self.out)
 def edit(self,path,change):
  rows=m.load_table(path);change(rows)
  with path.open('w',encoding='utf-8',newline='')as f:w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter='\t');w.writeheader();w.writerows(rows)
 def reject(self,pattern):
  with self.assertRaisesRegex(ValueError,pattern):self.prepare()
  self.assertFalse(self.out.exists())
 def test_full_model_and_catalog_footprint_replace_ambiguous_export(self):
  report=self.prepare()
  with(self.out/'bom-smd.csv').open(encoding='utf-8-sig',newline='')as f:rows=list(csv.DictReader(f))
  u=next(r for r in rows if r['Designator']=='U1');self.assertEqual(u,dict(zip(m.FIELDS,['ESP32-S3-WROOM-1-N8R8','U1','SMD,25.5x18mm','C2913201'])));self.assertEqual(report['components_per_board'],13);self.assertEqual(report['recommended_smt_service'],'standard');self.assertEqual(report['checks']['online_bom_match'],'not_run')
 def test_signed_coordinates_and_rotation_remain_exact(self):
  self.prepare();src={r['Designator']:r for r in m.load_table(self.cpl)}
  with(self.out/'placement-smd.csv').open(encoding='utf-8-sig',newline='')as f:out=list(csv.DictReader(f))
  self.assertEqual(len(out),10)
  for row in out:
   old=src[row['Designator']];self.assertEqual(row['Mid Y'],old['Mid Y'].removesuffix('mm'));self.assertEqual(row['Mid X'],old['Mid X'].removesuffix('mm'));self.assertEqual(row['Rotation'],old['Rotation'])
  self.assertTrue(any(float(r['Mid Y'])<0 for r in out))
 def test_bom_stock_has_only_real_parts_without_header_or_signature(self):
  report=self.prepare()
  for kind,count,parts in [('all',6,13),('smd',5,10),('tht',1,3)]:
   path=self.out/('bom-stock-'+kind+'.csv');self.assertFalse(path.read_bytes().startswith(b'\xef\xbb\xbf'))
   with path.open(encoding='utf-8',newline='') as f:rows=list(csv.reader(f))
   with(self.out/('bom-'+kind+'.csv')).open(encoding='utf-8-sig',newline='') as f:labeled=list(csv.reader(f))
   self.assertEqual(rows,labeled[1:]);self.assertEqual(len(rows),count);self.assertEqual(sum(len(r[1].split(',')) for r in rows),parts)
  self.assertFalse(report['bom_stock_import']['header'])
 def test_part_suffix_mismatch_is_rejected(self):self.edit(self.bom,lambda rows:next(r for r in rows if r['Designator']=='U1').update({'Manufacturer Part':'ESP32-S3-WROOM-1-N16R8'}));self.reject('model/C number mismatch')
 def test_wrong_c_number_pair_is_rejected(self):self.edit(self.bom,lambda rows:rows[0].update({'Supplier Part':'C14663'}));self.reject('model/C number mismatch')
 def test_unknown_c_number_is_rejected(self):self.edit(self.bom,lambda rows:rows[0].update({'Supplier Part':'C000000'}));self.reject('Unreviewed C number')
 def test_quantity_does_not_hide_missing_or_duplicate_reference(self):self.edit(self.bom,lambda rows:rows[0].update({'Quantity':'2'}));self.reject('quantity differs')
 def test_duplicate_cpl_designator_is_rejected(self):self.edit(self.cpl,lambda rows:rows.append(dict(rows[0])));self.reject('Duplicate placement')
 def test_units_are_not_relabelled(self):self.edit(self.cpl,lambda rows:rows[0].update({'Mid X':'9.652mil'}));self.reject('explicit mm')
 def test_existing_output_is_preserved(self):self.prepare();before=(self.out/'bom-smd.csv').read_bytes();self.assertRaisesRegex(ValueError,'refusing overwrite',self.prepare);self.assertEqual((self.out/'bom-smd.csv').read_bytes(),before)
if __name__=='__main__':unittest.main()
