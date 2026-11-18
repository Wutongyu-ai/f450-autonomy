import json,hashlib,shutil
from pathlib import Path
from xml.etree import ElementTree as E
root=Path(__file__).resolve().parents[1]
for variant in ('base','payload'):
    src=root/'models/generated'/('f450_like_'+variant)
    name='f450_like_v3_'+variant
    dst=src.parent/name
    shutil.copytree(src,dst,dirs_exist_ok=True)
    tree=E.parse(dst/'model.sdf')
    tree.find('model').set('name',name)
    for el in tree.iter('commandSubTopic'): el.text='command/v3_motor_speed'
    tree.write(dst/'model.sdf',encoding='utf-8')
    p=json.loads((src/'parameters.json').read_text()); p.update(model=name,sdf_sha256=hashlib.sha256((dst/'model.sdf').read_bytes()).hexdigest())
    (dst/'parameters.json').write_text(json.dumps(p,indent=2))
    (dst/'model.config').write_text((src/'model.config').read_text().replace(src.name,name))
    shutil.copytree(dst,Path('/opt/f450/PX4-Autopilot/Tools/simulation/gz/models')/name,dirs_exist_ok=True)
