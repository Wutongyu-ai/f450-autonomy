"""ROS-independent mission logic. Positions: local NED metres; time: monotonic seconds."""
from dataclasses import dataclass
from math import isfinite, dist


@dataclass(frozen=True)
class Config:
    altitude: float = 3.0
    side: float = 4.0
    tolerance: float = 0.3
    hover_s: float = 3.0
    dwell_s: float = 0.5
    prestream_s: float = 2.0
    stale_s: float = 0.75
    land_stale_s: float = 2.5
    stage_timeout_s: float = 45.0
    startup_timeout_s: float = 60.0
    landing_timeout_s: float = 40.0
    total_timeout_s: float = 240.0
    radius: float = 15.0
    max_altitude: float = 8.0
    target_max_age_s: float = 1.0
    visit_target: bool = False

    def __post_init__(self):
        for key, val in vars(self).items():
            if key != 'visit_target' and (not isfinite(val) or val <= 0):
                raise ValueError(f'{key} must be positive and finite')
        if self.altitude >= self.max_altitude or self.side * 2**0.5 >= self.radius:
            raise ValueError('route exceeds configured envelope')
        if self.prestream_s < 1.1:
            raise ValueError('PX4 needs more than one second of prestream')


@dataclass
class Telemetry:
    position: tuple = (0.0, 0.0, 0.0)
    position_at: float = float('-inf')
    status_at: float = float('-inf')
    land_at: float = float('-inf')
    valid: bool = False
    armed: bool = False
    offboard: bool = False
    landed: bool = True
    failsafe: bool = False
    reset_counter: tuple = (0, 0)


@dataclass
class Output:
    state: str
    setpoint: tuple | None = None
    command: str | None = None


def enu_to_ned(p):
    if len(p) != 3 or not all(isfinite(v) for v in p):
        raise ValueError('finite 3D position required')
    return (p[1], p[0], -p[2])


class Mission:
    terminal = {'DONE', 'FAILED'}

    def __init__(self, config=Config()):
        self.c = config
        self.state = 'WAIT'
        self.started = self.entered = self.last_now = None
        self.home = None
        self.goal = None
        self.route = []
        self.index = 0
        self.near_since = None
        self.last_command = float('-inf')
        self.events = []
        self.reason = ''
        self.target = None
        self.target_at = float('-inf')
        self.resets = None

    def transition(self, state, now, reason=''):
        self.events.append({'time': round(now, 3), 'from': self.state, 'to': state, 'reason': reason})
        self.state, self.entered, self.near_since = state, now, None
        self.last_command = float('-inf')
        if reason:
            self.reason = reason

    def accept_target(self, enu, frame, age, now):
        if frame != 'map' or not isfinite(age) or not 0 <= age <= self.c.target_max_age_s:
            return False
        try:
            ned = enu_to_ned(enu)
        except (ValueError, TypeError):
            return False
        if self.home is None or not self.in_envelope(ned):
            return False
        self.target, self.target_at = ned, now - age
        return True

    def in_envelope(self, p):
        h = self.home
        return (all(isfinite(v) for v in p) and
                dist(p[:2], h[:2]) <= self.c.radius and
                -0.5 <= h[2] - p[2] <= self.c.max_altitude)

    def healthy(self, t, now):
        return (t.valid and all(isfinite(v) for v in t.position) and
                all(0 <= now - stamp <= self.c.stale_s for stamp in
                    (t.position_at, t.status_at)) and
                0 <= now - t.land_at <= self.c.land_stale_s)

    def abort(self, now, reason):
        if self.state not in self.terminal | {'LAND', 'ABORT'}:
            self.transition('ABORT', now, reason)

    def command(self, name, now):
        if now - self.last_command >= 1.0:
            self.last_command = now
            return name
        return None

    def reached(self, p, now):
        if dist(p, self.goal) > self.c.tolerance:
            self.near_since = None
            return False
        if self.near_since is None:
            self.near_since = now
        return now - self.near_since >= self.c.dwell_s

    def tick(self, now, t):
        if not isfinite(now) or (self.last_now is not None and now < self.last_now):
            raise ValueError('time must be finite and monotonic')
        self.last_now = now
        if self.started is None:
            self.started = self.entered = now
        if self.state in self.terminal:
            return Output(self.state)
        healthy = self.healthy(t, now)
        if self.state == 'WAIT':
            if healthy and t.landed and not t.armed and not t.failsafe:
                self.home = tuple(t.position)
                self.resets = t.reset_counter
                x, y, z = self.home
                z -= self.c.altitude
                s = self.c.side
                self.route = [(x+s,y,z), (x+s,y+s,z), (x,y+s,z), (x,y,z)]
                self.goal = (x,y,z)
                self.transition('PRESTREAM', now)
            elif now - self.entered > self.c.startup_timeout_s:
                self.transition('FAILED', now, 'startup readiness timeout')
            return Output(self.state, self.goal)
        if self.state not in {'LAND', 'ABORT'}:
            if not healthy:
                self.abort(now, 'invalid or stale telemetry')
            elif t.reset_counter != self.resets:
                self.abort(now, 'estimator local frame reset')
            elif t.failsafe:
                self.abort(now, 'PX4 failsafe')
            elif not self.in_envelope(t.position):
                self.abort(now, 'geofence exceeded')
            elif self.state in {'TAKEOFF', 'HOVER', 'SQUARE', 'TARGET', 'RETURN'} and (not t.offboard or not t.armed):
                self.abort(now, 'offboard or arming lost')
            elif now - self.started > self.c.total_timeout_s:
                self.abort(now, 'mission timeout')
            elif now - self.entered > self.c.stage_timeout_s:
                self.abort(now, 'stage timeout')
        if self.state in {'LAND', 'ABORT'}:
            # Landing completion requires fresh status + land detector, not position.
            fresh = (0 <= now-t.status_at <= self.c.stale_s and
                     0 <= now-t.land_at <= self.c.land_stale_s)
            if fresh and t.landed and not t.armed:
                self.transition('DONE' if self.state == 'LAND' else 'FAILED', now)
                return Output(self.state)
            if now - self.entered > self.c.landing_timeout_s:
                self.transition('FAILED', now, 'landing unconfirmed before timeout')
                return Output(self.state)
            # Stop OFFBOARD heartbeat; explicitly request PX4 native LAND.
            return Output(self.state, command=self.command('land', now))
        if self.state == 'PRESTREAM' and now-self.entered >= self.c.prestream_s:
            self.transition('MODE', now)
        if self.state == 'MODE':
            if t.offboard:
                self.transition('ARM', now)
            else:
                return Output(self.state, self.goal, self.command('offboard', now))
        if self.state == 'ARM':
            if t.armed:
                self.transition('TAKEOFF', now)
            else:
                return Output(self.state, self.goal, self.command('arm', now))
        if self.state == 'TAKEOFF' and self.reached(t.position, now):
            self.transition('HOVER', now)
        elif self.state == 'HOVER' and now-self.entered >= self.c.hover_s:
            self.goal = self.route[0]
            self.transition('SQUARE', now)
        elif self.state == 'SQUARE' and self.reached(t.position, now):
            self.index += 1
            if self.index < len(self.route):
                self.goal = self.route[self.index]
                self.transition('SQUARE', now)
            elif self.c.visit_target and self.target is not None and now-self.target_at <= self.c.target_max_age_s:
                self.goal = self.target
                self.transition('TARGET', now)
            else:
                self.goal = (self.home[0], self.home[1], self.home[2]-self.c.altitude)
                self.transition('RETURN', now)
        elif self.state == 'TARGET' and self.reached(t.position, now):
            self.goal = (self.home[0], self.home[1], self.home[2]-self.c.altitude)
            self.transition('RETURN', now)
        elif self.state == 'RETURN' and self.reached(t.position, now):
            self.transition('LAND', now)
            return Output(self.state, command=self.command('land', now))
        return Output(self.state, self.goal)
