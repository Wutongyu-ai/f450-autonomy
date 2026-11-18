import math
import unittest
from dataclasses import replace
from f450_mission.core import Config, Mission, Telemetry, enu_to_ned
from simulate import run, SCENARIOS


def healthy(now=0, **kw):
    return Telemetry(position_at=now,status_at=now,land_at=now,valid=True,**kw)


class MissionTests(unittest.TestCase):
    def airborne(self):
        m = Mission()
        m.tick(0,healthy())
        m.tick(2.1,healthy(2.1))
        m.tick(2.2,healthy(2.2,offboard=True))
        m.tick(2.3,healthy(2.3,offboard=True,armed=True,landed=False))
        return m

    def test_config_validation(self):
        for values in [{'altitude':math.nan},{'side':-1},{'altitude':9},
                       {'side':12},{'prestream_s':0.5},{'stale_s':0}]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                Config(**values)

    def test_no_arming_without_telemetry(self):
        m = Mission()
        self.assertIsNone(m.tick(0,Telemetry()).command)
        self.assertEqual(m.tick(61,Telemetry()).state,'FAILED')

    def test_reject_start_when_armed(self):
        m = Mission()
        self.assertEqual(m.tick(0,healthy(armed=True)).state,'WAIT')

    def test_prestream_before_mode(self):
        m = Mission()
        self.assertIsNone(m.tick(0,healthy()).command)
        self.assertIsNone(m.tick(1.9,healthy(1.9)).command)
        self.assertEqual(m.tick(2.1,healthy(2.1)).command,'offboard')

    def test_mode_confirmation_before_arm(self):
        m = Mission()
        m.tick(0,healthy())
        self.assertEqual(m.tick(2.1,healthy(2.1)).command,'offboard')
        self.assertIsNone(m.tick(2.2,healthy(2.2)).command)
        self.assertEqual(m.tick(2.3,healthy(2.3,offboard=True)).command,'arm')

    def test_stale_each_telemetry_channel(self):
        for channel in ['position_at','status_at','land_at']:
            m = self.airborne()
            t = healthy(3,armed=True,offboard=True,landed=False)
            setattr(t,channel,0)
            out = m.tick(3,t)
            self.assertEqual(out.state,'ABORT')
            self.assertEqual(out.command,'land')
            self.assertIsNone(out.setpoint)

    def test_future_timestamp_rejected(self):
        m = Mission()
        self.assertEqual(m.tick(0,healthy(5)).state,'WAIT')

    def test_one_hz_land_detector_is_not_stale(self):
        m = self.airborne()
        t = healthy(3.5,armed=True,offboard=True,landed=False)
        t.land_at = 2.5
        self.assertEqual(m.tick(3.5,t).state,'TAKEOFF')

    def test_nonfinite_position(self):
        for v in [math.nan,math.inf,-math.inf]:
            m = self.airborne()
            self.assertEqual(m.tick(3,healthy(3,position=(v,0,-3),armed=True,offboard=True)).state,'ABORT')

    def test_frame_reset(self):
        m = self.airborne()
        self.assertEqual(m.tick(3,healthy(3,reset_counter=(1,0),armed=True,offboard=True)).state,'ABORT')

    def test_landing_needs_fresh_disarmed_confirmation(self):
        m = self.airborne()
        m.abort(3,'test')
        self.assertEqual(m.tick(4,healthy(4,armed=True,landed=True)).state,'ABORT')
        self.assertEqual(m.tick(5,healthy(3,landed=True)).state,'ABORT')
        self.assertEqual(m.tick(6,healthy(6,landed=True)).state,'FAILED')

    def test_landing_timeout_does_not_claim_success(self):
        m = self.airborne()
        m.abort(3,'test')
        self.assertEqual(m.tick(44,healthy(44,armed=True,landed=False)).state,'FAILED')
        self.assertIn('unconfirmed',m.reason)

    def test_stage_timeout(self):
        m = self.airborne()
        self.assertEqual(m.tick(50,healthy(50,armed=True,offboard=True,landed=False)).state,'ABORT')

    def test_total_timeout(self):
        m = self.airborne()
        m.entered = 239
        self.assertEqual(m.tick(241,healthy(241,armed=True,offboard=True,landed=False)).state,'ABORT')
        self.assertEqual(m.reason,'mission timeout')

    def test_coordinate_transform(self):
        self.assertEqual(enu_to_ned((1,2,3)),(2,1,-3))

    def test_target_validation(self):
        m = self.airborne()
        self.assertTrue(m.accept_target((1,2,3),'map',0.2,3))
        for p,frame,age in [((1,2,3),'camera',0),((1,2,3),'map',2),
                            ((1,2,3),'map',-1),((20,20,3),'map',0),
                            ((1,2,math.nan),'map',0)]:
            self.assertFalse(m.accept_target(p,frame,age,3))

    def test_dwell_resets_on_excursion(self):
        m = self.airborne()
        self.assertFalse(m.reached((0,0,-3),3))
        self.assertFalse(m.reached((0,0,-2),3.4))
        self.assertFalse(m.reached((0,0,-3),3.6))
        self.assertTrue(m.reached((0,0,-3),4.2))

    def test_clock_backwards(self):
        m = self.airborne()
        with self.assertRaises(ValueError):
            m.tick(1,healthy(1))

    def test_closed_loop_scenarios(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                result = run(scenario)
                self.assertEqual(result['state'],'DONE' if scenario in {'nominal','target'} else 'FAILED')
                self.assertTrue(result['landing_confirmed'])
                if scenario in {'nominal','target'}:
                    self.assertEqual(result['square_waypoints_completed'],4)
                    states = [e['to'] for e in result['events']]
                    for state in ['TAKEOFF','HOVER','SQUARE','RETURN','LAND','DONE']:
                        self.assertIn(state,states)
                    if scenario == 'target':
                        self.assertIn('TARGET',states)


if __name__ == '__main__':
    unittest.main()
