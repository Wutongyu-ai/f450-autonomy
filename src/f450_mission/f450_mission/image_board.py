import ctypes as c
import json
import os
from pathlib import Path

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from f450_interfaces.msg import VisualTarget

class Board(Node):
    def __init__(self):
        super().__init__('opencv_board_replay')
        root=Path(os.environ['V3_ROOT'])/'v3'
        self.library=c.CDLL(str(root/'bin/board.so'))
        self.buffer=(c.c_ubyte*(640*480))()
        if not self.library.load_image(os.fsencode(root/'left01.jpg'),self.buffer,640,480):
            raise RuntimeError('Expected OpenCV 640x480 board fixture')
        self.image=self.create_publisher(Image,'/fixture/image',5)
        self.target=self.create_publisher(VisualTarget,'/perception/detections',10)
        self.create_subscription(Image,'/fixture/image',self.detect,5)
        self.create_timer(.2,self.replay)
        self.log=(Path(os.environ['F450_RUN_DIR'])/'pixels.jsonl').open('w',buffering=1)

    def replay(self):
        msg=Image(); msg.header.stamp=self.get_clock().now().to_msg(); msg.header.frame_id='fixture_optical'
        msg.height=480; msg.width=640; msg.step=640; msg.encoding='mono8'; msg.data=bytes(self.buffer)
        self.image.publish(msg)

    def detect(self,msg):
        if (msg.header.frame_id,msg.encoding,msg.width,msg.height,msg.step,len(msg.data))!=('fixture_optical','mono8',640,480,640,307200): return
        result=(c.c_double*4)()
        pixels=(c.c_ubyte*len(msg.data)).from_buffer_copy(msg.data)
        detected=self.library.detect_board(pixels,640,480,result)
        self.log.write(json.dumps({'detected':bool(detected),'optical_xyz_rmse_px':list(result)})+'\n')
        if not detected: return
        out=VisualTarget(); out.header=msg.header; out.header.frame_id='map'
        out.position.x=1+result[0]; out.position.y=1+result[2]; out.position.z=3-result[1]
        out.confidence=float(max(0,1-result[3]/10)); out.track_id=1; out.tracking_state=1
        self.target.publish(out)

if __name__=='__main__':
    rclpy.init(); node=Board()
    try: rclpy.spin(node)
    except rclpy.executors.ExternalShutdownException: pass
    finally:
        node.log.close(); node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()
