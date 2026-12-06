import copy
import json
from pathlib import Path
import tempfile
import unittest

from codesign_agent.family import family_profile, generation_support
from codesign_agent.planner import build_plan
from codesign_agent.runtime_match import cache_file,load_cache,resolved_plan,store_verified_cache


ROOT=Path(__file__).resolve().parents[1]


def spec():
    return json.loads((ROOT/'examples/hardware/s3_n16r8_gpio.json').read_text(encoding='utf-8'))


def live_match():
    r=json.loads((ROOT/'tests/fixtures/runtime-match-cad.json').read_text(encoding='utf-8'))
    d=r['device']
    expected={'lcsc_id':d['property']['supplierId'],'name':d['name'],'manufacturer_part':d['property']['manufacturerId'],
        'symbol_uuid':d['association']['symbol']['uuid'],'footprint_uuid':d['association']['footprint']['uuid'],
        'device_uuid':d['uuid'],'library_uuid':d['libraryUuid'],
        'pins':{p['pinNumber']:p['pinName'] for p in r['symbol']['pins']}}
    return {'status':'matched','source':'live_search','model':d['property']['manufacturerId'],'device':d,'expected':expected}


class FamilyPlanTests(unittest.TestCase):
    def test_single_family_rule_plans_all_nine_ordering_variants_without_cad_locators(self):
        count=0
        catalog=json.loads((ROOT/'codesign_agent/catalog/esp32-selection.json').read_text(encoding='utf-8'))
        for item in catalog['variants']:
            family=family_profile(item['model'])
            if family is None:continue
            count+=1;data=spec()
            next(f for f in data['facts'] if f['id']=='module_model')['value']=item['model']
            plan=build_plan(data)
            self.assertIsNone(plan['parts'][0]['lcsc_id'])
            self.assertNotIn('device_uuid',plan['parts'][0]['expected'])
            self.assertEqual(plan['module_configuration']['flash_kib'],item['flash_kib'])
            self.assertEqual(plan['module_configuration']['psram_kib'],item['psram_kib'])
            self.assertEqual(plan['module_configuration']['firmware_status'],'not_generated')
        self.assertEqual(count,9)

    def test_antenna_and_r16v_variants_are_not_inferred_from_name_similarity(self):
        for model in ['ESP32-S3-WROOM-1U-N16R8','ESP32-S3-WROOM-1-N16R16VA','ESP32-S3-WROOM-1-N8R16','ESP32-C3-WROOM-02-N4']:
            self.assertIsNone(family_profile(model))
            self.assertEqual(generation_support(model),'not_adapted')

    def test_live_resolution_materializes_the_selected_identity_without_modifying_input(self):
        plan=build_plan(spec());before=copy.deepcopy(plan)
        resolved=resolved_plan(plan,live_match())
        self.assertEqual(plan,before)
        self.assertEqual(resolved['parts'][0]['expected']['manufacturer_part'],'ESP32-S3-WROOM-1-N16R8')
        self.assertEqual(resolved['parts'][0]['lcsc_id'],'C2913202')
        self.assertEqual(resolved['nets'],plan['nets'])
        self.assertEqual(resolved['module_configuration']['flash_kib'],16384)

    def test_wrong_runtime_model_supplier_library_association_and_pin_map_block(self):
        plan=build_plan(spec())
        for mutate in [lambda r:r.update(model='ESP32-S3-WROOM-1-N8R8'),
                       lambda r:r['expected'].update(lcsc_id='C1'),
                       lambda r:r['expected'].update(library_uuid='other'),
                       lambda r:r['expected'].update(footprint_uuid='other'),
                       lambda r:r['expected']['pins'].update({'4':'GND'})]:
            match=live_match();mutate(match)
            with self.assertRaisesRegex(ValueError,'RESOLUTION_'):
                resolved_plan(plan,match)


class CacheTests(unittest.TestCase):
    def test_cache_is_keyed_by_model_profile_and_cli_and_requires_real_completion(self):
        request=build_plan(spec())['module_request']
        with tempfile.TemporaryDirectory() as temp:
            path=cache_file(temp,request,'cli1')
            self.assertEqual(load_cache(path,request,'cli1'),(None,'miss'))
            failed={'status':'failed','checks':{}}
            with self.assertRaisesRegex(ValueError,'CACHE_REQUIRES'):
                store_verified_cache(path,request,live_match()['expected'],'cli1',failed)
            self.assertFalse(path.exists())
            good={'status':'schematic_verified','checks':{'reopen':'passed','schematic_drc':'passed'},'input_sha256':'input'}
            store_verified_cache(path,request,live_match()['expected'],'cli1',good)
            cached,state=load_cache(path,request,'cli1')
            self.assertEqual(state,'candidate_requires_live_revalidation')
            self.assertEqual(cached['model'],request['model'])
            self.assertEqual(load_cache(path,request,'cli2'),(None,'stale'))
            changed=copy.deepcopy(request);changed['family']['profile_sha256']='changed'
            self.assertNotEqual(path,cache_file(temp,changed,'cli1'))
            self.assertEqual(load_cache(path,changed,'cli1'),(None,'stale'))
            another=copy.deepcopy(request);another['model']='ESP32-S3-WROOM-1-N8R8'
            self.assertNotEqual(path,cache_file(temp,another,'cli1'))
            path.write_text('invalid-json',encoding='utf-8')
            self.assertEqual(load_cache(path,request,'cli1'),(None,'unreadable'))


if __name__=='__main__':
    unittest.main()
