"""Read-only flight observer; never publishes control commands."""
import json
import os
import time
from pathlib import Path
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from px4_msgs.msg import VehicleStatus, VehicleLocalPosition, VehicleLandDetected, BatteryStatus
from .node import topic


class Observer(Node):
    def __init__(self):
        super().__init__('independent_flight_observer'); self.out=Path(os.environ['F450_RUN_DIR'])
        self.log=(self.out/'observer.jsonl').open('w',buffering=1)
        self.armed=False; self.was_armed=False; self.landed=True; self.failsafe=False
        self.nav=None; self.status_at=self.land_at=-1e9; self.done=False; self.started=time.monotonic()
        q=QoSProfile(depth=5,reliability=ReliabilityPolicy.BEST_EFFORT,durability=DurabilityPolicy.VOLATILE)
        for cls,name in [(VehicleStatus,'vehicle_status'),(VehicleLocalPosition,'vehicle_local_position'),
                         (VehicleLandDetected,'vehicle_land_detected'),(BatteryStatus,'battery_status')]:
            self.create_subscription(cls,topic('out',name,cls),lambda msg,n=name:self.receive(n,msg),q)
        self.create_timer(0.1,self.tick)

    def receive(self,name,msg):
        now=time.monotonic(); r={'time':now,'topic':name,'timestamp':msg.timestamp}
        if name=='vehicle_status':
            self.armed=msg.arming_state==2; self.was_armed|=self.armed; self.nav=msg.nav_state
            self.failsafe|=msg.failsafe; self.status_at=now
            r.update(armed=self.armed,nav_state=self.nav,failsafe=msg.failsafe)
        elif name=='vehicle_land_detected':
            self.landed=msg.landed; self.land_at=now; r['landed']=self.landed
        elif name=='vehicle_local_position': r.update(position=[msg.x,msg.y,msg.z],valid=bool(msg.xy_valid and msg.z_valid))
        else: r.update(remaining=msg.remaining,voltage_v=msg.voltage_v,warning=msg.warning)
        self.log.write(json.dumps(r)+'\n')

    def tick(self):
        now=time.monotonic(); fresh=now-self.status_at<0.75 and now-self.land_at<2.5
        task_done=(self.out/'result.json').exists()
        if fresh and self.landed and not self.armed and (self.was_armed or task_done):
            result={'safe_state':True,'armed_observed':self.was_armed,'final_landed':True,'final_disarmed':True,
                    'px4_failsafe_observed':self.failsafe,'final_nav_state':self.nav,'observed_at':now,
                    'scope':'Independent unmodified PX4 telemetry; no control publication'}
            (self.out/'observer-summary.json').write_text(json.dumps(result,indent=2)); self.done=True
        elif now-self.started>330:
            (self.out/'observer-summary.json').write_text(json.dumps({'safe_state':False,'reason':'observer timeout'})); self.done=True


def main():
    rclpy.init(); node=Observer()
    try:
        while rclpy.ok() and not node.done: rclpy.spin_once(node,timeout_sec=0.1)
    finally:
        node.log.close(); node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()

if __name__=='__main__': main()
