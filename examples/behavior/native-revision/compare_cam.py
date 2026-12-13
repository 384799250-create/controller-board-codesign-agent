"""Compare actual Gerber/Excellon artwork in the two manufacturing review snapshots."""
import argparse
import json
from pathlib import Path
import sys

CASE = Path(__file__).resolve().parent
sys.path.insert(0, str(CASE.parent / 'mixed-controller/manufacturing'))
import prepare_panel as panel
sys.path.insert(0, str(CASE.parents[2]))
from codesign_agent.production import check, need, read_json, write_json


def compare(review):
    record = read_json(review)
    report = check(record, review.parent)
    before, after = [item['candidate'] for item in (record['baseline'], record)]
    rows = []
    for new in after['files']:
        if new['role'] != 'fabrication':
            continue
        old, = [v for v in before['files'] if v['id'] == new['id']]
        a, b = [review.parent / v['path'] for v in (old, new)]
        row = dict(name=a.name, before=old['sha256'], after=new['sha256'])
        need(a.suffix == b.suffix and a.name == b.name, 'CAM file name changed')
        if a.suffix in ('.GTL','.GBL','.GTO','.GBO','.GTS','.GBS','.GTP'):
            parse = panel.g.copper
            if a.suffix in ('.GTS', '.GBS'):
                parse = lambda value: panel.mfg.mask_geometry(value)[0]
            x,y = (parse(p.read_text(encoding='utf-8')) for p in (a,b))
            delta = x.symmetric_difference(y)
            row['delta_mm2'] = delta.area
            if delta.area > 1e-7:
                row['bounds_mm'] = list(delta.bounds)
        elif a.suffix == '.DRL':
            x,y = (sorted(panel.g.drills(p.read_text(encoding='utf-8'))) for p in (a,b))
            need(x == y, 'Drill registration changed')
            row['identical_holes'] = len(x)
        else:
            need(a.suffix == '.GKO' and a.read_bytes() == b.read_bytes(), 'Unexpected outline change')
            row['identical_outline'] = True
        rows.append(row)
    need(len(rows) == 10, 'Incomplete CAM comparison')
    return {'baseline':record['baseline']['candidate_sha256'], 'candidate':report['candidate_sha256'],
            'files':rows, 'limits':'Nominal 1-up proposals, top view / mm. No factory drawings or approval.'}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('review', type=Path)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    result = compare(args.review)
    if args.output:
        need(not args.output.exists(), 'Refusing to overwrite comparison')
        write_json(args.output, result)
    print(json.dumps([{k:v for k,v in row.items() if k not in ('before','after')} for row in result['files']]))
