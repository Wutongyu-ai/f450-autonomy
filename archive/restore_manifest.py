"""Restore the pinned upstream ROS package metadata before a local SITL replay."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

path = Path(__file__).resolve().parents[1] / "src/px4_msgs/package.xml"
expected = "ca2138ec3b3d33a6d65176b54dcd29a2259f31edfc81d824e194436875856daf"
if path.exists():
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit("Existing package.xml has a different digest")
else:
    url = "https://raw.githubusercontent.com/PX4/px4_msgs/392e831c1f659429ca83902e66820d7094591410/package.xml"
    with urlopen(url, timeout=30) as response:
        data = response.read()
    if sha256(data).hexdigest() != expected:
        raise SystemExit("Upstream manifest failed SHA256 verification")
    with path.open("xb") as handle:
        handle.write(data)
