"""Include original V1 source in V2 and verify original reports remain unchanged."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import zipfile

ROOT=Path(__file__).resolve().parents[1]
EXPECTED='6b86afecfba56c5f0711a566ff93542823eb8abf28c4f45ab69e90c283f41a4f'

def main():
    archive=ROOT.parent/'baselines/V1/f450_autonomy_v1.zip'
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=EXPECTED: raise RuntimeError('V1 archive hash mismatch')
    destination=ROOT/'baselines/V1/source'; hashes={}; reports_checked=0; mismatches=[]
    with zipfile.ZipFile(archive) as z:
        for entry in z.infolist():
            if entry.is_dir(): continue
            parts=PurePosixPath(entry.filename).parts
            if not parts or parts[0]!='f450_autonomy' or '..' in parts: raise ValueError('Unexpected archive path')
            relative=Path(*parts[1:]); data=z.read(entry); digest=hashlib.sha256(data).hexdigest()
            if relative.parts[0]=='reports':
                current=ROOT/relative; reports_checked+=1
                if not current.exists() or hashlib.sha256(current.read_bytes()).hexdigest()!=digest: mismatches.append(relative.as_posix())
            else:
                target=destination/relative; target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(data)
                hashes[relative.as_posix()]=digest
    result={'original_archive_sha256':EXPECTED,'source_files_included':len(hashes),'original_reports_checked':reports_checked,
            'changed_or_missing_original_reports':mismatches,'source_sha256':hashes}
    (ROOT/'baselines/V1/preservation-audit.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k!='source_sha256'},indent=2))
    if mismatches: raise SystemExit(2)

if __name__=='__main__': main()
