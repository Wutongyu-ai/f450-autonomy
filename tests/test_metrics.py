import unittest
from trajectory_metrics import segment_distance, metrics

class MetricsTests(unittest.TestCase):
    def test_perpendicular_and_endpoint_distance(self):
        self.assertAlmostEqual(segment_distance((2,1,-3),(0,0,-3),(4,0,-3)),1)
        self.assertAlmostEqual(segment_distance((5,0,-3),(0,0,-3),(4,0,-3)),1)
        self.assertAlmostEqual(segment_distance((0,0,-3),(0,0,-3),(0,0,-3)),0)

    def test_heartbeat_gap_and_path(self):
        rows = [dict(time=0,state='HOVER',position=[0,0,-3],setpoint=[0,0,-3],heartbeat_sent=True),
                dict(time=.05,state='SQUARE',position=[2,1,-3],setpoint=[4,0,-3],heartbeat_sent=True),
                dict(time=.1,state='SQUARE',position=[4,0,-3],setpoint=[4,0,-3],heartbeat_sent=True)]
        result = metrics(rows)
        self.assertAlmostEqual(result['heartbeat_mean_hz'],20)
        self.assertAlmostEqual(result['square_reference_path_distance']['max_m'],1)

    def test_no_data_is_not_success(self):
        result = metrics([])
        self.assertIsNone(result['duration_s'])
        self.assertIsNone(result['square_reference_path_distance'])
