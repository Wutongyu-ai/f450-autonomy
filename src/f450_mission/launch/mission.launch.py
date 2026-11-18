from launch import LaunchDescription
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
from pathlib import Path

def generate_launch_description():
    config = str(Path(get_package_share_directory('f450_mission'))/'config'/'mission.yaml')
    return LaunchDescription([
        Node(package='f450_mission', executable='mock_target', output='screen'),
        Node(package='f450_mission', executable='mission', parameters=[config], output='screen'),
    ])
