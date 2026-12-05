import argparse
import json
import re
from pathlib import Path
from zipfile import ZipFile

parser = argparse.ArgumentParser(description='Compare the linear geometry of this fixed probe export only')
parser.add_argument('exports_dir',type=Path)
root = parser.parse_args().exports_dir
baseline_path = root / 'changed-gerber.zip'
manufacturing_layers = {'.GTL','.GBL','.GTO','.GBO','.GTS','.GBS','.GTP','.GKO'}

def layers(path):
    with ZipFile(path) as archive:
        result = {}
        for name in archive.namelist():
            if Path(name).suffix.upper() not in manufacturing_layers:
                continue
            lines = archive.read(name).decode('utf-8-sig').splitlines()
            used = {int(m.group(1)) for line in lines if not line.startswith('%') and not line.startswith('G04')
                    for m in re.finditer(r'D(\d+)\*', line) if int(m.group(1)) >= 10}
            retained = []
            in_tracks = False
            segments = []
            position = None
            aperture_id = None
            for line in lines:
                if line == 'G04 Track Start*':
                    in_tracks = True
                    continue
                if line == 'G04 Track End*':
                    in_tracks = False
                    retained.append(json.dumps(sorted(segments)))
                    continue
                if in_tracks:
                    selection = re.fullmatch(r'G54D(\d+)\*',line)
                    point = re.fullmatch(r'G01X(-?\d+)Y(-?\d+)D0([12])\*',line)
                    if selection:
                        aperture_id = selection.group(1)
                    elif point:
                        next_position = (int(point.group(1)),int(point.group(2)))
                        if point.group(3) == '1':
                            if position is None or aperture_id is None:
                                raise ValueError('Incomplete linear track state')
                            segments.append((aperture_id,tuple(sorted((position,next_position)))))
                        position = next_position
                    elif line.strip():
                        raise ValueError('Unsupported track command: '+line)
                    continue
                if line.startswith('G04') or line.startswith('%TF.CreationDate'):
                    continue
                aperture = re.match(r'%ADD(\d+)', line)
                if aperture and int(aperture.group(1)) not in used:
                    continue
                retained.append(line)
            result[name] = '\n'.join(retained)
        return result

baseline = layers(baseline_path)
result = {}
for path in (root / 'repair-roundtrip-gerber.zip', root / 'repair-edited-gerber.zip'):
    current = layers(path)
    comparisons = {name: current.get(name) == content for name, content in baseline.items()}
    if len(current) != len(baseline) or not all(comparisons.values()):
        raise ValueError('Manufacturing layer differs: '+json.dumps(comparisons))
    result[path.name] = comparisons
print(json.dumps(result,indent=2))
