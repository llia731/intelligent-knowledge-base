#!/usr/bin/env python3
"""Extract authentic search SVG geometry/paint from a real offline Modao capture."""
import base64,gzip,hashlib,json,re,sys,xml.etree.ElementTree as ET,zipfile
from pathlib import Path
source=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
data=json.loads(source.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
ET.register_namespace('', 'http://www.w3.org/2000/svg')
points={'pause': (1202.73, 677), 'retry': (1202.73, 750), 'cloud': (851.66, 251), 'file-plus': (757.66, 394), 'folder': (882.66, 394), 'network': (1339.33, 196), 'list': (470, 607), 'track': (1339.33, 612), 'multimodal': (470, 919), 'task-doc': (479.48, 675), 'task-sheet': (479.48, 748), 'task-video': (479.48, 820), 'yuque': (1398.98, 507), 'feishu': (1582.98, 507), 'status-0': (1359.33, 673), 'status-1': (1355.81, 737.83), 'status-3': (1359.33, 877), 'status-4': (1359.33, 945), 'status-5': (1359.33, 1013), 'mode-0': (533.12, 987), 'mode-1': (695.39, 987), 'mode-2': (857.64, 987), 'mode-3': (1019.92, 987), 'mode-4': (1182.17, 987), 'format-0': (479.98, 516), 'format-1': (551.39, 516), 'format-2': (629.56, 516), 'format-3': (708.11, 516), 'format-4': (779.14, 516), 'format-6': (957, 516), 'format-7': (1029.86, 516), 'format-8': (1101.86, 516)}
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
(out/'provenance.json').write_text(json.dumps({'prototypeZipSha256':sha(archive.read_bytes()),'captureGeometrySha256':sha(source.read_bytes()),'assets':records},ensure_ascii=False,indent=2));print('EXTRACTED',len(records),'original upload SVG resources')

# The chunk glyph is an actual PNG in the original ZIP, not a guessed SVG.
image_entry='pm2mv9dlt722tkxks-mvak915c/uploads/images/0/7723/v2_tldv79.png'
with zipfile.ZipFile(archive) as z:image_bytes=z.read(image_entry)
assert image_bytes.startswith(b'\x89PNG\r\n\x1a\n')
widget=next(a for a in data['items']if 'wImage'in a['cls'] and abs(a['rect']['x']-1358.984375)<1 and abs(a['rect']['y']-809)<1)
assert widget['cid'].split('/')[-1].encode()in decoded
(out/'chunk.png').write_bytes(image_bytes)
manifest=json.loads((out/'provenance.json').read_text());manifest['images']=[{'file':'chunk.png','zipEntry':image_entry,'cid':widget['cid'],'sha256':sha(image_bytes),'unchangedZipBytes':True,'sourceRect':widget['rect']}]
(out/'provenance.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
print('EXTRACTED 1 original PNG, unchanged ZIP bytes')
