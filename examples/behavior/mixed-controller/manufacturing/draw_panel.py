"""Render this case's nominal carrier drawing and dimensioned DXF for review.

Pillow is used only to create a locally inspectable PNG. SVG/DXF keep mm
coordinates. All outputs are explicitly engineering references, not a release.
"""
import argparse, importlib.util, json, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

spec=importlib.util.spec_from_file_location('panel_drawing_geometry',Path(__file__).with_name('prepare_panel.py'))
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)


def draw(plan, output, font_path):
    shape=p.geometry(plan);output.mkdir(parents=True,exist_ok=True)
    for name in ['carrier-plan.png','carrier-plan.svg','carrier-layout-review.dxf']:
        p.need(not(output/name).exists(),'Refusing overwrite: '+name)
    pic=Image.new('RGB',(1660,1160),'white');d=ImageDraw.Draw(pic)
    def xy(q):return((q[0]+12)*10,(100-q[1])*10)
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="166mm" height="116mm" viewBox="-12 -100 166 116">',
         '<rect x="-12" y="-100" width="166" height="116" fill="white"/>',
         '<g font-family="Microsoft YaHei, sans-serif" fill="#193047">']
    dxf=['0','SECTION','2','HEADER','9','$INSUNITS','70','4','0','ENDSEC','0','SECTION','2','ENTITIES']
    def dxf_poly(coords,layer):
        pts=list(coords);dxf.extend(['0','LWPOLYLINE','8',layer,'90',str(len(pts)-1),'70','1'])
        for x,y in pts[:-1]:dxf.extend(['10',f'{x:.5f}','20',f'{y:.5f}'])
    def poly(geom,fill,stroke='#244538',width=.14,layer=None):
        for q in p.polygons(geom):
            coords=list(q.exterior.coords)
            if fill!='none':
                d.polygon([xy(v)for v in coords],fill=fill)
                for hole in q.interiors:d.polygon([xy(v)for v in hole.coords],fill='white')
            for ring in [q.exterior,*q.interiors]:d.line([xy(v)for v in ring.coords],fill=stroke,width=max(1,round(width*10)))
            paths=[]
            for ring in [q.exterior,*q.interiors]:
                pts=list(ring.coords);paths.append('M'+' L'.join(f'{x:.5f},{-y:.5f}'for x,y in pts)+' Z')
                if layer:dxf_poly(pts,layer)
            svg.append(f'<path d="{" ".join(paths)}" fill="{fill}" fill-rule="evenodd" stroke="{stroke}" stroke-width="{width}"/>')
    def text(x,y,value,size=2.4,color='#193047',bold=False):
        font=ImageFont.truetype(str(font_path),round(size*10))
        d.text(xy((x,y)),value,font=font,fill=color,anchor='lt')
        svg.append(f'<text x="{x}" y="{-y+size*.85}" font-size="{size}" fill="{color}" font-weight="{"bold"if bold else"normal"}">{value}</text>')
    def line(a,b,color='#536477',width=.12):
        d.line([xy(a),xy(b)],fill=color,width=max(1,round(width*10)))
        svg.append(f'<path d="M{a[0]},{-a[1]} L{b[0]},{-b[1]}" fill="none" stroke="{color}" stroke-width="{width}"/>')
    def circle(q,r,fill,stroke,layer):
        x,y=q;px,py=xy(q);d.ellipse([px-r*10,py-r*10,px+r*10,py+r*10],fill=fill,outline=stroke,width=2)
        svg.append(f'<circle cx="{x}" cy="{-y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width=".12"/>')
        dxf.extend(['0','CIRCLE','8',layer,'10',f'{x:.5f}','20',f'{y:.5f}','40',f'{r:.5f}'])

    # Nominal material/cutouts are drawn from exactly the CAM geometry.
    poly(shape['material'],'#e6efe8',layer='CARRIER_ROUTING_NOMINAL')
    poly(shape['product'],'#b9d8c4',width=.22,layer='PRODUCT_OUTLINE_REFERENCE')
    for tab in shape['tabs']:poly(tab,'#e9bf79',stroke='#967239',layer='SIX_SOLID_BRIDGES')
    # Draw the 15mm rectangle only outside the original PCB: it constrains new
    # carrier material, not a reinterpretation of the old module ground plane.
    clear=shape['keepout'].difference(shape['product'])
    poly(clear,'none',stroke='#c25933',width=.18,layer='ANTENNA_15MM_REFERENCE')
    dx,dy=plan['translation_mm']
    body=p.box((1000-359.331)*.0254+dx,(300-365.002)*.0254+dy,(1000+360)*.0254+dx,(300+650.471)*.0254+dy)
    poly(body,'#d4d9df',stroke='#465361',width=.18,layer='MODULE_ENVELOPE_REFERENCE')
    poly(shape['antenna'],'#f0c49a',stroke='#ad5729',width=.18,layer='ANTENNA_ENVELOPE_REFERENCE')
    text(35,52,'U1',3,bold=True);text(32,62,'ANT',2.3,color='#8c4522')
    for name,x in [('J1',8.89+dx),('J2',25.4+dx),('J3',43.18+dx)]:
        poly(p.box(x-5.08,17.08-1.25,x+5.08,17.08+1.25),'none',stroke='#34575d')
        text(x-2.3,21,name,2.3)
    for i,(x,y)in enumerate(plan['fiducials_mm'],1):
        circle((x,y),1,'#f7fafb','#1b4859','MARK_MASK_TOP')
        circle((x,y),.5,'#c7973a','#785c24','MARK_COPPER_TOP')
        text(x+2,y+1.2,'F'+str(i),1.9)
    for i,q in enumerate(plan['tooling_holes_mm'],1):
        circle(q,1,'white','#233c4d','NPTH_D2_TOOLING')
        text(q[0]+2,q[1]+1,'H'+str(i),1.9)
    # Explicit physical pin 1 reference from the existing module pad geometry.
    pin1=(16.65+dx,16.515+dy)
    circle(pin1,.42,'#b73535','#b73535','U1_PIN1_REFERENCE')
    text(pin1[0]-5.3,pin1[1]+1.1,'1',2.2,color='#a12c2c')
    line((0,93),(80,93));line((0,90),(0,95));line((80,90),(80,95));text(34,97,'80 mm',3)
    line((-6,0),(-6,88));line((-8,0),(-3,0));line((-8,88),(-3,88));text(-11,46,'88',2.8)
    line((49.144,64.0819634),(58,64.0819634),color='#ad5729')
    line((58,64.0819634),(58,80),color='#ad5729');text(59,73,'15.918',2.1,color='#ad5729')
    text(15.5,33,'50.8 × 45.72 mm',2.5,bold=True)
    text(18.5,29,'原产品板 / 尺寸与布线保留',2.2)
    line((2,25),(2,60),color='#316682',width=.3);line((2,60),(.8,57),color='#316682');line((2,60),(3.2,57),color='#316682')
    text(89,88,'标准型 SMT 单板载框',3.7,bold=True)
    text(89,81,'工程审核方案 / 未生产放行',2.8,color='#b04f2d',bold=True)
    labels=[
        '1-up：每载框 1 块产品板',
        '外框 80 × 88 mm，角 R2',
        '左右长边夹持，连续工艺边 8 mm',
        'F1–F3：不对称 L 形 MARK',
        '铜点 Ø1 / 阻焊开窗 Ø2 mm',
        '中心距外边 4 mm；周围净空 3 mm',
        'H1–H4：Ø2 mm 非金属化定位孔',
        '6 个实心连接桥，宽 4 mm',
        '桥位无铜；拟采用承托式锣板分离',
        '天线上方空窗；新增材料退让 ≥15 mm',
        '原板坐标平移 (+14.6, +39.94) mm',
        'U1 中心 (40,47.56)，旋转 0°',
        '物理 1 脚 (31.25,56.455) 红点',
        '70 PTH 保留；新增 4 NPTH 分文件',
        '刀径/内圆角/承托及分板须工厂确认',
        '最终生产稿需核对自动调整及坐标',
    ]
    for i,label in enumerate(labels):text(89,74-i*3.9,label,2.1)
    text(0,-6,'坐标：mm，原点在载框左下，顶视；无旋转、无镜像。',2.6)
    text(0,-11,'本图与 DXF 均为名义设计参考；单板 EDA 历史 DRC 不代表载框已获审核。',2.4,color='#914a2e')
    svg.append('</g></svg>')
    pic.save(output/'carrier-plan.png');(output/'carrier-plan.svg').write_text('\n'.join(svg),encoding='utf-8')
    dxf.extend(['0','ENDSEC','0','EOF']);(output/'carrier-layout-review.dxf').write_text('\n'.join(dxf)+'\n',encoding='ascii')


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--plan',type=Path,required=True);a.add_argument('--output',type=Path,required=True);a.add_argument('--font',type=Path,required=True);args=a.parse_args()
    draw(json.loads(args.plan.read_text(encoding='utf-8')),args.output,args.font)
    print('Wrote nominal carrier PNG/SVG/DXF review drawings.')
