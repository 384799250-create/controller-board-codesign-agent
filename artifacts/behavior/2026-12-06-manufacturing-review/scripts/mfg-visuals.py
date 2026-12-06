from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import json,importlib.util
r=Path.cwd();stage=r/'artifacts/behavior/2026-12-06-manufacturing-review';visual=stage/'visuals';visual.mkdir(exist_ok=True)
spec=importlib.util.spec_from_file_location('mfg',r/'examples/behavior/mixed-controller/manufacturing/review.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);report,shapes=m.review(r/'artifacts/behavior/2026-12-06-mixed-controller')
font=lambda n:ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',n)
im=Image.new('RGB',(1280,900),'#f6f8fb');d=ImageDraw.Draw(im);d.text((50,25),'模组底部：焊盘、焊膏和过孔位置',font=font(30),fill='#172b4d');d.text((50,77),'从实际 Gerber/钻孔重建，未改变开窗；单位 mm',font=font(21),fill='#516071')
scale=125;origin=(130,765)
def xy(x,y):return(origin[0]+(x-21.2)*scale,origin[1]-(y-6)*scale)
def drawshape(g,fill,outline=None):
 geoms=list(g.geoms)if hasattr(g,'geoms')else[g]
 for p in geoms:
  if p.geom_type=='Polygon':d.polygon([xy(x,y)for x,y in p.exterior.coords],fill=fill,outline=outline)
# Nominal ground-pour background is omitted so stencil and drill geometry remain visible.
for v in shapes['thermal']:
 x,y=xy(v['x_mm'],v['y_mm']);a=.6096/2*scale;b=.3048/2*scale;d.ellipse((x-a,y-a,x+a,y+a),fill='#b07b46');d.ellipse((x-b,y-b,x+b,y+b),fill='#263b53')
drawshape(shapes['epad_copper'],'#b07b46');drawshape(shapes['paste'].intersection(shapes['epad_copper']),'#d663aa')
for v in shapes['thermal']:
 x,y=xy(v['x_mm'],v['y_mm']);d.line((x-5,y,x+5,y),fill='white',width=1);d.line((x,y-5,x,y+5),fill='white',width=1)
for i,(color,label)in enumerate([('#b07b46','铜焊盘 / 过孔环'),('#d663aa','焊膏开窗与焊盘交集'),('#263b53','钻孔位置（阻焊未开窗）')]):
 y=160+i*55;d.rectangle((850,y,874,y+24),fill=color);d.text((890,y-4),label,font=font(20),fill='#172b4d')
for y,t in [(380,'9 个约 0.9 mm 方形焊盘'),(423,'16 个 Ø0.3048 mm 热过孔'),(466,'开窗约占 3.7 mm 区域的 53.1%'),(545,'未指定钢网厚度、填孔或塞孔'),(588,'盖油设计意图不等于填孔保证')]:d.text((820,y),t,font=font(21),fill='#172b4d')
d.text((50,842),'工程复核图；焊接参数和可加工公差由实际装配厂审核。',font=font(21),fill='#516071');im.save(visual/'thermal-pad-review.png')
im=Image.new('RGB',(1280,1000),'#f6f8fb');d=ImageDraw.Draw(im);d.text((50,25),'首次下载接线（样板到位后使用）',font=font(30),fill='#172b4d');d.text((50,80),'顶视图：板上文字可读，三个排针从左至右均为 1→4。',font=font(22),fill='#516071')
d.rounded_rectangle((500,150,1220,730),radius=14,fill='#e1efe8',outline='#497a68',width=3);d.rectangle((760,135,960,225),fill='#f6f8fb',outline='#497a68',width=3);d.text((785,162),'天线外伸',font=font(24),fill='#172b4d');d.text((560,255),'N8R8 逻辑控制板 / 仅 3.3 V 外供',font=font(26),fill='#172b4d')
headers=[('J1',555,['3V3','GND','EN','BOOT']),('J2',785,['OUT1','OUT2','OUT3','OUT4']),('J3',1015,['3V3','GND','TX','RX'])]
for name,x,labels in headers:
 d.text((x,525),name,font=font(23),fill='#172b4d')
 for i,label in enumerate(labels):
  a=x+i*45;d.rectangle((a,585,a+25,610),fill='#b07b46',outline='#233343');d.text((a+6,555),str(i+1),font=font(17),fill='#172b4d');d.text((a-4,625),label,font=font(14),fill='#172b4d')
d.rounded_rectangle((40,175,420,350),radius=12,fill='white',outline='#9aa8b7',width=2);d.text((65,190),'可调 3.3 V 电源',font=font(26),fill='#172b4d');d.text((65,240),'能力 ≥600 mA；首次限流观察',font=font(19),fill='#172b4d');d.text((65,283),'正极 → J1.1；负极 → J1.2',font=font(20),fill='#172b4d')
d.rounded_rectangle((40,390,420,650),radius=12,fill='white',outline='#9aa8b7',width=2);d.text((65,408),'3.3 V TTL UART 适配器',font=font(24),fill='#172b4d');
for i,t in enumerate(['TXD → J3.4（板 RX）','RXD ← J3.3（板 TX）','GND 接 J3.2（共地）','VCC 不接板；DTR/RTS 不接']):d.text((65,465+i*38),t,font=font(21),fill='#172b4d')
d.text((55,770),'进入下载：J1.4（BOOT）接 GND，J1.3（EN）短暂接地后释放。',font=font(24),fill='#172b4d');d.text((55,817),'手动下载模式烧录；完成后释放 BOOT，再给 EN 一个复位脉冲。',font=font(24),fill='#172b4d');d.text((55,880),'J1.1 / J3.1 为同一电源网。勿接 5 V / RS-232；输出仅接高阻仪表。',font=font(22),fill='#8c3c26');d.text((55,930),'本图未代表已接线或烧录；端口、文件哈希和电源须在实物操作前核实。',font=font(20),fill='#516071');im.save(visual/'programming-wiring.png')
print('Two review illustrations rendered')
