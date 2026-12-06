"""Bounded independent geometry check for this EDA export dialect (requires shapely)."""
import argparse,json,math,re,zipfile
from pathlib import Path
from collections import Counter
from shapely.geometry import Point,LineString,Polygon,box,GeometryCollection
from shapely.ops import unary_union,polygonize

def need(v,msg):
 if not v:raise ValueError(msg)

def copper(text):
 need('%FSLAX45Y45*%' in text and '%MOMM*%' in text,'Unsupported Gerber units/coordinate format')
 aps={};pieces=[];cur=None;ap=None;region=False;rings=[];ring=[]
 for raw in text.splitlines():
  s=raw.strip()
  if not s or s.startswith('G04') or s in ['G75*','M02*','%FSLAX45Y45*%','%MOMM*%']:continue
  m=re.fullmatch(r'%ADD(\d+)([CR]),([0-9.]+)(?:X([0-9.]+))?\*%',s)
  if m:aps[int(m[1])]=(m[2],float(m[3]),float(m[4]or m[3]));continue
  m=re.fullmatch(r'(?:G54)?D(\d+)\*',s)
  if m:ap=aps[int(m[1])];continue
  if s=='G36*':region=True;rings=[];ring=[];continue
  if s=='G37*':
   if ring:rings.append(ring)
   shape=GeometryCollection()
   for points in rings:
    # Gerber contours may touch themselves after 0.00001mm coordinate
    # rounding. Node the exact edges and apply even-odd fill to each face;
    # never buffer/repair the copper to create a connection.
    if points[-1]!=points[0]:points=points+[points[0]]
    faces=list(polygonize(unary_union(LineString(points))))
    selected=[]
    for face in faces:
     q=face.representative_point();crossings=0
     for (x1,y1),(x2,y2) in zip(points,points[1:]):
      if (y1>q.y)!=(y2>q.y) and q.x<(x2-x1)*(q.y-y1)/(y2-y1)+x1:crossings+=1
     if crossings%2:selected.append(face)
    shape=shape.symmetric_difference(unary_union(selected))
   pieces.append(shape);region=False;continue
  m=re.fullmatch(r'(G0[123])?X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*',s)
  need(m is not None,'Unsupported Gerber operation: '+s)
  mode,x,y,i,j,d=m.groups();end=(int(x)/1e5,int(y)/1e5);d=int(d)
  if d==2:
   if region:
    if ring:rings.append(ring)
    ring=[end]
  elif d==3:
   need(not region and ap is not None,'Bad flash')
   shape=Point(end).buffer(ap[1]/2,resolution=32)if ap[0]=='C'else box(end[0]-ap[1]/2,end[1]-ap[2]/2,end[0]+ap[1]/2,end[1]+ap[2]/2);pieces.append(shape)
  else:
   need(cur is not None,'Missing start');points=[cur,end]
   if mode in ['G02','G03']:
    need(i is not None and j is not None,'Missing arc center');cx,cy=cur[0]+int(i)/1e5,cur[1]+int(j)/1e5;r=math.hypot(cur[0]-cx,cur[1]-cy);a=math.atan2(cur[1]-cy,cur[0]-cx);b=math.atan2(end[1]-cy,end[0]-cx);sweep=(b-a)%(2*math.pi)if mode=='G03'else -((a-b)%(2*math.pi));sweep=sweep or (2*math.pi if mode=='G03'else -2*math.pi);n=max(8,math.ceil(abs(sweep)*r/.005));points=[(cx+r*math.cos(a+sweep*k/n),cy+r*math.sin(a+sweep*k/n))for k in range(n+1)];points[0]=cur;points[-1]=end
   if region:ring.extend(points[1:])
   else:
    need(ap is not None and ap[0]=='C','Unsupported track aperture');pieces.append(LineString(points).buffer(ap[1]/2,resolution=32))
  cur=end
 need(not region,'Unclosed region')
 return unary_union(pieces)

def drills(text):
 need('METRIC,LZ,0000.00000' in text,'Unsupported drill units');tools={};tool=None;holes=[]
 for line in text.splitlines():
  m=re.fullmatch(r'T(\d+)C([0-9.]+)',line)
  if m:tools[int(m[1])]=float(m[2]);continue
  m=re.fullmatch(r'T(\d+)',line)
  if m:tool=int(m[1]);continue
  m=re.fullmatch(r'X(-?[0-9.]+)Y(-?[0-9.]+)',line)
  if m:holes.append((float(m[1]),float(m[2]),tools[tool]))
 return holes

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
