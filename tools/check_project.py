"""Static packaging checks, distinct from runtime/SITL validation."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]

def main():
    counts={'python':0,'json':0,'xml':0,'shell':0,'model_hash':0}; errors=[]
    roots=[ROOT/'src/f450_mission',ROOT/'src/f450_interfaces',ROOT/'tools',ROOT/'tests',ROOT/'config',ROOT/'models',ROOT/'scripts']
    for folder in roots:
        for path in folder.rglob('*'):
            if not path.is_file() or '__pycache__' in path.parts: continue
            try:
                if path.suffix=='.py': ast.parse(path.read_text()); counts['python']+=1
                elif path.suffix=='.json': json.loads(path.read_text()); counts['json']+=1
                elif path.suffix in {'.sdf','.xml'}: ET.parse(path); counts['xml']+=1
                elif path.suffix=='.sh':
                    subprocess.run(['bash','-n',str(path)],check=True,capture_output=True); counts['shell']+=1
            except Exception as e: errors.append({'file':str(path.relative_to(ROOT)),'error':str(e)})
    for manifest in (ROOT/'models/generated').glob('*/parameters.json'):
        expected=json.loads(manifest.read_text())['sdf_sha256']; actual=hashlib.sha256((manifest.parent/'model.sdf').read_bytes()).hexdigest()
        counts['model_hash']+=1
        if actual!=expected: errors.append({'file':str(manifest),'error':'SDF checksum mismatch'})
    result={'scope':'static source/config integrity only','counts':counts,'errors':errors,'passed':not errors}
    (ROOT/'reports/v2/static-checks.json').write_text(json.dumps(result,indent=2)); print(json.dumps(result,indent=2))
    raise SystemExit(1 if errors else 0)

if __name__=='__main__': main()
