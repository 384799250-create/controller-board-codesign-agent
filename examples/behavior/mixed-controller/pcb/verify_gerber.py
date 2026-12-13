"""Bounded independent geometry check for this EDA export dialect (requires shapely)."""
import argparse,json,re,zipfile
from pathlib import Path
from shapely.geometry import Point,box

def need(v,msg):
 if not v:raise ValueError(msg)

import sys
if str(Path(__file__).resolve().parents[4]) not in sys.path:
 sys.path.insert(0,str(Path(__file__).resolve().parents[4]))
from codesign_agent.artwork import copper, drills

def verify(folder,readback):
 with zipfile.ZipFile(folder/'fabrication.zip')as z:
  names=z.namelist();need(sum(n.endswith('.DRL')for n in names)==1,'Duplicate drill files')
  top=copper(z.read('Gerber_TopLayer.GTL').decode());bottom=copper(z.read('Gerber_BottomLayer.GBL').decode())
  outline=z.read('Gerber_BoardOutlineLayer.GKO').decode();pts=[(int(x)/1e5,int(y)/1e5)for x,y in re.findall(r'X(-?\d+)Y(-?\d+)D0[12]',outline)]
  need(pts==[(0,-27.94),(0,17.78),(50.8,17.78),(50.8,-27.94),(0,-27.94)],'Wrong board outline')
  holes=drills(z.read('Drill_PTH_Through.DRL').decode())
 with zipfile.ZipFile(folder/'gerber.zip')as z:subset=drills(z.read('Drill_PTH_Through_Via.DRL').decode())
 need(len(subset)==58 and set(subset)<=set(holes),'Redundant via file is not exact subset')
 need(len(holes)==70 and len(set(holes))==70,'Missing/duplicate holes')
 d=json.loads(readback.read_text());expected=[(v['x']*.0254,v['y']*.0254,v['hole']*.0254)for v in d['vias']]
 for c in d['components']:
  for p in c['pads']:
   if p['hole']:expected.append((p['x']*.0254,p['y']*.0254,p['hole'][1]*.0254))
 need(len(expected)==70,'Wrong expected holes')
 for h in expected:need(sum(max(abs(a-b)for a,b in zip(h,v))<.0001 for v in holes)==1,'Drill registration mismatch')
 board=box(0,-27.94,50.8,17.78)
 for shape in [top,bottom]:need(board.buffer(.0001).covers(shape),'Copper outside board/antenna')
 for x,y,r in holes:need(board.covers(Point(x,y).buffer(r/2)),'Drill outside board')
 # Join copper regions on each face through every actual plated hole. Small tolerance is
 # below exported coordinate rounding; no board clearance rule is reduced.
 layers=[];nodes=[]
 for layer,shape in [(1,top),(2,bottom)]:
  shapes=list(shape.geoms)if shape.geom_type=='MultiPolygon'else [shape]
  for p in shapes:nodes.append((layer,p));layers.append(layer)
 parent=list(range(len(nodes)))
 def root(i):
  while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
  return i
 def join(a,b):parent[root(a)]=root(b)
 def at(layer,x,y):return [i for i,(l,p)in enumerate(nodes)if l==layer and p.buffer(.00005).covers(Point(x,y))]
 for x,y,r in holes:
  ids=at(1,x,y)+at(2,x,y);need(len(ids)>=2,'Drill lacks copper registration');
  for i in ids[1:]:join(ids[0],i)
 netroots={};contacts=0
 for c in d['components']:
  for p in c['pads']:
   if not p['net']:continue
   ids=at(1,p['x']*.0254,p['y']*.0254);need(ids,'Pad absent from top Gerber: '+c['designator']+'.'+p['number']);contacts+=1
   netroots.setdefault(p['net'],set()).update(root(i)for i in ids)
 need(len(netroots)==10 and all(len(v)==1 for v in netroots.values()),'Gerber open network: '+str(netroots))
 need(len({next(iter(v))for v in netroots.values()})==10,'Gerber short between networks')
 return dict(status='passed',method='independent Gerber copper union + plated-hole graph + native pad registration',parts=len(d['components']),connected_contacts=contacts,nets=10,plated_holes=len(holes),vias=len(subset),header_holes=12,outline_mm=[50.8,45.72],copper_outside_outline=False,duplicate_drilling=False,physical_test='not_run')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--folder',type=Path,required=True);p.add_argument('--readback',type=Path,required=True);a=p.parse_args();print(json.dumps(verify(a.folder,a.readback),indent=2))
