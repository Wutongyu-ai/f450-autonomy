"""Simulation-only experiments. Injection layer and native PX4 effects are logged separately."""
import json
import os
import signal
import subprocess
import time
from collections import deque
from pathlib import Path
import rclpy
from std_msgs.msg import String, Bool
from px4_msgs.msg import VehicleCommand
from .node import MissionNode
from .core import Mission, Config
from .vision import tracking_healthy


class HeartbeatPublisher:
    def __init__(self,node,publisher): self.node=node; self.publisher=publisher
    def publish(self,msg):
        n=self.node
        if n.fault=='heartbeat_burst' and n.injected is not None and time.monotonic()-n.injected<0.3: return
        self.publisher.publish(msg); n.actual_heartbeat=True


class ExperimentNode(MissionNode):
    def __init__(self):
        super().__init__()
        self.exp=json.loads(Path(os.environ['F450_EXPERIMENT']).read_text())
        self.mission=Mission(Config(**{**vars(Config()),**self.exp.get('mission',{})}))
        self.fault=self.exp.get('fault',''); self.injected=None; self.actual_heartbeat=False
        self.hb=HeartbeatPublisher(self,self.hb); self.delay_queue=deque(); self.recovered=False
        self.native_observing=False
        self.vision_state='LOST'; self.vision_state_at=float('-inf'); self.children=[]; self.force_cleared=False
        self.state_pub=self.create_publisher(String,'/mission/state',10)
        self.cancel_pub=self.create_publisher(Bool,'/mission/cancel',10)
        self.create_subscription(Bool,'/mission/cancel',self.cancel,10)
        self.create_subscription(String,'/perception/target_status',self.vision_health,10)
        if self.fault=='coordinate_error': self.inject('detector publishes camera_optical instead of map from startup')

    def event(self,typ,**values):
        self.log.write(json.dumps({'type':typ,'time':time.monotonic(),**values})+'\n')

    def inject(self,action):
        self.injected=time.monotonic(); self.event('fault',name=self.fault,action=action)

    def cancel(self,msg):
        if msg.data and self.mission.state not in Mission.terminal|{'WAIT'}:
            self.mission.abort(time.monotonic(),'operator cancellation')

    def vision_health(self,msg): self.vision_state=msg.data; self.vision_state_at=time.monotonic()

    def deliver_position(self,msg):
        if msg.xy_global and msg.ref_timestamp and msg.xy_valid:
            origin=(msg.ref_lat,msg.ref_lon,msg.ref_alt)
            old=getattr(self,'last_origin',None)
            if old and origin!=old and self.mission.state in {'TAKEOFF','HOVER','SQUARE','TARGET','RETURN'}:
                self.event('origin_changed',previous=old,current=origin,before=self.telemetry.position,after=[msg.x,msg.y,msg.z])
                self.mission.abort(time.monotonic(),'PX4 local origin changed')
            self.last_origin=origin
        super().position(msg)
        age=self.get_clock().now().nanoseconds/1e9-msg.timestamp/1e6
        if not -0.05<=age<=self.mission.c.stale_s: self.telemetry.valid=False

    def position(self,msg):
        if not hasattr(self,'fault'): return super().position(msg)
        active=self.injected is not None
        if active and self.fault in {'telemetry_loss','return_telemetry_loss'}: return
        if active and self.fault=='telemetry_delay':
            self.delay_queue.append((time.monotonic()+1.2,msg)); return
        if active and self.fault=='position_invalid': msg.xy_valid=False
        if active and self.fault=='estimator_reset': msg.xy_reset_counter=(msg.xy_reset_counter+1)%256
        self.deliver_position(msg)

    def send_command(self,name,stamp):
        if self.fault=='mode_reject' and name=='offboard':
            if self.injected is None: self.inject('send AUTO main mode 4 with unsupported submode 255, expect PX4 rejection')
            msg=VehicleCommand(); msg.timestamp=stamp; msg.command=VehicleCommand.VEHICLE_CMD_DO_SET_MODE
            msg.param1=1.0; msg.param2=4.0; msg.param3=255.0; msg.target_system=1; msg.target_component=1
            msg.source_system=42; msg.source_component=1; msg.from_external=True; self.cmd.publish(msg)
            self.event('command',name='invalid_auto_submode_255',timestamp=stamp); return
        if self.fault=='land_command_drop' and name=='land':
            if self.injected is None: self.inject('drop outbound LAND commands; Offboard heartbeat also stops normally')
            self.event('command_dropped',name='land'); return
        super().send_command(name,stamp)

    def local_command(self,args):
        out=(self.out/'fault-command.log').open('a')
        process=subprocess.Popen(args,stdout=out,stderr=out)
        self.children.append((process,out)); self.event('injection_process',argv=args,pid=process.pid)

    def step(self):
        if not hasattr(self,'exp') or self.finished: return
        now=time.monotonic(); self.actual_heartbeat=False
        for process,stream in list(self.children):
            code=process.poll()
            if code is not None:
                self.event('injection_process_exit',argv=process.args,exit_code=code)
                stream.close(); self.children.remove((process,stream))
        while self.delay_queue and self.delay_queue[0][0]<=now: self.deliver_position(self.delay_queue.popleft()[1])
        state=self.mission.state; msg=String(); msg.data=state; self.state_pub.publish(msg)
        if state in {'TAKEOFF','HOVER','SQUARE','RETURN','TARGET'} and (self.out/'pack-low').exists():
            self.mission.abort(now,'coupled pack low SOC')
        trigger='RETURN' if self.fault=='return_telemetry_loss' else ('TARGET' if self.fault in {'target_jump','vision_loss','gateway_exit'} else 'HOVER')
        if self.fault and self.injected is None and state==trigger and self.fault not in {'mode_reject','land_command_drop'}:
            self.inject('scheduled '+self.fault+' at '+state)
            if self.fault=='origin_shift':
                self.local_command(['/opt/f450/PX4-Autopilot/build/px4_sitl_default/bin/px4-commander','set_ekf_origin','47.39800','8.54616','0'])
            if self.fault=='node_exit':
                self.event('node_exit',exit_code=77); self.log.flush(); os._exit(77)
            if self.fault=='cancel': self.cancel_pub.publish(Bool(data=True))
            if self.fault=='route_breach': self.mission.route[0]=(100.0,0.0,-3.0)
            if self.fault=='agent_restart':
                pid=int(os.environ['F450_AGENT_PID'])
                executable=Path(Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')[0].decode()).name
                if executable!='MicroXRCEAgent': raise RuntimeError('Agent PID identity mismatch')
                # SIGTERM is ignored in this launch environment; inject an explicit process crash.
                self.event('agent_crash',pid=pid,signal='SIGKILL',identity=executable)
                os.kill(pid,signal.SIGKILL)
            if self.fault=='battery_low':
                for name,val in [('SIM_BAT_MIN_PCT','5'),('SIM_BAT_DRAIN','12')]:
                    self.local_command(['/opt/f450/PX4-Autopilot/build/px4_sitl_default/bin/px4-param','set',name,val])
            if self.fault=='gps_loss':
                # gz_bridge v1.16 supports SIM_GPS_USED, not the simulator_mavlink failure command.
                self.local_command(['/opt/f450/PX4-Autopilot/build/px4_sitl_default/bin/px4-param','set','SIM_GPS_USED','0'])
            if self.fault=='disturbance':
                model=self.exp['model']+'_0'
                self.local_command(['gz','topic','-t','/world/default/wrench/persistent','-m','gz.msgs.EntityWrench','-p',
                    f'entity: {{name: "{model}" type: MODEL}} wrench: {{force: {{x: 2 y: 0 z: 0}}}}'])
        if self.injected is not None and self.fault=='agent_restart' and now-self.injected>3 and not self.recovered:
            self.recovered=True; self.local_command(['MicroXRCEAgent','udp4','-p','8888']); self.event('recovery',name='agent restarted')
        if self.injected is not None and self.fault=='disturbance' and now-self.injected>2 and not self.force_cleared:
            self.force_cleared=True
            self.local_command(['gz','topic','-t','/world/default/wrench/clear','-m','gz.msgs.Entity','-p',f'name: "{self.exp["model"]}_0" type: MODEL'])
        if self.injected is not None and self.fault in {'heartbeat_loss','battery_low','agent_restart'}:
            # No active landing command may mask native PX4 failsafe behavior.
            self.native_observing |= self.fault in {'heartbeat_loss','agent_restart'} or self.telemetry.failsafe
            if not self.native_observing:
                # Keep normal control until the native battery protection actually activates.
                pass
            else:
                self.record_sample(now,'NATIVE_FAILSAFE_OBSERVE',None,False)
                if now-self.telemetry.status_at<0.75 and now-self.telemetry.land_at<2.5 and self.telemetry.landed and not self.telemetry.armed:
                    self.finish('SAFE_ABORT',0,'native '+self.fault)
                elif now-self.injected>65: self.finish('FAILED',2,'native failsafe observation timeout')
                return
        if state=='TARGET' and not tracking_healthy(self.vision_state,self.vision_state_at,now): self.mission.abort(now,'vision target lost or gateway stale')
        if self.fault=='gps_loss' and self.injected is not None and state=='HOVER':
            if now-self.injected<30: self.mission.entered=now
            else: self.mission.abort(now,'GPS fault observation window ended')
        if self.mission.home and any(not self.mission.in_envelope(p) for p in self.mission.route):
            self.mission.abort(now,'planned route exceeds geofence')
        if self.exp.get('task')=='takeoff' and state=='HOVER' and now-self.mission.entered>=self.mission.c.hover_s:
            self.mission.goal=(self.mission.home[0],self.mission.home[1],self.mission.home[2]-self.mission.c.altitude)
            self.mission.transition('RETURN',now)
        super().step()

    def record_sample(self,now,state,setpoint,heartbeat):
        super().record_sample(now,state,setpoint,self.actual_heartbeat)

    def finish(self,state,result,reason=''):
        super().finish(state,result,reason)
        path=self.out/'result.json'; data=json.loads(path.read_text()); data['experiment']=self.exp
        data['fault']=self.fault; data['injected_at']=self.injected; path.write_text(json.dumps(data,indent=2))


def main():
    rclpy.init(); node=ExperimentNode()
    try:
        while rclpy.ok() and not node.finished: rclpy.spin_once(node,timeout_sec=0.1)
    finally:
        node.log.close(); node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()
    raise SystemExit(node.result)

if __name__=='__main__': main()
