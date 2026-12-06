"""Select reviewed family rules without pre-binding every ordering code to CAD IDs."""

import hashlib
import json
from pathlib import Path
import re


ROOT=Path(__file__).with_name('catalog')
PROFILE=ROOT/'esp32s3-wroom1-family.json'


def family_profile(model):
    raw=PROFILE.read_bytes()
    rules=json.loads(raw)
    if not isinstance(model,str) or not re.fullmatch(rules['model_pattern'],model):
        return None
    variant=next((p for p in json.loads((ROOT/'esp32-selection.json').read_text(encoding='utf-8'))['variants'] if p['model']==model),None)
    if variant is None or variant['family']!='esp32-s3' or variant['antenna']!='pcb':
        return None
    return {**rules,'profile_sha256':hashlib.sha256(raw).hexdigest(),'variant':variant}


def generation_support(model):
    if model=='ESP32-S3-WROOM-1-N8R8':
        return 'limited_recipe'
    return 'runtime_match' if family_profile(model) else 'not_adapted'
