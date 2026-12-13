"""Build/check this case's proposed 1-up carrier CAM; not a production release.

Requires existing shapely and the case Gerber readers. Product copper/mask/paste,
holes, component rotations and dimensions are retained under one translation.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
import zipfile

from shapely.affinity import translate
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

CASE = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


g = module('panel_case_gerber', CASE / 'pcb/verify_gerber.py')
mfg = module('panel_case_mask', CASE / 'manufacturing/review.py')
need = g.need


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def same_export_grid(actual, expected):
    """Bound rounding by the diagonal of half a 0.00001mm grid cell.

    This applies only to added carrier curves. Product artwork is separately
    required to have zero geometric change within numerical integration noise.
    """
    if actual.is_empty or expected.is_empty:
        # GEOS overlay may leave sub-nanometer slivers when the same curved
        # strokes are reconstructed after translation. Product comparison and
        # missing-artwork comparison independently bound those operations.
        return actual.area < 1e-8 and expected.area < 1e-8
    bound=math.sqrt(2)*.000005+1e-9
    return (actual.is_valid and actual.hausdorff_distance(expected)<=bound
            and actual.symmetric_difference(expected).area<=bound*expected.length*2)


def polygons(shape):
    return list(shape.geoms) if shape.geom_type == 'MultiPolygon' else [shape]


def geometry(plan):
    need(plan['boards_per_carrier'] == 1, 'Only the reviewed one-up case is supported')
    need(plan['rotation_degrees'] == 0 and plan['mirror'] is False, 'Rotation/mirroring is not supported')
    w, h = plan['panel_mm']; rail = plan['rail_mm']; radius = plan['outer_corner_radius_mm']
    need(w > 70 and h > 70 and h > w, 'Panel dimensions/long-rail direction invalid')
    need(5 <= rail <= 8 and 1 <= radius <= 2, 'Rail/corner outside reviewed JLC range')
    outer = box(radius, radius, w-radius, h-radius).buffer(radius, resolution=32)
    frame = outer.difference(box(rail, rail, w-rail, h-rail))
    dx, dy = plan['translation_mm']
    need(plan['product_bounds_source_mm'] == [0, -27.94, 50.8, 17.78], 'Product board outline changed')
    # Use the same 0.00001mm grid as the exported absolute coordinates.
    b=plan['product_bounds_source_mm']
    product = box(round(b[0]+dx,5),round(b[1]+dy,5),round(b[2]+dx,5),round(b[3]+dy,5))
    need(plan['antenna_bounds_source_mm'] == [16.2729926,18.1419634,34.544,24.1419634], 'Case antenna envelope changed')
    antenna = translate(box(*plan['antenna_bounds_source_mm']), dx, dy)
    keepout = box(antenna.bounds[0]-15, antenna.bounds[1]-15, antenna.bounds[2]+15, antenna.bounds[3]+15)
    need(plan['antenna_added_material_clearance_mm'] == 15, 'Antenna clearance changed')
    tabs = [box(*b) for b in plan['tabs_mm']]
    need(len(tabs) == 6 and all(t.is_valid and t.area > 0 for t in tabs), 'Expected six valid solid tabs')
    for tab in tabs:
        need(tab.intersection(frame).area < 1e-7 and tab.intersection(product).area < 1e-7, 'Tab overlaps board/frame interior')
        need(tab.intersection(frame).length >= 3.99 and tab.intersection(product).length >= 3.99, 'Tab must bridge frame and board along >=4mm edge')
    additions = unary_union([frame, *tabs])
    need(additions.intersection(keepout).area < 1e-7, 'Added material intrudes into antenna clearance')
    need(frame.intersection(product).area < 1e-7 and outer.covers(product), 'Board does not fit carrier')
    material = unary_union([frame, product, *tabs])
    need(material.geom_type == 'Polygon' and material.is_valid, 'Carrier must be one connected valid solid')
    need(len(plan['fiducials_mm']) == 3 and len(plan['tooling_holes_mm']) == 4, 'Expected 3 MARKs and 4 tooling holes')
    fids = [Point(*p) for p in plan['fiducials_mm']]
    holes = [Point(*p) for p in plan['tooling_holes_mm']]
    need(len({(p.x, p.y) for p in fids}) == 3 and len({(p.x, p.y) for p in holes}) == 4, 'Duplicate fiducial/tooling position')
    need(Polygon([(p.x, p.y) for p in fids]).area > 100, 'MARKs are collinear or too close')
    center = outer.centroid
    need({(p.x,p.y) for p in fids} != {(round(2*center.x-p.x,6),round(2*center.y-p.y,6)) for p in fids}, 'MARKs must not be centrosymmetric')
    need(plan['fiducial_copper_diameter_mm'] == 1 and plan['fiducial_mask_diameter_mm'] == 2, 'Unexpected MARK dimensions')
    need(plan['fiducial_clear_radius_mm'] >= 3.5, 'MARK needs 3mm clearance beyond pad edge')
    need(plan['tooling_hole_diameter_mm'] == 2, 'Tooling drill not reviewed diameter')
    for p in fids:
        need(p.distance(outer.boundary) >= 3.85-1e-6, 'MARK too close to outer board edge')
        need(frame.covers(p.buffer(plan['fiducial_clear_radius_mm'])), 'MARK clearance not entirely on rail')
    for p in holes:
        need(frame.covers(p.buffer(1.5)), 'Tooling hole/clearance not entirely on rail')
        need(all(p.distance(f) >= 5 for f in fids), 'Tooling hole interferes with MARK')
    copper = frame.buffer(-plan['rail_copper_inset_mm'])
    need(plan['rail_copper_inset_mm'] >= .5 and plan['tooling_hole_copper_clearance_mm'] >= .5, 'Rail copper clearance too small')
    for p in fids:
        copper = copper.difference(p.buffer(plan['fiducial_clear_radius_mm'], resolution=32))
    for p in holes:
        copper = copper.difference(p.buffer(1+plan['tooling_hole_copper_clearance_mm'], resolution=32))
    return dict(outer=outer, frame=frame, product=product, antenna=antenna, keepout=keepout,
                tabs=tabs, material=material, rail_copper=copper, fids=fids, holes=holes)


OP = re.compile(r'(G0[123])?X(-?\d+)Y(-?\d+)((?:I-?\d+J-?\d+)?D0[123]\*)')


def shift_gerber(text, dx, dy):
    need('%FSLAX45Y45*%' in text and '%MOMM*%' in text, 'Unsupported Gerber coordinates')
    sx, sy = round(dx*1e5), round(dy*1e5)
    result = []
    for line in text.splitlines():
        match = OP.fullmatch(line.strip())
        if match:
            prefix, x, y, tail = match.groups()
            line = (prefix or '') + f'X{int(x)+sx}Y{int(y)+sy}' + tail
        elif line and not line.startswith(('G04','%')):
            need('X' not in line and 'Y' not in line, 'Unknown Gerber coordinate statement: '+line)
        result.append(line)
    return 'G04 ENGINEERING REVIEW ONLY - NOT RELEASED FOR MANUFACTURE*\n'+'\n'.join(result)+'\n'


def region(shape):
    lines = []
    for poly in polygons(shape):
        lines.append('G36*')
        for ring in [poly.exterior, *poly.interiors]:
            for i, (x,y) in enumerate(ring.coords):
                lines.append(f'G01X{round(x*1e5)}Y{round(y*1e5)}D0{2 if i==0 else 1}*')
        lines.append('G37*')
    return '\n'.join(lines)+'\n'


def append_graphics(text, extra):
    need(text.count('M02*') == 1, 'Ambiguous Gerber end')
    return text.replace('M02*', extra+'M02*')


def flashes(points, diameter, aperture):
    return (f'%ADD{aperture}C,{diameter:.5f}*%\nG54D{aperture}*\n' +
            ''.join(f'G01X{round(p.x*1e5)}Y{round(p.y*1e5)}D03*\n' for p in points))


def outline_text(material):
    out = ['G04 PROPOSED NOMINAL ROUTED CARRIER - ENGINEERING REVIEW ONLY*',
           'G04 Internal cutter radii, compensation, support and six final tab cuts require factory CAM*',
           '%FSLAX45Y45*%', '%MOMM*%', '%ADD10C,0.10000*%', 'G75*', 'G54D10*']
    for ring in [material.exterior, *material.interiors]:
        for i,(x,y) in enumerate(ring.coords):
            out.append(f'G01X{round(x*1e5)}Y{round(y*1e5)}D0{2 if i==0 else 1}*')
    return '\n'.join(out+['M02*',''])


def shift_drill(text, dx, dy):
    need(';TYPE=PLATED' in text and 'METRIC,LZ,0000.00000' in text, 'Expected original plated drill')
    lines=[';ENGINEERING REVIEW ONLY; translation only; original 70 plated holes']
    for line in text.splitlines():
        match=re.fullmatch(r'X(-?[0-9.]+)Y(-?[0-9.]+)', line)
        if match:line=f'X{float(match[1])+dx:.5f}Y{float(match[2])+dy:.5f}'
        lines.append(line)
    return '\n'.join(lines)+'\n'


def source_files(source, plan):
    archive=source/'pcb/release/fabrication.zip'
    need(sha(archive)==plan['source_fabrication_sha256'], 'Original fabrication identity changed')
    with zipfile.ZipFile(archive) as z:
        files={n:z.read(n).decode('utf-8') for n in z.namelist()}
    need(sum(n.endswith('.DRL') for n in files)==1, 'Duplicate source drill')
    return files


def build(source, plan, output):
    need(not output.exists(), 'Refusing overwrite of existing carrier output')
    shapes=geometry(plan); files=source_files(source,plan); dx,dy=plan['translation_mm']
    output.mkdir(parents=True); cam=output/'review-cam';cam.mkdir()
    for name,text in files.items():
        if name.endswith('.DRL'): mapped=shift_drill(text,dx,dy)
        elif name.endswith('.GKO'):mapped=outline_text(shapes['material'])
        else:
            mapped=shift_gerber(text,dx,dy)
            max_ap=max(map(int,re.findall(r'%ADD(\d+)',text)))+10
            if name.endswith(('.GTL','.GBL')):
                mapped=append_graphics(mapped,region(shapes['rail_copper']))
            if name.endswith('.GTL'):
                mapped=append_graphics(mapped,flashes(shapes['fids'],1,max_ap))
            if name.endswith('.GTS'):
                mapped=append_graphics(mapped,flashes(shapes['fids'],2,max_ap))
        (cam/name).write_text(mapped,encoding='utf-8')
    npth=';TYPE=NON_PLATED\n;ENGINEERING REVIEW ONLY; four carrier tooling holes\nM48\nMETRIC,LZ,0000.00000\nT01C2.00000\n%\nG05\nG90\nT01\n'
    npth+=''.join(f'X{p.x:.5f}Y{p.y:.5f}\n' for p in shapes['holes'])+'M30\n'
    (cam/'Drill_NPTH_Carrier.DRL').write_text(npth,encoding='utf-8')
    with(source/'pcb/release/placement-utf8.tsv').open(encoding='utf-8-sig',newline='')as f:placements=list(csv.DictReader(f,delimiter='\t'))
    fields=['Designator','Mid X','Mid Y','Layer','Rotation']
    for kind in ['smd','tht']:
        with(output/('carrier-placement-'+kind+'.csv')).open('w',encoding='utf-8',newline='')as f:
            writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
            for row in placements:
                if (row['SMD']=='Yes')==(kind=='smd'):
                    writer.writerow(dict(zip(fields,[row['Designator'],f'{float(row["Mid X"].removesuffix("mm"))+dx:.5f}',f'{float(row["Mid Y"].removesuffix("mm"))+dy:.5f}','Top',row['Rotation']])))
    (output/'panel-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    report=verify(source,plan,output)
    (output/'geometry-check.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return report


def verify(source, plan, output):
    shape=geometry(plan);source_text=source_files(source,plan);cam=output/'review-cam';dx,dy=plan['translation_mm']
    product=shape['product'];deltas={}
    for name,text in source_text.items():
        if name.endswith(('.DRL','.GKO')):continue
        parser=mfg.mask_geometry if name.endswith(('.GTS','.GBS')) else g.copper
        def parse(s):
            v=parser(s);return v[0] if isinstance(v,tuple) else v
        old=parse(text);new=parse((cam/name).read_text(encoding='utf-8'));expected=translate(old,dx,dy)
        diff=new.intersection(product).symmetric_difference(expected.intersection(product)).area
        need(diff<1e-7, 'Product layer geometry changed: '+name)
        need(expected.difference(new).area<1e-7, 'Original artwork missing outside product outline: '+name)
        allowed=shape['rail_copper']
        if name.endswith('.GTL'):allowed=unary_union([allowed,*[p.buffer(.5,resolution=32)for p in shape['fids']]])
        if name.endswith('.GTS'):allowed=unary_union([p.buffer(1,resolution=32)for p in shape['fids']])
        if not name.endswith(('.GTL','.GBL','.GTS')):allowed=Polygon()
        extra=new.difference(expected)
        # Subtracting translated curved mask contours may leave GEOS floating
        # fragments spread across the board. Ignore only fragments below
        # 1e-8 mm²; do not buffer, snap, repair or change any output geometry.
        pieces=list(extra.geoms) if hasattr(extra,'geoms') else [extra]
        meaningful_extra=unary_union([piece for piece in pieces if piece.area>=1e-8])
        need(same_export_grid(meaningful_extra,allowed), 'Unexpected/missing carrier artwork: '+name)
        deltas[name]=diff
    # Independent outline polygonization; verifies the actual GKO, not just plan.
    outline=(cam/'Gerber_BoardOutlineLayer.GKO').read_text(encoding='utf-8')
    rings=[];ring=[]
    for x,y,d in re.findall(r'X(-?\d+)Y(-?\d+)D0([12])\*',outline):
        if d=='2':
            if ring:rings.append(ring)
            ring=[]
        ring.append((int(x)/1e5,int(y)/1e5))
    if ring:rings.append(ring)
    exported=Polygon(rings[0],rings[1:]);need(exported.is_valid and exported.symmetric_difference(shape['material']).area<.001,'Exported carrier outline changed')
    need(exported.intersection(shape['keepout']).difference(product).area<1e-7,'Exported carrier invades antenna window')
    original=g.drills(source_text['Drill_PTH_Through.DRL']);pth=g.drills((cam/'Drill_PTH_Through.DRL').read_text());npth=g.drills((cam/'Drill_NPTH_Carrier.DRL').read_text())
    need(len(original)==len(pth)==70 and len(set(pth))==70,'Product hole count/duplicate changed')
    expected=[(round(x+dx,5),round(y+dy,5),d)for x,y,d in original]
    need(all(any(max(abs(a-b)for a,b in zip(p,q))<1e-6 for q in pth)for p in expected),'Product drill transform changed')
    need(len(npth)==4 and len(set(npth))==4 and set(npth)=={(p.x,p.y,2)for p in shape['holes']},'Tooling holes changed')
    need(';TYPE=NON_PLATED' in (cam/'Drill_NPTH_Carrier.DRL').read_text(),'Tooling holes must be NPTH')
    need(len(list(cam.glob('*.DRL')))==2,'Unexpected additional drill file')
    with(source/'pcb/release/placement-utf8.tsv').open(encoding='utf-8-sig',newline='')as f:old={row['Designator']:row for row in csv.DictReader(f,delimiter='\t')}
    seen=set()
    for kind,number in [('smd',10),('tht',3)]:
        with(output/('carrier-placement-'+kind+'.csv')).open(encoding='utf-8',newline='')as f:rows=list(csv.DictReader(f))
        need(len(rows)==number,'Wrong SMD/THT carrier counts')
        for row in rows:
            ref=row['Designator'];need(ref in old and ref not in seen,'Extra/duplicate placement');seen.add(ref);base=old[ref]
            need((base['SMD']=='Yes')==(kind=='smd') and row['Layer']=='Top','Assembly layer/group changed')
            need(row['Rotation']==base['Rotation'],'Rotation changed')
            need(abs(float(row['Mid X'])-float(base['Mid X'].removesuffix('mm'))-dx)<1e-6 and abs(float(row['Mid Y'])-float(base['Mid Y'].removesuffix('mm'))-dy)<1e-6,'CPL translation changed')
    need(seen==set(old),'Missing placements')
    added=unary_union([shape['frame'],*shape['tabs']])
    return dict(status='nominal_carrier_geometry_checked_factory_review_required',panel_mm=plan['panel_mm'],boards_per_carrier=1,product_mm=[50.8,45.72],translation_mm=plan['translation_mm'],rotation_degrees=0,mirror=False,material_connected=True,tabs=6,carrier_fiducials=3,npth_tooling_holes=4,preserved_pth_holes=70,preserved_components=13,smd=10,tht=3,product_layer_symmetric_difference_mm2=deltas,added_material_to_antenna_nominal_mm=added.distance(shape['antenna']),antenna_conservative_clear_rectangle_no_added_material=True,fiducial_min_edge_distance_mm=min(p.distance(shape['outer'].boundary)for p in shape['fids']),original_fabrication_sha256=sha(source/'pcb/release/fabrication.zip'),review_files_sha256={p.relative_to(output).as_posix():sha(p)for p in sorted(output.rglob('*'))if p.is_file()and p.name!='geometry-check.json'},eda_panel_project='not_created; independent CAM proposal only',eda_drc_for_carrier='not_run',factory_cutter_compensation_internal_radii='not_approved; nominal outline only',factory_fixture_and_final_depanel='not_approved',factory_dfm='not_run',physical_test='not_run',manufacturing_release=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--source',type=Path,required=True);parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--verify-only',action='store_true');args=parser.parse_args()
    try:
        plan=json.loads(args.plan.read_text(encoding='utf-8'));report=(verify if args.verify_only else build)(args.source,plan,args.output)
        print(json.dumps({k:v for k,v in report.items()if k!='review_files_sha256'},ensure_ascii=True,indent=2))
    except (OSError,ValueError,KeyError,TypeError) as error:parser.exit(1,str(error)+'\n')
