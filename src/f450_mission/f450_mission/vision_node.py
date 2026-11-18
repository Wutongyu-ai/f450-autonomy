import json
import os
import time
from pathlib import Path
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import PoseStamped
from std_msgs.msg import String
from f450_interfaces.msg import VisualTarget
from .vision import TargetFilter


class Gateway(Node):
    def __init__(self):
        super().__init__('visual_target_gateway')
        defaults=dict(confidence=0.7,confirmations=3,max_age=0.5,lost_after=0.6,max_jump=0.75)
        config=os.environ.get('F450_VISION_CONFIG')
        if not config and os.environ.get('F450_EXPERIMENT'): config=str(Path(os.environ['F450_EXPERIMENT']).parents[1]/'vision.json')
        if config: defaults.update(json.loads(Path(config).read_text()))
        values={k:self.declare_parameter(k,v).value for k,v in defaults.items()}
        self.filter=TargetFilter(**values)
        (Path(os.environ['F450_RUN_DIR'])/'vision-configuration.json').write_text(json.dumps(values,indent=2))
        self.pub=self.create_publisher(PoseStamped,'/perception/target_pose',10)
        self.health=self.create_publisher(String,'/perception/target_status',10)
        self.create_subscription(VisualTarget,'/perception/detections',self.on_detection,10)
        self.create_timer(0.1,self.tick)
        self.log=(Path(os.environ['F450_RUN_DIR'])/'vision.jsonl').open('w',buffering=1)
        self.exp=json.loads(Path(os.environ['F450_EXPERIMENT']).read_text()) if os.environ.get('F450_EXPERIMENT') else {}
        self.target_started=None
        self.create_subscription(String,'/mission/state',self.mission_state,10)

    def mission_state(self,msg):
        if msg.data=='TARGET' and self.target_started is None: self.target_started=time.monotonic()

    def on_detection(self,msg):
        p=msg.position; stamp=msg.header.stamp.sec+msg.header.stamp.nanosec/1e9
        accepted=self.filter.update((p.x,p.y,p.z),msg.header.frame_id,stamp,self.get_clock().now().nanoseconds/1e9,
                                    time.monotonic(),msg.confidence,msg.track_id,msg.tracking_state)
        self.log.write(json.dumps({'time':time.monotonic(),'accepted':accepted,'reason':self.filter.reason,
                                   'position':[p.x,p.y,p.z],'confidence':msg.confidence,'frame':msg.header.frame_id})+'\n')
        if accepted:
            target=PoseStamped(); target.header=msg.header; target.pose.position=msg.position; target.pose.orientation.w=1.0
            self.pub.publish(target)

    def tick(self):
        if self.exp.get('fault')=='gateway_exit' and self.target_started is not None and time.monotonic()-self.target_started>0.3:
            self.log.write(json.dumps({'type':'gateway_exit','time':time.monotonic(),'exit_code':78})+'\n'); self.log.flush(); os._exit(78)
        msg=String(); msg.data=self.filter.state(time.monotonic()); self.health.publish(msg)


class Detector(Node):
    def __init__(self):
        super().__init__('simulated_detection_source')
        self.pub=self.create_publisher(VisualTarget,'/perception/detections',10)
        self.exp=json.loads(Path(os.environ['F450_EXPERIMENT']).read_text())
        self.started=time.monotonic(); self.target_started=None
        self.create_subscription(String,'/mission/state',self.state,10); self.create_timer(0.1,self.tick)

    def state(self,msg):
        if msg.data=='TARGET' and self.target_started is None: self.target_started=time.monotonic()

    def tick(self):
        if time.monotonic()-self.started<2: return
        fault=self.exp.get('fault',''); active=self.target_started is not None and time.monotonic()-self.target_started>0.3
        if fault=='vision_loss' and active: return
        msg=VisualTarget(); msg.header.stamp=self.get_clock().now().to_msg(); msg.header.frame_id='map'
        msg.position.x,msg.position.y,msg.position.z=1.0,2.0,3.0
        msg.confidence=0.95; msg.track_id=1; msg.tracking_state=VisualTarget.TRACKING
        if fault=='coordinate_error': msg.header.frame_id='camera_optical'
        if fault=='target_jump' and active: msg.position.x=10.0
        self.pub.publish(msg)


def main():
    rclpy.init(); node=Detector() if os.environ.get('F450_DETECTOR')=='1' else Gateway()
    try: rclpy.spin(node)
    except rclpy.executors.ExternalShutdownException: pass
    finally:
        if hasattr(node,'log'): node.log.close()
        node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()

if __name__=='__main__': main()
