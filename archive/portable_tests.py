"""Run the portable subset without ROS, Gazebo or native OpenCV binaries."""
from pathlib import Path
import sys
import unittest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "tools"), str(root / "src/f450_mission"), str(root / "tests")]
modules = ["test_core", "test_acceptance", "test_metrics", "test_v2", "test_v2_acceptance"]
suite = unittest.defaultTestLoader.loadTestsFromNames(modules)
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() and result.testsRun == 44 and not result.skipped else 1)
