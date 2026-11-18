"""PX4 v1.16 DDS adapter for isolated container or dedicated WSL simulation."""
import json
import os
import time
import math
from pathlib import Path
from dataclasses import fields
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
from geometry_msgs.msg import PoseStamped
from px4_msgs.msg import (VehicleLocalPosition, VehicleStatus, VehicleLandDetected,
                          VehicleCommandAck, VehicleCommand, OffboardControlMode,
                          TrajectorySetpoint, TimesyncStatus)
from .core import Mission, Config, Telemetry


def topic(direction, name, cls):
    version = getattr(cls, 'MESSAGE_VERSION', 0)
    return f'/fmu/{direction}/{name}' + (f'_v{version}' if version else '')


class MissionNode(Node):
    def __init__(self):
        super().__init__('f450_mission')
        if os.environ.get('F450_SIMULATION_ONLY') != '1':
            raise RuntimeError('Use the provided isolated simulation launcher')
        defaults = Config()
        values = {f.name: self.declare_parameter(f.name, getattr(defaults, f.name)).value
                  for f in fields(Config)}
        self.mission = Mission(Config(**values))
        self.telemetry = Telemetry()
        self.last_stamps = {}
        self.event_count = 0
        self.finished = False
        self.result = 2
        self.nav_state = None
        self.fault_scenario = os.environ.get('F450_FAULT_SCENARIO', '')
        if self.fault_scenario not in {'', 'heartbeat_loss'}:
            raise ValueError('Unknown fault scenario')
        self.fault_started = None
        self.seen_auto_land = False
        self.graph_saved = False
        self.out = Path(os.environ.get('F450_RUN_DIR', '/results'))
        self.out.mkdir(parents=True, exist_ok=True)
        self.log = (self.out/'mission.jsonl').open('w', buffering=1)
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT,
                         durability=DurabilityPolicy.VOLATILE)
        self.hb = self.create_publisher(OffboardControlMode, topic('in','offboard_control_mode',OffboardControlMode), qos)
        self.sp = self.create_publisher(TrajectorySetpoint, topic('in','trajectory_setpoint',TrajectorySetpoint), qos)
        self.cmd = self.create_publisher(VehicleCommand, topic('in','vehicle_command',VehicleCommand), qos)
        for cls, name, cb in [(VehicleLocalPosition,'vehicle_local_position',self.position),
                              (VehicleStatus,'vehicle_status',self.status),
                              (VehicleLandDetected,'vehicle_land_detected',self.land),
                              (VehicleCommandAck,'vehicle_command_ack',self.ack),
                              (TimesyncStatus,'timesync_status',self.timesync)]:
            self.create_subscription(cls, topic('out',name,cls), cb, qos)
        self.create_subscription(PoseStamped, '/perception/target_pose', self.target, 10)
        self.create_timer(0.05, self.step)  # 20 Hz; no blocking work in callbacks

    def fresh(self, key, msg):
        # Duplicate/out-of-order samples must not renew the receipt watchdog.
        if msg.timestamp <= self.last_stamps.get(key, -1):
            return False
        self.last_stamps[key] = msg.timestamp
        return True

    def position(self, msg):
        if self.fresh('position', msg):
            self.telemetry.position = (msg.x,msg.y,msg.z)
            self.telemetry.valid = msg.xy_valid and msg.z_valid
            self.telemetry.position_at = time.monotonic()
            self.telemetry.reset_counter = (msg.xy_reset_counter,msg.z_reset_counter)

    def status(self, msg):
        if self.fresh('status', msg):
            self.nav_state = msg.nav_state
            self.telemetry.armed = msg.arming_state == VehicleStatus.ARMING_STATE_ARMED
            self.telemetry.offboard = msg.nav_state == VehicleStatus.NAVIGATION_STATE_OFFBOARD
            self.telemetry.failsafe = msg.failsafe
            self.telemetry.status_at = time.monotonic()

    def land(self, msg):
        if self.fresh('land', msg):
            self.telemetry.landed = msg.landed
            self.telemetry.land_at = time.monotonic()

    def ack(self, msg):
        self.log.write(json.dumps({'type':'ack','time':time.monotonic(),'command':msg.command,'result':msg.result})+'\n')
        # State confirmations are authoritative; denied mode/arm eventually time out.

    def timesync(self, msg):
        self.log.write(json.dumps({'type':'timesync','time':time.monotonic(),
            'source_protocol':msg.source_protocol,'timestamp':msg.timestamp,
            'remote_timestamp':msg.remote_timestamp,'observed_offset_us':msg.observed_offset,
            'estimated_offset_us':msg.estimated_offset,'round_trip_time_us':msg.round_trip_time})+'\n')

    def target(self, msg):
        p = msg.pose.position
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec/1e9
        age = self.get_clock().now().nanoseconds/1e9-stamp
        accepted = self.mission.accept_target((p.x,p.y,p.z),msg.header.frame_id,age,time.monotonic())
        self.log.write(json.dumps({'type':'target','accepted':accepted})+'\n')

    def send_command(self, name, stamp):
        msg = VehicleCommand()
        msg.timestamp = stamp
        msg.target_system = 1
        msg.target_component = 1
        msg.source_system = 42
        msg.source_component = 1
        msg.from_external = True
        if name == 'offboard':
            msg.command = VehicleCommand.VEHICLE_CMD_DO_SET_MODE
            msg.param1, msg.param2 = 1.0, 6.0
        elif name == 'arm':
            msg.command = VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM
            msg.param1 = 1.0
        else:
            msg.command = VehicleCommand.VEHICLE_CMD_NAV_LAND
        self.cmd.publish(msg)
        self.log.write(json.dumps({'type':'command','time':time.monotonic(),'name':name,'timestamp':stamp})+'\n')

    def step(self):
        if self.finished:
            return
        now = time.monotonic()
        if self.fault_scenario == 'heartbeat_loss' and self.mission.state == 'HOVER' and self.fault_started is None:
            self.fault_started = now
            self.log.write(json.dumps({'type':'fault','time':now,'name':'heartbeat_loss',
                                       'action':'stop all commands and Offboard heartbeats'})+'\n')
        if self.fault_started is not None:
            # Observe PX4's own failsafe. Do not let the mission core issue LAND here.
            self.record_sample(now,'LINK_LOSS_OBSERVE',None,False)
            fresh = (0 <= now-self.telemetry.status_at <= self.mission.c.stale_s and
                     0 <= now-self.telemetry.land_at <= self.mission.c.land_stale_s)
            if fresh and self.nav_state == VehicleStatus.NAVIGATION_STATE_AUTO_LAND:
                self.seen_auto_land = True
            if fresh and self.seen_auto_land and self.telemetry.landed and not self.telemetry.armed:
                self.finish('FAILSAFE_VERIFIED',0)
            elif now-self.fault_started > 50:
                self.finish('FAILED',2,'heartbeat-loss landing was not confirmed in 50 s')
            return
        out = self.mission.tick(now,self.telemetry)
        if out.state != 'WAIT' and not self.graph_saved:
            graph = {}
            for cls,name in [(VehicleLocalPosition,'vehicle_local_position'),(VehicleStatus,'vehicle_status'),
                             (VehicleLandDetected,'vehicle_land_detected'),(TimesyncStatus,'timesync_status')]:
                path = topic('out',name,cls)
                graph[path] = [{'node_name':info.node_name,'type':info.topic_type,
                                'qos':{'reliability':info.qos_profile.reliability.name,
                                       'durability':info.qos_profile.durability.name,
                                       'history':info.qos_profile.history.name,
                                       'depth':info.qos_profile.depth}}
                               for info in self.get_publishers_info_by_topic(path)]
            (self.out/'dds-graph.json').write_text(json.dumps(graph,indent=2))
            self.graph_saved = True
        stamp = self.get_clock().now().nanoseconds//1000
        if out.setpoint is not None:
            hb = OffboardControlMode()
            hb.timestamp, hb.position = stamp, True
            self.hb.publish(hb)
            sp = TrajectorySetpoint()
            sp.timestamp = stamp
            sp.position = [float(v) for v in out.setpoint]
            sp.velocity = [float('nan')]*3
            sp.acceleration = [float('nan')]*3
            sp.jerk = [float('nan')]*3
            sp.yaw, sp.yawspeed = 0.0, float('nan')
            self.sp.publish(sp)
        if out.command:
            self.send_command(out.command,stamp)
        for event in self.mission.events[self.event_count:]:
            self.get_logger().info(json.dumps(event))
            self.log.write(json.dumps({'type':'transition',**event})+'\n')
        self.event_count = len(self.mission.events)
        self.record_sample(now,out.state,out.setpoint,out.setpoint is not None)
        if out.state in Mission.terminal:
            self.finish(out.state,0 if out.state == 'DONE' else 2,self.mission.reason)

    def record_sample(self, now, state, setpoint, heartbeat):
        def finite(value):
            return value if math.isfinite(value) else None
        self.log.write(json.dumps({'type':'sample','time':now,'state':state,
                                   'position':[finite(v) for v in self.telemetry.position],'setpoint':setpoint,
                                   'armed':self.telemetry.armed,'landed':self.telemetry.landed,
                                   'offboard':self.telemetry.offboard,'nav_state':self.nav_state,
                                   'valid':self.telemetry.valid,'position_age_s':finite(now-self.telemetry.position_at),
                                   'px4_position_timestamp_us':self.last_stamps.get('position'),
                                   'ros_time_us':self.get_clock().now().nanoseconds//1000,'heartbeat_sent':heartbeat,
                                   'status_age_s':finite(now-self.telemetry.status_at),
                                   'land_age_s':finite(now-self.telemetry.land_at)},allow_nan=False)+'\n')
    def finish(self, state, result, reason=''):
        self.result = result
        (self.out/'result.json').write_text(json.dumps({'state':state,'reason':reason,
                'scenario':self.fault_scenario or 'mission','events':self.mission.events,
                'config':vars(self.mission.c)},indent=2))
        self.finished = True


def main():
    rclpy.init()
    node = MissionNode()
    try:
        while rclpy.ok() and not node.finished:
            rclpy.spin_once(node, timeout_sec=0.1)
    finally:
        node.log.close()
        node.destroy_node()
        rclpy.shutdown()
    raise SystemExit(node.result)
