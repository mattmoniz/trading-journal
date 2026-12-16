"""Minimal stdlib .xlsx reader (no openpyxl in the venv). read(path) -> {sheet name: list of rows (list of str|float|None)}. Untrusted-file safe: only zipfile + ElementTree, nothing executed."""
import re, zipfile
import xml.etree.ElementTree as ET
NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main', 'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
def _col(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group(): n = n * 26 + ord(ch) - 64
    return n - 1
def read(path):
    z = zipfile.ZipFile(path); ss = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si', NS): ss.append(''.join(t.text or '' for t in si.iter('{%s}t' % NS['m'])))
    wb = ET.fromstring(z.read('xl/workbook.xml')); rel = {r.get('Id'): r.get('Target') for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
    out = {}
    for s in wb.find('m:sheets', NS):
        tg = rel[s.get('{%s}id' % NS['r'])].lstrip('/'); tg = tg if tg.startswith('xl/') else 'xl/' + tg; rows = []
        for r in ET.fromstring(z.read(tg)).iter('{%s}row' % NS['m']):
            row = []
            for c in r.findall('m:c', NS):
                i = _col(c.get('r')); row += [None] * (i + 1 - len(row)); v = c.find('m:v', NS); t = c.get('t')
                if t == 'inlineStr': val = ''.join(x.text or '' for x in c.iter('{%s}t' % NS['m']))
                elif v is None: val = None
                elif t == 's': val = ss[int(v.text)]
                elif t in ('str', 'b', 'e'): val = v.text
                else: val = float(v.text)
                row[i] = val
            rows.append(row)
        out[s.get('name')] = rows
    return out
