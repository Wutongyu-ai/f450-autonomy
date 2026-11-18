"""Live ROS adapter construction check; explicitly not a PX4 flight test."""
import json
import os
from pathlib import Path
import rclpy
from f450_mission.node import MissionNode

if __name__ == '__main__':
    rclpy.init()
    node = MissionNode()
    try:
        for _ in range(5):
            rclpy.spin_once(node, timeout_sec=0.1)
        assert node.mission.state == 'WAIT', 'Must not arm without PX4 telemetry'
        result = {'adapter_constructed':True, 'state_without_px4':node.mission.state,
                  'scope':'ROS2 runtime/typesupport check only, no PX4 communication or flight'}
        (Path(os.environ['F450_RUN_DIR'])/'check.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(result))
    finally:
        node.log.close()
        node.destroy_node()
        rclpy.shutdown()
