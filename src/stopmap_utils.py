"""Stdlib-only helpers for stop-mapping checks (xlsx reader, UTM 48S, distance/bearing, HTML tables)."""
import zipfile, re, json
import xml.etree.ElementTree as ET
NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
def xlsx_sheets(path):
    z=zipfile.ZipFile(path)
    ss=[]
    if 'xl/sharedStrings.xml' in z.namelist():
        r=ET.fromstring(z.read('xl/sharedStrings.xml'))
        for si in r.findall('m:si',NS):
            ss.append(''.join(t.text or '' for t in si.iter('{%s}t'%NS['m'])))
    wb=ET.fromstring(z.read('xl/workbook.xml'))
    rels=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    rid={r.get('Id'):r.get('Target') for r in rels}
    out={}
    for s in wb.find('m:sheets',NS):
        t=rid[s.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')]
        t=t.lstrip('/'); t=t if t.startswith('xl/') else 'xl/'+t
        sh=ET.fromstring(z.read(t))
        rows={}
        for c in sh.iter('{%s}c'%NS['m']):
            ref=c.get('r'); col=re.match(r'[A-Z]+',ref).group(); rown=int(ref[len(col):])
            v=c.find('m:v',NS); ty=c.get('t')
            if ty=='inlineStr': val=''.join(t.text or '' for t in c.iter('{%s}t'%NS['m']))
            elif v is None: continue
            elif ty=='s': val=ss[int(v.text)]
            else: val=v.text
            rows.setdefault(rown,{})[col]=val
        out[s.get('name')]=rows
    return out
def docx_paras(path):
    z=zipfile.ZipFile(path)
    r=ET.fromstring(z.read('word/document.xml'))
    W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    return [''.join(t.text or '' for t in p.iter(W+'t')) for p in r.iter(W+'p')]

import math
a=6378137.0; f=1/298.257223563; k0=0.9996; e2=f*(2-f); ep2=e2/(1-e2)
def fwd(lat,lon,lon0=105.0):
    p=math.radians(lat); l=math.radians(lon-lon0)
    N=a/math.sqrt(1-e2*math.sin(p)**2); T=math.tan(p)**2; C=ep2*math.cos(p)**2; A=l*math.cos(p)
    e4=e2*e2; e6=e4*e2
    M=a*((1-e2/4-3*e4/64-5*e6/256)*p-(3*e2/8+3*e4/32+45*e6/1024)*math.sin(2*p)+(15*e4/256+45*e6/1024)*math.sin(4*p)-(35*e6/3072)*math.sin(6*p))
    x=k0*N*(A+(1-T+C)*A**3/6+(5-18*T+T*T+72*C-58*ep2)*A**5/120)+500000
    y=k0*(M+N*math.tan(p)*(A*A/2+(5-T+9*C+4*C*C)*A**4/24+(61-58*T+T*T+600*C-330*ep2)*A**6/720))+10000000
    return x,y
def inv(x,y,lon0=105.0):
    x-=500000; y-=10000000
    M=y/k0; mu=M/(a*(1-e2/4-3*e2**2/64-5*e2**3/256))
    e1=(1-math.sqrt(1-e2))/(1+math.sqrt(1-e2))
    p1=mu+(3*e1/2-27*e1**3/32)*math.sin(2*mu)+(21*e1**2/16-55*e1**4/32)*math.sin(4*mu)+(151*e1**3/96)*math.sin(6*mu)+(1097*e1**4/512)*math.sin(8*mu)
    N1=a/math.sqrt(1-e2*math.sin(p1)**2); T1=math.tan(p1)**2; C1=ep2*math.cos(p1)**2
    R1=a*(1-e2)/(1-e2*math.sin(p1)**2)**1.5; D=x/(N1*k0)
    lat=p1-(N1*math.tan(p1)/R1)*(D*D/2-(5+3*T1+10*C1-4*C1*C1-9*ep2)*D**4/24+(61+90*T1+298*C1+45*T1*T1-252*ep2-3*C1*C1)*D**6/720)
    lon=(D-(1+2*T1+C1)*D**3/6+(5-2*C1+28*T1-3*C1*C1+8*ep2+24*T1*T1)*D**5/120)/math.cos(p1)
    return math.degrees(lat),lon0+math.degrees(lon)
def hav(a_,b_):
    R=6371008.8; la1,lo1,la2,lo2=map(math.radians,(*a_,*b_))
    h=math.sin((la2-la1)/2)**2+math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 2*R*math.asin(math.sqrt(h))
def bear(a_,b_):
    la1,lo1,la2,lo2=map(math.radians,(*a_,*b_)); y=math.sin(lo2-lo1)*math.cos(la2); x=math.cos(la1)*math.sin(la2)-math.sin(la1)*math.cos(la2)*math.cos(lo2-lo1)
    return (math.degrees(math.atan2(y,x))+360)%360
def seg_nearest(p,a_,b_):
    ax,ay=a_;bx,by=b_;px,py=p; dx,dy=bx-ax,by-ay; L=dx*dx+dy*dy
    t=0 if L==0 else max(0,min(1,((px-ax)*dx+(py-ay)*dy)/L)); cx,cy=ax+t*dx,ay+t*dy
    return math.hypot(px-cx,py-cy),t


def html_table(columns, rows):
    import html
    h = ['<table style="border-collapse:collapse;font-size:12px"><thead><tr>']
    h += ['<th style="border:1px solid #999;padding:3px 6px;background:#eee;text-align:left">%s</th>' % html.escape(str(c)) for c in columns]
    h.append('</tr></thead><tbody>')
    for r in rows:
        h.append('<tr>' + ''.join('<td style="border:1px solid #ccc;padding:3px 6px;vertical-align:top">%s</td>' % html.escape(str(r.get(c, '') if isinstance(r, dict) else r[i])) for i, c in enumerate(columns)) + '</tr>')
    h.append('</tbody></table>')
    return ''.join(h)


def write_xlsx_sheets(path, sheets_dict):
    """Write {sheet_name: {row_int: {col_letter: val}}} to a valid OpenXML .xlsx file using stdlib only."""
    import html
    col_idx = lambda c: sum((ord(ch) - 64) * (26 ** i) for i, ch in enumerate(reversed(c)))
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        snames = list(sheets_dict.keys())
        ct = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
              '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
              '<Default Extension="xml" ContentType="application/xml"/>',
              '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>']
        for i in range(len(snames)):
            ct.append(f'<Override PartName="/xl/worksheets/sheet{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
        ct.append('</Types>')
        z.writestr('[Content_Types].xml', ''.join(ct))
        z.writestr('_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        wb = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
              '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>']
        wbrels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
        for i, name in enumerate(snames):
            wb.append(f'<sheet name="{html.escape(str(name), quote=True)}" sheetId="{i+1}" r:id="rId{i+1}"/>')
            wbrels.append(f'<Relationship Id="rId{i+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i+1}.xml"/>')
        wb.append('</sheets></workbook>')
        wbrels.append('</Relationships>')
        z.writestr('xl/workbook.xml', ''.join(wb))
        z.writestr('xl/_rels/workbook.xml.rels', ''.join(wbrels))
        for i, name in enumerate(snames):
            rmap = sheets_dict[name]
            ws = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                  '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
            for rn in sorted(rmap):
                cols = rmap[rn]
                if not cols: continue
                ws.append(f'<row r="{rn}">')
                for col in sorted(cols, key=col_idx):
                    val = cols[col]
                    if val is None or val == '': continue
                    sval = str(val)
                    if isinstance(val, (int, float)) and not isinstance(val, bool):
                        ws.append(f'<c r="{col}{rn}"><v>{sval}</v></c>')
                    elif re.fullmatch(r'-?\d+(\.\d+)?', sval) and not (len(sval) > 1 and sval[0] == '0' and sval[1] != '.'):
                        ws.append(f'<c r="{col}{rn}"><v>{sval}</v></c>')
                    else:
                        ws.append(f'<c r="{col}{rn}" t="inlineStr"><is><t>{html.escape(sval)}</t></is></c>')
                ws.append('</row>')
            ws.append('</sheetData></worksheet>')
            z.writestr(f'xl/worksheets/sheet{i+1}.xml', ''.join(ws))


def show(columns, rows, title=None):
    """Display a table in Jupyter (falls back to plain print)."""
    try:
        from IPython.display import display, HTML
        if title:
            display(HTML('<b>%s</b>' % title))
        display(HTML(html_table(columns, rows)))
    except ImportError:
        print(title or '')
        for r in rows:
            print(r)
