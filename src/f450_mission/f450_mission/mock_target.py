"""Synthetic ENU target, explicitly not a camera detector or estimator input."""
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped


def main():
    rclpy.init()
    node = Node('mock_target')
    pub = node.create_publisher(PoseStamped, '/perception/target_pose', 10)
    def publish():
        msg = PoseStamped()
        msg.header.stamp = node.get_clock().now().to_msg()
        msg.header.frame_id = 'map'
        msg.pose.position.x, msg.pose.position.y, msg.pose.position.z = 1.0, 2.0, 3.0
        msg.pose.orientation.w = 1.0
        pub.publish(msg)
    node.create_timer(0.1, publish)
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
