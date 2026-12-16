"""Tests of the actual JLCEDA PCB and its exported copper, not a dev-board demo.

Native decoder: bounded JLCEDA Pro 4.1.126, top-side components, circular holes,
rectangular, oval or elliptical pads. The mixed-controller CAM adapter remains case-specific.
"""
import importlib.util
import json
import math
from html import escape
from pathlib import Path
import zipfile

from .production import fields, need, read_json, sha, write_json


def native_records(path):
    """Shared record stream for board connectivity and embedded library artwork."""
    decoder = json.JSONDecoder()
    document = None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        need("||" in line, "Unsupported native PCB record encoding")
        header_text, body = line.split("||", 1)
        header = json.loads(header_text)
        if body.startswith("|"):
            need(body == "|", "Unknown native tombstone")
            value = None
        else:
            value, end = decoder.raw_decode(body)
            need(body[end:].strip("|") == "", "Unexpected native record suffix")
        if header["type"] == "DOCHEAD":
            document = value
        need(document is not None, "Native file has no document header")
        yield document, header, value


def decode_native(path):
    """Decode the PCB document and footprint pads directly from saved epcb2 bytes."""
    footprints = {}
    rows = []
    for document, header, value in native_records(path):
        if header["type"] == "DOCHEAD" and document["docType"] == "FOOTPRINT":
            need(document["uuid"] not in footprints, "Duplicate embedded footprint")
            footprints[document["uuid"]] = []
        if document['docType'] == 'FOOTPRINT' and header['type'] == 'PAD':
            footprints[document['uuid']].append((header['id'], value))
        if document['docType'] == 'PCB' and value is not None: rows.append((header, value))
    heads = [v for h, v in rows if h['type'] == 'DOCHEAD']
    need(len(heads) == 1, 'Exactly one native PCB document required')
    attributes = {}
    for h, v in rows:
        if h['type'] == 'ATTR':
            attrs = attributes.setdefault(v['parentId'], {})
            need(v['key'] not in attrs, 'Duplicate component attribute')
            attrs[v['key']] = v['value']
    nets = {}
    for h, v in rows:
        if h['type'] == 'PAD_NET':
            tag, component, number, primitive = json.loads(h['id'])
            need(tag == 'PAD_NET' and (component, primitive) not in nets, 'Duplicate native pad')
            nets[component, primitive] = (number, v['padNet'])
    components = []
    for h, v in rows:
        if h['type'] != 'COMPONENT': continue
        need(v['layerId'] == 1, 'Native decoder currently requires top-side components')
        attrs = attributes[h['id']]; footprint = attrs['Footprint']
        need(footprint in footprints, 'Missing embedded native footprint')
        angle = math.radians(v['angle']); pads = []
        for primitive, p in footprints[footprint]:
            need(not p['specialPad'] and p['defaultPad']['padType'] in ('RECT', 'ELLIPSE', 'OVAL'), 'Unsupported native pad geometry')
            number, net = nets[h['id'], primitive]
            need(str(p['num']) == number, 'Native footprint/pad number mismatch')
            px, py = p['centerX'], p['centerY']
            pads.append({'id': h['id'] + primitive, 'number': number, 'net': net,
                'x': v['x'] + px * math.cos(angle) - py * math.sin(angle),
                'y': v['y'] + px * math.sin(angle) + py * math.cos(angle),
                'shape': p['defaultPad']['padType'], 'width': p['defaultPad']['width'], 'height': p['defaultPad']['height'],
                'layer': p['layerId'], 'rotation': (v['angle'] + p['padAngle']) % 360,
                'hole': p['hole']})
        components.append({'id': h['id'], 'designator': attrs['Designator'],
            'device': attrs['Device'], 'footprint': footprint, 'x': v['x'], 'y': v['y'],
            'rotation': v['angle'], 'pads': pads})
    return {'pcb_uuid': heads[0]['uuid'], 'components': components,
            'lines': [(h['id'], v) for h, v in rows if h['type'] == 'LINE' and v['layerId'] in (1, 2)],
            'vias': [(h['id'], v) for h, v in rows if h['type'] == 'VIA'],
            'outlines': [v for h, v in rows if h['type'] == 'POLY' and v['layerId'] == 11],
            'pours': [v for h, v in rows if h['type'] == 'POUR']}


def checked_pad_stubs(native, readback):
    """4.1.126 omits four sub-pad stubs on reopen. Never synthesize API records.

    Opt-in only for this board. Match the exact previously audited native paths,
    the real same-net pads, and the endpoints of both adjoining API tracks.
    """
    lines = {row["id"]: row for row in readback["lines"]}
    need(len(lines) == len(readback["lines"]), "Duplicate API track ID")
    omitted = {key: v for key, v in native["lines"] if key not in lines}
    if not omitted:
        return []
    ids = ("976e4a2d78f5a09f", "252ee66d93264302", "6931f03020659f9b", "0c7a6f248f0387a9")
    need(set(omitted) == set(ids), "Unknown or missing native-only tracks")
    result = []
    for i, key in enumerate(ids, 1):
        v = omitted[key]
        x, net, ref = 750 + 100*i, f"OUT_{i}", f"R{i+2}"
        need((v["netName"], v["layerId"], v["width"], v["startX"], v["endX"],
              v["startY"], v["endY"]) == (net, 1, 10, x, x, -709.8, -709.7),
             "Unreviewed native-only stub geometry")
        pads = [p for c in native["components"] if c["designator"] == ref
                for p in c["pads"] if p["number"] == "1" and p["net"] == net and p["layer"] == 1]
        need(len(pads) == 1 and abs(pads[0]["x"] - x) < .001 and abs(pads[0]["y"] + 709.66) < .001
             and min(pads[0]["width"], pads[0]["height"]) > 30, "Stub not inside its reviewed pad")
        ends = [l["id"] for l in lines.values() if l["net"] == net and l["layer"] == 1 and
                (x, -709.8) in [(l["x"], l["y"]), (l["ex"], l["ey"])]]
        need(len(ends) == 2, "Native stub lost its live adjoining tracks")
        result.append({"id": key, "net": net, "pad": ref + ".1", "length_mil": 0.1, "adjacent": sorted(ends)})
    return result


def native_consistency(native, readback, netlist, *, expansion=False):
    """Reject old/wrong PCB export evidence even if someone refreshes file hashes."""
    physical = {c['designator']: c for c in native['components']}
    exported = {c['designator']: c for c in readback['components']}
    logical = {c['props']['Designator']: c for c in netlist['components'].values()}
    need(len(physical) == len(native['components']) == len(readback['components']) == len(netlist['components'])
         and set(physical) == set(exported) == set(logical),
         'Native PCB/readback/netlist designators differ')
    # The official API quantizes footprint coordinates/dimensions to 0.1 mil.
    # This comparison allowance is not used to join CAM copper or relax PCB DRC.
    def close(a, b): return abs(a - b) <= 0.051
    networks = {}; contacts = 0
    for ref, component in physical.items():
        e = exported[ref]; props = logical[ref]['props']
        need(component['id'] == e['id'] and component['device'] == props['Device']
             and component['footprint'] == props['Footprint'], 'PCB component identity differs: ' + ref)
        need(all(close(component[k], e[k]) for k in ('x', 'y', 'rotation')), 'Stale PCB component pose: ' + ref)
        pads = {p['id']: p for p in e['pads']}
        need(len(pads) == len(e['pads']) == len(component['pads']) and set(pads) == {p['id'] for p in component['pads']}, 'Stale/missing PCB pads: ' + ref)
        logical_pins = {p['number']: p['net'] for p in logical[ref]['pinInfoMap'].values()}
        for p in component['pads']:
            q = pads[p['id']]
            need(p['number'] == q['number'] and p['net'] == q['net'] == logical_pins.get(p['number'], ''),
                 'PCB pad/net mismatch: ' + ref + '.' + p['number'])
            need(all(close(p[k], q[k]) for k in ('x', 'y', 'rotation'))
                 and close(p['width'], q['pad'][1]) and close(p['height'], q['pad'][2])
                 and p['layer'] == q['layer'], 'Native footprint geometry/readback differs: ' + ref + '.' + p['number'])
            need(p['shape'] == q['pad'][0], 'Native PCB pad shape differs: ' + ref)
            # 4.1.126 stores a zero round hole on the eight SO8 SMD pads;
            # getAllPins reports null. Never normalize a drilled or through pad.
            zero = (expansion and ref == 'U1' and p['layer'] == 1 and p['shape'] == 'OVAL'
                    and p['hole'] == {'holeType': 'ROUND', 'width': 0, 'height': 0})
            if p['hole'] is None or zero:
                need(q['hole'] is None, 'Native hole/readback differs')
            else:
                need(q['hole'] is not None and p['hole']['holeType'] == q['hole'][0]
                     and close(p['hole']['width'], q['hole'][1]) and close(p['hole']['height'],q['hole'][1]), 'Native hole/readback differs')
            if p['net']:
                networks.setdefault(p['net'], set()).add(ref + '.' + p['number']); contacts += 1
    stubs = []
    if "reopen_profile" in readback:
        need(readback["reopen_profile"] == "mixed-4.1.126-pad-stubs", "Unsupported reopen profile")
        stubs = checked_pad_stubs(native, readback)
    native_only = {row["id"] for row in stubs}
    need(len(native['lines']) == len(readback['lines']) + len(stubs), 'Native PCB track count differs from exported readback')
    lines = {r['id']: r for r in readback['lines']}
    for id_, line in native['lines']:
        if id_ in native_only:
            continue
        need(id_ in lines, 'Stale PCB route ID'); q = lines[id_]
        need(line['netName'] == q['net'] and line['layerId'] == q['layer'], 'Native PCB route net/layer changed')
        for k, dest in [('startX','x'),('startY','y'),('endX','ex'),('endY','ey'),('width','width')]:
            need(close(line[k], q[dest]), 'Native PCB route geometry differs from CAM readback')
    need(len(native['vias']) == len(readback['vias']), 'Native PCB via count differs')
    vias = {r['id']: r for r in readback['vias']}
    for id_, v in native['vias']:
        need(id_ in vias, 'Stale PCB via ID'); q = vias[id_]
        need(v['netName'] == q['net'] and all(close(v[a], q[b]) for a, b in
             [('centerX','x'),('centerY','y'),('holeDiameter','hole'),('viaDiameter','diameter')]), 'Native PCB via differs')
    outline = [0,0,'L',0,850,900,850,900,0,0,0] if expansion else [0,-1100,'L',0,700,2000,700,2000,-1100,0,-1100]
    need(len(native['outlines']) == 1 and native['outlines'][0]['path'] == outline, 'Unreviewed target PCB outline')
    pours = [{'net':p['netName'],'layer':p['layerId'],'source':p['path'][0]} for p in native['pours']]
    need(pours == readback['pours'] and len(pours) == 2, 'Native PCB copper pour differs from exported readback')
    drc = readback['drc']
    need(drc['state'] == 'passed' and drc['totalCount'] == 0 and drc['failedItems'] == 0
         and drc.get('violations') == [] and len({g['name'] for g in drc['groups']}) >= 8
         and all(g['count'] == 0 for g in drc['groups']), 'PCB DRC evidence is incomplete/failed')
    return {'parts': len(physical), 'physical_pads': sum(len(c['pads']) for c in physical.values()),
            'connected_contacts': contacts, 'networks': {k: sorted(v) for k,v in sorted(networks.items())},
            'copper_tracks': len(native['lines']), 'vias': len(vias),
            **({'editor_tracks': len(lines), 'native_only_pad_stubs': stubs} if stubs else {}),
            'outline_mm': [22.86,21.59] if expansion else [50.8,45.72], 'copper_pour_definitions': len(pours),
            'drc': 'existing export evidence rechecked against unchanged native PCB; not a fresh EDA DRC run'}


def render_board(path, archive, readback, adapter):
    """Actual CAM copper/pad positions, not an image standing in for simulation."""
    with zipfile.ZipFile(archive) as z:
        top=adapter.copper(z.read('Gerber_TopLayer.GTL').decode())
        bottom=adapter.copper(z.read('Gerber_BottomLayer.GBL').decode())
        holes=adapter.drills(z.read('Drill_PTH_Through.DRL').decode())
    svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="-4 -31 59 69" width="708" height="828">',
         '<rect x="-4" y="-31" width="59" height="69" fill="#f3f4f0"/>',
         '<text x="0" y="-27" font-family="sans-serif" font-size="2.2">Actual JLCEDA PCB · mixed-controller</text>',
         '<text x="0" y="-23" font-family="sans-serif" font-size="1.5">CAM copper / native pad coordinates · static inspection</text>',
         '<g transform="scale(1,-1)"><rect x="0" y="-27.94" width="50.8" height="45.72" fill="#163b2e" stroke="#476c56" stroke-width="0.25"/>',
         bottom.svg(scale_factor=.03,fill_color='#a8c2d6',opacity=.25),
         top.svg(scale_factor=.03,fill_color='#d6b778',opacity=.8)]
    for x,y,diameter in holes: svg.append(f'<circle cx="{x}" cy="{y}" r="{diameter/2}" fill="#101714"/>')
    svg.append('</g>')
    for c in readback['components']:
        x,y=c['x']*.0254,-c['y']*.0254
        svg.append(f'<text x="{x}" y="{y-1.5}" fill="#fff9df" font-family="sans-serif" text-anchor="middle" font-size="1.6">{escape(c["designator"])}</text>')
    svg += ['<text x="0" y="33" font-family="sans-serif" font-size="1.7">J1 power/reset · J2 OUT1–4 · J3 UART</text>',
            '<text x="0" y="36" font-family="sans-serif" font-size="1.4">50.8 × 45.72 mm · 13 parts · no physical simulation implied</text>','</svg>']
    path.write_text('\n'.join(svg),encoding='utf-8')
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return  # SVG is the portable vector result; Pillow is optional.
    image=Image.new('RGB',(708,828),'#f3f4f0'); draw=ImageDraw.Draw(image)
    def xy(x,y):return ((x+4)*12,(-y+31)*12)
    draw.rectangle([xy(0,17.78),xy(50.8,-27.94)],fill='#163b2e',outline='#476c56',width=2)
    for shape,color in [(bottom,'#526c72'),(top,'#d6b778')]:
        polygons=list(shape.geoms) if shape.geom_type=='MultiPolygon' else [shape]
        for polygon in polygons:
            draw.polygon([xy(x,y) for x,y in polygon.exterior.coords],fill=color)
            for hole in polygon.interiors:draw.polygon([xy(x,y) for x,y in hole.coords],fill='#163b2e')
    for x,y,d in holes:
        cx,cy=xy(x,y);r=d*6;draw.ellipse((cx-r,cy-r,cx+r,cy+r),fill='#101714')
    font=ImageFont.load_default(size=18);small=ImageFont.load_default(size=15)
    draw.text((48,28),'Actual JLCEDA target PCB',fill='#10231b',font=font)
    draw.text((48,62),'CAM copper and native pad positions / static inspection',fill='#314c3c',font=small)
    for c in readback['components']:
        x,y=xy(c['x']*.0254,c['y']*.0254)
        draw.text((x,y-22),c['designator'],fill='#fff9df',font=small,anchor='mm')
    draw.text((48,760),'J1 power/reset | J2 OUT1-4 | J3 UART',fill='#10231b',font=small)
    draw.text((48,790),'50.8 x 45.72 mm | 13 parts | not a physical simulation',fill='#314c3c',font=small)
    image.save(path.with_suffix('.png'))


def passive_evaluation(netlist):
    """Nominal ideal R/C calculations from actual component values and actual nets.

    No ESP32 transistor, rail impedance, leakage, ESR, RF or layout parasitic model.
    Values are observables, not an automatic electrical acceptance decision.
    """
    components = {c['props']['Designator']: c for c in netlist['components'].values()}
    def part(ref, value, nets):
        p = components[ref]
        need(p['props'].get('Value') == value, 'Unreviewed actual component value: ' + ref)
        need({r['net'] for r in p['pinInfoMap'].values()} == set(nets), 'Actual passive topology differs: ' + ref)
    part('R1','10kΩ',['VDD33','EN']); part('C3','1uF',['EN','GND'])
    part('R2','10kΩ',['VDD33','BOOT']); part('C1','10uF',['VDD33','GND']); part('C2','100nF',['VDD33','GND'])
    for i in range(1,5): part('R'+str(i+2),'10kΩ',['OUT_'+str(i),'GND'])
    tau = 10000 * 1e-6
    return {'method':'nominal ideal passive-network calculation from PCB export; NOT MCU mixed-signal simulation',
            'assumptions':['ideal 3.3V step and ideal GPIO sources','initially discharged C3','no leakage/ESR/driver impedance or parasitics',
                           'component tolerances and real EN thresholds are not modeled'],
            'en_rc':{'r_ohm':10000,'c_farad':1e-6,'tau_ms':tau*1000,'t90_ms':-math.log(0.1)*tau*1000,
                     'samples':[{'time_ms':t,'voltage_v':3.3*(1-math.exp(-t/1000/tau))} for t in [0,1,5,10,20,50]]},
            'output_pulldown':{'r_ohm_each':10000,'ideal_high_v':3.3,'current_ma_each':0.33,'four_high_total_ma':1.32},
            'decoupling_nominal_uf':10.1,'electrical_acceptance':'pending; no supply, EN timing or GPIO drive capability qualification'}


def run(manifest, base, output):
    fields(manifest, ['pcb_test_version','profile','files'], 'PCB test manifest')
    expansion = manifest['profile'] == 'devkit-lm75b-4.1.126'
    need(manifest['pcb_test_version']=='0.1' and (expansion or manifest['profile']=='mixed-controller-4.1.126'), 'Unsupported PCB test adapter')
    files = {}; hashes = {}
    for row in manifest['files']:
        fields(row,['role','path','sha256'],'PCB test file')
        need(row['role'] not in files,'Duplicate PCB test role')
        path = (base/row['path']).resolve(); need(path.is_file() and sha(path)==row['sha256'],'PCB test input changed: '+row['role'])
        files[row['role']]=path; hashes[row['role']]=row['sha256']
    need(set(files)=={'pcb_native','pcb_readback','pcb_netlist','fabrication','gerber'},'Incomplete target PCB inputs')
    need(not output.exists(), 'PCB test output already exists')
    native = decode_native(files['pcb_native']); readback=read_json(files['pcb_readback']); netlist=read_json(files['pcb_netlist'])
    consistency = native_consistency(native,readback,netlist,expansion=expansion)
    if expansion:
        from . import devkit_cam
        geometry=devkit_cam.verify(files,native,readback,netlist)
        passive={'pullup_ohm_each':4700,'bypass_nf':100,'electrical_acceptance':'pending; verify loaded rail and I2C waveforms'}
    else:
        # Reuse the actual independently tested CAM algorithm, not its old passed flag.
        adapter=Path(__file__).resolve().parents[1]/'examples/behavior/mixed-controller/pcb/verify_gerber.py'
        spec=importlib.util.spec_from_file_location('pcb_cam_check',adapter); module=importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except ModuleNotFoundError as error:
            raise ValueError('Target PCB CAM checks require the optional shapely dependency') from error
        need(files['fabrication'].parent==files['gerber'].parent
             and files['fabrication'].name=='fabrication.zip' and files['gerber'].name=='gerber.zip','CAM adapter expects paired archive names')
        geometry=module.verify(files['fabrication'].parent,files['pcb_readback'])
        passive=passive_evaluation(netlist)
    report={'pcb_test_version':'0.1','status':'pcb_connectivity_checks_passed','profile':manifest['profile'],
        'source_files_sha256':hashes,'pcb_uuid':native['pcb_uuid'],'native_consistency':consistency,
        'cam_connectivity':geometry,'passive_network':passive,
        'firmware_on_target_pcb':'not_run','user_pcb_acceptance':'pending','physical_board':'not_run',
        'whole_board_simulation':'not_available_in_wokwi',
        'limits':['Checks this actual native PCB and CAM copper, not a generic development board.',
                  'Wokwi executes MCU digital behavior through an explicit simulation carrier; it cannot import epcb2 or simulate PCB parasitics.',
                  'Nominal passive calculations do not validate power integrity, RF, thermal, transient load or real hardware.']}
    output.mkdir(parents=True,exist_ok=False)
    write_json(output/'pcb-test-report.json',report)
    if expansion:
        (output/'pcb-test-report.md').write_text(devkit_cam.description(report),encoding='utf-8')
        devkit_cam.render(output/'target-pcb.svg', files, geometry['address_7bit'])
    else:
        (output/'pcb-test-report.md').write_text(markdown(report),encoding='utf-8')
        render_board(output/'target-pcb.svg',files['fabrication'],readback,module)
    return report


def markdown(report):
    c=report['native_consistency'];g=report['cam_connectivity'];p=report['passive_network']
    lines=['# 嘉立创目标 PCB 测试', '', '测试输入为生成的原生PCB、实际焊盘网络和制造铜层；开发板固件演示不算目标PCB通过。', '',
        f"状态：{report['status']}；用户验收 pending；整板物理仿真未完成。", '',
        f"原生PCB：{c['parts']}器件、{c['physical_pads']}焊盘、{c['copper_tracks']}铜线段、{c['vias']}过孔。", '',
        f"独立CAM：{g['nets']}网络/{g['connected_contacts']}有网接触点/{g['plated_holes']}孔的连通、隔离和注册通过。", '',
        '## 实际PCB接口', '', '| 网络 | 物理端点 |', '| --- | --- |']
    for name, pins in c['networks'].items(): lines.append('| '+name+' | '+', '.join(pins)+' |')
    lines += ['', '## 理想无源网络计算', '',
        f"R1/C3 EN网络：τ={p['en_rc']['tau_ms']:.3f}ms，90%充电时间={p['en_rc']['t90_ms']:.3f}ms。", '',
        '这些是实际R/C值在理想电源、无漏电/寄生/容差条件下的计算，不能据此宣布上电复位、电源或GPIO电气通过。', '',
        '实际电源波形、复位/启动、输出负载、RF/热及制造/实板仍需相应工具或实测。', '']
    return '\n'.join(lines)
