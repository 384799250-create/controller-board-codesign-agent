"""Materialize a family plan from live CAD readback and cache verified identities."""

import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import uuid


def cache_file(directory, request, cli_version):
    key=json.dumps([request['model'],request['family']['profile_sha256'],cli_version],separators=(',',':'))
    return Path(directory)/('module-'+hashlib.sha256(key.encode('utf-8')).hexdigest()[:32]+'.json')


def load_cache(path, request, cli_version):
    if not path.is_file():
        return None,'miss'
    try:
        data=json.loads(path.read_text(encoding='utf-8'))
        if (data['model']!=request['model'] or data['profile_sha256']!=request['family']['profile_sha256']
                or data['cli_version']!=cli_version or data['validation']['status']!='schematic_verified'):
            return None,'stale'
        return data,'candidate_requires_live_revalidation'
    except (OSError,ValueError,KeyError,TypeError):
        return None,'unreadable'


def resolved_plan(plan, match):
    request=plan['module_request']
    expected=match.get('expected',{})
    device=match.get('device',{})
    props=device.get('property',{})
    if (match.get('status')!='matched' or match.get('model')!=request['model']
            or expected.get('manufacturer_part')!=request['model'] or props.get('manufacturerId')!=request['model']
            or expected.get('lcsc_id')!=props.get('supplierId') or not re.fullmatch(r'C[1-9][0-9]*',str(expected.get('lcsc_id','')))
            or expected.get('device_uuid')!=device.get('uuid') or expected.get('name')!=device.get('name')
            or expected.get('library_uuid')!=request['family']['trusted_library_uuid']
            or device.get('libraryUuid')!=request['family']['trusted_library_uuid']
            or not isinstance(expected.get('pins'),dict) or set(expected['pins'])!=set(request['family']['pin_map'])):
        raise ValueError('RESOLUTION_READBACK_MISMATCH: live identity differs from requested module')
    for key,attribute in [('symbol_uuid','symbol'),('footprint_uuid','footprint')]:
        if not expected.get(key) or expected[key]!=device.get('association',{}).get(attribute,{}).get('uuid'):
            raise ValueError('RESOLUTION_ASSOCIATION_MISMATCH')
    for number,name in expected['pins'].items():
        if not isinstance(name,str):
            raise ValueError('RESOLUTION_PIN_MAP')
        canonical=re.sub(r'^GPIO([0-9]+)$',r'IO\1',name)
        if number=='41' and canonical=='EPAD':canonical='GND'
        if number=='36' and canonical=='IO44':canonical='RXD0'
        if number=='37' and canonical=='IO43':canonical='TXD0'
        if canonical!=request['family']['pin_map'][number]:
            raise ValueError('RESOLUTION_PIN_MAP')
    result=copy.deepcopy(plan)
    module=next(p for p in result['parts'] if p['designator']=='U1')
    module.update(lcsc_id=expected['lcsc_id'],expected=copy.deepcopy(expected),resolution='matched')
    result['module_match']={'model':request['model'],'source':match['source'],'lcsc_id':expected['lcsc_id'],
                            'device_uuid':expected['device_uuid'],'profile_sha256':request['family']['profile_sha256']}
    return result


def store_verified_cache(path, request, expected, cli_version, report):
    if (report.get('status')!='schematic_verified' or report.get('checks',{}).get('reopen')!='passed'
            or report['checks'].get('schematic_drc')!='passed'):
        raise ValueError('CACHE_REQUIRES_VERIFIED_ENGINEERING')
    data={'cache_version':'0.1','model':request['model'],'profile_sha256':request['family']['profile_sha256'],
          'cli_version':cli_version,'expected':expected,
          'validation':{'status':'schematic_verified','scope':request['family']['recipe'],
                        'input_sha256':report['input_sha256'],'verified_at':datetime.now(timezone.utc).isoformat()}}
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    temporary.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    temporary.replace(path)
