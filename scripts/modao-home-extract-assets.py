#!/usr/bin/env python3
"""Extract authentic search SVG geometry/paint from a real offline Modao capture."""
import base64,gzip,hashlib,json,re,sys,xml.etree.ElementTree as ET,zipfile
from pathlib import Path
source=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
data=json.loads(source.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
ET.register_namespace('', 'http://www.w3.org/2000/svg')
points={'stat-0': (649.1875, 191), 'stat-1': (908.375, 191), 'stat-2': (1167.578125, 191), 'stat-3': (1426.78125, 191), 'stat-4': (1685.984375, 191), 'quick-0': (553, 398), 'quick-1': (761.5, 398), 'quick-2': (970.5, 398), 'quick-3': (1179.5, 398), 'quick-4': (1388.5, 398), 'quick-5': (1597.5, 398), 'quick-6': (553, 520), 'quick-7': (762, 520), 'feed-0': (474, 707), 'feed-1': (474, 777), 'feed-2': (474, 847), 'feed-3': (474, 917), 'gap-0': (479, 1142), 'gap-1': (792.5, 1142), 'gap-2': (1106, 1142), 'gap-3': (1419.5, 1142), 'eye': (1678, 717), 'nav-0': (24, 91), 'nav-1': (24, 146), 'nav-2': (25, 201), 'nav-3': (24, 256), 'nav-4': (24, 311), 'nav-5': (24, 366), 'nav-6': (24, 421), 'logo': (30, 21.5), 'search': (292, 23.109375), 'bell': (1772, 22), 'help': (1820, 22), 'settings': (1868, 22)}
archive=Path('prototype/智能知识库V1.0.zip')
with zipfile.ZipFile(archive) as z:
 entry=next(n for n in z.namelist() if n.endswith('/extra/data.1.js'))
 decoded=gzip.decompress(base64.b64decode(re.search(rb'H4sIA[A-Za-z0-9+/=]+',z.read(entry)).group(0)))
records=[]
def geometry(svg):return [(e.tag,sorted((k,v)for k,v in e.attrib.items()if k not in ['fill','stroke','class']))for e in ET.fromstring(svg).iter()]
for name,(x,y) in points.items():
 a=min(data['icons'],key=lambda a:abs(a['rect']['x']-x)+abs(a['rect']['y']-y));assert abs(a['rect']['x']-x)+abs(a['rect']['y']-y)<1
 assert a['cid'].split('/')[-1].encode() in decoded
 raw=a['svg'];root=ET.fromstring(raw);root.attrib.pop('class',None);shapes=[e for e in root.iter()if e.tag.split('}')[-1]in['path','line','polyline','rect','circle']];assert len(shapes)==len(a['paths'])
 for e,p in zip(shapes,a['paths']):
  for attr in ['fill','stroke']:e.set(attr,p[attr])
 svg=ET.tostring(root,encoding='utf-8');assert geometry(raw)==geometry(svg);assert b'<script'not in svg and b'foreignObject'not in svg
 (out/(name+'.svg')).write_bytes(svg);records.append({'file':name+'.svg','cid':a['cid'],'rect':a['rect'],'sourceSvgSha256':sha(raw.encode()),'sha256':sha(svg),'drawingGeometryUnchanged':True,'drawingGeometrySha256':sha(json.dumps(geometry(raw)).encode()),'zipEntry':entry+'#gzip-decoded','paint':'actual computed fill/stroke serialized; UI uses alpha mask/currentColor for state colors'})
(out/'provenance.json').write_text(json.dumps({'prototypeZipSha256':sha(archive.read_bytes()),'captureGeometrySha256':sha(source.read_bytes()),'assets':records},ensure_ascii=False,indent=2));print('EXTRACTED',len(records),'original home SVG resources')
