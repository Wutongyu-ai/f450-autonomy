import concurrent.futures
import json
import time
import urllib.request

suffix = '/ubuntu/pool/main/l/lapack/liblapack-dev_3.10.0-2ubuntu1_amd64.deb'
def check(host):
    start = time.monotonic()
    row = {'host':host,'limit_bytes':524288}
    try:
        req = urllib.request.Request('http://'+host+suffix, headers={'Range':'bytes=0-524287'})
        with urllib.request.urlopen(req, timeout=15) as response:
            row['status'] = response.status
            row['bytes_read'] = len(response.read(524288))
    except Exception as exc:
        row['error'] = str(exc)
    row['elapsed_s'] = round(time.monotonic()-start,3)
    return row

with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    print(json.dumps(list(pool.map(check,['archive.ubuntu.com','us.archive.ubuntu.com'])),indent=2))
