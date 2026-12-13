"""Case-specific pre-fabrication measurements; not a factory DFM approval."""
import argparse,csv,hashlib,importlib.util,json,math,re,sys,zipfile
from pathlib import Path
from itertools import combinations
from shapely.geometry import Point,Polygon,box,MultiPoint
from shapely.ops import unary_union

def need(value,message):
 if not value:raise ValueError(message)

def mask_geometry(text):
 """Read only this export's flash-only mask and its exact RoundRect macro."""
 need('%FSLAX45Y45*%' in text and '%MOMM*%' in text,'Unsupported mask coordinates')
 expected='%AMRoundRect*1,1,$1,$2,$3*1,1,$1,$4,$5*1,1,$1,0-$2,0-$3*1,1,$1,0-$4,0-$5*20,1,$1,$2,$3,$4,$5,0*20,1,$1,$4,$5,0-$2,0-$3,0*20,1,$1,0-$2,0-$3,0-$4,0-$5,0*20,1,$1,0-$4,0-$5,$2,$3,0*4,1,4,$2,$3,$4,$5,0-$2,0-$3,0-$4,0-$5,$2,$3,0*%'
 aperture={};current=None;items=[]
 from shapely.affinity import translate
 for line in text.splitlines():
  s=line.strip()
  if not s or s.startswith('G04')or s in ['G75*','M02*','%FSLAX45Y45*%','%MOMM*%']:continue
  if s.startswith('%AM'):need(s==expected,'Unknown aperture macro');continue
  m=re.fullmatch(r'%ADD(\d+)RoundRect,([0-9.X-]+)\*%',s)
  if m:
   d,x1,y1,x2,y2=map(float,m[2].split('X'));aperture[int(m[1])]=MultiPoint([(x1,y1),(x2,y2),(-x1,-y1),(-x2,-y2)]).convex_hull.buffer(d/2,resolution=32);continue
  m=re.fullmatch(r'%ADD(\d+)C,([0-9.]+)\*%',s)
  if m:aperture[int(m[1])]=Point(0,0).buffer(float(m[2])/2,resolution=32);continue
  m=re.fullmatch(r'G54D(\d+)\*',s)
  if m:current=aperture[int(m[1])];continue
  m=re.fullmatch(r'G01X(-?\d+)Y(-?\d+)D03\*',s)
  need(m is not None and current is not None,'Unsupported mask operation: '+s)
  items.append(translate(current,int(m[1])/1e5,int(m[2])/1e5))
 return unary_union(items),items

def review(source):
 source=source.resolve();case=Path(__file__).resolve().parents[1];spec=importlib.util.spec_from_file_location('case_gerber',case/'pcb/verify_gerber.py');g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
 revised=(source/'revision-report.json').is_file()
 release=source/'pcb/release'
 pcb=source/('project' if revised else 'pcb/final-project')/'pcb/PCB2.epcb2'
 if revised:
  report=json.loads((source/'revision-report.json').read_text(encoding='utf-8'))
  need(report['status']=='board_revised' and report['project_sha256']['pcb/PCB2.epcb2']==hashlib.sha256(pcb.read_bytes()).hexdigest(),'Revised PCB evidence changed')
  manifest=json.loads((source/'pcb-test-manifest.json').read_text(encoding='utf-8'))
  for item in manifest['files']:
   need(hashlib.sha256((source/item['path']).read_bytes()).hexdigest()==item['sha256'],'Changed PCB evidence: '+item['role'])
 read=json.loads((source/('pcb/final-readback.json' if revised else 'pcb/reopened-readback.json')).read_text(encoding='utf-8'))
 with zipfile.ZipFile(release/'fabrication.zip')as z:
  def artwork(name):
   return z.read(name).decode() if revised else (release/'gerber-raw'/name).read_text()
  copper=g.copper(artwork('Gerber_TopLayer.GTL'))
  copper_bottom=g.copper(artwork('Gerber_BottomLayer.GBL'))
  silk=g.copper(artwork('Gerber_TopSilkscreenLayer.GTO'))
  top,top_items=mask_geometry(z.read('Gerber_TopSolderMaskLayer.GTS').decode());bottom,bottom_items=mask_geometry(z.read('Gerber_BottomSolderMaskLayer.GBS').decode());paste=g.copper(z.read('Gerber_TopPasteMaskLayer.GTP').decode());holes=g.drills(z.read('Drill_PTH_Through.DRL').decode())
 board=box(0,-27.94,50.8,17.78)
 need(len(top_items)==79 and len(bottom_items)==12,'Unexpected mask aperture count')
 components={c['designator']:c for c in read['components']};via_results=[]
 for v in read['vias']:
  x,y=v['x']*.0254,v['y']*.0254;hole=Point(x,y).buffer(v['hole']*.0254/2,resolution=32)
  via_results.append(dict(id=v['id'],x_mm=x,y_mm=y,net=v['net'],top_hole_open_area_mm2=hole.intersection(top).area,bottom_hole_open_area_mm2=hole.intersection(bottom).area,paste_on_hole_mm2=hole.intersection(paste).area,top_hole_to_mask_opening_mm=hole.distance(top)))
 epad=components['U1']['pads'];epad=[p for p in epad if p['number']=='41'];rects=[box(p['x']*.0254-p['pad'][1]*.0254/2,p['y']*.0254-p['pad'][2]*.0254/2,p['x']*.0254+p['pad'][1]*.0254/2,p['y']*.0254+p['pad'][2]*.0254/2)for p in epad];epad_copper=unary_union(rects);epad_bounds=epad_copper.bounds;epad_box=box(*epad_bounds)
 epad_paste=paste.intersection(epad_copper);thermal=[v for v in via_results if epad_box.buffer(.71).covers(Point(v['x_mm'],v['y_mm']))and v['net']=='GND'];need(len(thermal)==16,'Thermal via selection mismatch')
 min_holes=min((math.hypot(x-a,y-b)-(d+e)/2,(x,y,d),(a,b,e))for(x,y,d),(a,b,e)in combinations(holes,2))
 min_edge=min(board.boundary.distance(Point(x,y))-d/2 for x,y,d in holes)
 via_annuli=[(v['diameter']-v['hole'])*.0254/2 for v in read['vias']]
 tht=[p for c in read['components']for p in c['pads']if p['hole']];annuli=[(min(p['pad'][1:3])-p['hole'][1])*.0254/2 for p in tht]
 mask_web=min(a.distance(b)for a,b in combinations(top_items,2))
 overlap=silk.intersection(top)
 smd=[];thtrows=[]
 with(release/'placement-utf8.tsv').open(encoding='utf-8-sig',newline='')as f:
  for row in csv.DictReader(f,delimiter='\t'):
   (smd if row['SMD']=='Yes'else thtrows).append(row)
 need(len(smd)==10 and len(thtrows)==3,'Wrong assembly split')
 body_box=box((1000-359.331)*.0254,(300-365.002)*.0254,(1000+360)*.0254,(300+650.471)*.0254)
 header_envelope=[]
 for name in ['J1','J2','J3']:
  c=components[name];header_envelope.append(dict(designator=name,rotation=c['rotation'],pin1_x_mm=min(p['x']for p in c['pads'])*.0254,y_mm=c['y']*.0254,nearest_row_center_to_board_edge_mm=abs(c['y']+1100)*.0254,manufacturers_mechanical_drawing_verified=False))
 result=dict(status='engineering_review_complete_supplier_decisions_required',source_project_sha256=hashlib.sha256(pcb.read_bytes()).hexdigest(),method='Actual Gerber/Excellon/pad dimensions and strict mask macro parsing; nominal geometry only',dimensions=dict(board_mm=[50.8,45.72],pcb_plus_module_xy_envelope_approx_mm=[50.8,(300+650.471+1100)*.0254],module_overhang_mm=(300+650.471-700)*.0254),manufacturing=dict(min_track_mm=min(l['width']for l in read['lines'])*.0254,min_via_drill_mm=min(v['hole']for v in read['vias'])*.0254,min_via_pad_mm=min(v['diameter']for v in read['vias'])*.0254,min_nominal_via_annulus_mm=min(via_annuli),min_nominal_tht_annulus_mm=min(annuli),min_drill_edge_spacing_mm=min_holes[0],closest_hole_pair=min_holes[1:],min_hole_edge_to_board_edge_mm=min_edge,min_copper_to_board_edge_mm=min(copper.distance(board.boundary),copper_bottom.distance(board.boundary)),min_top_mask_opening_separation_mm=mask_web,silkscreen_overlap_with_top_mask_opening_mm2=overlap.area,mask_flash_counts=dict(top=len(top_items),bottom=len(bottom_items))),thermal_pad=dict(solder_land_count=9,land_mm=[epad[0]['pad'][1]*.0254,epad[0]['pad'][2]*.0254],pitch_mm=sorted(set(p['x'] for p in epad))[1]*.0254-sorted(set(p['x'] for p in epad))[0]*.0254,land_cluster_bounds_mm=epad_bounds,land_cluster_nominal_size_mm=[epad_bounds[2]-epad_bounds[0],epad_bounds[3]-epad_bounds[1]],paste_intersecting_land_mm2=epad_paste.area,paste_fraction_of_segmented_lands=epad_paste.area/epad_copper.area,paste_fraction_of_cluster_envelope=epad_paste.area/epad_box.area,thermal_vias=len(thermal),vias_with_exposed_top_drill=sum(v['top_hole_open_area_mm2']>1e-9 for v in thermal),vias_with_exposed_bottom_drill=sum(v['bottom_hole_open_area_mm2']>1e-9 for v in thermal),via_holes_with_paste=sum(v['paste_on_hole_mm2']>1e-9 for v in thermal),stencil_thickness_mm=None,via_fill_or_plug_specified=False),all_vias=dict(count=len(via_results),top_drills_with_mask_opening=sum(v['top_hole_open_area_mm2']>1e-9 for v in via_results),bottom_drills_with_mask_opening=sum(v['bottom_hole_open_area_mm2']>1e-9 for v in via_results),drills_intersecting_paste=sum(v['paste_on_hole_mm2']>1e-9 for v in via_results),note='No Gerber opening over a drill is tenting intent only, not proof of a filled/plugged/capped via or actual mask coverage'),assembly=dict(smd_count=len(smd),tht_count=len(thtrows),module_single_reflow_required=True,module_msl=3,header_envelopes=header_envelope),supplier_dfm='not_run',physical_test='not_run',via_details=via_results)
 return result,dict(top_mask=top,bottom_mask=bottom,paste=paste,epad_copper=epad_copper,thermal=thermal)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();need(not a.output.exists(),'Refusing overwrite');v,_=review(a.source);a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps({k:x for k,x in v.items()if k!='via_details'},ensure_ascii=True,indent=2))
