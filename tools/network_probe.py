"""Bounded read-only network diagnostics. No proxy/VPN configuration changes."""
import concurrent.futures
import json
import platform
import time
import urllib.request
import urllib.error
from pathlib import Path

URLS = {
    'docker_registry': 'https://registry-1.docker.io/v2/',
    'docker_cache': 'https://mirror.gcr.io/v2/',
    'ubuntu_archive': 'http://archive.ubuntu.com/ubuntu/dists/jammy/InRelease',
    'ros_repository': 'https://packages.ros.org/ros2/ubuntu/dists/jammy/InRelease',
    'gazebo_repository': 'https://packages.osrfoundation.org/gazebo/ubuntu-stable/dists/jammy/InRelease',
    'github_source': 'https://raw.githubusercontent.com/PX4/PX4-Autopilot/54f0455ffcd755534539a7cf33a09a20bf71d29d/README.md',
}

def probe(item):
    name, url = item
    start = time.monotonic()
    result = {'name':name,'url':url}
    try:
        with urllib.request.urlopen(url, timeout=15) as response:
            result.update(status=response.status, bytes_read=len(response.read(65536)))
    except urllib.error.HTTPError as exc:
        result.update(status=exc.code, error=str(exc))
    except Exception as exc:
        result.update(error=f'{type(exc).__name__}: {exc}')
    result['elapsed_s'] = round(time.monotonic()-start,3)
    return result

if __name__ == '__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(probe,URLS.items()))
    report = {'platform':platform.platform(),'probes':results,
              'note':'Registry 401 confirms HTTP/TLS reachability, not layer download success.'}
    target = Path(__file__).resolve().parents[1]/'reports'/'network-probe.json'
    target.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
